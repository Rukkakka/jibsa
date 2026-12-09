"""HTTP 에러 응답을 에러 문구로 만든다 (본문 미리보기·민감한 값 가리기). `core/http/retry.py`·`core/browser/`·각 소스가 쓴다."""

import json
import re
from urllib.parse import (
    urlsplit,
    urlunsplit,
)

from httpx import (
    HTTPError,
    HTTPStatusError,
    Response,
)

from typing import Any


# 덤 조회(부가 정보·주소 다듬기 등)가 실패해도 주된 결과는 돌려줄 때 세 소스가 공통으로 잡는 실패: 재시도 뒤에도 남은
# HTTP 오류·timeout·연결 오류(HTTPError)와 응답 모양이 바뀐 경우(ValueError: JSON·UTF-8 해석 실패, pydantic
# ValidationError). 소스마다 더 잡는 것은 각 소스가 더한다 (직방 학군은 요청 제한, 당근은 GraphQL 에러를 담은 JibsaError).
# ValueError 는 jibsa 자체의 값 변환 실패도 잡지만, 응답 문자열을 숫자·날짜로 바꾸다 나는 실패도 형식 변경이라 가르지
# 않는다 (handle_errors 가 ValueError 를 PARSE_ERROR 로 보는 것과 같다)
OPTIONAL_LOOKUP_BASE_ERRORS: tuple[type[Exception], ...] = (HTTPError, ValueError)

BODY_PREVIEW_LIMIT: int = 2048
RETRY_BODY_PREVIEW_LIMIT: int = 200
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
# message 에 그대로 나갔다. 값을 따옴표 앞에서 끊으면 `token=["…"]` 처럼 괄호로 시작하는 값이 다시 나갔다).
# 머리를 낱말 시작 + 앞보기 + 소유 수량자로 둔 것은, 앞이 열린 `[\w-]*키워드[\w-]*` 가 긴 낱말(base64url 덩어리, 키워드가
# 되풀이되는 글자)에서 제곱 시간이 걸려서다 (2026-12-08 공통 코드 리뷰: 4만 자 본문을 가리는 데 33초, 시작 경계만 붙이면
# `cookie` 되풀이에서 여전히 제곱)
SENSITIVE_TEXT_PATTERN: re.Pattern[str] = re.compile(
    r'(?<![\w-])(?P<head>(?:(?P<auth>(?=[\w-]*?authorization)[\w-]++)|(?P<cookie>(?=[\w-]*?cookie)[\w-]++)'
    r'|(?=[\w-]*?(?:token|secret|password|passwd|api[-_]?key|access[-_]?key|'
    r'private[-_]?key|service[-_]?key|credential))[\w-]++)'
    r'(?:\\*["\'])?\s*[=:]\s*)'
    r'(?:'
    r'(?P<quote>\\*["\']).*?(?P=quote)'
    r'|\[[^\]\n]*\]?|\{[^}\n]*\}?|\([^)\n]*\)?'
    rf'|(?(auth)(?:[A-Za-z][\w.-]*[ \t]+)?){_SENSITIVE_WORD}(?(cookie)(?:;[ \t]*{_SENSITIVE_WORD})*)'
    r')',
    re.IGNORECASE,
)


class ResponseStatusError(HTTPStatusError):
    """`HTTPStatusError` whose message carries a truncated response body."""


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
    except (json.JSONDecodeError, TypeError, RecursionError):
        # 아주 깊게 중첩된 JSON 은 `json.loads`·`_redact_json` 이 재귀 한도를 넘으니 글자로 가린다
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
    except (ValueError, RecursionError):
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
