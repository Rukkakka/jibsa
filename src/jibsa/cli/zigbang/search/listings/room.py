"""직방 `jibsa zigbang search listings room` 명령: 원룸·오피스텔·빌라 매물."""

import typer

from jibsa.cli.common.options import (
    DepositMaxOption,
    DepositMinOption,
    FieldsOption,
    HintedBadParameter,
    PrettyOption,
    PriceMaxOption,
    PriceMinOption,
    RentMaxOption,
    RentMinOption,
    infer_trade_types,
    require_finite,
    split_csv,
)
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.common.paging import NextOption, decode_next, encode_next
from jibsa.cli.zigbang.common import SOURCE
from jibsa.cli.zigbang.hints import ROOM_HINTS
from jibsa.cli.zigbang.search.listings.common import (
    AreaMinOption,
    LatOption,
    LngOption,
    QueryArgument,
    ScopeRadiusOption,
    listings_app,
    require_center,
    room_conditions,
    scope,
)
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.common.constants import (
    CONDITIONS,
    FLOOR_FILTERS,
    MAX_LIST_LIMIT,
    OPTION_FILTERS,
    ROOM_TYPES,
    TRADE_TYPES,
)
from jibsa.providers.zigbang.service.room.constants import (
    DETAILS_MAX,
    GEOHASH_PRECISION,
    PROPERTY_TYPES,
)
from jibsa.providers.zigbang.service.room.search import (
    attach_building_use,
    search_listings,
    skipped_error,
    skipped_types,
    unsearchable_note,
    unsearchable_types,
)

from typing import Annotated


STAY_SERVICE_NOTE: str = (
    '단기임대는 중개사가 올린 원룸·오피스텔·빌라 단기 계약 매물입니다. 직방이 따로 운영하는 주 단위 '
    '단기임대 서비스는 매물이 달라 jibsa zigbang search listings stay 로 찾습니다'
)


AreaMaxOption = Annotated[float | None, typer.Option(min=0, help='면적 상한 (㎡)')]


AreaPyeongMinOption = Annotated[float | None, typer.Option(min=0, help='면적 하한 (평). ㎡ 조건과 함께 주면 둘 다 만족')]


AreaPyeongMaxOption = Annotated[float | None, typer.Option(min=0, help='면적 상한 (평)')]


