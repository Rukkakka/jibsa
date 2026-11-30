import json
import sys
from collections.abc import (
    Collection,
    Generator,
    Iterable,
    Mapping,
    Sequence,
)
from contextlib import contextmanager
from difflib import get_close_matches
from math import isfinite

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
from typer._click.exceptions import (  # Typer 가 내장한 Click 의 예외. 비공개 경로라 Typer 업그레이드 시 확인 필요.
    ClickException,
    UsageError,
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
from jibsa.core.geo import in_korea
from jibsa.core.http import long_retry_after
from jibsa.core.listing import (
    NOT_APPLICABLE_PRICE_FIELDS,
    PAGE_FIELDS,
    SHARED_TRADE_TYPES,
    SITE_NAMES,
    Listing,
    Result,
    collected_notes,
    listing_field_names,
)
from jibsa.core.notes import (
    note,
    tagged_notes,
)
from jibsa.core.ratelimit import (
    wait_hint,
    whole_seconds,
)
from jibsa.core.schema import (
    is_request_validation_error,
    reset_null_item_tally,
)

from typing import (
    Any,
    NamedTuple,
    NoReturn,
    TypeVar,
    cast,
)


# 지금 도는 명령의 소스. `handle_errors` 가 명령이 도는 동안만 정해 두고, `emit` 이 읽는다 (명령 코드 85곳이 소스를 다시 넘기지 않게).
# 명령 밖에서 부른 `emit` 은 소스를 몰라 공통 안내를 붙이지 않는다
_command_source: str | None = None
# 목록 옵션 값 바로 뒤에 띄어 쓴 낱말: (옵션 긴 이름, 그 옵션에 준 마지막 값, 뒤에 띄어 쓴 위치 낱말들). `remember_spaced_value` 참고
_spaced_value: tuple[str, str, tuple[str, ...]] | None = None
# 출력 좌표의 소수 자리. 일곱째 자리가 약 1cm 라 원본 정밀도를 잃지 않는다
COORDINATE_DECIMALS: int = 7
# 1억 (만원). 이만큼 이상 금액이 있으면 notes 에 억 환산 예시를 붙인다 (`manwon_note`)
MANWON_PER_EOK: int = 10000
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
ChoiceT = TypeVar('ChoiceT', bound=str)
# 하나만 받는 옵션의 허용값 (`check_choice`). 글자 말고 숫자 옵션(네이버 --pyeong-range)도 있다
OptionT = TypeVar('OptionT')
TradeT = TypeVar('TradeT', bound=str)


class UsageHints(NamedTuple):
    """다른 소스의 옵션·값을 옮겨 써 틀린 사용법에, 이 명령에서 주는 법을 알리는 표. 값을 바꿔 받지는 않는다.

    같은 조건이 소스마다 옵션·값이 달라(직방 `--condition 반려동물`, 당근 `--option 반려동물가능`) 다른 소스 명령을
    옮겨 쓰다 틀리기 쉽다. 목록 옵션의 틀린 값은 `split_csv` 가, 없는 옵션·숫자로 못 바꾸는 값은 `jibsa.cli.app.run` 이
    이 표로 찾는다. 안내는 옵션(`--condition 반려동물`), 다른 명령(`jibsa zigbang search listings apt`), 그 조건이
    이 명령에 없다는 문장 중 하나다. 뜻이 조금 다른 조건(네이버 `탑층` 과 직방 `옥탑방`)은 넣지 않는다.

    Attributes:
        by_value: 옵션과 상관없이 값만으로 정해지는 안내 (`'반려동물가능': '--condition 반려동물'`). 이 명령 옵션의 값도
            넣어, 없는 옵션에 준 값(`--facility 엘리베이터`)을 맞는 옵션으로 안내한다.
        by_option_value: 옵션마다 뜻이 다른 값 (`'--room': {'2': '--room 투룸'}`). `by_value` 보다 먼저 본다.
        by_option: 이 명령에 없는 옵션의 안내 (`'--move-in-now': '--condition 즉시입주'`). 값으로 못 정할 때 쓴다.
    """

    by_value: Mapping[str, str] = {}
    by_option_value: Mapping[str, Mapping[str, str]] = {}
    by_option: Mapping[str, str] = {}

    def hint(self, option: str, value: str | None) -> str | None:
        """`option` 에 `value`(쉼표로 여럿)를 줘 틀렸을 때의 힌트. 표에 없으면 None."""
        option_values = self.by_option_value.get(option, {})
        parts = csv_parts(value or '')
        usages = list(dict.fromkeys(
            usage for part in parts if (usage := option_values.get(part) or self.by_value.get(part))
        ))
        if not usages and option in self.by_option:
            usages = [self.by_option[option]]
        if not usages:
            return None
        if all(usage.startswith('-') for usage in usages):
            # 여러 값이 각각 다른 옵션이면 이어 붙여 그대로 쓸 수 있는 옵션 줄로 준다
            return f"이 명령에서는 이렇게 주세요: {' '.join(usages)}"
        return ' / '.join(
            f'이 명령에서는 이렇게 주세요: {usage}' if usage.startswith('-')
            else f'{usage} 로 찾으세요' if usage.startswith('jibsa ')
            else usage
            for usage in usages
        )


class ChangedUsage(NamedTuple):
    """예전 문서대로 부른 사용법 오류에 바뀐 사용법을 알리는 안내 (`jibsa.cli.app.changed_usage_hint`).

    Attributes:
        hint: 바뀐 사용법.
        removed_options: 뺀 옵션. 주면 이 옵션을 줬을 때만 알리고, 새 사용법의 다른 오류(옵션 오타·인자 누락)는
            원래 힌트에 맡긴다. 없앤 명령은 비워 둔다.
    """

    hint: str
    removed_options: frozenset[str] = frozenset()


class HintedUsageError(UsageError):
    """기본 힌트('--help 로 확인') 대신 정해 둔 힌트를 싣는 사용법 오류."""

    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.hint = hint


class HintedBadParameter(typer.BadParameter):
    """`HintedUsageError` 처럼 정해 둔 힌트를 싣는 옵션 값 오류. 메시지는 'Invalid value for --옵션: …' 꼴이다.

    `option` 이 None 이면 Click 이 오류 난 인자·옵션 이름('complex_id', '--complex')을 채운다 (`parser` 안에서 던질 때).
    """

    def __init__(self, message: str, option: str | None, hint: str) -> None:
        super().__init__(message, param_hint=option)
        self.hint = hint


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


FIELDS_HINT = (
    '결과 JSON 의 매물 키 이름을 그대로 쓰세요 (예: --fields id,trade_type,deposit_manwon,rent_manwon,area_m2,floor,address,url). '
    'notes 와 결과의 total·has_more·next 같은 칸은 --fields 로 거르지 않습니다'
)


def csv_parts(value: str) -> list[str]:
    """목록 옵션 값 하나를 쉼표로 나눠 앞뒤 공백을 지우고 빈 조각을 뺀다 (`'원룸, 투룸,'` → `['원룸', '투룸']`).

    값이 통째로 비면(`''`, `' , '`) 빈 목록이다. 막을지와 그 message 는 부르는 쪽이 정한다.
    """
    return [part.strip() for part in value.split(',') if part.strip()]


def check_fields(values: list[str] | None) -> list[str] | None:
    """`--fields` 의 필드 이름을 검증한다 (Typer 옵션 콜백). 요청 전에 막아, 틀린 이름이 빠진 키(해당 없음)로 읽히지 않게 한다.

    값 하나가 통째로 비면(`--fields ''`) 막는다. 끝에 쉼표가 붙은 값(`id,`)은 빈 조각만 건너뛴다.
    """
    if not values:
        return None
    known = listing_field_names()
    fields: list[str] = []
    for value in values:
        parts = csv_parts(value)
        if not parts:
            raise HintedBadParameter('필드 이름이 비었습니다', '--fields', FIELDS_HINT)
        fields += parts
    fields = list(dict.fromkeys(fields))
    unknown = [field for field in fields if field not in known]
    if unknown:
        raise HintedBadParameter(
            f"매물에 없는 필드입니다: {', '.join(unknown)}",
            '--fields',
            FIELDS_HINT,
        )
    return fields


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
        for name, field in model.model_fields.items()
        if not field.exclude
    ))
    if 'floor' in names:
        names.insert(names.index('floor') + 1, 'floor_number')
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


