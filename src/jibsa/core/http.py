import asyncio
import json
import logging
import re
from abc import (
    ABC,
    abstractmethod,
)
from collections.abc import (
    Awaitable,
    Callable,
)
from datetime import (
    datetime,
    timezone,
)
from email.utils import parsedate_to_datetime
from functools import cached_property
from math import isfinite
from types import TracebackType
from urllib.parse import (
    urlsplit,
    urlunsplit,
)

from httpx import (
    AsyncClient,
    Client,
    HTTPError,
    HTTPStatusError,
    NetworkError,
    RemoteProtocolError,
    Response,
    TimeoutException,
    TransportError,
)
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)
from tenacity import RetryCallState

from jibsa.core.browser import (
    DISCARD_STATE_STATUSES,
    AsyncBrowserTransport,
    BrowserOptions,
    BrowserTransport,
)
from jibsa.core.ratelimit import (
    RateLimiter,
    RateLimitPolicy,
)

from typing import (
    Annotated,
    Any,
    ClassVar,
    TypeVar,
)


logger = logging.getLogger(__name__)

# 덤 조회(부가 정보·주소 다듬기 등)가 실패해도 주된 결과는 돌려줄 때 세 소스가 공통으로 잡는 실패: 재시도 뒤에도 남은
# HTTP 오류·timeout·연결 오류(HTTPError)와 응답 모양이 바뀐 경우(ValueError: JSON·UTF-8 해석 실패, pydantic
# ValidationError). 소스마다 더 잡는 것은 각 소스가 더한다 (직방 학군은 요청 제한, 당근은 GraphQL 에러를 담은 JibsaError).
# ValueError 는 jibsa 자체의 값 변환 실패도 잡지만, 응답 문자열을 숫자·날짜로 바꾸다 나는 실패도 형식 변경이라 가르지
# 않는다 (handle_errors 가 ValueError 를 PARSE_ERROR 로 보는 것과 같다)
OPTIONAL_LOOKUP_BASE_ERRORS: tuple[type[Exception], ...] = (HTTPError, ValueError)
# 다시 보내면 나을 수 있는 전송 오류: 시간 초과, 연결·읽기·쓰기 실패, 서버가 응답 중 끊음. 프록시 거절(ProxyError)·
# 지원하지 않는 URL(UnsupportedProtocol)·요청 형식 오류(LocalProtocolError)처럼 다시 보내도 같은 TransportError 는 빼서
# 재시도 대기와 요청 제한 슬롯을 쓰지 않는다 (2026-10-14 확인: CONNECT 를 403 으로 거절하는 프록시에 3번 시도)
RETRYABLE_TRANSPORT_ERRORS: tuple[type[TransportError], ...] = (TimeoutException, NetworkError, RemoteProtocolError)

BODY_PREVIEW_LIMIT: int = 2048
RETRY_BODY_PREVIEW_LIMIT: int = 200
RETRY_DEFAULT_WAIT_SECONDS: float = 1.0
RETRY_MAX_WAIT_SECONDS: float = 60.0
SENSITIVE_KEY_PATTERN: re.Pattern[str] = re.compile(
    r'(token|secret|password|passwd|api[-_]?key|access[-_]?key|'
    r'private[-_]?key|service[-_]?key|authorization|cookie|credential)',
    re.IGNORECASE,
)
# 따옴표 없는 값 한 낱말
_SENSITIVE_WORD: str = r'[^,;\s&}<\n]+'
# JSON 으로 읽히지 않는 본문(HTML·JS 안의 JSON, 잘린 JSON)에서 민감한 키 뒤의 값을 가린다. 키 뒤 따옴표(`"`·`'`·`\"`·`\\\"`)는
# 건너뛰고, 값은 모양마다 끝까지 가린다: 따옴표로 시작하면 같은 꼴의 닫는 따옴표까지(공백·`;` 포함), `[`·`{`·`(` 로 시작하면 닫는
# 괄호까지, 그 밖에는 한 낱말. `authorization` 은 스킴 낱말 뒤의 값까지(`Bearer`·`Token`·`KakaoAK` …), `cookie` 는 `;` 로 이은 쌍까지
# 가린다 (2026-11-24 확인: 따옴표 친 키·`\"` 로 감싼 키의 값, 공백 든 따옴표 값의 뒤 토막, 스킴 뒤 값, cookie 의 두 번째 쌍이 에러
# message 에 그대로 나갔다. 값을 따옴표 앞에서 끊으면 `token=["…"]` 처럼 괄호로 시작하는 값이 다시 나갔다)
SENSITIVE_TEXT_PATTERN: re.Pattern[str] = re.compile(
    r'(?P<head>(?:(?P<auth>[\w-]*authorization[\w-]*)|(?P<cookie>[\w-]*cookie[\w-]*)'
    r'|[\w-]*(?:token|secret|password|passwd|api[-_]?key|access[-_]?key|'
    r'private[-_]?key|service[-_]?key|credential)[\w-]*)'
    r'(?:\\*["\'])?\s*[=:]\s*)'
    r'(?:'
    r'(?P<quote>\\*["\']).*?(?P=quote)'
    r'|\[[^\]\n]*\]?|\{[^}\n]*\}?|\([^)\n]*\)?'
    rf'|(?(auth)(?:[A-Za-z][\w.-]*[ \t]+)?){_SENSITIVE_WORD}(?(cookie)(?:;[ \t]*{_SENSITIVE_WORD})*)'
    r')',
    re.IGNORECASE,
)

