"""피터팬 목록 조건 글자 만들기와 이름표 맞추기 (모바일 웹 `houseFilterStore` 의 `getFilterDataForAPI` 와 같은 글자)."""
import json
from collections.abc import Iterable

from jibsa.providers.peterpanz.service.common.constants import (
    AREA_MAX,
    AREA_MIN,
    BUILDING_TYPES,
    UNBOUNDED_AMOUNT,
    WON_PER_MANWON,
    ListingKind,
)
from jibsa.providers.peterpanz.service.common.models import PeterpanzListingConditions


def compact_label(label: str) -> str:
    """공백을 모두 지운 글자 ('10층 이상' → '10층이상').

    CLI 는 이 꼴을 옵션 값으로 받는다. 값에 공백이 있으면 따옴표 없이 쓸 때 다음 낱말이 지역 이름으로 읽힌다.
    당근 `--building-age 10년이내` 와 같은 꼴이다.
    """
    return ''.join(label.split())


def canonical_label(value: str, labels: Iterable[str]) -> str | None:
    """`compact_label` 로 비교해 맞는 피터팬 이름표(공백 포함)를 돌려준다. 없으면 None.

    '10층이상'·'10층 이상' → '10층 이상', '쓰리룸이상' → '쓰리룸 이상', '집주인인증' → '집주인 인증'.
    """
    wanted = compact_label(value)
    for label in labels:
        if compact_label(label) == wanted:
            return label
    return None


def _json_list(values: Iterable[str]) -> str:
    # JS `JSON.stringify` 와 같은 꼴: 한글 그대로, 쉼표 뒤 공백 없음
    return json.dumps(list(values), ensure_ascii=False, separators=(',', ':'))


def _range(low: int | None, high: int | None, low_default: str, high_default: str, scale: int = 1) -> str:
    # 한쪽이 없으면 그쪽의 '제한 없음' 값을 보낸다
    return f'{low_default if low is None else low * scale}~{high_default if high is None else high * scale}'


def _amount(low: int | None, high: int | None) -> str:
    # 만원 입력은 원으로 바꿔 보낸다. 최소·최대 어느 쪽이든 '제한 없음' 은 같은 값이다
    return _range(low, high, UNBOUNDED_AMOUNT, UNBOUNDED_AMOUNT, WON_PER_MANWON)


def build_filter(
    kind: ListingKind,
    conditions: PeterpanzListingConditions,
    box: tuple[float, float, float, float] | None = None,
) -> str:
    """목록 요청의 `filter` 글자를 만든다. 조각을 웹과 같은 순서로 '||' 로 잇는다.

    `box` 는 `(south, north, west, east)` (`core.geo.box_around` 순서)다. 역·동 번호를 줄 때는 서버가 범위를 무시하므로 넘기지 않는다.
    이름표는 다시 검사하지 않는다. CLI 가 `canonical_label` 로 맞춘 값을 넘긴다.

    예:
        `build_filter('room', PeterpanzListingConditions(trade_types=['월세'], deposit_max=1000, rent_max=50))` →
        `'buildingType;["원/투룸"]||contractType;["월세"]||checkDeposit:999~10000000||checkMonth:999~500000'`

        `build_filter('apt', PeterpanzListingConditions(rooms=['투룸'], household='1000세대 이상'), (37.1, 37.2, 126.9, 127.0))` →
        `'latitude:37.1000000~37.2000000||longitude:126.9000000~127.0000000||buildingType;["아파트"]||roomType;["투룸"]||households;["1000세대 이상"]'`
    """
    parts: list[str] = []
    if box is not None:
        south, north, west, east = box
        parts.append(f'latitude:{south:.7f}~{north:.7f}')
        parts.append(f'longitude:{west:.7f}~{east:.7f}')
    parts.append('buildingType;' + _json_list(BUILDING_TYPES[kind]))
    if conditions.trade_types:
        parts.append('contractType;' + _json_list(conditions.trade_types))
    # 리뷰 오탐 (2026-12-24): 거래를 섞어도 서버는 checkDeposit·checkMonth·checkPrice 를 그 금액이 있는 거래에만 건다. room 신림동 전세,월세 + 월세 30 이상
    # totalCount 1,716 이 거래별 244 + 1,472 와 같고, villa 매매,전세 + 보증금 1억 이하(122 = 34 + 88)·매매가 3억 이하(253 = 9 + 244)도 같다
    if conditions.deposit_min is not None or conditions.deposit_max is not None:
        parts.append('checkDeposit:' + _amount(conditions.deposit_min, conditions.deposit_max))
    if conditions.rent_min is not None or conditions.rent_max is not None:
        parts.append('checkMonth:' + _amount(conditions.rent_min, conditions.rent_max))
    if conditions.rent_includes_manage_cost:
        parts.append('isManagerFee;["add"]')
    if conditions.price_min is not None or conditions.price_max is not None:
        parts.append('checkPrice:' + _amount(conditions.price_min, conditions.price_max))
    # 상가는 면적 이름이 다르고(checkSiteSize) 이 명령이 받지 않는다
    if kind != 'store' and (conditions.area_min is not None or conditions.area_max is not None):
        parts.append('checkRealSize:' + _range(conditions.area_min, conditions.area_max, AREA_MIN, AREA_MAX))
    if conditions.floors:
        parts.append('roomCount_etc;' + _json_list(conditions.floors))
    if kind != 'apt' and conditions.rooms:
        parts.append('roomType;' + _json_list(conditions.rooms))
    if conditions.multilayer:
        parts.append('isMultilayer;["true"]')
    if conditions.conditions:
        parts.append('additional_options;' + _json_list(conditions.conditions))
    # 아파트 방 수는 웹이 이 자리에 붙인다 (`getFilterDataForAPI`)
    if kind == 'apt' and conditions.rooms:
        parts.append('roomType;' + _json_list(conditions.rooms))
    if conditions.household is not None:
        parts.append('households;' + _json_list([conditions.household]))
    if conditions.building_age is not None:
        parts.append('permitRange;' + _json_list([conditions.building_age]))
    return '||'.join(parts)
