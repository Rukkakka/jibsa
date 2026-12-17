"""직방 `jibsa zigbang search listings stay` 명령: 단기임대 매물."""

import typer

from jibsa.cli.common.options import (
    FieldsOption,
    PrettyOption,
    check_choice,
    require_finite,
    split_csv,
    validate_ranges,
)
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE
from jibsa.cli.zigbang.search.listings.common import (
    LatOption,
    LimitOption,
    LngOption,
    QueryArgument,
    listings_app,
    require_center,
    resolve_search_center,
    scope,
)
from jibsa.core.errors import RegionNotFoundError
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.core.korean import is_ri_code, particle, quoted
from jibsa.core.notes import UPDATE_MAYBE_NEEDED, note
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.api.models.request.stay.search import (
    ZigbangGuestItemsFiltersRequestParameterModel,
)
from jibsa.providers.zigbang.service.region import (
    MAX_RADIUS_KM,
    FoundItems,
    boundary_expected,
    boundary_missing_note,
    city_gu_search_items,
    divided_region_error,
    dong_boundary,
    lacks_dong_code,
    region_scope_items,
    resolve_region_scope,
    search_items,
    wide_area_note,
    wide_boundary_note,
)
from jibsa.providers.zigbang.service.stay.constants import (
    STAY_BUILDING_TYPE_BY_LABEL,
    STAY_DISCOUNT_TYPE_BY_LABEL,
    STAY_FLOOR_TYPE_BY_LABEL,
    STAY_GEOHASH_PRECISION,
    STAY_OPTION_BY_LABEL,
    STAY_WEEKLY_PRICE_NOTE,
)
from jibsa.providers.zigbang.service.stay.models.search import ZigbangStayConditions
from jibsa.providers.zigbang.service.stay.search import (
    check_stay_sort,
    search_stay_listings,
    stay_distance_sort_error,
)

from typing import Annotated


STAY_STRUCTURES: tuple[str, ...] = ('복층', '단층')


