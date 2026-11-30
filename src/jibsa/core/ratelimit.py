import asyncio
import json
import logging
import sys
import time
from collections.abc import (
    Awaitable,
    Callable,
    Generator,
)
from contextlib import (
    contextmanager,
)
from math import isfinite
from pathlib import Path

from httpx import (
    Request,
    Response,
)
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from jibsa.core.errors import JibsaError
from jibsa.core.state import (
    StateDirError,
    state_dir,
    write_text_atomic,
)

from typing import (
    Annotated,
    Any,
)


if sys.platform == 'win32':
    import msvcrt
else:
    import fcntl


logger = logging.getLogger(__name__)

WINDOW_SECONDS: float = 60.0


def whole_seconds(seconds: float) -> int:
    """남은 대기를 알릴 정수 초로 올린다. 0.999 를 더해 버려 61.0004초는 61초다 (`math.ceil` 이면 62초가 된다)."""
    return int(seconds + 0.999)


def wait_hint(seconds: int) -> str:
    """사이트가 429·5xx 와 함께 준 긴 Retry-After 를 알리는 hint 의 꼬리 문장. 5xx 면 부르는 쪽이 앞에 사이트 장애 안내를 붙인다."""
    return f'{seconds}초가 지난 뒤 다시 부르고, 그사이에는 다른 소스를 쓰세요'


class RateLimitedError(JibsaError):
    """요청을 보내기 전에 로컬 제한으로 거절했을 때.

    Args:
        source: 소스 이름 (naver, zigbang, daangn, dabang).
        retry_after: 다시 시도할 수 있을 때까지 남은 초.
        reason: 'cooldown' (429 이후 대기 중) 또는 'budget' (분당 상한 초과). 사이트가 정한 대기는 하위 클래스
            `ServerWaitError` ('server_wait') 다.
    """

    def __init__(self, source: str, retry_after: float, reason: str) -> None:
        seconds = max(whole_seconds(retry_after), 1)
        if reason == 'cooldown':
            message = f'{source} 요청이 429 로 차단되어 쿨다운 중입니다. {seconds}초 뒤 다시 시도하세요'
            hint = '쿨다운 중에는 요청을 보내지 않습니다. 그동안 다른 소스를 쓰세요'
        else:
            message = f'{source} 분당 요청 상한에 도달했습니다. {seconds}초 뒤 다시 시도하세요'
            hint = '조회 범위를 줄이거나 잠시 뒤 다시 시도하세요'
        super().__init__(
            code='RATE_LIMITED',
            message=message,
            hint=hint,
            details={'retry_after_seconds': seconds, 'reason': reason},
        )
        self.retry_after = retry_after
        self.reason = reason


class ServerWaitError(RateLimitedError):
    """사이트가 5xx 와 함께 재시도 대기 상한(60초)보다 오래 기다리라고 해서, 그 시간 동안 요청을 보내지 않을 때.

    에러 code 는 `UPSTREAM_ERROR`(사이트 장애)지만 요청 전에 로컬에서 거절한 것이라 `RateLimitedError` 를 물려받는다. 덤 조회가
    요청 제한처럼 `[실패]` 로 삼키고 남은 덤 조회를 멈추며 업데이트를 권하지 않게 한다. 네이버는 429 쿨다운(`RateLimitedError`)은
    덤 조회에서 잡지 않지만 이 에러는 잡는다 (`providers/naver/service/common/constants.py` `OPTIONAL_LOOKUP_ERRORS`). 물려받지 않으면 명령 도중 대기가 걸렸을 때
    받은 본 결과까지 버리고 명령 전체가 실패했고, 당근은 `UPSTREAM_ERROR` 인 `JibsaError` 를 API 변경으로 읽어 업데이트를 권했다
    (`providers/daangn/service/listing/listing.py`, 2026-11-30 구현 확인).

    Args:
        source: 소스 이름 (naver, zigbang, daangn, dabang).
        retry_after: 다시 시도할 수 있을 때까지 남은 초.
        status: 대기를 건 응답의 HTTP 상태. 매일 API 감시가 서버 오류(고장 아님)로 세는 근거라 싣는다. 모르면 None.
    """

    def __init__(self, source: str, retry_after: float, status: int | None) -> None:
        seconds = max(whole_seconds(retry_after), 1)
        shown = f'서버 오류(HTTP {status})' if status is not None else '서버 오류'
        # RateLimitedError.__init__ 은 code·문구를 RATE_LIMITED 로 정해 건너뛰고 JibsaError 를 바로 부른다
        JibsaError.__init__(
            self,
            code='UPSTREAM_ERROR',
            message=f'{source} 사이트가 기다려 달라고 했습니다 ({shown}). {seconds}초 뒤 다시 시도하세요',
            hint=f'사이트 장애일 수 있으니 {wait_hint(seconds)}',
            details={'retry_after_seconds': seconds, 'reason': 'server_wait', 'status': status},
        )
        self.retry_after = retry_after
        self.reason = 'server_wait'
        self.status = status


