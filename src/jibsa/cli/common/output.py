import json
import sys
from collections.abc import (
    Generator,
    Mapping,
    Sequence,
)
from contextlib import contextmanager
from difflib import get_close_matches

import typer
from httpx import (
    HTTPError,
    HTTPStatusError,
    ProxyError,
)
from pydantic import (
    BaseModel,
    ValidationError,
)
from pydantic_core import ErrorDetails
from typer._click.exceptions import (  # Typer 가 내장한 Click 의 예외. 비공개 경로라 Typer 업그레이드 시 확인 필요.
    ClickException,
)
from typer._click.globals import get_current_context

from jibsa.core.browser import (
    CERT_HINT,
    PROXY_HINT,
    CertificateError,
    CorsBlockedError,
    EntryStatusError,
)
from jibsa.core.dates import reset_unread_dates
from jibsa.core.errors import JibsaError
from jibsa.core.http.retry import long_retry_after
from jibsa.core.listing import (
    Listing,
    listing_model_field_names,
)
from jibsa.core.notes import (
    note,
    tagged_notes,
)
from jibsa.core.numbers import format_manwon
from jibsa.core.ratelimit import (
    wait_hint,
    whole_seconds,
)
from jibsa.core.result import (
    PAGE_FIELDS,
    SITE_NAMES,
    Result,
    collected_notes,
)
from jibsa.core.schema import (
    is_request_validation_error,
    reset_null_item_tally,
)

from typing import (
    Any,
)


# 지금 도는 명령의 소스. `handle_errors` 가 명령이 도는 동안만 정해 두고, `emit` 이 읽는다 (명령 코드 85곳이 소스를 다시 넘기지 않게).
# 명령 밖에서 부른 `emit` 은 소스를 몰라 공통 안내를 붙이지 않는다
_command_source: str | None = None
# 출력 좌표의 소수 자리. 일곱째 자리가 약 1cm 라 원본 정밀도를 잃지 않는다
COORDINATE_DECIMALS: int = 7
# 1억 (만원). 이만큼 이상 금액이 있으면 notes 에 억 환산 예시를 붙인다 (`manwon_note`)
MANWON_PER_EOK: int = 10000
# 사이트 API 가 이 상태로 답하면 사이트 장애로 안내한다. 게이트웨이·점검·시간 초과라 요청 모양이 틀려 나는 일이 드물다.
# 500 은 다방 학교 단계 코드가 틀릴 때도 나서 스펙 변경 hint 그대로 둔다 (2026-12-08 공통 코드 리뷰·사용자 결정)
GATEWAY_ERROR_STATUSES: tuple[int, ...] = (502, 503, 504)
# `--fields` 로 고르지 않아도 늘 내는 묶음 필드 (묶음 설명 → 필드). 묶음 필드는 묶음 매물에만 있어 다른 매물에는 키가 없다.
# 도움말(`options.FieldsOption`)도 이 표에서 만든다.
# - 네이버 중복 묶음: notes 가 가리키는 중개사 수·호가 범위. 2026-10-31 재검증: --fields price_manwon,…
#   으로 고르자 묶음 범위(30억~33억)가 빠져 notes 가 가리키는 33억 호가를 보지 못하고 최고 호가를 32억으로 답했다
# - 직방 아파트 묶음: 빠지면 가격이 묶음 최저가인지 모르고 매물별 가격을 볼 묶음 ID 도 없다. 신규분양이면 가격이 분양가인지도 모른다
# - 직방 상가 공실 묶음: 빠지면 `--business` 결과 뒤쪽 공실 줄을 업종 매물과 가를 수 없는데 [참고] 안내는 이 키를 읽으라고 한다
#   (2026-11-20 리뷰 재현: --fields id,business,rent_manwon 에 키가 없었다)
ALWAYS_FIELD_GROUPS: dict[str, tuple[str, ...]] = {
    '네이버 중복 묶음': ('realtor_count', 'asking_range'),
    '직방 아파트 묶음': ('mixed_prices', 'catalog_id', 'listing_ids', 'realtor_count', 'listing_kind'),
    '직방 상가 공실 묶음': ('vacant_section',),
}
# 다음 명령에 넘길 id 와 묶음 필드. 당근 주변 동 표시(in_regions)는 동 검색이 그 동 매물만 주게 되어 없앴다 (#215)
ALWAYS_FIELDS: frozenset[str] = frozenset({'id'}).union(*ALWAYS_FIELD_GROUPS.values())


