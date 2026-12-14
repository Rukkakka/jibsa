"""당근 `jibsa daangn search commute` 명령: 통근 검색."""

import typer

from jibsa.cli.common.options import (
    DepositMaxOption,
    DepositMinOption,
    FieldsOption,
    PrettyOption,
    PriceMaxOption,
    PriceMinOption,
    RentMaxOption,
    RentMinOption,
    validate_ranges,
)
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, complex_name_hint
from jibsa.cli.daangn.search.common import (
    OTHER_PLACE_INPUTS,
    ApprovalOption,
    AreaMaxOption,
    AreaMinOption,
    DealOption,
    ExtraOption,
    FloorOption,
    MoveInNowOption,
    RoomCountOption,
    StructureOption,
    TradeOption,
    WithManageCostOption,
    YearlyRentMaxOption,
    YearlyRentMinOption,
    listing_conditions,
    manage_cost_filtered_note,
    require_one_target,
    search_app,
    station_named,
)
from jibsa.core.errors import JibsaError
from jibsa.core.korean import quoted
from jibsa.core.notes import UPDATE_NEEDED, note
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import PROPERTY_TYPES
from jibsa.providers.daangn.service.common.response import FeedQueryRejectedError
from jibsa.providers.daangn.service.commute.commute import search_commute
from jibsa.providers.daangn.service.commute.constants import (
    COMMUTE_STATION_DEFAULT_LIMIT,
    COMMUTE_STATION_MAX_LIMIT,
)
from jibsa.providers.daangn.service.region.address import find_address
from jibsa.providers.daangn.service.region.area import resolve_area
from jibsa.providers.daangn.service.region.station import (
    same_station_notes,
    station_argument,
)
from jibsa.providers.daangn.service.region.university import (
    find_university,
    same_university_notes,
)

from typing import Annotated


# search commute 의 -t. search listings 는 기본 종류를 적은 ListingPropertyTypeOption (search/listings.py)
PropertyTypeOption = Annotated[
    list[str] | None,
    typer.Option('--type', '-t', help=f"{', '.join(PROPERTY_TYPES)}. 반복하거나 쉼표로 구분. 기본 전체. 투룸은 투룸 이상 (쓰리룸·포룸 포함)"),
]