def manwon_text(value: int) -> str:
    """만원 정수를 읽는 금액으로 쓴다 (`440000` → '44억 원', `119700` → '11억 9,700만 원', `1000` → '1,000만 원')."""
    eok, man = divmod(value, MANWON_PER_EOK)
    parts = ([f'{eok:,}억'] if eok else []) + ([f'{man:,}만'] if man else [])
    return ' '.join(parts or ['0']) + ' 원'


def _manwon_values(value: Any, key: str = '') -> Generator[int, None, None]:
    """출력의 만원 금액 (키가 `_manwon` 으로 끝나는 값과 그 범위 목록). 소수점 아래가 있는 값은 예시로 쓰지 않아 뺀다."""
    if isinstance(value, Mapping):
        for name, item in value.items():
            yield from _manwon_values(item, name)
    elif isinstance(value, list):
        for item in value:
            yield from _manwon_values(item, key)
    elif key.endswith('_manwon') and isinstance(value, int | float) and not isinstance(value, bool) and float(value).is_integer():
        yield int(value)


def manwon_note(payload: Any) -> str | None:
    """1억 이상 금액이 있으면 그 결과의 값으로 만든 억 환산 예시. 없으면 None.

    가이드의 환산 규칙만으로는 큰 금액의 자리를 틀린다 (2026-10-24 에이전트 검증: sonnet 이 당근 실거래 440000 을
    '4억 4,000만 원' 으로 28번 중 8번 옮겼다. 가이드 예시와 같은 숫자 119700 도 '1억 1,970만' 으로 적었고, 규칙 문구를
    바꿔도 줄지 않았다). 숫자 바로 옆 notes 에 정답을 둔다 (같은 때 나란히 돌려 이 안내가 있으면 8번 중 0번, 끄면 8번 중
    2번). 가장 큰 값과, 끝자리가 있는지가 다른 값(있으면) 하나를 든다.
    """
    values = sorted({value for value in _manwon_values(payload) if value >= MANWON_PER_EOK}, reverse=True)
    if not values:
        return None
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
    `next_token`(이어 받기 표, `jibsa.cli.paging`)이 있으면 `result` 의 `next` 로 넣고, 없으면 모델이 든 `next: null` 그대로다.
    `fields`(`--fields`)를 주면 매물마다 그 필드와 늘 내는 필드(`ALWAYS_FIELDS`)만 남긴다. `data` 가 `Result` 면 그
    `notes` 를 넘겨받은 `notes` 뒤에 붙인다. 지역·범위처럼 결과 모델에 없는 칸을 결과 앞(목록이면 페이지 칸 바로 뒤)에 붙일 때는
    결과를 dict 로 풀지 말고 `head` 로 준다 (dict 로 풀면 결과의 `notes` 와 매물 모델을 알 수 없다).
    출력에 연세(`yearly_rent_manwon`)나 1억 이상 금액이 있으면 그 값으로 만든 읽는 법(`yearly_rent_note`·`manwon_note`)을
    `notes` 끝에 붙인다. 출력 날짜 칸에서 읽지 못한 날짜가 있으면 칸마다 `[참고]` 한 줄을 붙인다 (`unread_date_notes`).
    명령이 응답에서 빈 항목을 뺐는데 `notes` 에 빈 항목 안내가 없으면 공통 안내도 붙인다.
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
            # 요청 모델 검증 오류 문구. 검증 함수가 던진 ValueError 는 pydantic 이 붙이는 'Value error, ' 를 뗀다
            '; '.join(
                str(error['ctx']['error'])
                if error.get('type') == 'value_error' and 'error' in error.get('ctx', {})
                else error['msg']
                for error in exc.errors()
            ),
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
            'jibsa 내부 오류입니다. 다른 소스를 쓰거나 jibsa --verbose <명령> 처럼 jibsa 바로 뒤에 --verbose 를 붙여 다시 실행해 보세요',
            source=source,
        )
        raise typer.Exit(code=1)
    finally:
        _command_source = None