class RateLimitPolicy(BaseModel):
    """소스별 요청 제한 정책. 같은 소스를 쓰는 모든 프로세스가 공유한다.

    Args:
        min_interval: 요청 사이 최소 간격 (초).
        max_per_minute: 최근 60초 동안 허용하는 최대 요청 수. None 이면 제한 없음.
        cooldown: 429 를 받은 뒤 요청을 보내지 않는 시간 (초). 응답에
            `Retry-After` 가 있으면 그 값과 이 값 중 큰 쪽을 쓴다.
        max_wait: 한 요청이 슬롯을 기다릴 최대 시간 (초). 넘으면 기다리지 않고
            `RateLimitedError` 를 낸다.
        enabled: False 면 제한을 끈다.
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    min_interval: Annotated[
        float,
        Field(ge=0, description='요청 사이 최소 간격 (초)')
    ] = 0.5
    max_per_minute: Annotated[
        int | None,
        Field(ge=1, description='최근 60초 동안 최대 요청 수')
    ] = None
    cooldown: Annotated[
        float,
        Field(ge=0, description='429 이후 요청을 멈추는 시간 (초)')
    ] = 300.0
    max_wait: Annotated[
        float,
        Field(ge=0, description='슬롯 대기 최대 시간 (초)')
    ] = 60.0
    enabled: Annotated[
        bool,
        Field(description='제한 사용 여부')
    ] = True


class RateLimiter:
    """파일 기반 요청 제한기. 프로세스가 달라도 같은 소스는 같은 파일을 공유한다.

    상태 파일(`<state_dir>/ratelimit/<source>.json`)에 최근 요청 슬롯과 쿨다운 종료 시각, 사이트가 정한 서버 오류 대기
    종료 시각(`server_wait_until`)을 기록하고, 읽고 쓰는 동안 `flock`(Windows 는 `msvcrt.locking`)으로 잠근다. 잠금은 슬롯을
    예약하는 짧은 순간만 잡고, 실제 대기는 잠금 밖에서 한다.

    Args:
        source: 소스 이름. 상태 파일 이름이 된다.
        policy: 제한 정책.
    """

    def __init__(self, source: str, policy: RateLimitPolicy) -> None:
        self.source = source
        self.policy = policy

    @property
    def path(self) -> Path:
        return state_dir() / 'ratelimit' / f'{self.source}.json'

    def _read_state(self) -> dict[str, Any]:
        """상태 파일을 읽는다. 없거나 깨졌으면(JSON·UTF-8 해석 실패, 너무 깊게 중첩돼 읽지 못함) 빈 상태.

        쓰기는 임시 파일을 바꿔치기해 원자적이라 잠그지 않고 읽어도 반쯤 쓴 파일을 보지 않는다.
        """
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError as exc:
            # 경로 중간이 파일이면 macOS·Linux 는 NotADirectoryError 를 내지만 Windows 는 FileNotFoundError 를 내서 아직 기록이
            # 없는 것과 구분되지 않는다. 그 경로에는 상태를 쓸 수 없으니 같은 상태 디렉터리 오류로 본다
            # (2026-10-13 CI windows-latest: 상태 디렉터리 자리에 파일이 있어도 limits 가 빈 상태로 exit 0)
            if any(parent.is_file() for parent in self.path.parents):
                raise StateDirError(state_dir(), exc) from exc
            return {}
        except (ValueError, RecursionError):
            return {}
        except OSError as exc:
            raise StateDirError(state_dir(), exc) from exc
        # 손으로 고쳤거나 깨진 값(`null`, 문자열)이 `float()` 에서 터지면 그 소스의 모든 요청과 `limits --reset` 까지
        # PARSE_ERROR·INTERNAL_ERROR('다른 소스를 쓰세요')로 실패했다 (2026-10-11 실측: `{"recent": ["abc"]}`).
        # 그래서 숫자가 아닌 시각을 버린다. 다음에 쓸 때 정리된 상태로 덮어쓴다
        state: dict[str, Any] = {}
        if isinstance(data, dict):
            blocked_until = data.get('blocked_until')
            if _is_time(blocked_until):
                state['blocked_until'] = blocked_until
            # 서버 오류 대기도 쿨다운처럼 상한을 몰라 그대로 둔다. 상태 코드는 100~599 정수일 때만 남기고, 버려도 대기는 남는다
            server_wait_until = data.get('server_wait_until')
            if _is_time(server_wait_until):
                state['server_wait_until'] = server_wait_until
            server_wait_status = data.get('server_wait_status')
            if isinstance(server_wait_status, int) and not isinstance(server_wait_status, bool) and 100 <= server_wait_status <= 599:
                state['server_wait_status'] = server_wait_status
            recent = data.get('recent')
            if isinstance(recent, list):
                state['recent'] = [slot for slot in recent if _is_time(slot)]
        # 슬롯은 예약한 때부터 max_wait 안에만 잡힌다. 그보다 먼 미래 슬롯은 시계가 뒤로 갔거나(NTP 보정·VM 복원) 손으로 고친
        # 값이라 버린다 (2026-10-11 실측: recent 에 1시간 뒤 슬롯 하나로 직방 요청이 '3600초 뒤' RATE_LIMITED). 쿨다운
        # (blocked_until)은 서버 Retry-After 만큼 길 수 있어 상한을 몰라 그대로 둔다. 풀려면 limits --reset
        if 'recent' in state:
            latest = time.time() + self.policy.max_wait
            state['recent'] = [slot for slot in state['recent'] if slot <= latest]
        return state

    @contextmanager
    def _locked_state(self) -> Generator[dict[str, Any], None, None]:
        path = self.path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            lock = open(path.with_suffix('.lock'), 'a+')
        except OSError as exc:
            raise StateDirError(state_dir(), exc) from exc
        with lock:
            try:
                # 상태 파일 잠금을 잡는다. 다른 프로세스가 잡고 있으면 풀릴 때까지 기다린다
                if sys.platform == 'win32':
                    # Windows 에는 fcntl 이 없다. 잠금 파일 첫 바이트를 잠그고, 실패하면 1초 간격으로 10번 다시 시도한 뒤 OSError 를 낸다.
                    # 잠금은 슬롯을 예약하는 짧은 순간만 잡으므로 그 안에 풀린다
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    fcntl.flock(lock, fcntl.LOCK_EX)
            except OSError as exc:
                # 잠금을 지원하지 않는 파일 시스템(NFS·SMB 의 ENOLCK 등)도 모든 소스에서 같이 실패한다
                raise StateDirError(state_dir(), exc) from exc
            try:
                state = self._read_state()
                yield state
                try:
                    write_text_atomic(path, json.dumps(state))
                except OSError as exc:
                    raise StateDirError(state_dir(), exc) from exc
            finally:
                if sys.platform == 'win32':
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock, fcntl.LOCK_UN)

    def reserve(self) -> float:
        """다음 요청 슬롯을 예약하고 그때까지 기다릴 초를 돌려준다.

        Raises:
            RateLimitedError: 쿨다운 중이거나, 슬롯까지 `max_wait` 보다 오래
                기다려야 할 때. 이 경우 슬롯을 예약하지 않는다.
            ServerWaitError: 사이트가 정한 서버 오류 대기 중일 때 (슬롯을 예약하지 않는다).
        """
        if not self.policy.enabled:
            return 0.0
        with self._locked_state() as state:
            now = time.time()
            blocked_until = float(state.get('blocked_until', 0.0))
            if blocked_until > now:
                raise RateLimitedError(self.source, blocked_until - now, 'cooldown')
            server_wait_until = float(state.get('server_wait_until', 0.0))
            if server_wait_until > now:
                raise ServerWaitError(self.source, server_wait_until - now, state.get('server_wait_status'))

            recent = sorted(
                float(slot) for slot in state.get('recent', [])
                if float(slot) > now - WINDOW_SECONDS
            )
            slot = now
            if recent:
                slot = max(slot, recent[-1] + self.policy.min_interval)
            limit = self.policy.max_per_minute
            if limit is not None and len(recent) >= limit:
                slot = max(slot, recent[-limit] + WINDOW_SECONDS)

            delay = slot - now
            if delay > self.policy.max_wait:
                raise RateLimitedError(self.source, delay, 'budget')

            recent.append(slot)
            state['recent'] = recent
            return delay

    def _raise_if_cooling_down(self) -> None:
        """쿨다운 중이면 `RateLimitedError`, 서버 오류 대기 중이면 `ServerWaitError` 를 낸다.

        `reserve` 는 슬롯을 잡을 때만 쿨다운을 본다. 슬롯을 기다리는 동안 다른 프로세스가 429 를 받아 쿨다운을 걸면,
        미리 잡아 둔 슬롯(분당 상한이면 최대 `max_wait` 뒤)의 요청이 막힌 서버로 그대로 나갔다. 서버 오류 대기도 같다.
        """
        state = self._read_state()
        now = time.time()
        remaining = float(state.get('blocked_until', 0.0)) - now
        if remaining > 0:
            raise RateLimitedError(self.source, remaining, 'cooldown')
        remaining = float(state.get('server_wait_until', 0.0)) - now
        if remaining > 0:
            raise ServerWaitError(self.source, remaining, state.get('server_wait_status'))

    def acquire(self) -> None:
        delay = self.reserve()
        if delay > 0:
            time.sleep(delay)
            self._raise_if_cooling_down()

    async def aacquire(self) -> None:
        # reserve() 는 상태 파일 잠금(flock)을 기다린다. 다른 jibsa 프로세스가 잠금을 잡고 있을 때 이벤트 루프가 멈추지
        # 않도록 스레드에서 부른다
        delay = await asyncio.to_thread(self.reserve)
        if delay > 0:
            await asyncio.sleep(delay)
            self._raise_if_cooling_down()

    def block(self, retry_after: float | None = None) -> float:
        """429 를 받았을 때 쿨다운을 건다. 이미 더 긴 쿨다운이 있으면 유지한다.

        Returns:
            float: 쿨다운 종료 시각 (epoch 초).
        """
        if not self.policy.enabled:
            return 0.0
        seconds = max(self.policy.cooldown, retry_after or 0.0)
        with self._locked_state() as state:
            blocked_until = max(float(state.get('blocked_until', 0.0)), time.time() + seconds)
            state['blocked_until'] = blocked_until
            return blocked_until

    def wait_for_server(self, retry_after: float, status: int) -> float:
        """사이트가 5xx 와 함께 오래 기다리라고 했을 때 그 시간 동안 요청을 막는다. 이미 더 긴 대기가 있으면 유지한다.

        429 쿨다운(`block`)과 따로 둔다. 정책의 `cooldown` 을 섞지 않고 사이트가 준 시간만 쓴다.

        Args:
            retry_after: 사이트가 정한 대기 (초).
            status: 그 응답의 HTTP 상태. 대기를 건 응답이 서버 오류였다는 것을 에러에 싣는다 (`ServerWaitError`).

        Returns:
            float: 대기 종료 시각 (epoch 초). 정책이 꺼져 있으면 0.0.
        """
        if not self.policy.enabled:
            return 0.0
        with self._locked_state() as state:
            until = time.time() + retry_after
            if until > float(state.get('server_wait_until', 0.0)):
                state['server_wait_until'] = until
                state['server_wait_status'] = status
            return float(state['server_wait_until'])

    def record(self, count: int) -> None:
        """요청 제한 훅을 거치지 않고 이미 나간 요청 `count` 건을 최근 요청으로 남긴다.

        브라우저가 사이트 첫 화면을 열 때 페이지 JS 가 스스로 부르는 사이트 API 가 그런 요청이다. 기다리지 않고
        지금 시각으로 남겨, 이어지는 요청의 간격·분당 상한 계산에 들어가게 한다.
        """
        if not self.policy.enabled or count <= 0:
            return
        with self._locked_state() as state:
            now = time.time()
            recent = [float(slot) for slot in state.get('recent', []) if float(slot) > now - WINDOW_SECONDS]
            state['recent'] = sorted(recent + [now] * count)

    def reset(self) -> None:
        """쿨다운·서버 오류 대기와 요청 기록을 지운다."""
        with self._locked_state() as state:
            state.clear()

    def status(self) -> dict[str, Any]:
        """현재 쿨다운·서버 오류 대기·최근 60초 요청 수를 돌려준다. 읽기만 해서 쓰기 막힌 상태 폴더에서도 볼 수 있다."""
        state = self._read_state()
        now = time.time()
        blocked_until = float(state.get('blocked_until', 0.0))
        server_wait_until = float(state.get('server_wait_until', 0.0))
        recent = [float(slot) for slot in state.get('recent', []) if float(slot) > now - WINDOW_SECONDS]
        return {
            'source': self.source,
            'cooldown_remaining_seconds': max(whole_seconds(blocked_until - now), 0),
            'server_wait_remaining_seconds': max(whole_seconds(server_wait_until - now), 0),
            'requests_last_minute': len(recent),
            'policy': self.policy.model_dump(),
        }

    def on_rate_limited(self, response: Response) -> None:
        """429 응답이면 쿨다운을 걸고 곧바로 `RateLimitedError` 를 낸다.

        쿨다운(최소 2분)이 재시도 대기 상한(60초)보다 길어 재시도는 어차피 로컬에서
        거절된다. `HTTPStatusError` 로 두면 tenacity 가 `Retry-After` 만큼 헛되이
        기다리므로, 재시도 대상이 아닌 에러로 바로 끝낸다. 제한을 끈 정책이면
        아무것도 하지 않아 기존 429 재시도가 그대로 동작한다.
        """
        if response.status_code != 429 or not self.policy.enabled:
            return
        # core.http 의 파서를 쓰되 순환 import 를 피하려고 여기서 가져온다.
        from jibsa.core.http import retry_after_seconds

        header = response.headers.get('Retry-After')
        blocked_until = self.block(retry_after_seconds(header) if header else None)
        raise RateLimitedError(self.source, blocked_until - time.time(), 'cooldown')

    def on_server_wait(self, response: Response) -> None:
        """5xx 응답이 재시도 대기 상한(60초)보다 긴 `Retry-After` 를 주면 그 시간을 상태 파일에 남겨 다음 명령도 막는다.

        에러를 내지 않는다. 응답은 그대로 `raise_for_status` 와 재시도 술어(`retry_after_too_long`)로 가서 이 명령도 멈춘다.
        남기지 못해도(상태 폴더 오류) 경고만 낸다. 에러를 내면 원래 응답의 에러를 덮는다.
        """
        if response.status_code < 500 or not self.policy.enabled:
            return
        # core.http 의 판정을 쓰되 순환 import 를 피하려고 여기서 가져온다.
        from jibsa.core.http import long_retry_after

        seconds = long_retry_after(response.headers.get('Retry-After'))
        if seconds is not None:
            self.record_server_wait(seconds, response.status_code)

    def record_server_wait(self, retry_after: float, status: int) -> None:
        """사이트가 5xx 와 함께 정한 대기를 요청 제한 상태 파일에 남긴다 (`wait_for_server`). 정책이 꺼져 있으면 하지 않는다.

        남기지 못해도(상태 폴더 오류) 경고만 낸다. 에러를 내면 원래 응답의 에러나 뒤의 판정을 덮는다.
        """
        if not self.policy.enabled:
            return
        try:
            self.wait_for_server(retry_after, status)
        except (StateDirError, OSError) as error:
            logger.warning('사이트가 정한 대기를 요청 제한에 남기지 못했습니다: %s', error)

    def event_hooks(self) -> dict[str, list[Callable[..., None]]]:
        """sync httpx `Client` 용 event hooks: 요청 전 슬롯 대기, 응답 시 서버 오류 대기 기록·429 쿨다운."""
        def on_request(request: Request) -> None:
            self.acquire()

        def on_response(response: Response) -> None:
            self.on_server_wait(response)
            self.on_rate_limited(response)

        return {'request': [on_request], 'response': [on_response]}

    def async_event_hooks(self) -> dict[str, list[Callable[..., Awaitable[None]]]]:
        """`AsyncClient` 용 event hooks. 동작은 `event_hooks` 와 같다."""
        async def on_request(request: Request) -> None:
            await self.aacquire()

        async def on_response(response: Response) -> None:
            # 429 면 block(), 5xx 면 wait_for_server() 가 상태 파일 잠금을 기다리므로 aacquire 처럼 스레드에서 부른다
            if response.status_code >= 500:
                await asyncio.to_thread(self.on_server_wait, response)
            elif response.status_code == 429:
                await asyncio.to_thread(self.on_rate_limited, response)

        return {'request': [on_request], 'response': [on_response]}


def _is_time(value: Any) -> bool:
    """상태 파일에서 읽은 값을 시각으로 쓸 수 있는지. 숫자이고 유한한 실수로 바꿀 수 있어야 한다.

    약 1.8×10³⁰⁸ 이상인 정수는 실수로 바꿀 수 없어 `isfinite` 가 OverflowError 를 낸다. 잡지 않으면 깨진 값을 버리려던 정리가
    그 소스의 모든 요청과 `limits`·`limits --reset` 을 INTERNAL_ERROR 로 실패시켰다 (2026-11-23 리뷰·재현).
    """
    if not isinstance(value, (int, float)):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