@listings_app.command('stay')
def stay_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    weekly_rent_min: Annotated[int | None, typer.Option(min=0, help='주당 요금 하한 (만원)')] = None,
    weekly_rent_max: Annotated[int | None, typer.Option(min=0, help='주당 요금 상한 (만원)')] = None,
    rooms: Annotated[int | None, typer.Option('--room', min=1, max=4, help='방 수. 1~3 은 정확히 그 수, 4 는 4개 이상')] = None,
    building: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"방 종류: {', '.join(STAY_BUILDING_TYPE_BY_LABEL)}. 반복하거나 쉼표로 구분 (OR)")
    ] = None,
    area_min: Annotated[float | None, typer.Option(min=0, help='전용면적 하한 (㎡)')] = None,
    area_max: Annotated[float | None, typer.Option(min=0, help='전용면적 상한 (㎡)')] = None,
    discount: Annotated[
        list[str] | None,
        typer.Option('--discount', help=f"할인: {', '.join(STAY_DISCOUNT_TYPE_BY_LABEL)}. 반복하거나 쉼표로 구분 (OR)")
    ] = None,
    pet: Annotated[bool, typer.Option('--pet', help='반려동물 허용 매물만')] = False,
    structure: Annotated[str | None, typer.Option('--structure', help='구조: 복층, 단층')] = None,
    option: Annotated[
        list[str] | None,
        typer.Option('--option', help=f"옵션: {', '.join(STAY_OPTION_BY_LABEL)}. 반복하거나 쉼표로 구분 (AND)")
    ] = None,
    parking: Annotated[bool, typer.Option('--parking', help='주차 가능 매물만')] = False,
    elevator: Annotated[bool, typer.Option('--elevator', help='엘리베이터 있는 매물만')] = False,
    floor: Annotated[
        list[str] | None,
        typer.Option('--floor', help=f"층: {', '.join(STAY_FLOOR_TYPE_BY_LABEL)}. 반복하거나 쉼표로 구분 (OR)")
    ] = None,
    check_in: Annotated[str | None, typer.Option(help='입주 희망일 (YYYY-MM-DD). --check-out 과 함께')] = None,
    check_out: Annotated[str | None, typer.Option(help='마지막으로 머무는 날 (YYYY-MM-DD). 직방은 이 날까지 이용일로 센다 (4주 = 11-01~11-28). --check-in 과 함께')] = None,
    flexibility: Annotated[int | None, typer.Option(min=0, max=30, help='일정을 앞뒤로 며칠까지 유연하게 볼지 (--check-in 과 함께)')] = None,
    radius: Annotated[
        float | None,
        typer.Option(min=0.1, max=MAX_RADIUS_KM, help='검색 반경 (km). 주면 이름 검색도 그 중심에서 반경 안의 지도 매물을 찾는다. 안 주면 역·학교·동·구 이름은 직방 단기임대 검색 결과 그대로, 좌표는 1km'),
    ] = None,
    # 다른 명령의 --sort 와 달리 값이 영어지만 바꾸지 않는다 (바꾸면 호환 깨짐). 2026-10-31 에이전트 검증에서 이 명령을 쓴
    # 2명 모두 --help 대로 --sort price 를 줬고, 한국어 값을 주면 에러 hint 가 값들을 알린다
    sort: Annotated[
        str,
        typer.Option(
            '--sort',
            help=(
                'recommended 직방 추천순 (기본), price 주당 임대료+관리비 낮은 순, newest 최근 등록순, '
                'distance 역에서 가까운 순 (--radius 없는 역 이름 검색에서만)'
            ),
        ),
    ] = 'recommended',
    limit: LimitOption = 15,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """직방 단기임대(주 단위 계약) 매물을 직방 추천순(기본)·가격·최근 등록 순으로 조회한다. 금액은 주당 만원.

    원룸·빌라의 '단기임대' 거래(search room --trade 단기임대)와 다른 별도 서비스다.
    역·학교·동·구 이름은 직방 단기임대 검색 결과를 직방 순서 그대로 준다 (역은 역에서 1km 안, 동·구는 이웃 동 매물이 섞일 수
    있다). --radius 나 --lat/--lng 를 주면 그 중심에서 반경 안의 지도 매물을 준다. 가까운 매물은 distance_km 로 고른다.
    상세는 결과의 id(stay-123) 로 jibsa zigbang listing <id>. 금액은 주당 임대료+관리비이고, 기간 전체 비용은 직방이 로그인한
    사용자에게만 계산해 줘서 주지 않는다.

    예: jibsa zigbang search listings stay 강남역 --weekly-rent-max 50 --type 오피스텔 --option 세탁기,와이파이
        jibsa zigbang search listings stay 역삼동 --check-in 2026-11-01 --check-out 2026-11-28 --room 1 --sort price
    """
    require_center(query, lat, lng)
    require_finite('--radius', radius)
    validate_ranges(
        ('weekly-rent', weekly_rent_min, weekly_rent_max),
        ('area', area_min, area_max),
    )
    with handle_errors(SOURCE):
        ZigbangGuestItemsFiltersRequestParameterModel(
            check_in_date=check_in, check_out_date=check_out, flexibility=flexibility,
        )
        stay_sort = check_stay_sort(sort)
        if stay_sort == 'distance' and (radius is not None or lat is not None):
            # 좌표·반경은 찾은 곳과 상관없이 늘 막히는 조합이라 지역 검색 요청 전에 막는다. 이름은 역인지 알아야 해 서비스가 막는다
            raise stay_distance_sort_error()
    if structure is not None:
        structure = check_choice(structure, STAY_STRUCTURES, '--structure')
    buildings = split_csv(building, tuple(STAY_BUILDING_TYPE_BY_LABEL), '--type')
    discounts = split_csv(discount, tuple(STAY_DISCOUNT_TYPE_BY_LABEL), '--discount')
    options = split_csv(option, tuple(STAY_OPTION_BY_LABEL), '--option')
    floors = split_csv(floor, tuple(STAY_FLOOR_TYPE_BY_LABEL), '--floor')
    with handle_errors(SOURCE), ZigbangClient() as client:
        radius_km = radius or DEFAULT_RADIUS_KM
        split_note: str | None = None
        found: FoundItems | None = None
        # 이름으로 찾고 --radius 를 주지 않았으면 직방 단기임대 검색(역·학교·동·구)의 결과를 그대로 받는다
        by_name = lat is None and radius is None
        whole_address = False
        if lat is not None and lng is not None:
            region, notes = resolve_search_center(client, query, lat, lng, radius_km)
        else:
            found = search_items(client, query or '')
            items, dropped = found
            if by_name:
                # 어느 동·구인지 묻는 것은 좌표를 쓰지 않는다. 지역으로 바꾸기 전의 검색 결과로 먼저 판단해, 좌표 없는 동이 섞여도
                # 묻는 에러가 좌표 에러(UPSTREAM_ERROR)로 바뀌지 않게 한다
                best, split_items = region_scope_items(query or '', items, dropped=dropped)
                whole_address = best.type == 'address' and bool(best.source and best.source.local1)
                if whole_address and (divided := split_items or city_gu_search_items(query or '', items)):
                    # '○가' 로 나뉜 동(성수동 → 성수동1가·2가)과 구가 있는 시(성남시)는 직방 검색창이 동·구를 따로 준다. 지역 검색
                    # 여럿을 합친 순서·수는 웹에 없어 합치지 않고 어느 곳인지 묻는다 (2026-11-15 실측: 성수동2가 검색에 성수동1가
                    # 매물도 온다)
                    raise divided_region_error(query or '', divided)
            region, split_note, _ = resolve_region_scope(client, query or '', found=found)
            notes = []
        # --radius 로 찾으면 반경 안의 '○가' 동 매물이 이미 결과에 들어 있어 '빠졌다' 는 안내는 맞지 않다
        if split_note and radius is None:
            notes.append(split_note)
        if whole_address and is_ri_code(region.legal_division_code) and region.local3:
            # 직방 지역 결과에는 리가 없고 local3 이 그 위 읍·면이라 검색 API 가 읍·면 전체를 준다 (2026-10-11 실측: 양근리 →
            # 양평읍 창대리 매물)
            notes.append(note(
                '범위',
                f"{quoted(region.name, '은/는')} 리 단위라 직방 단기임대 지역 검색이 상위 {region.local3} 기준으로 찾았습니다. "
                '리 주변만 보려면 --radius 를 주세요',
            ))
        boundary = dong_boundary(client, region) if by_name and not whole_address else None
        if by_name and not whole_address and boundary is None and boundary_expected(region):
            # 동인데 직방이 경계나 법정동 코드를 주지 않았다 (코드가 없으면 경계를 묻지도 못한다). 말없이 반경으로 바꾸지 않고 알린다
            notes.append(boundary_missing_note(region, radius_km, missing='법정동 코드를' if lacks_dong_code(region) else '경계를'))
        if boundary is not None and (wide_note := wide_boundary_note(region, boundary, STAY_GEOHASH_PRECISION, radius_km)):
            notes.append(wide_note)
            boundary = None
        if not whole_address and boundary is None and (wide_note := wide_area_note(query or '', region, radius_km)):
            notes.append(wide_note)
        conditions = ZigbangStayConditions(
            weekly_price_min=weekly_rent_min,
            weekly_price_max=weekly_rent_max,
            room_count=rooms,
            building_types=buildings,
            area_min_m2=area_min,
            area_max_m2=area_max,
            discounts=discounts,
            pet_allowed=pet,
            duplex=None if structure is None else structure == '복층',
            options=options,
            parking=parking,
            elevator=elevator,
            floors=floors,
            check_in=check_in,
            check_out=check_out,
            flexibility=flexibility,
        )
        try:
            result = search_stay_listings(
                client,
                region,
                conditions=conditions,
                sort=stay_sort,
                radius_km=radius_km,
                limit=limit,
                use_search_api=by_name,
                whole_address=whole_address,
                boundary=boundary,
            )
        except RegionNotFoundError as exc:
            if not whole_address:
                raise
            # 단기임대 지역 검색이 동을 찾지 못하면(2026-10 의 세종의 동, _search_stay_by_search_api) room·store 처럼 동 경계(넓거나
            # 없으면 반경) 안 지도 칸으로 다시 찾는다
            missing = exc.query
            region, notes, boundary, radius_km = scope(client, query, lat, lng, radius, STAY_GEOHASH_PRECISION, found=found)
            # 대체 경로로 찾았으니 [실패] 다 (docs/common.md 의 태그 정의). 지금은 매물이 없는 곳까지
            # 지역 검색이 찾아 이 경로를 타면 직방이 바뀐 것이라 업데이트 문구를 붙인다. 매일 API 감시는 업데이트 문구 없는 [실패]
            # 를 잠깐 실패한 덤 조회로 보아, 대체 경로도 0건이면 고장 대신 확인 못 함으로 넘겼다 (2026-11-10 리뷰·실측: 세종
            # 반곡동·나성동, 매물 0건인 인제군 서화면·울릉군 울릉읍, 양근리·애월읍 모두 지역 검색이 찾았다)
            notes.insert(0, note(
                '실패',
                f"직방 단기임대 지역 검색이 {missing}{particle(missing, '을/를')} 찾지 못해 지역 전체 대신 지도로 찾았습니다. "
                f'직방 지역 검색이 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}',
            ))
            result = search_stay_listings(
                client, region, conditions=conditions, sort=stay_sort, radius_km=radius_km, limit=limit, boundary=boundary,
            )
        if check_in is not None and result.items:
            notes.append(STAY_WEEKLY_PRICE_NOTE)
        emit(result, pretty, notes=notes, fields=fields)
