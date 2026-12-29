"""여러 소스 CLI 가 함께 쓰는 옵션. 도움말까지 같은 옵션 별칭(다르면 각 소스 CLI 에 둔다), 옵션 값 읽기·검사(`split_csv`·`check_choice`·`validate_ranges` 등), 다른 소스 표현을 옮겨 쓴 사용법에 주는 힌트 표 형식(`UsageHints`·`ChangedUsage`)."""

from collections.abc import (
    Collection,
    Iterable,
    Mapping,
    Sequence,
)
from math import isfinite
from types import MappingProxyType

import typer
from typer._click.exceptions import (  # Typer 가 내장한 Click 의 예외. 비공개 경로라 Typer 업그레이드 시 확인 필요.
    UsageError,
)

from jibsa.cli.common.output import ALWAYS_FIELD_GROUPS
from jibsa.core.geo import in_korea
from jibsa.core.listing import (
    NOT_APPLICABLE_PRICE_FIELDS,
    SHARED_TRADE_TYPES,
    listing_field_names,
)
from jibsa.core.notes import note

from typing import (
    Annotated,
    NamedTuple,
    NoReturn,
    TypeVar,
    cast,
)


# 목록 옵션 값 바로 뒤에 띄어 쓴 낱말: (옵션 긴 이름, 그 옵션에 준 마지막 값, 뒤에 띄어 쓴 위치 낱말들). `remember_spaced_value` 참고
_spaced_value: tuple[str, str, tuple[str, ...]] | None = None
ChoiceT = TypeVar('ChoiceT', bound=str)
# 하나만 받는 옵션의 허용값 (`check_choice`). 글자 말고 숫자 옵션(네이버 --pyeong-range)도 있다
OptionT = TypeVar('OptionT')
TradeT = TypeVar('TradeT', bound=str)


class UsageHints(NamedTuple):
    """다른 소스의 옵션·값을 옮겨 써 틀린 사용법에, 이 명령에서 주는 법을 알리는 표. 값을 바꿔 받지는 않는다.

    같은 조건이 소스마다 옵션·값이 달라(직방 `--condition 반려동물`, 당근 `--condition 반려동물가능`, 네이버 `--facility`) 다른 소스 명령을
    옮겨 쓰다 틀리기 쉽다. 목록 옵션의 틀린 값은 `split_csv` 가, 없는 옵션·숫자로 못 바꾸는 값은 `jibsa.cli.app.run` 이
    이 표로 찾는다. 안내는 옵션(`--condition 반려동물`), 다른 명령(`jibsa zigbang search listings apt`), 그 조건이
    이 명령에 없다는 문장 중 하나다. 뜻이 조금 다른 조건(네이버 `탑층` 과 직방 `옥탑방`)은 넣지 않는다. 같은 뜻인지 확인하지 못한
    조건(네이버 `--owner-verified` 와 피터팬 `--condition 집주인인증`)은 옵션만 주지 않고 비슷한 조건이라고 밝힌 문장으로 넣는다.

    값은 붙여 쓴 꼴로 넣는다. 공백이 든 값(피터팬 '쓰리룸 이상')은 그대로 찾아 없으면 공백을 빼고 한 번 더 찾는다.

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
        usages: list[str] = []
        for part in csv_parts(value or ''):
            compact = part.replace(' ', '')
            usage = (
                option_values.get(part) or self.by_value.get(part)
                or option_values.get(compact) or self.by_value.get(compact)
            )
            if usage and usage not in usages:
                usages.append(usage)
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
    """예전 문서대로 부른 사용법 오류에 바뀐 사용법을 알리는 안내 (`jibsa.cli.usage.changed_usage_hint`).

    Attributes:
        hint: 없앤 명령(옵션 없이 명령 자체가 바뀐 것)의 바뀐 사용법. `by_option` 이 있으면 쓰지 않는다.
        by_option: 뺀·이름 바꾼 옵션 → 그 옵션 하나의 안내. 이 옵션을 줬을 때만 그 옵션의 안내를 알리고, 새 사용법의
            다른 오류(옵션 오타·인자 누락)는 원래 힌트에 맡긴다. 이름 바꿈 안내는 `renamed_options` 로 만든다.
    """

    hint: str = ''
    by_option: Mapping[str, str] = MappingProxyType({})


def renamed_options(renames: Mapping[str, str]) -> dict[str, str]:
    """옛 옵션 이름 → 새 이름 표를 `ChangedUsage.by_option` 의 옵션별 이름 바꿈 안내로 바꾼다.

    `{'--pyeong': '--pyeong-id'}` → `{'--pyeong': '옵션 이름이 바뀌었습니다: --pyeong → --pyeong-id'}`.
    """
    return {old: f'옵션 이름이 바뀌었습니다: {old} → {new}' for old, new in renames.items()}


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

    이름 잇기(`cli.usage.joined_name_args`)는 Click 이 인자를 읽기 전에 하고 옵션의 허용값은 명령 본문의 `split_csv` 만 안다.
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
    """`--pyeong-id 7 --pyeong-id 8` 과 `--pyeong-id 7,8` 을 모두 받아 1 이상 정수 목록으로 만든다 (중복은 한 번). 없으면 None. 값 하나가 통째로 비면(`--pyeong-id ''`) 막는다.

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
            단기임대가 없다). 주지 않으면 안내에는 다섯 소스 공통 유형(`SHARED_TRADE_TYPES`)만 쓴다. 연세는 당근에만 있어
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


PrettyOption = Annotated[
    bool | None,
    typer.Option('--pretty/--compact', help='JSON 들여쓰기. 기본값은 터미널이면 pretty, 파이프면 compact'),
]
# 늘 나오는 묶음 필드 설명 (`output.ALWAYS_FIELD_GROUPS` 에서 만든다)
_ALWAYS_FIELDS_HELP = ', '.join(group + '의 ' + '·'.join(fields) for group, fields in ALWAYS_FIELD_GROUPS.items())
FieldsOption = Annotated[
    list[str] | None,
    typer.Option(
        '--fields',
        callback=check_fields,
        help=(
            '매물마다 낼 필드만 고른다 (출력이 준다). 결과의 매물 키 이름을 반복하거나 쉼표로 구분 '
            '(예: id,trade_type,deposit_manwon,rent_manwon,area_m2,floor,address,url). '
            f'id 와 묶음 필드({_ALWAYS_FIELDS_HELP})는 늘 나온다. 기본 전체'
        ),
    ),
]
DepositMinOption = Annotated[int | None, typer.Option(min=0, help='보증금/전세금 하한 (만원)')]
DepositMaxOption = Annotated[int | None, typer.Option(min=0, help='보증금/전세금 상한 (만원)')]
RentMinOption = Annotated[int | None, typer.Option(min=0, help='월세 하한 (만원)')]
RentMaxOption = Annotated[int | None, typer.Option(min=0, help='월세 상한 (만원)')]
PriceMinOption = Annotated[int | None, typer.Option(min=0, help='매매가 하한 (만원)')]
PriceMaxOption = Annotated[int | None, typer.Option(min=0, help='매매가 상한 (만원)')]
