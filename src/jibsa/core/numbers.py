"""금액·숫자 값: 단위 환산(만원·평), 사이트와 같은 반올림, 범위 묶음 모델. 모든 소스의 service 가 쓴다."""

import math
from decimal import (
    ROUND_HALF_UP,
    Context,
    Decimal,
)

from pydantic import (
    BaseModel,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
)

from jibsa.core.schema import drop_unset_fields

from typing import (
    Annotated,
    Any,
)


SQUARE_METERS_PER_PYEONG: float = 3.305785


# 한국어 거래 이름(매물 trade_type 값·--trade 입력) → 거래별로 묶은 출력 객체의 키. 키는 용어집 낱말이라 코드 속성 이름과 같다:
# 외국에도 있는 거래는 영어 뜻, 한국에만 있는 임대 제도는 소리대로 쓴다 (출력 규약 '칸 이름 규칙')
TRADE_KEY_BY_NAME: dict[str, str] = {
    '매매': 'sale',
    '전세': 'jeonse',
    '월세': 'wolse',
    '단기임대': 'short_term',
    '연세': 'yeonse',
    '전월세': 'jeonse_wolse',
}


class AmountSet(BaseModel):
    """거래 하나의 금액 묶음 (범위의 한 끝, 거래별 평균 등). 칸 이름은 매물 금액 칸과 같다.

    생성할 때 넘긴 칸만 출력한다. 넘긴 None 은 모름(null)이고, 넘기지 않은 칸은 그 거래에 해당 없음이라 키가 없다
    (매매는 price_manwon, 전세는 deposit_manwon, 월세·단기임대는 deposit_manwon·rent_manwon 만 넘긴다).
    """

    price_manwon: Annotated[
        float | None,
        Field(description='매매가 (만원)')
    ] = None
    deposit_manwon: Annotated[
        float | None,
        Field(description='보증금 또는 전세금 (만원)')
    ] = None
    rent_manwon: Annotated[
        float | None,
        Field(description='월세 (만원)')
    ] = None
    converted_price_manwon: Annotated[
        float | None,
        Field(description='전월세 환산가 (만원). 직방 평형 시세 추이의 전월세 거래 범위에만 있다')
    ] = None

    @model_serializer(mode='wrap')
    def keep_given_fields(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        return drop_unset_fields(self, handler(self), type(self).model_fields)


class AmountRange(BaseModel):
    """금액 범위. 두 끝은 거래 하나의 금액 묶음이다 (월세는 보증금·월세 짝)."""

    lowest: Annotated[
        AmountSet | None,
        Field(description='낮은 쪽 끝')
    ]
    highest: Annotated[
        AmountSet | None,
        Field(description='높은 쪽 끝')
    ]


class NumberRange(BaseModel):
    """숫자 하나짜리 범위 (단지 동 층수, 계약 주 수 등)."""

    lowest: Annotated[
        int | float | None,
        Field(description='낮은 쪽 끝. 모르면 null')
    ]
    highest: Annotated[
        int | float | None,
        Field(description='높은 쪽 끝. 모르면 null')
    ]


def m2_to_pyeong(m2: float | None) -> float | None:
    if m2 is None:
        return None
    return round(m2 / SQUARE_METERS_PER_PYEONG, 1)


def won_to_manwon(won: float | int | str | None) -> float | None:
    """원 단위 값을 만원 단위로 바꾼다. 금액은 원 단위까지 낸다 (375,700원 → 37.57).

    빈 값이나 숫자가 아닌 문자열은 None. 만원 소수 넷째 자리가 1원이라, 1원 아래만 반올림해 부동소수점 찌꺼기를 지운다
    (docs/development/output-contract.md 금액 절).
    """
    if won is None or won == '':
        return None
    try:
        return round(float(won) / 10_000, 4)
    except (TypeError, ValueError):
        return None


def format_manwon(value: float | int) -> str:
    """만원 금액을 글자(라벨·안내 문구)로 쓴다. 반올림하지 않고 원 단위까지 쓴다 (37.57 → '37.57', 3.0 → '3').

    `:g` 는 유효숫자 6자리라 12345.6789 를 '12345.7' 로 줄이므로 쓰지 않는다. 천 단위 쉼표는 넣지 않는다.
    """
    if isinstance(value, int):
        return str(value)
    return f'{round(value, 4):.4f}'.rstrip('0').rstrip('.')


def js_round(value: float) -> int:
    """JS `Math.round` 처럼 .5 를 늘 올려 반올림한다. 사이트 웹(JS Math.round)과 숫자를 맞출 때 쓴다.

    Python `round` 는 .5 를 짝수로 보내 (2.5 → 2) 웹과 1 씩 달라진다.
    """
    return math.floor(value + 0.5)


def js_to_fixed(value: float, digits: int) -> Decimal:
    """JS `Number.prototype.toFixed(digits)` 처럼 소수 `digits` 자리로 반올림한다. 사이트 웹과 숫자를 맞출 때 쓴다.

    `toFixed` 는 float 의 정확한 이진 값으로 반올림하고 정확히 반이면 0 에서 먼 쪽으로 올린다. 그래서 정확한 값(`Decimal(value)`)을
    `ROUND_HALF_UP` 으로 맞춘다. Python `f'{x:.2f}'`·`round` 는 정확히 반인 값을 짝수로 보내고(84.125 → 84.12, 웹 84.13),
    `Decimal(str(x))` 는 이진 값이 반보다 조금 작은 소수를 올린다(0.15 → 0.2, 웹 0.1. 0.15 의 이진 값은 0.1499…) (2026-11-20 리뷰:
    다방 거리·당근 면적이 따로 흉내 내다 어긋났다). 기본 정밀도(28자리)면 1e26 부터 `InvalidOperation` 이라 float 최댓값(약 1.8e308)도
    담게 넉넉히 준다. JS 는 1e21 이상을 지수 표기로 내지만 jibsa 는 소수 자리를 그대로 낸다. 유한한 값만 받는다.
    """
    return Decimal(value).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP, context=Context(prec=400))


def rescale(value: float | int | None, factor: str) -> float | None:
    """단위를 바꾸는 곱셈. 부동소수점 찌꺼기 없이 곱하고 반올림하지 않는다. None 은 None.

    예: `rescale(0.6523, '100')` → 65.23, `rescale(850, '0.001')` → 0.85, `rescale(0.85, '1000')` → 850.0.
    """
    if value is None:
        return None
    return float(Decimal(str(value)) * Decimal(factor))


def in_range(value: float | None, minimum: float | None, maximum: float | None) -> bool:
    """범위 조건에 맞는지. 조건이 있는데 값을 모르면 맞지 않는다고 본다 (서버가 받지 않아 받은 뒤 거르는 조건에 쓴다).

    직방 아파트·상가(면적·공급면적·상가 조건)가 같은 규칙으로 거르게 한 곳에 둔다.
    """
    if minimum is None and maximum is None:
        return True
    return value is not None and (minimum is None or value >= minimum) and (maximum is None or value <= maximum)


def number_range(lowest: int | float | None, highest: int | float | None) -> NumberRange | None:
    """두 끝으로 만든 숫자 범위 (동 층수, 계약 주 수 등). 두 끝을 모두 모르면 범위도 모름(None)이고, 한 끝만 모르면 그 끝만 null 이다."""
    if lowest is None and highest is None:
        return None
    return NumberRange(lowest=lowest, highest=highest)