_T = TypeVar('_T', bound='BaseHTTPClient')


class ResponseStatusError(HTTPStatusError):
    """`HTTPStatusError` whose message carries a truncated response body."""


class BaseHTTPClient(BaseModel, ABC):
    """Shared base model for the httpx-based provider clients.

    Defines the connection options every provider shares and a unified
    lifecycle for the sync/async httpx clients. Subclasses declare their own
    `host` and build `_client` / `_async_client` with ``@cached_property``.

    Args:
        verify: TLS 인증서 검증. 요청은 Chromium 이 보내므로 켜기·끄기만 받는다 (Chromium 은 인증서 파일을 받지 않고
            내장 목록과 OS 에 설치된 인증서를 믿는다). Defaults to True.
        proxy: 브라우저가 쓸 프록시 URL. Defaults to None.
        timeout: 브라우저 요청의 응답 헤더가 올 때까지(연결 포함)와 본문 조각 사이 간격의 제한(초). httpx 의 읽기 제한처럼
            조금씩 계속 오는 응답은 전체가 더 길어도 받는다 (`core.browser.fetch.fetch_arguments`). Defaults to 20.
        rate_limit: 프로세스 간 공유 요청 제한 정책. None 이면 클래스의
            `default_rate_limit` 을 쓴다. Defaults to None.

    Attributes:
        source_name: 요청 제한 상태 파일 이름 (서브클래스가 지정).
        default_rate_limit: 서브클래스 기본 제한 정책.
        rate_limiter: `source_name` 과 정책으로 만든 `RateLimiter`. 서브클래스는
            `rate_limit_hooks()` / `async_rate_limit_hooks()` 를 httpx 클라이언트의
            `event_hooks` 로 넘긴다.
        browser_entry_url: 브라우저가 처음 열 사이트 화면 (서브클래스가 지정). 서브클래스는
            `browser_transport()` / `async_browser_transport()` 를 httpx 클라이언트의 `transport` 로 넘긴다.
        browser_ready_cookie: 첫 화면을 연 뒤 생길 때까지 기다리고, 남긴 쿠키를 쓸 수 있는지 볼 쿠키 이름.
        browser_api_hosts: 첫 화면이 보낸 요청을 요청 제한에 셀 사이트 API 호스트. 비면 `browser_entry_url` 의 호스트.
            호스트 필드에서 만드는 property 라, 호스트 필드를 바꿔도 맞는다 (서브클래스가 덮어쓴다). 서브클래스의 호스트
            필드(`host` 등)를 바꾸면 `browser_api_hosts` 는 따라 바뀌지만 첫 화면(`browser_entry_url`)은 그대로다. 요청은
            첫 화면 탭에서 보내므로 호스트를 다른 출처로 바꾸면 그 서버가 첫 화면 출처의 CORS 를 허용해야 한다.
        browser_discard_statuses: 우리 요청이 받으면 남긴 쿠키를 버릴 HTTP 상태.
    """

    source_name: ClassVar[str] = 'default'
    default_rate_limit: ClassVar[RateLimitPolicy] = RateLimitPolicy()
    browser_entry_url: ClassVar[str] = ''
    browser_ready_cookie: ClassVar[str | None] = None
    browser_discard_statuses: ClassVar[frozenset[int]] = DISCARD_STATE_STATUSES

    model_config = ConfigDict(
        extra='forbid',
    )

    verify: bool = True

    proxy: str | None = None

    timeout: Annotated[
        int,
        Field(gt=0)
    ] = 20

    rate_limit: RateLimitPolicy | None = None

    @cached_property
    def rate_limiter(self) -> RateLimiter:
        policy = self.rate_limit or self.default_rate_limit
        return RateLimiter(self.source_name, policy)

    def rate_limit_hooks(self) -> dict[str, list[Callable[..., None]]]:
        return self.rate_limiter.event_hooks()

    def async_rate_limit_hooks(self) -> dict[str, list[Callable[..., Awaitable[None]]]]:
        # async 쪽(이 훅, `_async_client`, provider 의 `arun_request_*`)은 CLI 가 부르지 않지만 라이브러리로 쓸 때의 공개 API 라
        # 일부러 둔다 (provider-conventions.md '요청 메서드'). 호출부 0건은 죽은 코드가 아니다. 2026-10-11 실측: 세 소스
        # arun_request_* 를 한 번씩 실제로 불러 모두 200 (직방 search_v2, 당근 livable_region_scopes, 네이버 시·도 목록)
        return self.rate_limiter.async_event_hooks()

    @property
    def browser_api_hosts(self) -> frozenset[str]:
        # 비면 첫 화면 호스트를 쓴다 (`BrowserOptions`). 서브클래스는 호스트 필드에서 만든다. 클래스 상수로 따로 적으면 호스트
        # 필드를 바꿨을 때 어긋나, 첫 화면이 그 호스트로 보낸 요청과 CORS 사전 요청을 요청 제한에 세지 못하고 첫 화면에서 받은
        # 그 호스트의 429 도 놓친다 (`core/browser/session.py` 의 `count_request`·`count_preflight`·`on_entry_rate_limited`)
        return frozenset()

    def _browser_options(self) -> BrowserOptions:
        return BrowserOptions(
            source=self.source_name, entry_url=self.browser_entry_url, ready_cookie=self.browser_ready_cookie,
            api_hosts=self.browser_api_hosts, discard_statuses=self.browser_discard_statuses,
            rate_limiter=self.rate_limiter, proxy=self.proxy, verify=self.verify, timeout=self.timeout,
        )

    def browser_transport(self) -> BrowserTransport:
        """사이트 첫 화면을 연 브라우저로 요청을 보내는 transport (`core/browser/`). 프록시도 브라우저가 쓴다."""
        return BrowserTransport(self._browser_options())

    def async_browser_transport(self) -> AsyncBrowserTransport:
        """`browser_transport()` 의 비동기판."""
        return AsyncBrowserTransport(BrowserTransport(self._browser_options()))

    @property
    @abstractmethod
    def _client(self) -> Client:
        """
        Synchronous HTTP client. Subclasses must override this with
        ``@cached_property`` so `close()` can locate it via
        ``__dict__.pop('_client', None)``. ``@cached_property`` cannot be
        combined with ``@abstractmethod``, so the abstract declaration stays a
        plain property.
        """
        ...

    @property
    @abstractmethod
    def _async_client(self) -> AsyncClient:
        """
        Asynchronous HTTP client. Subclasses must override this with
        ``@cached_property``; see ``_client``.
        """
        ...

    def close(self) -> None:
        """
        Close the sync client only: an async client cannot be closed from
        sync code. If ``arun_request_*`` was used, close with ``aclose()`` or
        ``async with`` instead (a plain ``with`` leaves the async pool open).
        """
        client: Client | None = self.__dict__.pop('_client', None)
        if client is not None:
            client.close()

    async def aclose(self) -> None:
        """
        Close the async client and the sync client too. 동기 클라이언트의 브라우저는 브라우저 스레드가 앞의 일(첫 화면이면 Chromium 띄우기에 문서
        40초·load 10초·쿠키 5초까지)을 마친 뒤 닫아(`core/browser/transport.py` `_BrowserThread`), 다른 스레드에서 기다려 이벤트 루프를 막지 않는다.
        """
        async_client: AsyncClient | None = self.__dict__.pop('_async_client', None)
        if async_client is not None:
            await async_client.aclose()
        await asyncio.to_thread(self.close)

    def __enter__(self: _T) -> _T:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None
    ) -> None:
        self.close()

    async def __aenter__(self: _T) -> _T:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None
    ) -> None:
        await self.aclose()