def not_allowed_message(value: object, allowed: Iterable[object]) -> str:
    """허용 밖 라벨 값의 에러 문장. `split_csv` 와 따로 검사하는 옵션도 같은 문장을 쓴다."""
    return f"허용되지 않는 값입니다: '{value}'. 가능한 값: {', '.join(map(str, allowed))}"


def _reject_choice(message: str, option: str, hints: UsageHints | None, value: object) -> NoReturn:
    """허용 밖의 값을 사용법 오류로 낸다. 글자 값이 `hints` 에 있으면 이 명령에서 주는 법을 힌트로 붙인다."""
    hint = hints.hint(option, value) if hints and isinstance(value, str) else None
    if hint:
        raise HintedBadParameter(message, option, hint)
    raise typer.BadParameter(message, param_hint=option)


def check_choice(
    value: object,
    allowed: Collection[OptionT],
    option: str,
    *,
    context: str | None = None,
    hints: UsageHints | None = None,
) -> OptionT:
    """하나만 받는 옵션의 값이 허용값인지 보고 그 허용값을 돌려준다. 값의 타입은 `allowed` 를 따른다 (`split_csv` 와 같다).

    글자 값은 앞뒤 공백을 다듬어 비교한다. 쉼표로 여러 값을 주면 `split_csv` 와 같은 규칙으로 조각을 나눠(조각마다 공백
    다듬기, 빈 조각 건너뛰기, 같은 값은 한 번) 서로 다른 허용값이 둘 이상이면 '하나만 주세요' 로 막고, 하나면 그 값을 받는다.
    허용 밖의 값(쉼표 값이면 첫 번째 틀린 조각)이나 다듬고 나서 빈 값은 `not_allowed_message` 문장으로 사용법 오류를 낸다.
    글자가 아닌 값(네이버 --pyeong-range 의 정수)은 그대로 비교한다.

    Args:
        context: 에러 문장 끝에 괄호로 붙이는 덧말 (예: '--level 어린이집 의 설립 구분'. 허용값이 다른 옵션에 따라 바뀔 때).
        hints: 허용 밖의 글자 값(쉼표 값이면 첫 틀린 조각)이 표에 있으면 이 명령에서 주는 법을 에러 힌트로 알린다 (`split_csv` 와 같다).
    """
    suffix = f' ({context})' if context else ''

    def match(given: object) -> OptionT:
        for choice in allowed:
            if choice == given:
                return choice
        _reject_choice(f'{not_allowed_message(given, allowed)}{suffix}', option, hints, given)

    if not isinstance(value, str):
        return match(value)
    text = value.strip()
    if ',' not in text:
        return match(text)
    chosen: list[OptionT] = []
    for part in csv_parts(text):
        choice = match(part)
        if choice not in chosen:
            chosen.append(choice)
    if len(chosen) > 1:
        raise typer.BadParameter(f"하나만 주세요: {', '.join(map(str, chosen))}{suffix}", param_hint=option)
    # 조각이 모두 비면 다듬은 값 그대로 허용 밖으로 알린다
    return chosen[0] if chosen else match(text)


