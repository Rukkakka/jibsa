"""당근 `jibsa daangn search` 그룹 객체와 검색 명령이 함께 쓰는 옵션·헬퍼."""

import typer

from jibsa.cli.common.options import (
    HintedBadParameter,
    infer_trade_types,
    require_korea,
    split_csv,
)
from jibsa.cli.daangn.hints import LISTING_HINTS
from jibsa.core.errors import RegionNotFoundError
from jibsa.core.korean import particle
from jibsa.core.notes import note
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import (
    BUILDING_APPROVAL_FILTER_BY_LABEL,
    DEAL_FILTER_BY_LABEL,
    FLOOR_FILTER_BY_LABEL,
    OPTION_FILTER_BY_LABEL,
    PROPERTY_TYPES,
    ROOM_COUNT_FILTER_BY_LABEL,
    STRUCTURE_FILTER_BY_LABEL,
    TRADE_TYPES,
)
from jibsa.providers.daangn.service.common.listing import property_type_notes
from jibsa.providers.daangn.service.common.models import DaangnListingConditions
from jibsa.providers.daangn.service.region.models.station import DaangnStation
from jibsa.providers.daangn.service.region.station import find_station

from typing import Annotated


search_app = typer.Typer(help='매물·지역·단지·통근 검색', no_args_is_help=True)


LatOption = Annotated[float | None, typer.Option(help='중심 위도 (지역 이름 대신)')]


LngOption = Annotated[float | None, typer.Option(help='중심 경도 (지역 이름 대신)')]


# 매물 조건 옵션. search listings(--complex 포함)·search commute 가 같이 쓴다 (listing_conditions)
TradeOption = Annotated[
    list[str] | None,
    typer.Option('--trade', help='매매, 전세, 월세, 단기임대, 연세 (1년치 월세를 한 번에 내는 제주 거래). 반복하거나 쉼표로 구분. 기본 전체'),
]


# 연세 범위 (웹은 제주에서만 연세 칩·연세 범위를 보여 주지만 서버는 어느 지역에서나 받는다)
YearlyRentMinOption = Annotated[int | None, typer.Option(min=0, help='연세 하한 (만원, 1년치). --trade 연세 와 함께')]


YearlyRentMaxOption = Annotated[int | None, typer.Option(min=0, help='연세 상한 (만원, 1년치). --trade 연세 와 함께')]


WithManageCostOption = Annotated[
    bool,
    typer.Option('--rent-includes-manage-cost', help='월세 범위를 월세 + 관리비로 비교 (당근 "관리비 포함"). --rent-min/--rent-max 와 함께'),
]


AreaMinOption = Annotated[float | None, typer.Option(min=0, help='유형별 면적 하한 (㎡): 일반 매물 전용, 주택·건물·공장 연면적, 토지 대지면적')]


AreaMaxOption = Annotated[float | None, typer.Option(min=0, help='유형별 면적 상한 (㎡): 일반 매물 전용, 주택·건물·공장 연면적, 토지 대지면적')]


FloorOption = Annotated[
    list[str] | None,
    typer.Option('--floor', help=f"층수: {', '.join(FLOOR_FILTER_BY_LABEL)}. 반복하거나 쉼표로 구분"),
]


RoomCountOption = Annotated[
    list[str] | None,
    typer.Option('--room', help=f"방 개수: {', '.join(ROOM_COUNT_FILTER_BY_LABEL)}. 반복하거나 쉼표로 구분"),
]


StructureOption = Annotated[
    list[str] | None,
    typer.Option('--structure', help=f"방 구조: {', '.join(STRUCTURE_FILTER_BY_LABEL)}. 반복하거나 쉼표로 구분. -t 원룸 과 함께"),
]


