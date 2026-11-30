"""재시도 판정과 `Retry-After` 읽기. 각 소스의 재시도 설정·`core/ratelimit.py`·`core/browser/` 가 쓴다."""

import logging
from datetime import (
    datetime,
    timezone,
)
from email.utils import parsedate_to_datetime
from math import isfinite

from httpx import (
    HTTPStatusError,
    NetworkError,
    RemoteProtocolError,
    TimeoutException,
    TransportError,
)
from tenacity import RetryCallState

from jibsa.core.http.errors import describe_failed_attempt


logger = logging.getLogger(__name__)

# 다시 보내면 나을 수 있는 전송 오류: 시간 초과, 연결·읽기·쓰기 실패, 서버가 응답 중 끊음. 프록시 거절(ProxyError)·
# 지원하지 않는 URL(UnsupportedProtocol)·요청 형식 오류(LocalProtocolError)처럼 다시 보내도 같은 TransportError 는 빼서
# 재시도 대기와 요청 제한 슬롯을 쓰지 않는다 (2026-10-14 확인: CONNECT 를 403 으로 거절하는 프록시에 3번 시도)
RETRYABLE_TRANSPORT_ERRORS: tuple[type[TransportError], ...] = (TimeoutException, NetworkError, RemoteProtocolError)
RETRY_DEFAULT_WAIT_SECONDS: float = 1.0
RETRY_MAX_WAIT_SECONDS: float = 60.0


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