def remember_spaced_value(option: str, given: str, words: Sequence[str]) -> None:
    """목록 옵션 값 바로 뒤에 띄어 쓴 위치 낱말을 기억해 둔다 (`-t 원룸 오피스텔 역삼동` 의 `--type`, `원룸`, `오피스텔`·`역삼동`).

    이름 잇기(`cli.app.joined_name_args`)는 Click 이 인자를 읽기 전에 하고 옵션의 허용값은 명령 본문의 `split_csv` 만 안다.
    그래서 잇기는 기록만 하고, 낱말이 그 옵션의 허용값이면 `split_csv` 가 막는다. `-t 원룸 송파구 신천동` 처럼 허용값이 아닌
    낱말은 지역 이름이라 그대로 지나간다.
    """
    global _spaced_value
    _spaced_value = (option, given, tuple(words))


def forget_spaced_value() -> None:
    """기억해 둔 띄어 쓴 낱말을 지운다. 인자를 읽기 전과 명령이 끝난 뒤에 부른다 (`cli.app.run`)."""
    global _spaced_value
    _spaced_value = None


def split_csv(
    values: list[str] | None,
    allowed: tuple[ChoiceT, ...],
    option: str,
    hints: UsageHints | None = None,
) -> list[ChoiceT]:
    """`-t 원룸 -t 빌라` 와 `-t 원룸,빌라` 를 모두 받아 검증된 목록으로 만든다. 값의 타입은 `allowed` 를 따른다.

    허용 밖의 값이 `hints` 에 있으면 이 명령에서 주는 법을 에러 힌트로 알린다 (`UsageHints`). 값을 바꿔 받지는 않는다.
    값 하나가 통째로 비면(`--trade ''`) 막는다. 끝에 쉼표가 붙은 값(`전세,`)은 빈 조각만 건너뛴다.
    값 바로 뒤에 그 옵션의 허용값을 띄어 썼으면(`-t 원룸 오피스텔 역삼동`, `remember_spaced_value`) 지역 이름으로 읽혀 조건이
    말없이 빠지므로 막고 쉼표로 이으라고 알린다.
    """
    if _spaced_value is not None and _spaced_value[0] == option:
        spaced = [word for word in _spaced_value[2] if word in allowed]
        if spaced:
            given = _spaced_value[1]
            raise typer.BadParameter(
                f"{option} 값을 띄어 썼습니다 ({', '.join(spaced)}). 여러 값은 쉼표로 잇습니다 (예: {option} {given},{','.join(spaced)})",
                param_hint=option,
            )
    result: list[ChoiceT] = []
    for value in values or []:
        parts = csv_parts(value)
        if not parts:
            _reject_choice(not_allowed_message(value.strip(), allowed), option, hints, value.strip())
        for part in parts:
            if part not in allowed:
                # 틀린 값 하나만 본다. 쉼표로 함께 준 맞는 값까지 다른 옵션으로 안내하지 않게
                _reject_choice(not_allowed_message(part, allowed), option, hints, part)
            if part not in result:
                result.append(part)
    return result