@search_app.command('commute')
def commute_command(
    workplace: Annotated[
        str | None,
        typer.Argument(help="회사가 있는 동·구 이름 (예: 역삼동, '강남구 신사동'). 그 중심을 회사 위치로 본다. 역은 --station, 대학은 --university, 도로명 주소는 --address, 좌표는 --lat/--lng")
    ] = None,
    station: Annotated[
        str | None,
        typer.Option('--station', help="회사 근처 지하철역 이름 (예: 강남역). 노선을 붙이면 그 역 (예: '서울5호선 양평역')"),
    ] = None,
    university: Annotated[
        str | None,
        typer.Option('--university', help="회사 위치로 볼 대학 이름 (예: '연세대학교 신촌캠퍼스')"),
    ] = None,
    address: Annotated[
        str | None,
        typer.Option('--address', help="회사 도로명 주소 (예: '테헤란로 152'). 당근 웹 검색창 주소 검색과 같이 찾은 좌표를 회사 위치로 본다"),
    ] = None,
    lat: Annotated[float | None, typer.Option(help='회사 위도 (이름 대신)')] = None,
    lng: Annotated[float | None, typer.Option(help='회사 경도 (이름 대신)')] = None,
    max_minutes: Annotated[
        int,
        typer.Option('--subway-minutes-max', min=1, max=90, help='타는 역에서 회사 역까지 지하철 시간 상한 (분)')
    ] = 30,
    property_type: PropertyTypeOption = None,
    trade: TradeOption = None,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    yearly_rent_min: YearlyRentMinOption = None,
    yearly_rent_max: YearlyRentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    with_manage_cost: WithManageCostOption = False,
    area_min: AreaMinOption = None,
    area_max: AreaMaxOption = None,
    floor: FloorOption = None,
    room_count: RoomCountOption = None,
    structure: StructureOption = None,
    approval: ApprovalOption = None,
    deal: DealOption = None,
    option: ExtraOption = None,
    move_in_now: MoveInNowOption = False,
    limit: Annotated[int, typer.Option(min=1, max=COMMUTE_STATION_MAX_LIMIT, help='역당 최대 매물 수 (100건씩 페이지를 넘겨 받는다)')] = COMMUTE_STATION_DEFAULT_LIMIT,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """회사까지 지하철로 갈 수 있는 역 주변 매물을 역별로 찾는다 (당근 웹 출퇴근 지도).

    회사에서 가장 가까운 역을 찾고, 그 역까지 --subway-minutes-max 안에 오는 역들 중 가까운 역부터 최대 10곳의
    주변 매물을 모은다. 조건은 당근 서버에서 건다 (search listings 의 --household-min/max·--parking-min 은 없다).

    예: jibsa daangn search commute --station 강남역 --subway-minutes-max 20 -t 원룸 --trade 월세 --rent-max 70
    예: jibsa daangn search commute --address '테헤란로 152' --subway-minutes-max 20 -t 원룸 --trade 월세
    """
    validate_ranges(
        ('deposit', deposit_min, deposit_max), ('rent', rent_min, rent_max),
        ('yearly-rent', yearly_rent_min, yearly_rent_max),
        ('price', price_min, price_max), ('area', area_min, area_max),
    )
    require_one_target(workplace, station, university, lat, lng, 'workplace', address=address)
    with handle_errors(SOURCE), DaangnClient() as client:
        conditions, notes = listing_conditions(
            property_type=property_type, trade=trade,
            deposit_min=deposit_min, deposit_max=deposit_max, rent_min=rent_min, rent_max=rent_max,
            price_min=price_min, price_max=price_max, with_manage_cost=with_manage_cost,
            area_min=area_min, area_max=area_max, floor=floor, room_count=room_count,
            structure=structure, approval=approval, deal=deal, option=option, move_in_now=move_in_now,
            yearly_rent_min=yearly_rent_min, yearly_rent_max=yearly_rent_max,
        )
        # 당근 웹 출퇴근 지도는 회사 위치를 카카오 장소 검색으로 찾는다. 당근 API 가 아니라 옮기지 않고, 당근 웹 검색창이 찾는
        # 역·대학·동·구의 좌표를 회사 위치로 쓴다 (#215)
        if station is not None:
            found_station = station_named(client, station)
            lat, lng = found_station.lat, found_station.lng
            notes += same_station_notes(found_station) + [note('범위', f'{found_station.name}을 회사 위치로 보았습니다')]
        elif university is not None:
            found_university = find_university(client, university)
            lat, lng = found_university.lat, found_university.lng
            notes += same_university_notes(found_university) + [
                note('범위', f"{quoted(found_university.name, '을/를')} 회사 위치로 보았습니다"),
            ]
        elif address is not None:
            found_address = find_address(client, address)
            lat, lng = found_address.lat, found_address.lng
            notes.append(note('범위', f'{found_address.label} 의 좌표를 회사 위치로 보았습니다'))
        elif workplace is not None:
            with complex_name_hint(client, workplace, station_hint=f"회사 근처 역이면 --station '{station_argument(workplace)}' 으로 주세요"):
                area = resolve_area(client, workplace, other_inputs=OTHER_PLACE_INPUTS)
            lat, lng = area.lat, area.lng
            notes.append(note('범위', f'{area.full_name} 중심(당근 지역 검색의 중심 좌표)을 회사 위치로 보았습니다'))
        # require_one_target 이 넷 중 하나를 요구했다
        assert lat is not None and lng is not None
        try:
            result = search_commute(
                client,
                lat,
                lng,
                max_minutes=max_minutes,
                conditions=conditions,
                limit=limit,
            )
        except FeedQueryRejectedError:
            raise JibsaError(
                code='UPSTREAM_ERROR',
                message='당근 출퇴근 API 가 바뀌어(웹 쿼리 해시 거절) 출퇴근 검색을 할 수 없습니다',
                hint=f'jibsa daangn search listings --station <역 이름> 으로 역 주변을 찾으세요. {UPDATE_NEEDED}',
            ) from None
        if with_manage_cost and any(listing.manage_cost_manwon is None for listing in result.listings):
            notes.append(manage_cost_filtered_note('jibsa daangn listing <id> 로 봅니다'))
        emit(result, pretty, notes=notes, fields=fields)
