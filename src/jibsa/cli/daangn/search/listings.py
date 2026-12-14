"""당근 `jibsa daangn search listings` 명령: 매물 검색."""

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
    require_finite,
    validate_ranges,
)
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.common.paging import NextOption, decode_next, encode_next
from jibsa.cli.daangn.common import SOURCE, complex_id_value, complex_name_hint
from jibsa.cli.daangn.search.common import (
    OTHER_PLACE_INPUTS,
    ApprovalOption,
    AreaMaxOption,
    AreaMinOption,
    DealOption,
    ExtraOption,
    FloorOption,
    LatOption,
    LngOption,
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
from jibsa.core.korean import particle
from jibsa.core.listing import Listing
from jibsa.core.notes import note
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import (
    LISTING_MAX_LIMIT,
    MAP_ZOOM_MAX,
    MAP_ZOOM_MIN,
    POINT_ZOOM,
    PROPERTY_TYPES,
)
from jibsa.providers.daangn.service.common.models import DaangnRegion
from jibsa.providers.daangn.service.common.response import FeedQueryRejectedError
from jibsa.providers.daangn.service.complex.listings import list_complex_listings
from jibsa.providers.daangn.service.complex.models.listings import (
    DaangnComplexListingsResult,
)
from jibsa.providers.daangn.service.listing.constants import DETAILS_MAX
from jibsa.providers.daangn.service.listing.listing import attach_details
from jibsa.providers.daangn.service.region.address import find_address
from jibsa.providers.daangn.service.region.area import (
    map_query_rejected_error,
    resolve_area,
)
from jibsa.providers.daangn.service.region.models.address import DaangnAddress
from jibsa.providers.daangn.service.region.models.area import DaangnArea
from jibsa.providers.daangn.service.region.models.station import DaangnStation
from jibsa.providers.daangn.service.region.models.university import DaangnUniversity
from jibsa.providers.daangn.service.region.station import (
    same_station_notes,
    station_argument,
)
from jibsa.providers.daangn.service.region.university import (
    find_university,
    same_university_notes,
)
from jibsa.providers.daangn.service.search.around import (
    search_station,
    search_university,
)
from jibsa.providers.daangn.service.search.map import search_dong, search_map_area
from jibsa.providers.daangn.service.search.models.around import (
    DaangnStationSearchResult,
    DaangnUniversitySearchResult,
)
from jibsa.providers.daangn.service.search.models.map import (
    DaangnDongSearchResult,
    DaangnMapSearchResult,
)

from typing import Annotated, Any


# --details 를 붙일 수 있는 매물 검색 결과 (동·지도 범위·역·대학·단지)
ListingsResult = (
    DaangnDongSearchResult | DaangnMapSearchResult | DaangnStationSearchResult | DaangnUniversitySearchResult
    | DaangnComplexListingsResult
)


StationOption = Annotated[
    str | None,
    typer.Option(
        '--station',
        help="지하철역 이름 (예: 역삼역). 이름이 같은 역이 여럿이면 첫 역이고, 노선을 붙이면 그 역 (예: '서울5호선 양평역')",
    ),
]


UniversityOption = Annotated[
    str | None,
    typer.Option(
        '--university',
        help="대학 이름 (예: 연세대학교). 캠퍼스가 여럿이면 캠퍼스까지 붙인다 (예: '연세대학교 신촌캠퍼스')",
    ),
]


AddressOption = Annotated[
    str | None,
    typer.Option(
        '--address',
        help=(
            "도로명 주소 (예: '테헤란로 152'). 당근 웹 검색창 주소 검색과 같이 후보를 찾아 그 좌표를 가운데에 둔 지도 화면 범위다. "
            "후보가 여럿이면 REGION_AMBIGUOUS 로 알리니 후보의 도로명 주소 그대로 다시 준다"
        ),
    ),
]


# 지도 범위 검색의 줌. 매물 검색은 구·좌표·주소, 단지 목록은 좌표로만 지도 범위를 찾아 도움말을 따로 둔다. 예전에는 단지
# 목록도 매물 검색 도움말을 써 '구 이름·--address' 라고 했지만 단지 목록은 구 이름에 --zoom 을 막고 --address 가 없다
# (2026-11-12 리뷰)
ZoomOption = Annotated[
    int | None,
    typer.Option(
        min=MAP_ZOOM_MIN,
        max=MAP_ZOOM_MAX,
        help=(
            f'구 이름·--lat/--lng·--address 로 찾을 때 웹 지도 줌 ({MAP_ZOOM_MIN}~{MAP_ZOOM_MAX}). 범위는 웹 데스크톱 지도 화면이다. '
            f'기본은 웹과 같다 (구 12, 좌표·주소 {POINT_ZOOM}: 약 1.6×1.7km). 1 작으면 가로·세로가 2배'
        ),
    ),
]


# search listings 의 -t. --complex 와 조건이 하나도 없는 --university 는 웹처럼 기본 종류가 달라 적는다 (2026-11-12 리뷰: '기본 전체'
# 만 있어 단지 안 상가가 빠지는 줄 몰랐다). search commute 의 --university 는 회사 위치라 같은 문구를 쓰지 않는다
ListingPropertyTypeOption = Annotated[
    list[str] | None,
    typer.Option(
        '--type', '-t',
        help=(
            f"{', '.join(PROPERTY_TYPES)}. 반복하거나 쉼표로 구분. 기본 전체 (--complex 는 당근 웹 단지 화면처럼 아파트·주택·오피스텔·원룸·투룸, "
            "조건이 하나도 없는 --university 는 원룸·투룸·오피스텔). 투룸은 투룸 이상 (쓰리룸·포룸 포함)"
        ),
    ),
]


# 아파트 단지 조건. 단지 하나를 보는 --complex 와는 함께 쓸 수 없다
HouseholdMinOption = Annotated[int | None, typer.Option(min=0, help='단지 세대수 하한 (-t 를 주지 않거나 아파트·오피스텔을 넣을 때)')]


HouseholdMaxOption = Annotated[int | None, typer.Option(min=0, help='단지 세대수 상한 (-t 를 주지 않거나 아파트·오피스텔을 넣을 때)')]


ParkingMinOption = Annotated[float | None, typer.Option(min=0, help='세대당 주차대수 하한 (-t 를 주지 않거나 아파트·오피스텔을 넣을 때)')]


def _station_resume(station: DaangnStation) -> dict[str, Any]:
    """역 주변 목록을 이어 받을 때 역을 다시 찾지 않도록 이어 받기 표에 담을 역 (역 ID 는 출력에서 빠져 따로 담는다)."""
    return {'m': 'station', 'station': {**station.model_dump(), 'station_id': station.station_id}}


def _university_resume(university: DaangnUniversity) -> dict[str, Any]:
    """대학 주변 목록을 이어 받을 때 대학을 다시 찾지 않도록 이어 받기 표에 담을 대학 (대학 ID 는 출력에서 빠져 따로 담는다)."""
    return {'m': 'university', 'university': {**university.model_dump(), 'university_id': university.university_id}}


@search_app.command('listings')
def search_command(
    region: Annotated[
        str | None,
        typer.Argument(help="동·구 이름 (예: 역삼동, 강남구, '강남구 신사동'). 동은 웹 지도에서 동을 누른 목록(그 동 매물만), 구는 웹 지도의 구 화면 범위 목록")
    ] = None,
    station: StationOption = None,
    university: UniversityOption = None,
    address: AddressOption = None,
    complex_id: Annotated[
        int | None,
        typer.Option(
            '--complex', parser=complex_id_value, metavar='<int>',
            help='단지 ID. 지역·좌표 대신 해당 단지의 현재 매물 조회. -t 를 안 주면 당근 웹 단지 화면처럼 아파트·주택·오피스텔·원룸·투룸만 (상가 등은 -t 로)',
        )
    ] = None,
    lat: LatOption = None,
    lng: LngOption = None,
    zoom: ZoomOption = None,
    property_type: ListingPropertyTypeOption = None,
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
    household_min: HouseholdMinOption = None,
    household_max: HouseholdMaxOption = None,
    parking_min: ParkingMinOption = None,
    limit: Annotated[int, typer.Option(min=1, max=LISTING_MAX_LIMIT, help='조회할 매물 수 (제외 전)')] = 20,
    details: Annotated[
        bool,
        typer.Option(
            '--details',
            help=f'매물마다 상세를 1회씩 더 받아 목록에 없는 관리비·등록일·번지 주소·사용승인일·방 구조를 채운다. 요청이 매물 수만큼 늘어난다 (앞 {DETAILS_MAX}건)',
        ),
    ] = False,
    next_: NextOption = None,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """당근 웹에서 매물 목록이 나오는 화면과 같은 목록을 준다. 조건은 당근 서버에서 건다.

    동 이름은 웹 지도에서 동을 누른 목록처럼 그 동 매물만 최근 게시 순으로 준다. 구 이름, --lat/--lng, --address(도로명 주소
    의 좌표)는 웹 지도 화면(데스크톱 기준, --zoom)의 매물 목록을 최근 순으로, --station 은 웹 역 화면의 역 주변 목록을 역까지
    도보 분(walk_minutes)과 함께, --university 는 웹 대학 페이지의 대학 주변 목록을 준다. 이름은 당근 웹 검색창과 같이 정확히
    같은 곳만 찾는다.

    예: jibsa daangn search listings 역삼동 -t 원룸 --trade 월세 --deposit-max 1000 --rent-max 70 --condition 반려동물가능
    예: jibsa daangn search listings --station 역삼역 -t 원룸 --trade 월세 --condition 반려동물가능
    예: jibsa daangn search listings --university '연세대학교 신촌캠퍼스' -t 원룸 --trade 월세 --limit 10 --details
    예: jibsa daangn search listings --address '테헤란로 152' -t 오피스텔 --trade 월세
    예: jibsa daangn search listings 노형동 --trade 연세 --yearly-rent-max 1000

    결과에 next 가 있으면 같은 지역·조건에 --next <결과의 next 값> 을 붙여 이어 받는다. 이어 받을 때는 지역·역·대학을 다시 찾지 않는다.
    """
    position = decode_next(next_)
    require_finite('--parking-min', parking_min)
    validate_ranges(
        ('deposit', deposit_min, deposit_max), ('rent', rent_min, rent_max),
        ('yearly-rent', yearly_rent_min, yearly_rent_max),
        ('price', price_min, price_max), ('area', area_min, area_max),
        ('household', household_min, household_max),
    )
    complex_conditions = (household_min, household_max, parking_min)
    if complex_id is not None:
        if any(value is not None for value in (region, station, university, address, lat, lng, zoom, *complex_conditions)):
            raise typer.BadParameter(
                '--complex는 지역·역·대학·주소·좌표·줌·세대수·주차대수 조건과 함께 사용할 수 없습니다', param_hint='--complex',
            )
    else:
        require_one_target(region, station, university, lat, lng, 'region', address=address)
    if zoom is not None and (station is not None or university is not None):
        raise typer.BadParameter(
            '--zoom 은 구 이름·--lat/--lng·--address 로 지도 화면 범위를 찾을 때만 씁니다. 역·대학 주변 목록은 당근이 범위를 정합니다',
            param_hint='--zoom',
        )
    if (station is not None or university is not None) and any(value is not None for value in complex_conditions):
        # 역 주변 매물 목록은 단지 세대수·주차대수 조건을 받지 않는다 (2026-10-31 실측: 강남역 아파트 전세 5억 이하에
        # --household-min 500·--parking-min 1.5 를 줘도 안 줘도 같은 4건이고 도시형·17세대 단지가 섞였다). 웹은 이 조건을 보내고
        # 서버가 무시해 결과가 조용히 틀리므로 막는다. 예전에는 반경 검색으로 바꿔 찾았다 (#215 에서 뺌)
        raise typer.BadParameter(
            '역·대학 주변 목록은 단지 세대수·주차대수 조건을 받지 않습니다. 이 조건은 동 이름으로 찾으세요',
            param_hint='--household-min / --household-max / --parking-min',
        )

    def emit_listings(result: ListingsResult, notes: list[str], resume: dict[str, Any] | None) -> None:
        # 서비스가 준 다음 위치에 검색 방식·찾은 위치를 더해 이어 받기 표를 만든다 (단지 매물은 이어 받지 않는다)
        next_position = getattr(result, 'next_position', None)
        next_token = encode_next({**resume, **next_position}) if resume is not None and next_position else None
        # 상세·관리비 안내는 결과 안내 뒤에 나가야 해 결과의 notes 끝에 넣는다 (emit 이 결과 notes 를 넘긴 notes 뒤에 붙인다)
        if details and result.items is not None:
            # 결과마다 매물 모델이 달라(동·지도·역·대학·단지) 공통 Listing 으로 넘긴다. 하위 모델은 그대로 남는다.
            # 단지 매물은 당근이 목록을 주지 않으면 items 가 null(모름)이라 [] 로 바꿔 내보내지 않고 그대로 둔다
            found: list[Listing] = list(result.items)
            listings, detail_notes = attach_details(client, found)
            result = result.model_copy(
                update={'items': listings, 'returned': len(listings), 'notes': [*result.notes, *detail_notes]},
            )
        # 상세를 붙인 뒤에도 관리비가 null 인 매물이 있을 수 있다 (상세를 못 받았거나 앞 `DETAILS_MAX` 건 밖이거나 상세에도 없는 매물)
        if with_manage_cost and any(listing.manage_cost_manwon is None for listing in result.items or []):
            note_text = (
                manage_cost_filtered_note('상세를 붙이지 못한 매물(위 [실패]·[참고] 안내)이면 jibsa daangn listing <id> 로 봅니다', details=True)
                if details else manage_cost_filtered_note('--details 로 채웁니다 (매물당 요청 1회)')
            )
            result = result.model_copy(update={'notes': [*result.notes, note_text]})
        emit(result, pretty, notes=notes, next_token=next_token, fields=fields)

    def emit_map(
        center_lat: float,
        center_lng: float,
        map_zoom: int,
        place_notes: list[str],
        *,
        by: str,
        region: DaangnRegion | None = None,
        after: str | None = None,
        total: int | None = None,
        found_address: DaangnAddress | None = None,
        sidos: list[list[str]] | None = None,
    ) -> None:
        # `by` 는 지도 범위 쿼리가 거절됐을 때 에러 문구에 쓸 입력의 종류다 ('좌표'·'구 이름'·'주소')
        try:
            map_result = search_map_area(
                client, center_lat, center_lng, zoom=map_zoom, conditions=conditions, limit=limit, region=region,
                after=after, total=total, address=found_address, sidos=sidos,
            )
        except FeedQueryRejectedError:
            raise map_query_rejected_error('search listings', by=by) from None
        scope = [] if after is not None else [note(
            '범위',
            f'당근 웹 지도 화면(데스크톱, 줌 {map_zoom}, 가로 {map_result.width_km:g}km × 세로 {map_result.height_km:g}km) 안 '
            '매물을 웹 목록처럼 최근 순으로 줍니다. distance_km 는 화면 가운데까지의 거리라 순서와 상관없습니다. '
            '범위를 바꾸려면 --zoom 을 주세요 (1 작으면 가로·세로 2배)',
        )]
        emit_listings(
            map_result, common_notes + place_notes + scope,
            {
                'm': 'map', 'lat': center_lat, 'lng': center_lng, 'zoom': map_zoom,
                **({'address': found_address.model_dump()} if found_address else {}),
            },
        )

    def resume_search(position: dict[str, Any]) -> None:
        # 앞 결과가 찾은 위치(지도 범위·역·대학·동)로 바로 이어 받는다. 위치를 찾는 요청과 그 안내는 첫 결과에만 있다
        mode = position['m']
        # 앞 결과가 찾은 동·시·도는 다시 찾지 않는다 (요청을 아낀다). 동을 못 찾았으면(None) 서비스가 다시 찾아 본다
        found_region = DaangnRegion.model_validate(position['region']) if position.get('region') else None
        sidos = position.get('sidos')
        if mode == 'map':
            # 이어 받는 쪽은 처음 준 입력이 구 이름인지 좌표인지 알 수 없다 (이어 받기 표에 주소만 남는다)
            emit_map(
                float(position['lat']), float(position['lng']), int(position['zoom']), [],
                by='주소' if position.get('address') else '지도 범위', region=found_region,
                after=str(position['after']), total=position.get('total'),
                found_address=DaangnAddress.model_validate(position['address']) if position.get('address') else None,
                sidos=sidos,
            )
        elif mode == 'station':
            found_station = DaangnStation.model_validate(position['station'])
            station_result = search_station(
                client, found_station, conditions=conditions, limit=limit, after=str(position['after']), region=found_region,
                sidos=sidos,
            )
            emit_listings(station_result, common_notes, _station_resume(found_station))
        elif mode == 'university':
            found_university = DaangnUniversity.model_validate(position['university'])
            university_result = search_university(
                client, found_university, conditions=conditions, limit=limit, after=str(position['after']),
                region=found_region, sidos=sidos,
            )
            emit_listings(university_result, common_notes, _university_resume(found_university))
        else:
            area = DaangnArea.model_validate(position['area'])
            dong_result = search_dong(
                client, area, conditions=conditions, limit=limit, after=str(position['after']), total=position.get('total'),
                received=int(position.get('received') or 0),
            )
            emit_listings(dong_result, common_notes, {'m': 'dong', 'area': area.model_dump()})

    with handle_errors(SOURCE), DaangnClient() as client:
        conditions, common_notes = listing_conditions(
            property_type=property_type, trade=trade,
            deposit_min=deposit_min, deposit_max=deposit_max, rent_min=rent_min, rent_max=rent_max,
            price_min=price_min, price_max=price_max, with_manage_cost=with_manage_cost,
            area_min=area_min, area_max=area_max, floor=floor, room_count=room_count,
            structure=structure, approval=approval, deal=deal, option=option, move_in_now=move_in_now,
            yearly_rent_min=yearly_rent_min, yearly_rent_max=yearly_rent_max,
            household_min=household_min, household_max=household_max, parking_min=parking_min,
        )
        if position is not None:
            resume_search(position)
            return
        if complex_id is not None:
            # 단지 하나의 현재 매물 (당근 단지 화면 순이라 거리가 없다)
            complex_result = list_complex_listings(client, complex_id, conditions=conditions, limit=limit)
            emit_listings(complex_result, common_notes, None)
            return
        if lat is not None and lng is not None:
            emit_map(lat, lng, zoom or POINT_ZOOM, [], by='좌표')
            return
        if address is not None:
            # 웹 검색창 주소 모드처럼 후보 하나의 좌표를 받아 그 자리의 지도 화면 범위 목록이다 (좌표 검색과 같은 줌)
            found_address = find_address(client, address)
            emit_map(found_address.lat, found_address.lng, zoom or POINT_ZOOM, [note(
                '범위',
                f'{found_address.label} 의 좌표를 가운데에 둔 지도 화면 범위입니다',
            )], by='주소', found_address=found_address)
            return
        if station is not None:
            found_station = station_named(client, station)
            station_result = search_station(client, found_station, conditions=conditions, limit=limit)
            emit_listings(station_result, common_notes + [note(
                '범위',
                f'{found_station.name} 주변 매물을 당근 웹 역 화면의 목록 순서로 줍니다 (walk_minutes 는 역까지 도보 분)',
            )] + same_station_notes(found_station), _station_resume(found_station))
            return
        if university is not None:
            found_university = find_university(client, university)
            university_result = search_university(client, found_university, conditions=conditions, limit=limit)
            emit_listings(university_result, common_notes + [note(
                '범위',
                f'{found_university.name} 주변 매물을 당근 웹 대학 페이지의 목록 순서로 줍니다 (범위는 당근이 정한다. '
                'distance_km 는 대학까지의 직선거리)',
            )] + same_university_notes(found_university), _university_resume(found_university))
            return
        # require_one_target 이 나머지는 지역 이름을 요구했다
        assert region is not None
        # 역 이름은 `--station` 이 읽는 꼴로 준다 ('서울 강남역' 은 '서울' 을 노선으로 읽어 못 찾는다, `station_argument`)
        with complex_name_hint(client, region, station_hint=f"역 주변 매물은 --station '{station_argument(region)}' 으로 찾습니다"):
            area = resolve_area(client, region, other_inputs=OTHER_PLACE_INPUTS)
        if area.level == '동':
            # 동인지 구인지는 이름을 찾아야 알아(--zoom 은 구 이름에 쓴다) 지역을 찾은 뒤에 막는다. 이름 모양('…동')으로 짐작하지
            # 않는다 (2026-11-12 리뷰 오탐: 요청 전에 막으라고 했다)
            if zoom is not None:
                raise typer.BadParameter(
                    '--zoom 은 구 이름·--lat/--lng·--address 로 지도 화면 범위를 찾을 때만 씁니다. 동은 그 동 매물 목록이라 범위가 없습니다',
                    param_hint='--zoom',
                )
            result = search_dong(client, area, conditions=conditions, limit=limit)
            emit_listings(result, common_notes, {'m': 'dong', 'area': area.model_dump()})
            return
        district = DaangnRegion(sido=area.name1, sigungu=area.name2, region_id=area.region_id)
        emit_map(area.lat, area.lng, zoom or area.zoom, [note(
            '범위',
            f'{area.full_name}{particle(area.full_name, "은/는")} 구라 웹 지도의 구 화면처럼 구 중심의 지도 범위로 찾았습니다. '
            '범위가 사각형이라 이웃 구 매물도 섞이고 구 전체가 다 들어가지 않을 수 있습니다. 동 하나는 동 이름으로 찾으세요',
        )], by='구 이름', region=district)