def split_ints(values: list[str] | None, option: str) -> list[int] | None:
    """`--pyeong 7 --pyeong 8` 과 `--pyeong 7,8` 을 모두 받아 1 이상 정수 목록으로 만든다 (중복은 한 번). 없으면 None. 값 하나가 통째로 비면(`--pyeong ''`) 막는다.

    다른 목록 옵션(`split_csv`)처럼 쉼표를 받는다. 정수만 받으면 평형 13개(헬리오시티 84㎡)를 고르려던 에이전트가 쉼표로
    줬다가 막히고, 셸 변수에 옵션을 묶다가 인자 하나로 넘겨 다시 틀렸다 (2026-10-24 에이전트 검증: 8명 중 4명).
    """
    result: list[int] = []
    for value in values or []:
        parts = csv_parts(value)
        if not parts:
            raise typer.BadParameter(f"1 이상의 정수를 주세요: '{value.strip()}'", param_hint=option)
        for part in parts:
            if not (part.isascii() and part.isdigit()) or int(part) < 1:
                raise typer.BadParameter(f"1 이상의 정수를 주세요: '{part}'", param_hint=option)
            if int(part) not in result:
                result.append(int(part))
    return result or None


def number_text(value: float) -> str:
    """옵션 값을 에러 문구에 쓴다 (범위 검사, `--next` 조건 비교).

    면적·좌표처럼 소수인 값은 받은 그대로 쓰고 정수인 소수(33.0)만 '.0' 을 뗀다. :g 는 유효숫자 6자리라 33.0579001 과
    33.0579002 가 똑같이 보였다 (2026-11-23 리뷰). 금액(int)에 :g 를 쓰면 1000000 이 1e+06 이 된다.
    """
    return str(value).removesuffix('.0') if isinstance(value, float) else str(value)