@listings_app.command('room')
def search_room_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    property_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"매물 유형: {', '.join(PROPERTY_TYPES)}. 반복하거나 쉼표로 구분. 기본 전체. 원룸은 방 하나짜리라 원룸형 오피스텔도 나온다 (방 1개짜리 아파트는 search listings apt 로)")
    ] = None,
    trade: Annotated[
        list[str] | None,
        typer.Option('--trade', help='거래 유형: 전세, 월세, 매매, 단기임대. 반복하거나 쉼표로 구분. 기본 전체 (월세에는 단기임대가 빠진다)')
    ] = None,
    room: Annotated[
        list[str] | None,
        typer.Option(
            '--room',
            help=f"방 구조: {', '.join(ROOM_TYPES)}. 반복하거나 쉼표로 구분 (OR). 원룸 카테고리=원룸형 3종(빌라 건물 원룸 포함), 빌라=투룸 이상, 오피스텔=원룸형·투룸·쓰리룸 이상"
        )
    ] = None,
    radius: ScopeRadiusOption = None,
    limit: Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help='직방 목록 순으로 확인할 매물 수 (제외 전). 종류가 여럿이면 종류별로 고르게 나눈다')] = 15,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    manage_cost_min: Annotated[int | None, typer.Option(min=0, help='월 관리비 하한 (만원)')] = None,
    manage_cost_max: Annotated[int | None, typer.Option(min=0, help='월 관리비 상한 (만원)')] = None,
    no_manage_cost: Annotated[bool, typer.Option('--no-manage-cost', help='관리비 없는 매물만 (관리비 범위와 함께 못 씀)')] = False,
    area_min: AreaMinOption = None,
    area_max: AreaMaxOption = None,
    area_pyeong_min: AreaPyeongMinOption = None,
    area_pyeong_max: AreaPyeongMaxOption = None,
    floor: Annotated[
        list[str] | None,
        typer.Option('--floor', help=f"층: {', '.join(FLOOR_FILTERS)}. 반복하거나 쉼표로 구분 (OR). 지상은 반지하·옥탑방 제외")
    ] = None,
    bathroom: Annotated[int | None, typer.Option(min=1, max=3, help='욕실 수. 1·2 는 정확히 그 수, 3 은 3개 이상')] = None,
    option: Annotated[
        list[str] | None,
        typer.Option('--option', help=f"옵션: {', '.join(OPTION_FILTERS)}. 반복하거나 쉼표로 구분 (AND, 모두 갖춘 매물)")
    ] = None,
    condition: Annotated[
        list[str] | None,
        typer.Option('--condition', help=f"기타 조건: {', '.join(CONDITIONS)}. 반복하거나 쉼표로 구분 (AND)")
    ] = None,
    details: Annotated[
        bool,
        typer.Option(
            '--details',
            help=(
                f'매물마다 상세를 1회씩 더 받아 건물 용도(residence_type, 근린생활시설·고시원 등)와 사용승인일(approved_date)을 붙인다. '
                f'요청이 매물 수만큼 늘어난다 (앞 {DETAILS_MAX}건). 직방에는 연식 조건이 없어 연식은 이것으로 본다'
            ),
        ),
    ] = False,
    next_: NextOption = None,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """원룸·오피스텔·빌라를 직방 목록 순서(안심추천 → 안심일반 → 일반)로 조회한다. 모든 조건은 직방 서버에서 거른다.

    거리순이 아니다. 매물마다 검색 중심에서의 거리(distance_km)가 있으니 가까운 매물은 그 값으로 고른다.
    종류를 여럿 찾으면(기본은 원룸·오피스텔·빌라 모두) --limit 을 종류별로 고르게 나눠 종류별 묶음으로 준다.
    동 이름을 주고 --radius 를 주지 않으면 반경 대신 그 동 경계 안의 매물을 준다.
    역 이름은 직방 역 주변 목록(반경은 --radius), 학교·구·시 이름과 --lat/--lng 는 반경 검색이다. 반경 밖 매물은 나오지 않는다.

    예: jibsa zigbang search listings room 역삼동 -t 원룸 --trade 월세 --deposit-max 1000 --rent-max 70
        jibsa zigbang search listings room 역삼동 -t 빌라,오피스텔 --room 투룸 --trade 전세 --condition 전세대출,엘리베이터
        jibsa zigbang search listings room 신림역 --floor 지상 --option 에어컨,세탁기 --manage-cost-max 10
        jibsa zigbang search listings room 성수동 -t 원룸 --trade 월세 --limit 10 --details
        jibsa zigbang search listings room 성수동 -t 원룸 --trade 월세 --limit 10 --next <앞 결과의 next>
    """
    require_center(query, lat, lng)
    require_finite('--radius', radius)
    position = decode_next(next_)
    with handle_errors(SOURCE):
        conditions = room_conditions(
            deposit_min=deposit_min,
            deposit_max=deposit_max,
            rent_min=rent_min,
            rent_max=rent_max,
            price_min=price_min,
            price_max=price_max,
            room=room,
            manage_cost_min=manage_cost_min,
            manage_cost_max=manage_cost_max,
            no_manage_cost=no_manage_cost,
            area_min=area_min,
            area_max=area_max,
            area_pyeong_min=area_pyeong_min,
            area_pyeong_max=area_pyeong_max,
            floor=floor,
            bathroom=bathroom,
            option=option,
            condition=condition,
            hints=ROOM_HINTS,
        )
    property_types = split_csv(property_type, PROPERTY_TYPES, '--type', ROOM_HINTS)
    trade_types, trade_notes = infer_trade_types(
        split_csv(trade, TRADE_TYPES, '--trade'),
        rent=rent_min is not None or rent_max is not None,
        price=price_min is not None or price_max is not None,
        deposit=deposit_min is not None or deposit_max is not None,
    )
    conditions = conditions.model_copy(update={'trade_types': trade_types})
    # 고른 종류(기본은 셋)가 모두 조회할 수 없는 조합이면 요청 전에 막는다. 일부만이면 요청하고 안내한다 (`search_listings`)
    chosen_types = property_types or list(PROPERTY_TYPES)
    unsearchable = skipped_types(chosen_types, trade_types, conditions.room_types)
    if len(unsearchable) == len(chosen_types):
        message, hint = skipped_error(unsearchable, trade_types, conditions.room_types)
        # 리뷰 오탐 (2026-12-16): param 이 --trade·--room 이 원인이어도 --type 인 것은 고른 종류 전부를 못 쓰는 조합이라서다. 원인 옵션은 message 가, 고치는 법은 hint 가 말한다 (skipped_error)
        raise HintedBadParameter(message, '--type', hint)
    # -t 를 주지 않았으면 기본 세 종류 중 빠지는 종류(원룸 매매)도 알린다
    no_trade_types = unsearchable_types(chosen_types, trade_types)
    if no_trade_types:
        trade_notes.append(unsearchable_note(no_trade_types))
    if '단기임대' in trade_types:
        trade_notes.append(STAY_SERVICE_NOTE)

    with handle_errors(SOURCE), ZigbangClient() as client:
        region, notes, boundary, radius_km = scope(client, query, lat, lng, radius, GEOHASH_PRECISION)
        result = search_listings(
            client,
            region,
            conditions=conditions,
            property_types=property_types,
            radius_km=radius_km,
            limit=limit,
            boundary=boundary,
            subway_id=region.subway_id,
            start=position,
        )
        if details:
            result = attach_building_use(client, result)
        emit(result, pretty, notes=trade_notes + notes, next_token=encode_next(result.next_position), fields=fields)