def _dumps(data: Any, pretty: bool | None) -> str:
    if pretty is None:
        pretty = sys.stdout.isatty()
    # 리뷰 오탐 (2026-10-18, 근거 고침 2026-11-20): allow_nan 을 끄지 않는다. 끄면 NaN 하나에 출력 전체가 실패하므로 끄지 않고,
    # 글자로 오는 당근 숫자(`LooseFloat`)는 유한하지 않으면 그 단계(`_to_float`)에서 모름(None)으로 바꿔 NaN 이 되지 않게 한다
    return json.dumps(
        data,
        ensure_ascii=False,
        indent=2 if pretty else None,
        separators=None if pretty else (',', ':'),
    )


def _tidy_numbers(value: Any) -> Any:
    """숫자를 짧게 쓴다. `lat`·`lng` 는 소수 일곱째 자리(약 1cm)로 반올림해 부동소수점 찌꺼기(127.04934499999999)를
    지우고, 소수점 아래가 없는 실수는 정수로 쓴다 (`1000.0` → `1000`). 매물마다 금액·면적에 붙는 `.0` 이 토큰만 쓴다.
    """
    if isinstance(value, dict):
        return {
            key: _tidy_numbers(round(item, COORDINATE_DECIMALS) if key in ('lat', 'lng') and isinstance(item, float) else item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_tidy_numbers(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _listing_models(value: Any) -> set[type[Listing]]:
    """결과에 든 매물 모델 (통근 검색은 역 묶음 안)."""
    if isinstance(value, Listing):
        return {type(value)}
    if isinstance(value, BaseModel):
        value = [getattr(value, name) for name in type(value).model_fields]
    elif isinstance(value, Mapping):
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        return set().union(*(_listing_models(item) for item in value))
    return set()


def missing_fields_note(data: Any, fields: list[str]) -> str | None:
    """`--fields` 로 고른 필드 중 이 결과의 매물 모델에 없는 것을 알리는 안내. 매물이 없으면 알 수 없어 None.

    `check_fields` 는 모든 명령의 매물 필드로 보아, 다른 명령에만 있는 필드는 통과한 뒤 출력에서 조용히 빠진다 (2026-10-23
    실측: 통근 검색을 맡긴 에이전트 2명 모두 당근 역 검색의 walk_minutes 를 골라 역까지 도보 시간 walk_to_station_minutes 를
    받지 못했다. 그때 이름이고 지금은 통근 검색도 walk_minutes 로 같다). 한 명령도 모드(동·역·단지·--details)마다 매물 모델이 달라 요청 전에는 가릴 수 없어, 요청 뒤에 알린다.
    """
    models = _listing_models(data)
    if not models:
        return None
    names = list(dict.fromkeys(
        name
        for model in sorted(models, key=lambda model: model.__name__)
        for name in listing_model_field_names(model)
    ))
    missing = [field for field in fields if field not in names]
    if not missing:
        return None
    # 목록만 주면 다시 부르지 않고 넘어가서 비슷한 이름을 앞에 둔다 (2026-10-23 에이전트 검증: walk_minutes 안내를 받은
    # 에이전트가 walk_to_station_minutes 로 다시 부르지 않았다. 당시 이름이고 지금은 통근 검색도 walk_minutes 로 같다)
    similar = [f'{field} 대신 {match[0]}' for field in missing if (match := get_close_matches(field, names, n=1, cutoff=0.6))]
    return note(
        '참고',
        f"--fields 에서 이 명령의 매물에 없어 빠진 필드: {', '.join(missing)}"
        + (f" ({', '.join(similar)})" if similar else '')
        + f". 이 명령의 매물 필드: {', '.join(names)}",
    )


def manwon_text(value: int | float) -> str:
    """만원 금액을 읽는 금액으로 쓴다 (`440000` → '44억 원', `119700` → '11억 9,700만 원', `1000` → '1,000만 원').

    소수점 아래가 있으면 원까지 쓴다 (`123456.78` → '12억 3,456만 7,800 원', `10000.5` → '1억 5,000 원').
    """
    won = 0
    if not float(value).is_integer():
        value, won = divmod(round(value * MANWON_PER_EOK), MANWON_PER_EOK)
    eok, man = divmod(int(value), MANWON_PER_EOK)
    parts = ([f'{eok:,}억'] if eok else []) + ([f'{man:,}만'] if man else []) + ([f'{won:,}'] if won else [])
    return ' '.join(parts or ['0']) + ' 원'


def _manwon_values(value: Any, key: str = '') -> Generator[int | float, None, None]:
    """출력의 만원 금액 (키가 `_manwon` 으로 끝나는 값과 그 범위 목록). 정수로 읽히는 값은 `int`, 소수점 아래가 있는 값은 `float` 그대로 낸다."""
    if isinstance(value, Mapping):
        for name, item in value.items():
            yield from _manwon_values(item, name)
    elif isinstance(value, list):
        for item in value:
            yield from _manwon_values(item, key)
    elif key.endswith('_manwon') and isinstance(value, int | float) and not isinstance(value, bool):
        yield int(value) if float(value).is_integer() else value


def manwon_note(payload: Any) -> str | None:
    """1억 이상 금액이 있으면 그 결과의 값으로 만든 억 환산 예시. 없으면 None.

    가이드의 환산 규칙만으로는 큰 금액의 자리를 틀린다 (2026-10-24 에이전트 검증: sonnet 이 당근 실거래 440000 을
    '4억 4,000만 원' 으로 28번 중 8번 옮겼다. 가이드 예시와 같은 숫자 119700 도 '1억 1,970만' 으로 적었고, 규칙 문구를
    바꿔도 줄지 않았다). 숫자 바로 옆 notes 에 정답을 둔다 (같은 때 나란히 돌려 이 안내가 있으면 8번 중 0번, 끄면 8번 중
    2번). 가장 큰 값과, 끝자리가 있는지가 다른 값(있으면) 하나를 든다. 1억 이상 정수가 없고 소수(원 단위 평균 등)만 있으면
    가장 큰 소수 하나로 만들고, 원까지 쓴다 (`123456.78 = 12억 3,456만 7,800 원`).
    """
    big = [value for value in _manwon_values(payload) if value >= MANWON_PER_EOK]
    values = sorted({value for value in big if isinstance(value, int)}, reverse=True)
    if not values:
        if not big:
            return None
        return note('참고', f'금액은 만원 단위입니다: {format_manwon(max(big))} = {manwon_text(max(big))}')
    round_eok = values[0] % MANWON_PER_EOK == 0
    examples = [values[0], *[value for value in values[1:] if (value % MANWON_PER_EOK == 0) != round_eok][:1]]
    return note('참고', '금액은 만원 단위입니다: ' + ', '.join(f'{value} = {manwon_text(value)}' for value in examples))


def _field_values(value: Any, field: str) -> Generator[Any, None, None]:
    """출력에서 키가 `field` 인 값 (매물 목록·상세, 통근 검색은 역 묶음 안)."""
    if isinstance(value, Mapping):
        for name, item in value.items():
            if name == field:
                yield item
            else:
                yield from _field_values(item, field)
    elif isinstance(value, list):
        for item in value:
            yield from _field_values(item, field)


def yearly_rent_note(payload: Any) -> str | None:
    """연세(`yearly_rent_manwon`, 당근 제주 매물)가 있으면 그 결과의 값으로 연세를 읽는 법을 알리는 안내. 없으면 None.

    연세는 1년치 월세를 한 번에 내는 제주 거래라 만원 숫자만 보면 월세로 읽어 열두 배로 셈하기 쉽다. 억 환산 안내
    (`manwon_note`)처럼 숫자 옆 notes 에 결과의 실제 값으로 정답을 둔다. `--fields` 로 고른 뒤의 값으로 만든다.
    """
    value = next(
        (
            int(item) for item in _field_values(payload, 'yearly_rent_manwon')
            if isinstance(item, int | float) and not isinstance(item, bool) and item > 0 and float(item).is_integer()
        ),
        None,
    )
    if value is None:
        return None
    return note(
        '참고', f'연세는 1년치 월세를 한 번에 내는 제주 거래입니다: yearly_rent_manwon {value} = 1년에 {manwon_text(value)} (월세 아님)',
    )


def _is_page(value: Any) -> bool:
    """페이지 결과 dict 인지 (`PAGE_FIELDS` 여섯 칸과 `items` 를 모두 키로 가진 dict). 통근 검색은 역마다 안쪽에도 있다."""
    return isinstance(value, dict) and 'items' in value and all(name in value for name in PAGE_FIELDS)


def _order_pages(value: Any) -> Any:
    """결과 안의 모든 페이지 dict 를 '페이지 칸 여섯 → 나머지 칸(원래 순서) → items' 순서로 다시 세운다 (안쪽까지)."""
    if isinstance(value, dict):
        ordered = {key: _order_pages(sub) for key, sub in value.items()}
        if not _is_page(value):
            return ordered
        return {
            **{name: ordered[name] for name in PAGE_FIELDS},
            **{key: sub for key, sub in ordered.items() if key not in PAGE_FIELDS and key != 'items'},
            'items': ordered['items'],
        }
    if isinstance(value, list):
        return [_order_pages(item) for item in value]
    return value


def _select_fields(value: Any, fields: frozenset[str]) -> Any:
    """`items` 목록(통근 검색은 역마다의 `items`)의 매물에서 고른 필드만 남긴다. 원소가 페이지 dict(통근 검색의 역)면 거르지 않고 그 안으로 들어간다. 결과 머리(total·notes 등)는 그대로."""
    if isinstance(value, dict):
        return {
            key: [
                _select_fields(item, fields) if _is_page(item)
                else {name: field for name, field in item.items() if name in fields} if isinstance(item, dict)
                else item
                for item in sub
            ] if key == 'items' and isinstance(sub, list) else _select_fields(sub, fields)
            for key, sub in value.items()
        }
    if isinstance(value, list):
        return [_select_fields(item, fields) for item in value]
    return value


def emit(
    data: BaseModel | dict[str, Any],
    pretty: bool | None = None,
    notes: list[str] | None = None,
    next_token: str | None = None,
    fields: list[str] | None = None,
    head: dict[str, Any] | None = None,
) -> None:
    """결과를 `{"notes": [...], "result": {...}}` 틀 하나로 stdout 에 쓴다.

    `notes` 는 안내가 없어도 `[]` 로 늘 있고, `result` 는 `data`(모델이나 dict)의 칸이다. 목록 결과(`Page`·`OptionalPage`)는
    페이지 칸 여섯(`PAGE_FIELDS`) → `head` 와 그 명령의 다른 칸 → `items` 순서로 세운다 (안쪽 페이지도 같다). 값을 모르는
    필드는 `null` 로 남기고, 매물에 해당 없는 필드는 `Listing` 이 키째 뺀다 (`Listing.not_applicable_fields`).
    `next_token`(이어 받기 표, `jibsa.cli.common.paging`)이 있으면 `result` 의 `next` 로 넣고, 없으면 모델이 든 `next: null` 그대로다.
    `fields`(`--fields`)를 주면 매물마다 그 필드와 늘 내는 필드(`ALWAYS_FIELDS`)만 남긴다. `data` 가 `Result` 면 그
    `notes` 를 넘겨받은 `notes` 뒤에 붙인다. 지역·범위처럼 결과 모델에 없는 칸을 결과 앞(목록이면 페이지 칸 바로 뒤)에 붙일 때는
    결과를 dict 로 풀지 말고 `head` 로 준다 (dict 로 풀면 결과의 `notes` 와 매물 모델을 알 수 없다).
    출력에 연세(`yearly_rent_manwon`)나 1억 이상 금액이 있으면 그 값으로 만든 읽는 법(`yearly_rent_note`·`manwon_note`)을
    `notes` 끝에 붙인다. 출력 날짜 칸에서 읽지 못한 날짜가 있으면 칸마다 `[참고]` 한 줄을 붙인다 (`unread_date_notes`).
    명령이 응답에서 빈 항목을 뺐으면(합 > 0) 공통 `[제외]` 안내를 늘 붙인다. `notes` 에 자리별 빈 항목 안내가 이미 있으면
    응답 전체 수가 위 안내와 겹칠 수 있다는 문구로 붙인다.
    """
    # 결과의 안내는 명령이 넘긴 안내 뒤에 붙인다 (명령마다 `notes=… + result.notes` 로 넘기던 순서)
    if isinstance(data, Result):
        notes = [*(notes or []), *data.notes]
    # 새 dict 로 만든다 (`next` 를 넣어도 명령이 넘긴 dict 는 그대로)
    payload: dict[str, Any] = {**(head or {}), **(data.model_dump(mode='json') if isinstance(data, BaseModel) else data)}
    if fields:
        payload = _select_fields(payload, frozenset(fields) | ALWAYS_FIELDS)
        if missing := missing_fields_note(data, fields):
            notes = [*(notes or []), missing]
    # 고른 필드만 남긴 뒤에 만든다 (예시 값이 출력에 있어야 한다)
    if yearly := yearly_rent_note(payload):
        notes = [*(notes or []), yearly]
    if money := manwon_note(payload):
        notes = [*(notes or []), money]
    site = SITE_NAMES.get(_command_source or '')
    # 못 읽은 날짜 `[참고]` 와 빈 항목 공통 `[제외]` 안내 (`collected_notes`). 명령 밖(`handle_errors` 밖)에서 부른 `emit` 은 소스를 몰라 붙이지 않는다.
    # `--fields` 로 고르지 않은 날짜 칸의 안내는 뺀다
    if site is not None and (collected := collected_notes(site, notes or [], frozenset(fields) if fields else None)):
        notes = [*(notes or []), *collected]
    if next_token is not None:
        payload['next'] = next_token
    typer.echo(_dumps(_tidy_numbers({'notes': tagged_notes(notes or []), 'result': _order_pages(payload)}), pretty))


def emit_error(code: str, message: str, hint: str | None = None, /, details: dict[str, Any] | None = None, **extra: Any) -> None:
    """`{"error": {...}}` 를 stderr 에 쓴다. 터미널이면 들여쓰기, 아니면 한 줄.

    `code`·`message`·`hint` 는 위치 인자로만 받아, `JibsaError.details` 에 같은 이름의 키가 있어도 인자가 겹쳐
    (TypeError) 에러 JSON 대신 traceback 으로 끝나지 않는다. 겹친 키는 앞의 세 값을 덮어쓰지 않는다.
    `details` 는 `JibsaError.details` 라 None 도 null 로 싣는다 (모름, 예: `candidate_count`). 다른 키워드 값은 None 이면 뺀다.
    """
    error: dict[str, Any] = {'code': code, 'message': message}
    if hint:
        error['hint'] = hint
    error.update({
        key: value for key, value in extra.items()
        if value is not None and key not in ('code', 'message', 'hint')
    })
    error.update({key: value for key, value in (details or {}).items() if key not in ('code', 'message', 'hint')})
    # 들여쓰기는 stdout 이 아니라 에러를 쓰는 stderr 가 터미널인지로 정한다 (`jibsa ... | jq` 도 에러는 터미널에 보인다)
    typer.echo(_dumps({'error': error}, sys.stderr.isatty()), err=True)


def request_validation_message(errors: Sequence[ErrorDetails]) -> str:
    """요청 모델 검증 오류의 에러 `message`. 검증 함수가 던진 ValueError 는 pydantic 이 붙이는 'Value error, ' 를 뗀다.

    `handle_errors` 와, 같은 문구에 hint 만 바꿔 내는 명령(당근 `search complexes` 의 가격 조건)이 같이 쓴다.
    """
    return '; '.join(
        str(error['ctx']['error'])
        if error.get('type') == 'value_error' and 'error' in error.get('ctx', {})
        else error['msg']
        for error in errors
    )


@contextmanager
def handle_errors(source: str) -> Generator[None, None, None]:
    """예외를 `{"error": {...}}` JSON 으로 stderr 에 쓰고 exit code 1 (입력 검증 실패는 2) 로 끝낸다.

    LLM 이 실패 원인을 읽고 다음 행동(재시도, 조건 수정)을 고를 수 있도록
    코드와 힌트를 함께 남긴다. 예상하지 못한 예외도 traceback 대신 INTERNAL_ERROR 로 쓴다.
    명령이 시작할 때 응답에서 뺀 빈 항목의 합과 못 읽은 날짜 모음을 비우고, 명령이 도는 동안 `emit` 이 그 소스를 읽을 수 있게 정해 둔다.
    """
    global _command_source
    reset_null_item_tally()
    reset_unread_dates()
    _command_source = source
    try:
        yield
    except JibsaError as exc:
        # 다른 소스 때문에 난 에러(지역 조회를 맡은 직방의 요청 제한 등)는 details 의 source 가 이긴다
        emit_error(exc.code, exc.message, exc.hint, source=source, details=exc.details)
        # 조회 중에야 알 수 있는 입력 오류(오피스텔에 평형 조건 등)도 사용법 오류와 같은 exit code 2 로 맞춘다
        raise typer.Exit(code=2 if exc.code == 'INVALID_ARGUMENT' else 1)
    except ValidationError as exc:
        if not is_request_validation_error(exc):
            # 응답 모델 검증 실패는 소스 응답이 바뀐 것이다. 입력을 고쳐도 소용없다. 어느 필드인지 없으면 원인을 못 찾는다
            emit_error(
                'PARSE_ERROR',
                f'{exc.title} 검증 실패: ' + '; '.join(
                    f"{'.'.join(map(str, error['loc']))}: {error['msg']}" for error in exc.errors()
                ),
                '비공식 API 응답 형식이 바뀌었을 수 있습니다. 다른 소스를 쓰세요',
                source=source,
            )
            raise typer.Exit(code=1)
        # 사용법 오류(jibsa.cli.app.run)와 같은 '<명령> --help' 힌트. 명령 밖이면 일반 문구
        context = get_current_context(silent=True)
        emit_error(
            'INVALID_ARGUMENT',
            request_validation_message(exc.errors()),
            '옵션 값을 확인하세요' if context is None else f"'{context.command_path} --help' 로 사용법을 확인하세요",
            source=source,
        )
        # 사용법 오류와 같은 종류라 exit code 도 2 로 맞춘다.
        raise typer.Exit(code=2)
    except HTTPStatusError as exc:
        status = exc.response.status_code
        code = {
            404: 'NOT_FOUND',
            429: 'RATE_LIMITED',
        }.get(status, 'UPSTREAM_ERROR')
        # 요청 제한이 켜져 있으면(CLI 는 늘) 429 는 응답 훅이 쿨다운을 걸고 RateLimitedError 로 바꿔 여기 오지 않는다.
        # 제한을 끈 정책(RateLimitPolicy(enabled=False))만 여기 오고, 그때는 쿨다운을 걸지 않으므로 막아 두었다고 하지 않는다
        hint = {
            404: 'ID 가 맞는지, 매물이 내려가지 않았는지 확인하세요',
            429: (
                '네이버 봇 차단입니다. 몇 분 기다리고, 그사이 다른 소스를 쓰세요'
                if source == 'naver'
                else '요청이 너무 잦습니다. 잠시 후 다시 시도하세요'
            ),
        }.get(status, '비공식 API 라 스펙이 바뀌었을 수 있습니다')
        retry_after: int | None = None
        if status >= 500 or status == 429:
            # 사이트가 60초를 넘게 기다리라고 한 응답은 재시도하지 않고 여기로 온다. 스펙 변경이나 잠시 뒤 재시도로 안내하지 않는다
            seconds = long_retry_after(exc.response.headers.get('Retry-After'))
            if seconds is not None:
                retry_after = whole_seconds(seconds)
                hint = (
                    wait_hint(retry_after) if status == 429
                    else f'사이트가 서버 오류를 줬습니다. 사이트 장애일 수 있으니 {wait_hint(retry_after)}'
                )
        if status in GATEWAY_ERROR_STATUSES and retry_after is None and not isinstance(exc, EntryStatusError):
            # 502·503·504 는 요청 모양이 틀려 나는 일이 드물다. 스펙 변경으로 안내하면 에이전트가 업데이트를 권한다
            hint = f'사이트 API 가 서버 오류(HTTP {status})를 줬습니다. 사이트 장애일 수 있으니 잠시 뒤 한 번만 다시 부르고, 같으면 다른 소스를 쓰세요'
        if isinstance(exc, EntryStatusError) and status >= 500 and retry_after is None:
            # 사이트 첫 화면 문서의 5xx 는 API 스펙 변경이 아니라 사이트 장애다 (재시도한 뒤에도 같았다). 스펙 변경으로 안내하면
            # 에이전트가 업데이트를 권했다 (2026-11-10 리뷰: 다방 홈 500 을 재현하니 '스펙이 바뀌었을 수 있다')
            hint = '사이트 첫 화면이 서버 오류를 줬습니다. 사이트 장애일 수 있으니 잠시 뒤 한 번만 다시 부르고, 같으면 다른 소스를 쓰세요'
        emit_error(code, str(exc), hint, source=source, status=status, retry_after_seconds=retry_after)
        raise typer.Exit(code=1)
    except CorsBlockedError as exc:
        # 사이트 CORS 설정이 바뀌어 응답을 읽지 못했다. 다시 불러도 같아 다른 소스로 돌린다
        emit_error(
            'UPSTREAM_ERROR',
            f'{type(exc).__name__}: {exc}',
            '사이트가 이 요청의 응답을 막았습니다. 비공식 API 가 바뀌었을 수 있으니 다른 소스를 쓰세요',
            source=source,
        )
        raise typer.Exit(code=1)
    except ProxyError as exc:
        # 프록시 설정 문제는 다시 불러도 같아 설정을 가리킨다 (주소 해석 실패·지원하지 않는 프록시·프록시 연결 실패)
        emit_error(
            'NETWORK_ERROR',
            f'{type(exc).__name__}: {exc}',
            PROXY_HINT,
            source=source,
        )
        raise typer.Exit(code=1)
    except CertificateError as exc:
        # 브라우저가 인증서를 믿지 못했다. 다시 불러도 같아 OS 에 인증서를 넣으라고 가리킨다 (첫 화면은 `_entry_error` 가 같은 hint)
        emit_error(
            'NETWORK_ERROR',
            f'{type(exc).__name__}: {exc}',
            CERT_HINT,
            source=source,
        )
        raise typer.Exit(code=1)
    except HTTPError as exc:
        emit_error(
            'NETWORK_ERROR',
            f'{type(exc).__name__}: {exc}',
            '네트워크 상태를 확인하고 다시 시도하세요',
            source=source,
        )
        raise typer.Exit(code=1)
    except ValueError as exc:
        # JSON 이 아닌 응답(차단 페이지 등)의 JSONDecodeError, 당근 RelayStoreNotFoundError·RelayRecordNotFoundError 포함.
        # LookupError(KeyError·IndexError)는 jibsa 자체 버그라 INTERNAL_ERROR 로 보낸다. 응답 모양 때문에 인덱스가 어긋날
        # 수 있는 값은 응답 모델에서 막는다 (직방 경계 꼭짓점 `GeoJsonPoint`)
        emit_error(
            'PARSE_ERROR',
            f'{type(exc).__name__}: {exc}',
            '응답이 예상한 형식이 아닙니다. 차단 페이지이거나 구조가 바뀌었을 수 있으니 다른 소스를 쓰세요',
            source=source,
        )
        raise typer.Exit(code=1)
    except (ClickException, typer.Exit):
        # 사용법 오류와 정상 종료는 jibsa.cli.app.run 이 처리한다
        raise
    except BrokenPipeError:
        # 출력을 받는 쪽(`| head` 등)이 먼저 닫았다. jibsa 오류가 아니라 INTERNAL_ERROR 로 내지 않는다. Typer 가 EPIPE 를
        # 받아 stdout 을 감싸고 exit 1 로 끝낸다 (잡으면 에러 JSON 과 'Exception ignored ... BrokenPipeError' 가 함께 나왔다)
        raise
    except Exception as exc:
        emit_error(
            'INTERNAL_ERROR',
            f'{type(exc).__name__}: {exc}',
            'jibsa 내부 오류입니다. 이 에러 JSON 을 jibsa --version 출력과 함께 사용자에게 그대로 보여 주세요',
            source=source,
        )
        raise typer.Exit(code=1)
    finally:
        _command_source = None