# 한 값만 받는다. 반복은 공통 층 `repeated_option` 이 막고, 여기서는 쉼표로 둘 이상 준 것만 막는다. search complexes 의 단지
# 사용승인일도 같다
# 리뷰 오탐 (2026-12-02): 다른 소스의 --building-age-max(연수 상한)는 이 이름표 하나로 옮길 값이 없어 힌트 표에 두지 않는다.
# 사용법 오류 message 가 이미 'Possible options: --building-age' 를 알린다
ApprovalOption = Annotated[
    str | None,
    typer.Option('--building-age', help=f"사용승인일: {', '.join(BUILDING_APPROVAL_FILTER_BY_LABEL)} 중 하나"),
]


DealOption = Annotated[
    str | None,
    typer.Option('--deal', help=f"거래 방식: {', '.join(DEAL_FILTER_BY_LABEL)} 중 하나 (직거래 = 집주인이 직접 올린 매물)"),
]


ExtraOption = Annotated[
    list[str] | None,
    typer.Option('--condition', help=f"기타 조건: {', '.join(OPTION_FILTER_BY_LABEL)}. 반복하거나 쉼표로 구분"),
]


MoveInNowOption = Annotated[bool, typer.Option('--move-in-now', help='즉시 입주 가능한 매물만')]


# --trade 없이 가격만 준 매물 검색의 안내 (listing_conditions)
NO_TRADE_WITH_PRICE_NOTE: str = (
    '--trade 없이 가격 조건만 주면 당근 웹처럼 거래 유형을 고르지 않아, 그 금액이 없는 다른 거래(전세·매매 등) 매물도 나옵니다. '
    '한 거래 유형만 찾으려면 --trade 를 함께 주세요 (예: --trade 월세)'
)


# 지역 이름을 받는 매물·통근 검색이 지역을 못 찾았을 때 덧붙이는 다른 입력
OTHER_PLACE_INPUTS: str = '역은 --station, 대학은 --university, 도로명 주소는 --address, 좌표는 --lat/--lng 로 찾습니다'


def station_named(client: DaangnClient, name: str) -> DaangnStation:
    """`--station` 의 역 (`find_station`). 없으면 search listings·search commute 가 같은 힌트로 끝난다.

    Raises:
        RegionNotFoundError: 이름이 같은 지하철역이 없을 때. 전에는 두 명령이 힌트를 따로 써 출퇴근 검색에는 역 후보를 보는
            법이 빠져 있었다 (2026-11-12 리뷰). 고른 첫 역에 위치 정보나 역 ID 가 없으면 `find_station` 이 같은 계열의 에러로 알린다.
    """
    found = find_station(client, name)
    if found is None:
        raise RegionNotFoundError(
            name,
            hint=(
                "이름이 같은 지하철역이 없습니다. 역 이름(예: '역삼역')으로 다시 주세요. "
                "역 후보는 'jibsa daangn search locations <이름>' 의 stations 에 있습니다"
            ),
        )
    return found


def manage_cost_filtered_note(how: str, *, details: bool = False) -> str:
    """--rent-includes-manage-cost 결과에 관리비가 null 인 매물이 있을 때의 안내. `how` 는 관리비 금액을 보는 법.

    `details` 는 `--details` 를 줬는지다. 주면 상세를 붙인 뒤에도 null 인 매물이 있으므로(상세를 못 붙였거나 당근 상세에도 없다) 문장을 그에 맞춘다.
    당근 서버가 월세+관리비로 걸렀지만 목록 카드에는 관리비가 없다 (docs/daangn.md). 2026-10-31 에이전트 검증: 관리비가 null 이라
    '월세+관리비를 확인할 수 없다' 며 조건에 맞는 매물을 모두 뺐다. 문서에만 있던 내용이라 결과 옆에 둔다
    """
    middle = (
        'manage_cost_manwon 이 null 인 매물도 조건에는 맞습니다. 상세를 붙였는데 null 이면 당근 상세에도 관리비가 없는 매물입니다'
        if details else '목록에는 관리비가 없어 manage_cost_manwon 이 null 이어도 조건에는 맞습니다'
    )
    return note('참고', f'--rent-includes-manage-cost 로 당근이 월세+관리비 기준으로 걸렀습니다. {middle}. 관리비 금액은 {how}')


