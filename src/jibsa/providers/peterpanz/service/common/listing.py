"""피터팬 목록·상세가 같이 쓰는 변환 (금액·층·주소·거래 방식·빈 값)."""
import re

from jibsa.core.address import join_address
from jibsa.core.listing import TradeType
from jibsa.core.numbers import won_to_manwon
from jibsa.providers.peterpanz.service.common.constants import (
    HIDDEN_FLOOR_TYPE,
    LISTING_URL,
    RELATIVE_FLOOR_TEXTS,
    TRADE_TYPES,
)


FLOOR_NUMBER_PATTERN: re.Pattern[str] = re.compile(r'(\d+)층')
BASEMENT_FLOOR_PATTERN: re.Pattern[str] = re.compile(r'(?:지하|B)\s*-?\s*(\d+)층?')


def listing_url(hidx: int) -> str:
    """매물 웹 페이지 주소."""
    return LISTING_URL.format(hidx=hidx)


def trade_type_of(contract_type: str | None) -> TradeType | None:
    """피터팬 거래 이름이 jibsa 가 아는 거래면 그대로, 아니면 None."""
    for trade_type in TRADE_TYPES:
        if contract_type == trade_type:
            return trade_type
    return None


def price_fields(trade_type: TradeType, deposit: int | None, monthly_fee: int | None) -> dict[str, float | None]:
    """원 단위 금액을 거래에 맞는 만원 칸으로 나눈다. 매매가는 `deposit` 에 온다 (2026-12-23 실측). 0 원은 0 이다."""
    if trade_type == '매매':
        return {'price_manwon': won_to_manwon(deposit)}
    if trade_type == '전세':
        return {'deposit_manwon': won_to_manwon(deposit)}
    return {'deposit_manwon': won_to_manwon(deposit), 'rent_manwon': won_to_manwon(monthly_fee)}


def floor_label(floor_type: int | None, floor_text: str | None) -> str | None:
    """웹이 보여 주는 층 글자를 `Listing.floor` 꼴로 바꾼다. 비었거나 '-' 면 None.

    집주인이 층을 숨긴 매물(`floor_type` 2)은 웹처럼 저층·중층·고층만 낸다. 실제 층은 받지도 않는다. 숨기지 않은 매물의 글자는
    '19층' → '19', '지하2층'·'B2' → '지하2', 'B-1층' → '지하1', '반지층/지하'·'반지' → '반지하', '옥탑' → '옥탑' 이고, 저층·중층·고층과
    그 밖의 글자는 그대로 둔다 (`core.listing.normalize_floor` 와 같다).
    """
    text = (floor_text or '').strip()
    if floor_type == HIDDEN_FLOOR_TYPE:
        return text if text in RELATIVE_FLOOR_TEXTS else None
    if text in ('', '-'):
        return None
    number = FLOOR_NUMBER_PATTERN.fullmatch(text)
    if number is not None:
        return number.group(1)
    basement = BASEMENT_FLOOR_PATTERN.fullmatch(text)
    if basement is not None:
        return f'지하{int(basement.group(1))}'
    if '반지' in text:
        return '반지하'
    if '옥탑' in text:
        return '옥탑'
    return text


def address_of(sido: str | None, sigungu: str | None, dong: str | None) -> str | None:
    """시·도·시군구·동을 이은 주소. 웹 화면이 동까지만 보여 주므로 번지는 받지 않는다 (2026-12-23 실측)."""
    return join_address(sido, sigungu, dong)


def deal_type_of_user(user_type: str | None) -> str | None:
    """목록 `attribute.userType` → `deal_type`. 'user' 는 직거래, 'agent' 는 중개거래, 그 밖(None 포함)은 모름."""
    if user_type == 'user':
        return '직거래'
    if user_type == 'agent':
        return '중개거래'
    return None


def deal_type_of_trade(trade_type: str | None) -> str | None:
    """상세 aptInfo `trade_type` → `deal_type`. 목록과 상세가 읽는 칸은 달라도 내는 값은 같아야 해서 한 파일에 둔다."""
    if trade_type == '직거래':
        return '직거래'
    if trade_type == '중개':
        return '중개거래'
    return None


def positive_float(value: float | int | None) -> float | None:
    """피터팬은 면적을 모를 때 0 을 준다. 0 이하·None 이면 None (금액에는 쓰지 않는다. 금액 0 은 0 이다)."""
    if value is None or value <= 0:
        return None
    return float(value)


def positive_int(value: int | None) -> int | None:
    """피터팬은 세대수·방 수·단지 번호를 모를 때 0 을 준다. 0 이하·None 이면 None."""
    if value is None or value <= 0:
        return None
    return value


def building_floor_of(total: int | None) -> str | None:
    """건물 전체 층수를 `Listing.building_floor`(글자)로 바꾼다 (3 → '3'). 0 이하·None 이면 None."""
    total = positive_int(total)
    return None if total is None else str(total)


def text_or_none(value: str | int | None) -> str | None:
    """글자로 바꿔 앞뒤 공백을 자르고, 빈 글자와 '-' 는 None 으로 바꾼다."""
    if value is None:
        return None
    text = str(value).strip()
    return None if text in ('', '-') else text