def create_base_url(host: str) -> str:
    """`https://<host>`. 요청은 https 첫 화면을 연 브라우저가 보내 http 는 혼합 콘텐츠로 막혀 스킴은 https 하나다."""
    return f'https://{host}'


def _redact_json(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: '<redacted>'
            if SENSITIVE_KEY_PATTERN.search(str(key))
            else _redact_json(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_json(item) for item in value]
    if isinstance(value, str):
        return _redact_text(value)
    return value


def _redact_text(value: str) -> str:
    # 따옴표로 시작한 값은 따옴표를 남긴다 (맞지 않은 `quote` 는 빈 글자가 된다)
    return SENSITIVE_TEXT_PATTERN.sub(r'\g<head>\g<quote><redacted>\g<quote>', value)


def strip_userinfo(netloc: str) -> str:
    """주소의 `netloc` 에서 사용자 정보(`user:pass@`)를 뗀 `호스트[:포트]`. 에러 문구에 싣는 주소에 쓴다."""
    return netloc.rsplit('@', 1)[-1]


def _request_origin(exc: HTTPStatusError) -> str:
    """Name the request behind a status error without assuming one was attached.

    `HTTPStatusError.request` raises rather than returning None when the error
    was built without one, so the attribute is never read unguarded.
    """
    try:
        request = exc.request
    except RuntimeError:
        return '<unknown request>'
    # 주소의 사용자 정보(@ 앞)·쿼리·조각은 에러 문구에 남기지 않는다
    parts = urlsplit(str(request.url))
    url = urlunsplit((parts.scheme, strip_userinfo(parts.netloc), parts.path, '', ''))
    return f'{request.method} {url}'


def _body_preview(response: Response, limit: int) -> str:
    """Render a response body short enough to sit inside an exception message.

    A body that was never read raises rather than returning text, so every
    failure here resolves to a marker instead of propagating.
    """
    try:
        body = response.text
    except Exception:
        return '<unread>'

    body = body.strip()
    if not body:
        return '<empty>'

    try:
        body = json.dumps(
            _redact_json(json.loads(body)),
            ensure_ascii=False,
        )
    except (json.JSONDecodeError, TypeError):
        body = _redact_text(body)

    if len(body) > limit:
        return f'{body[:limit]}... (truncated, {len(body)} chars)'
    return body


def raise_for_status(response: Response) -> None:
    """`Response.raise_for_status` that keeps the error body in the message.

    비공식 API 는 거절 사유를 본문에만 담아 보내므로(예: 직방의 "원룸의 경우 매매
    거래 유형은 존재하지 않습니다"), 본문을 잘라 예외 메시지에 붙인다. 헤더는
    인증정보가 있으므로 넣지 않는다.

    Raises:
        ResponseStatusError: If the response carries a `4xx` or `5xx` status.
            It subclasses `HTTPStatusError`, so retry predicates that match on
            that type are unaffected.
    """
    try:
        response.raise_for_status()
    except HTTPStatusError as exc:
        raise ResponseStatusError(
            f'{_request_origin(exc)} -> '
            f'{response.status_code} {response.reason_phrase}\n'
            f'Response body: {_body_preview(response, BODY_PREVIEW_LIMIT)}',
            request=exc.request,
            response=exc.response,
        ) from None


def error_body(exc: HTTPStatusError) -> dict[str, Any] | None:
    """HTTP 에러 응답의 본문 객체 (거절 사유 code·msg 를 읽을 때). JSON 객체가 아니면 None."""
    try:
        body = exc.response.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def describe_failed_attempt(exc: BaseException | None) -> str:
    """Render a failed attempt as one line for the retry log."""
    if exc is None:
        return '<no exception recorded>'
    if not isinstance(exc, HTTPStatusError):
        return f'{type(exc).__name__}: {exc}'

    body = ' '.join(_body_preview(exc.response, RETRY_BODY_PREVIEW_LIMIT).split())
    return (
        f'{_request_origin(exc)} -> '
        f'{exc.response.status_code} {exc.response.reason_phrase} '
        f'| body: {body}'
    )


def long_retry_after(header: str | None) -> float | None:
    """`Retry-After` 헤더가 재시도 대기 상한(`RETRY_MAX_WAIT_SECONDS`)보다 길면 그 초, 아니면 None.

    헤더가 없거나 비었거나 못 읽거나 60초 이하면 None 이다. 사이트가 60초보다 오래 기다리라고 한 응답을 가르는 한 곳이라,
    재시도 술어(`retry_after_too_long`)·5xx 대기 기록(`RateLimiter.on_server_wait`)·첫 화면(`BrowserState.finish_entry`)·
    에러 출력(`handle_errors`)이 모두 이것을 쓴다.
    """
    if not header:
        return None
    seconds = retry_after_seconds(header)
    if seconds is None or seconds <= RETRY_MAX_WAIT_SECONDS:
        return None
    return seconds


def retry_after_too_long(exc: BaseException) -> bool:
    """HTTP 에러 응답의 `Retry-After` 가 재시도 대기 상한(`RETRY_MAX_WAIT_SECONDS`)보다 긴지. 헤더가 없거나 못 읽으면 거짓.

    사이트가 60초보다 오래 기다리라고 하면 상한까지만 쉬고 다시 보내지 않고 재시도를 멈추게 하는 술어가 쓴다 (첫 화면은
    `BrowserState.finish_entry` 가 같은 기준으로 멈춘다).
    """
    return isinstance(exc, HTTPStatusError) and long_retry_after(exc.response.headers.get('Retry-After')) is not None


def should_retry_idempotent(exc: BaseException) -> bool:
    if isinstance(exc, HTTPStatusError):
        code = exc.response.status_code
        return (code >= 500 or code == 429) and not retry_after_too_long(exc)
    return isinstance(exc, RETRYABLE_TRANSPORT_ERRORS)


def retry_after_seconds(header: str) -> float | None:
    """Read a `Retry-After` value in either form RFC 9110 allows.

    Args:
        header (str): Raw header value, as delay-seconds or an HTTP-date.

    Returns:
        float | None: Seconds to wait, or None when the value parses as
            neither form.
    """
    try:
        seconds = float(header)
    except ValueError:
        pass
    else:
        return seconds if isfinite(seconds) else None

    try:
        deadline = parsedate_to_datetime(header)
    except (ValueError, OverflowError):
        # 연·일 숫자가 C long 을 넘으면 ValueError 가 아니라 OverflowError 가 난다
        return None
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    return (deadline - datetime.now(timezone.utc)).total_seconds()


def wait_retry_after(retry_state: RetryCallState) -> float:
    """Honour a rate-limit `Retry-After` header, capped at 60 seconds.

    Waits 1 second when the failure carries no usable header. A `Retry-After` over 60
    seconds never gets here: the retry predicates stop first (`retry_after_too_long`).
    """
    outcome = retry_state.outcome
    if outcome is None:
        return RETRY_DEFAULT_WAIT_SECONDS

    exc = outcome.exception()
    if not isinstance(exc, HTTPStatusError):
        return RETRY_DEFAULT_WAIT_SECONDS

    header = exc.response.headers.get('Retry-After')
    if not header:
        return RETRY_DEFAULT_WAIT_SECONDS

    seconds = retry_after_seconds(header)
    if seconds is None:
        return RETRY_DEFAULT_WAIT_SECONDS

    return min(max(seconds, 0.0), RETRY_MAX_WAIT_SECONDS)


def log_retry_before_sleep(retry_state: RetryCallState) -> None:
    outcome = retry_state.outcome
    next_action = retry_state.next_action
    if outcome is None or next_action is None:
        return

    logger.warning(
        'Attempt %s failed: %s | Retrying in %ss...',
        retry_state.attempt_number,
        describe_failed_attempt(outcome.exception()),
        next_action.sleep,
    )