def require_finite(option: str, value: float | None) -> None:
    """유한하지 않은 숫자(inf·nan)를 거절한다. typer 의 min·max 검사는 nan 을 통과시킨다."""
    if value is not None and not isfinite(value):
        raise typer.BadParameter('유한한 숫자를 주세요 (inf·nan 은 받지 않습니다)', param_hint=option)


def validate_ranges(*ranges: tuple[str, float | None, float | None]) -> None:
    """`(이름, 하한, 상한)` 마다 유한하지 않은 값과 --이름-min 이 --이름-max 보다 큰 범위를 조회 전에 거절한다.

    세 소스가 같은 입력에 같은 오류(INVALID_ARGUMENT)를 내도록 여기 한 곳에서 검사한다. inf 는 typer 의 min=0 을
    통과해 서버로 나가 400 을 받고, nan 은 요청 모델의 영어 메시지로 끝났다 (2026-10-11 실측: 직방 `--area-min inf`
    → sizeMinM2=inf 400 → UPSTREAM_ERROR).
    """
    for name, low, high in ranges:
        for value in (low, high):
            require_finite(f'--{name}-min / --{name}-max', value)
        if low is not None and high is not None and low > high:
            raise typer.BadParameter(
                f'--{name}-min({number_text(low)}) 이 --{name}-max({number_text(high)}) 보다 큽니다',
                param_hint=f'--{name}-min',
            )