def require_one_place(name: str | None, lat: float | None, lng: float | None, param_hint: str, what: str) -> None:
    """이름과 좌표 중 정확히 하나를 받는다. 둘 다 주면 어느 쪽으로 찾았는지 헷갈린다.

    `what` 은 이 명령이 이름 자리에 받는 것 ('동·구 이름'). 전에는 늘 '동 이름' 이라 구 이름도 받는 search complexes, 역·대학·단지
    이름도 받는 search locations 에서 받는 입력을 좁게 알렸다 (2026-11-12 리뷰).
    """
    require_korea(lat, lng)
    has_coordinate = lat is not None and lng is not None
    if name is None and not has_coordinate:
        raise typer.BadParameter(f'{what} 또는 --lat/--lng 를 주세요', param_hint=param_hint)
    if name is not None and has_coordinate:
        raise typer.BadParameter(
            f"{what}{particle(what, '과/와')} --lat/--lng 는 함께 줄 수 없습니다. 하나만 주세요", param_hint=param_hint,
        )


def listing_conditions(
    *,
    property_type: list[str] | None,
    trade: list[str] | None,
    deposit_min: int | None,
    deposit_max: int | None,
    rent_min: int | None,
    rent_max: int | None,
    price_min: int | None,
    price_max: int | None,
    with_manage_cost: bool,
    area_min: float | None,
    area_max: float | None,
    floor: list[str] | None,
    room_count: list[str] | None,
    structure: list[str] | None,
    approval: str | None,
    deal: str | None,
    option: list[str] | None,
    move_in_now: bool,
    yearly_rent_min: int | None = None,
    yearly_rent_max: int | None = None,
    household_min: int | None = None,
    household_max: int | None = None,
    parking_min: float | None = None,
) -> tuple[DaangnListingConditions, list[str]]:
    """매물 검색 옵션(search listings·commute·--complex 공통)을 검색 조건 묶음으로 바꾼다.

    --trade 없이 금액 조건만 줬다는 안내와 매물 종류 안내를 함께 돌려준다. 조건 조합이 잘못되면 묶음을
    만들 때 ValidationError 가 나므로 `handle_errors` 안에서 부른다.

    Raises:
        typer.BadParameter: 모르는 라벨이거나 사용승인일·거래 방식을 둘 이상 줬을 때, 월세 범위 없이 --rent-includes-manage-cost 를 줬을 때,
            준 --trade 에 금액 조건이 걸릴 거래가 없을 때 (연세만 + 월세 범위, 연세 없이 연세 범위 등).
    """
    if with_manage_cost and rent_min is None and rent_max is None:
        # 월세 범위의 비교 기준만 바꾸는 옵션이라 혼자서는 서버가 거르지 않는다 (2026-10-23 실측: 세종 반곡동 월세 122건이
        # 옵션을 줘도 122건). 받아 두면 관리비까지 따져 거른 줄 안다
        raise typer.BadParameter('월세 범위를 월세 + 관리비로 비교하는 옵션이라 --rent-min/--rent-max 와 함께 주세요', param_hint='--rent-includes-manage-cost')
    property_types = split_csv(property_type, PROPERTY_TYPES, '--type', LISTING_HINTS)
    has_rent = rent_min is not None or rent_max is not None
    has_yearly = yearly_rent_min is not None or yearly_rent_max is not None
    has_price = price_min is not None or price_max is not None
    has_deposit = deposit_min is not None or deposit_max is not None
    trade_types: list[str] = split_csv(trade, TRADE_TYPES, '--trade')
    trade_notes: list[str] = []
    if has_rent and trade_types and set(trade_types) == {'연세'}:
        # 연세 금액을 월세 범위로 옮겨 쓰기 쉽다. 아래 공통 검사도 막지만 '월세·단기임대 거래에만' 만 알려 연세 범위 옵션을
        # 알리지 않는다. 당근 웹도 연세만 고르면 월세 범위를 보여 주지 않는다 (services2 `$c`: 월세 범위는 MONTH·SHORT 일 때만)
        raise HintedBadParameter(
            '--trade 연세 에는 월세가 없어 --rent-min/--rent-max 를 적용할 수 없습니다',
            '--trade',
            '연세(1년치를 한 번에 내는 금액) 범위는 --yearly-rent-min/--yearly-rent-max 로 주세요 (만원). 보증금은 --deposit-min/--deposit-max',
        )
    if trade_types:
        # 준 거래 유형에 가격 조건이 걸릴 유형이 없으면(전세 + 월세 상한, 월세 + 연세 상한) 서버가 조건을 무시해 입력 오류로 막는다.
        # 준 유형은 그대로다. 연세는 당근에만 있어 안내에 당근 거래 유형(`TRADE_TYPES`)을 쓴다
        trade_types, trade_notes = infer_trade_types(
            trade_types, rent=has_rent, price=has_price, deposit=has_deposit, yearly=has_yearly, allowed=TRADE_TYPES,
        )
    elif has_rent or has_price or has_deposit or has_yearly:
        # 당근 웹은 거래 유형을 고르지 않으면 가격 범위만 보내 그 금액이 없는 다른 거래 매물도 나온다. 예전에는 jibsa 가 가격
        # 조건으로 거래 유형을 짐작해 넣었다. 웹처럼 짐작하지 않고 알린다 (#215, 2026-11-11 사용자 결정)
        trade_notes.append(note('참고', NO_TRADE_WITH_PRICE_NOTE))
    approvals = split_csv([approval] if approval is not None else None, tuple(BUILDING_APPROVAL_FILTER_BY_LABEL), '--building-age')
    deals = split_csv([deal] if deal is not None else None, tuple(DEAL_FILTER_BY_LABEL), '--deal')
    if len(approvals) > 1 or len(deals) > 1:
        raise typer.BadParameter('사용승인일과 거래 방식은 하나만 받습니다', param_hint='--building-age / --deal')
    conditions = DaangnListingConditions(
        property_types=property_types,
        trade_types=trade_types,
        deposit_min=deposit_min,
        deposit_max=deposit_max,
        rent_min=rent_min,
        rent_max=rent_max,
        yearly_rent_min=yearly_rent_min,
        yearly_rent_max=yearly_rent_max,
        price_min=price_min,
        price_max=price_max,
        rent_includes_manage_cost=with_manage_cost,
        area_min=area_min,
        area_max=area_max,
        floors=split_csv(floor, tuple(FLOOR_FILTER_BY_LABEL), '--floor', LISTING_HINTS),
        room_counts=split_csv(room_count, tuple(ROOM_COUNT_FILTER_BY_LABEL), '--room', LISTING_HINTS),
        structures=split_csv(structure, tuple(STRUCTURE_FILTER_BY_LABEL), '--structure', LISTING_HINTS),
        building_approval=approvals[0] if approvals else None,
        deal=deals[0] if deals else None,
        options=split_csv(option, tuple(OPTION_FILTER_BY_LABEL), '--condition', LISTING_HINTS),
        move_in_now=move_in_now,
        household_min=household_min,
        household_max=household_max,
        parking_min=parking_min,
    )
    return conditions, trade_notes + property_type_notes(property_types, conditions.structures)


def require_one_target(
    region: str | None,
    station: str | None,
    university: str | None,
    lat: float | None,
    lng: float | None,
    param_hint: str,
    address: str | None = None,
) -> None:
    """지역 이름·`--station`·`--university`·`--address`·`--lat/--lng` 중 정확히 하나를 받는다 (웹 검색창에서 칸 하나를 고르는 것과 같다)."""
    require_korea(lat, lng)
    given = [value is not None for value in (region, station, university, address)] + [lat is not None and lng is not None]
    if sum(given) == 0:
        raise typer.BadParameter('지역 이름, --station, --university, --address, --lat/--lng 중 하나를 주세요', param_hint=param_hint)
    if sum(given) > 1:
        raise typer.BadParameter(
            '지역 이름, --station, --university, --address, --lat/--lng 는 함께 줄 수 없습니다. 하나만 주세요', param_hint=param_hint,
        )