def infer_trade_types(
    trade_types: list[TradeT],
    *,
    rent: bool = False,
    price: bool = False,
    deposit: bool = False,
    yearly: bool = False,
    allowed: tuple[str, ...] | None = None,
) -> tuple[list[TradeT], list[str]]:
    """`--trade` 없이 월세·매매가 조건만 주면 그 조건이 뜻하는 거래 유형으로 좁힌다.

    가격 조건은 그 금액이 있는 매물에만 걸리므로, 월세 상한만 주면 월세가 없는 매매·전세가
    그대로 통과한다. "월세 50 이하" 를 `--rent-max 50` 으로만 옮겨도 월세만 나오도록 한다.
    보증금 조건만 주면 보증금이 없는 매매가 통과하므로 보증금이 있는 전세·월세·단기임대로 좁힌다.
    매매가와 보증금을 함께 주면 어느 쪽인지 알 수 없어 좁히지 않는다.

    `--trade` 를 줬는데 가격 조건이 걸릴 거래 유형이 하나도 없으면(전세 + 월세 상한 등) 사용법 오류로
    막는다. 세 소스 모두 서버가 그 조건을 조용히 무시해 조건 없는 결과가 나온다 (2026-10-10 실측).
    일부만 겹치면(전세·월세 + 월세 상한) 서버가 해당 거래에만 걸어 그대로 둔다.

    Args:
        trade_types: 사용자가 준 거래 유형. 있으면 그대로 쓴다.
        rent: 월세 조건(하한·상한)을 줬는지.
        price: 매매가 조건을 줬는지.
        deposit: 보증금 조건을 줬는지.
        yearly: 연세 조건을 줬는지 (당근만 있다). `--trade` 를 준 검사에만 쓰고 짐작에는 쓰지 않는다 (당근은 `--trade` 가
            없으면 짐작하지 않는다).
        allowed: 이 검색이 다루는 거래 유형. 주면 좁힌 결과와 안내에서 그 밖의 유형을 뺀다 (직방 아파트에는
            단기임대가 없다). 주지 않으면 안내에는 네 소스 공통 유형(`SHARED_TRADE_TYPES`)만 쓴다. 연세는 당근에만 있어
            다른 소스에 '연세 거래에만 쓰세요' 라고 하지 않는다.

    Returns:
        tuple[list[str], list[str]]: 검색할 거래 유형과, 좁혔으면 결과에 붙일 안내.

    Raises:
        typer.BadParameter: 가격 조건이 `--trade` 의 어느 거래 유형에도 해당하지 않을 때.
    """
    if trade_types:
        for given, field, option in (
            (rent, 'rent_manwon', '--rent-min/--rent-max'),
            (yearly, 'yearly_rent_manwon', '--yearly-rent-min/--yearly-rent-max'),
            (price, 'price_manwon', '--price-min/--price-max'),
            (deposit, 'deposit_manwon', '--deposit-min/--deposit-max'),
        ):
            if given and all(field in NOT_APPLICABLE_PRICE_FIELDS.get(trade, frozenset()) for trade in trade_types):
                # 이 검색이 다루지 않는 거래 유형은 권하지 않는다 (직방 아파트에 '단기임대에만 쓰세요' 라고 하던 문제)
                applicable = [
                    trade for trade, fields in NOT_APPLICABLE_PRICE_FIELDS.items()
                    if field not in fields and trade in (SHARED_TRADE_TYPES if allowed is None else allowed)
                ]
                raise typer.BadParameter(
                    f"--trade {','.join(trade_types)} 에는 해당 금액이 없어 {option} 를 적용할 수 없습니다. "
                    f"이 조건은 {'·'.join(applicable)} 거래에만 쓰세요",
                    param_hint='--trade',
                )
        return trade_types, []
    if rent and price:
        inferred = ['매매', '월세']
    elif rent:
        inferred = ['월세']
    elif price and not deposit:
        inferred = ['매매']
    elif deposit and not price:
        inferred = ['전세', '월세', '단기임대']
    else:
        return trade_types, []
    if allowed is not None:
        inferred = [trade for trade in inferred if trade in allowed]
    narrowed = note(
        '거래',
        f"--trade 를 주지 않아 가격 조건에 맞춰 {'·'.join(inferred)}만 검색했습니다. "
        '다른 거래 유형도 보려면 --trade 로 지정하세요',
    )
    # 좁힌 값은 세 소스가 같이 쓰는 거래 유형 이름(매매·전세·월세·단기임대)이다
    return cast(list[TradeT], inferred), [narrowed]


def require_korea(lat: float | None, lng: float | None) -> None:
    """--lat/--lng 가 하나만 왔거나 한국 밖이면 사용법 오류(INVALID_ARGUMENT, exit 2)로 막는다.

    하나만 주면 지역명으로만 검색되어 준 좌표가 조용히 무시되므로 둘 다 요구한다.
    """
    if (lat is None) != (lng is None):
        raise HintedUsageError(
            '--lat 과 --lng 는 함께 주어야 합니다',
            '좌표로 검색하려면 --lat 과 --lng 를 둘 다 주고, 아니면 둘 다 빼고 지역 이름으로 검색하세요',
        )
    if lat is None or lng is None or in_korea(lat, lng):
        return
    raise HintedUsageError(
        f'좌표 ({lat}, {lng}) 는 한국 밖입니다. jibsa 는 한국 매물만 조회합니다',
        '한국 안의 좌표를 주거나 지역 이름으로 검색하세요',
    )
