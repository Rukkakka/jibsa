"""네이버 `jibsa naver search listings` 명령: 지역·단지·재개발 구역 매물 목록."""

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
    check_choice,
    infer_trade_types,
    require_finite,
    split_csv,
    split_ints,
    validate_ranges,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.common.paging import (
    NextOption,
    decode_next,
    encode_next,
)
from jibsa.cli.naver.common import (
    SOURCE,
    TRADE_TYPES,
    is_area_number,
    lookup_complex_number,
    redevelopment_number,
    require_location,
    split_dongs,
)
from jibsa.cli.naver.hints import LISTING_HINTS
from jibsa.cli.naver.search.common import area_location, search_app
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.common.constants import (
    ENTRANCE_CODE_BY_NAME,
    MAX_LIST_LIMIT,
    ONE_ROOM_SHAPE_CODE_BY_NAME,
    SEARCH_CODES_BY_PROPERTY,
    SORT_TYPE_BY_NAME,
)
from jibsa.providers.naver.service.common.models import NaverTradeConditions
from jibsa.providers.naver.service.listing.complex import list_complex_articles
from jibsa.providers.naver.service.redevelopment.listings import (
    list_redevelopment_articles,
)
from jibsa.providers.naver.service.region.models.search import NaverRegion
from jibsa.providers.naver.service.search.constants import (
    AREA_BASES,
    BATHROOM_CODE_BY_NAME,
    DEFAULT_SEARCH_PROPERTY_TYPES,
    DIRECTION_FILTER_CODE_BY_NAME,
    FACILITY_CODE_BY_NAME,
    FLOOR_CODE_BY_NAME,
    LOAN_CODE_BY_NAME,
    MOVE_IN_CODE_BY_NAME,
    PARKING_CODE_BY_NAME,
    ROOM_COUNT_CODE_BY_NAME,
)
from jibsa.providers.naver.service.search.listings import (
    search_area,
)
from jibsa.providers.naver.service.search.models.listings import NaverListingConditions

from typing import (
    Annotated,
)


PROPERTY_TYPES: tuple[str, ...] = tuple(SEARCH_CODES_BY_PROPERTY)


# search listings 의 단지·재개발 모드가 받는 옵션. 받지 않는 옵션을 준 에러의 힌트에 쓴다 (`_reject_options`)
MODE_ACCEPTED_OPTIONS: dict[str, str] = {
    '--complex': (
        '단지 모드는 거래 유형·평형(--pyeong-id)·동(--building-dong)·가격·정렬·--limit 만 받습니다. 면적으로 고르려면 '
        'naver complex <단지> 결과의 pyeongs[] 에서 area_m2 로 평형 ID(pyeong_id)를 찾아 --pyeong-id 로 주세요'
    ),
    '--redevelopment': '재개발 모드는 거래 유형·가격·정렬·--limit 만 받습니다',
}


def _price_trade_types(
    trade: list[str] | None,
    deposit_min: int | None,
    deposit_max: int | None,
    rent_min: int | None,
    rent_max: int | None,
    price_min: int | None,
    price_max: int | None,
) -> tuple[list[str], list[str]]:
    """--trade 를 확인하고, 거래 유형을 주지 않았으면 가격 조건에 맞는 거래 유형을 추론한다 (`infer_trade_types`)."""
    return infer_trade_types(
        split_csv(trade, TRADE_TYPES, '--trade'),
        rent=rent_min is not None or rent_max is not None,
        price=price_min is not None or price_max is not None,
        deposit=deposit_min is not None or deposit_max is not None,
    )


def _reject_options(mode: str, options: dict[str, object]) -> None:
    """모드(--complex·--redevelopment)가 받지 않는 옵션을 주었으면 한꺼번에 알린다. 값이 None 이면 주지 않은 것이다.

    힌트에 그 모드가 받는 옵션을 적는다. `--help` 만 알리면 단지 매물을 면적(--area-min)으로 거르려던 에이전트가 평형
    번호(--pyeong-id)로 고르는 법을 몰라 다시 틀렸다 (2026-10-24 에이전트 검증: 헬리오시티 84㎡ 매물).
    """
    invalid = [name for name, value in options.items() if value is not None]
    if invalid:
        raise HintedBadParameter(
            f"{mode}와 함께 사용할 수 없습니다: {', '.join(invalid)}",
            mode,
            f"{MODE_ACCEPTED_OPTIONS[mode]}. 'jibsa naver search listings --help' 로 사용법을 확인하세요",
        )


def _trade_conditions(
    trade: list[str] | None,
    deposit_min: int | None,
    deposit_max: int | None,
    rent_min: int | None,
    rent_max: int | None,
    price_min: int | None,
    price_max: int | None,
) -> tuple[NaverTradeConditions, list[str]]:
    """단지·재개발 구역 매물 목록의 거래 유형·가격을 확인하고 조건 묶음과 거래 유형 추론 안내를 준다.

    지역 검색보다 받는 조건이 적다.
    """
    trade_types, trade_notes = _price_trade_types(trade, deposit_min, deposit_max, rent_min, rent_max, price_min, price_max)
    validate_ranges(('deposit', deposit_min, deposit_max), ('rent', rent_min, rent_max), ('price', price_min, price_max))
    with handle_errors(SOURCE):
        conditions = NaverTradeConditions(
            trade_types=trade_types,
            deposit_min=deposit_min,
            deposit_max=deposit_max,
            rent_min=rent_min,
            rent_max=rent_max,
            price_min=price_min,
            price_max=price_max,
        )
    return conditions, trade_notes


def _search_complex_listings(
    complex_: str,
    conditions: NaverTradeConditions,
    trade_notes: list[str],
    *,
    pyeong: list[int] | None,
    dong: list[str] | None,
    sort: str,
    limit: int,
    pretty: bool | None,
    fields: list[str] | None,
) -> None:
    """단지의 매물 목록 (기본 네이버 랭킹 순). 가격 조건은 네이버 서버 필터로 거른다.

    예: jibsa naver search listings --complex 개포자이 --trade 매매 --building-dong 104 --price-max 300000 --sort 가격낮은순
    """
    dong_names = split_dongs(dong)
    with handle_errors(SOURCE), NaverClient() as client:
        complex_number, villa, notes = lookup_complex_number(client, complex_, '--complex')
        result = list_complex_articles(
            client,
            complex_number,
            conditions=conditions,
            pyeong_numbers=pyeong,
            dong_names=dong_names,
            sort=sort,
            villa=villa,
            limit=limit,
        )
        # 이름으로 찾았으면 고른 단지 번호를 함께 줘야 real-price·complex 로 이어 조회할 수 있다
        emit(result, pretty, notes=trade_notes + notes, fields=fields, head={'complex_id': complex_number})


def _search_redevelopment_listings(
    area: str,
    conditions: NaverTradeConditions,
    trade_notes: list[str],
    *,
    sort: str,
    limit: int,
    pretty: bool | None,
    fields: list[str] | None,
) -> None:
    """재개발 구역 하나(번호 또는 이름)의 매물 목록 (기본 네이버 랭킹 순). 가격 조건은 네이버 서버 필터로 거른다."""
    with handle_errors(SOURCE), NaverClient() as client:
        # 이름으로 찾았으면 고른 구역 번호를 함께 줘야 redevelopment 로 이어 조회할 수 있다
        area_number, notes = redevelopment_number(client, area, '--redevelopment')
        # 번호로 받았으면 없는 번호가 0건 성공으로 나오지 않게 구역을 확인하고, 이름으로 찾았으면 이름 해석이 이미 확인했다
        result = list_redevelopment_articles(
            client, area_number, conditions=conditions, sort=sort, limit=limit, verify_area=is_area_number(area),
        )
        emit(result, pretty, notes=trade_notes + notes, fields=fields, head={'redevelopment_id': area_number})


def _listing_conditions(
    *,
    property_type: list[str] | None,
    trade: list[str] | None,
    deposit_min: int | None,
    deposit_max: int | None,
    rent_min: int | None,
    rent_max: int | None,
    price_min: int | None,
    price_max: int | None,
    manage_cost_min: int | None,
    manage_cost_max: int | None,
    room: list[str] | None,
    area_min: float | None,
    area_max: float | None,
    area_basis: str,
    floor: list[str] | None,
    direction: list[str] | None,
    bathroom: list[str] | None,
    facility: list[str] | None,
    one_room_shape: list[str] | None,
    move_in: list[str] | None,
    loan: str | None,
    photo_only: bool,
    household_min: int | None,
    household_max: int | None,
    parking: list[str] | None,
    entrance: list[str] | None,
    building_age_min: int | None,
    building_age_max: int | None,
    subway_minutes: int | None,
    owner_verified: bool,
) -> tuple[NaverListingConditions, list[str]]:
    """지역 매물 검색(search listings) 옵션을 확인해 조건 묶음과 거래 유형 추론 안내로 바꾼다.

    Raises:
        typer.BadParameter: 모르는 라벨이거나 범위가 거꾸로일 때.
    """
    property_types = split_csv(property_type, PROPERTY_TYPES, '--type', LISTING_HINTS)
    trade_types, trade_notes = _price_trade_types(trade, deposit_min, deposit_max, rent_min, rent_max, price_min, price_max)
    room_types = split_csv(room, tuple(ROOM_COUNT_CODE_BY_NAME), '--room', LISTING_HINTS)
    floors = split_csv(floor, tuple(FLOOR_CODE_BY_NAME), '--floor', LISTING_HINTS)
    directions = split_csv(direction, tuple(DIRECTION_FILTER_CODE_BY_NAME), '--direction', LISTING_HINTS)
    bathrooms = split_csv(bathroom, tuple(BATHROOM_CODE_BY_NAME), '--bathroom', LISTING_HINTS)
    facilities = split_csv(facility, tuple(FACILITY_CODE_BY_NAME), '--facility', LISTING_HINTS)
    one_room_shapes = split_csv(one_room_shape, tuple(ONE_ROOM_SHAPE_CODE_BY_NAME), '--structure', LISTING_HINTS)
    move_in_types = split_csv(move_in, tuple(MOVE_IN_CODE_BY_NAME), '--move-in', LISTING_HINTS)
    parking_types = split_csv(parking, tuple(PARKING_CODE_BY_NAME), '--complex-parking', LISTING_HINTS)
    entrances = split_csv(entrance, tuple(ENTRANCE_CODE_BY_NAME), '--entrance')
    area_basis = check_choice(area_basis, AREA_BASES, '--area-basis')
    if loan is not None:
        loan = check_choice(loan, LOAN_CODE_BY_NAME, '--loan')
    validate_ranges(
        ('deposit', deposit_min, deposit_max),
        ('rent', rent_min, rent_max),
        ('price', price_min, price_max),
        ('manage-cost', manage_cost_min, manage_cost_max),
        ('area', area_min, area_max),
        ('household', household_min, household_max),
        ('building-age', building_age_min, building_age_max),
    )
    with handle_errors(SOURCE):
        conditions = NaverListingConditions(
            trade_types=trade_types,
            deposit_min=deposit_min,
            deposit_max=deposit_max,
            rent_min=rent_min,
            rent_max=rent_max,
            price_min=price_min,
            price_max=price_max,
            property_types=property_types,
            room_types=room_types,
            area_min=area_min,
            area_max=area_max,
            area_basis=area_basis,
            floors=floors,
            directions=directions,
            manage_cost_min=manage_cost_min,
            manage_cost_max=manage_cost_max,
            bathrooms=bathrooms,
            facilities=facilities,
            one_room_shapes=one_room_shapes,
            move_in=move_in_types,
            loan=loan,
            photo_only=photo_only,
            household_min=household_min,
            household_max=household_max,
            parking=parking_types,
            entrances=entrances,
            building_age_min=building_age_min,
            building_age_max=building_age_max,
            subway_minutes=subway_minutes,
            owner_verified_only=owner_verified,
        )
    return conditions, trade_notes


@search_app.command('listings')
def search_command(
    query: Annotated[
        str | None,
        typer.Argument(help="주소·동·구·역·단지 이름 (예: '역삼동 719-28', 테헤란로 152, 역삼동, 성동구, 강남역, 개포자이). 동·구·군·구 없는 시·세종 이름이면 그 경계 전체를 찾는다. --lat/--lng 를 주면 생략")
    ] = None,
    complex_: Annotated[str | None, typer.Option('--complex', help='단지 이름 또는 번호. 지역·좌표와 함께 사용할 수 없다')] = None,
    redevelopment: Annotated[
        str | None,
        typer.Option('--redevelopment', help='재개발 구역 번호(search redevelopments 결과의 redevelopment_id) 또는 이름 (예: 성수전략정비구역제3지구). 그 구역 매물을 찾는다. 같은 이름이 여러 구역이면 후보의 구역 번호를 준다. 지역·좌표·--complex 와 함께 사용할 수 없다')
    ] = None,
    pyeong: Annotated[list[str] | None, typer.Option('--pyeong-id', metavar='<int>', help='--complex 전용: 평형 ID (평수 아님). 반복하거나 쉼표로 구분')] = None,
    dong: Annotated[list[str] | None, typer.Option('--building-dong', help='--complex 전용: 동 이름 (104 또는 104동). 반복하거나 쉼표로 구분')] = None,
    lat: Annotated[float | None, typer.Option(help='중심 위도')] = None,
    lng: Annotated[float | None, typer.Option(help='중심 경도')] = None,
    property_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"{', '.join(PROPERTY_TYPES)}. 반복하거나 쉼표로 구분. 기본 주거용 ({'·'.join(DEFAULT_SEARCH_PROPERTY_TYPES)}). 빌라에는 단지형 연립·다세대도 들어간다")
    ] = None,
    trade: Annotated[
        list[str] | None,
        typer.Option('--trade', help='매매, 전세, 월세, 단기임대. 반복하거나 쉼표로 구분. 기본 전체')
    ] = None,
    radius: Annotated[
        float | None,
        typer.Option(min=0.1, max=3.0, help=f'검색 반경 (km, 기본 {DEFAULT_RADIUS_KM:g}). 반경 밖 매물은 뺀다. 동·구·군·구 없는 시·세종 이름으로 찾았을 때 주면 경계 전체 대신 그 중심 반경으로 찾는다')
    ] = None,
    limit: Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help='최대 결과 수')] = 30,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    manage_cost_min: Annotated[int | None, typer.Option(min=0, help='관리비 하한 (만원)')] = None,
    manage_cost_max: Annotated[int | None, typer.Option(min=0, help='관리비 상한 (만원)')] = None,
    room: Annotated[
        list[str] | None,
        typer.Option('--room', help=f"방 수: {', '.join(ROOM_COUNT_CODE_BY_NAME)} (원룸=방 1개, 포룸이상=방 4개 이상). 반복하거나 쉼표로 구분")
    ] = None,
    area_min: Annotated[float | None, typer.Option(min=0, help='면적 하한 (㎡, 1평=3.3㎡). 기준은 --area-basis')] = None,
    area_max: Annotated[float | None, typer.Option(min=0, help='면적 상한 (㎡). 기준은 --area-basis')] = None,
    area_basis: Annotated[
        str,
        typer.Option('--area-basis', help=f"--area-min/max 의 면적 기준: {', '.join(AREA_BASES)}. 결과의 area_m2 는 기준과 무관하게 전용면적")
    ] = '전용',
    floor: Annotated[
        list[str] | None,
        typer.Option('--floor', help=f"층: {', '.join(FLOOR_CODE_BY_NAME)}. 반복하거나 쉼표로 구분 (꼭대기 층은 고층이자 탑층)")
    ] = None,
    direction: Annotated[
        list[str] | None,
        typer.Option('--direction', help=f"방향: {', '.join(DIRECTION_FILTER_CODE_BY_NAME)}. 반복하거나 쉼표로 구분")
    ] = None,
    bathroom: Annotated[
        list[str] | None,
        typer.Option('--bathroom', help=f"욕실 수: {', '.join(BATHROOM_CODE_BY_NAME)}. 반복하거나 쉼표로 구분")
    ] = None,
    facility: Annotated[
        list[str] | None,
        typer.Option('--facility', help=f"시설: {', '.join(FACILITY_CODE_BY_NAME)}. 반복하거나 쉼표로 구분. 여러 개면 모두 갖춘 매물만")
    ] = None,
    one_room_shape: Annotated[
        list[str] | None,
        typer.Option('--structure', help=f"원룸 구조: {', '.join(ONE_ROOM_SHAPE_CODE_BY_NAME)}. 반복하거나 쉼표로 구분. 분리형에는 방이 여럿인 매물도 들어가니 원룸만 보려면 --room 원룸 과 함께. 구조를 입력한 매물만 걸려 아파트·오피스텔·단지형 빌라는 모두, 다른 매물도 일부 빠진다")
    ] = None,
    move_in: Annotated[
        list[str] | None,
        typer.Option('--move-in', help=f"입주 가능일: {', '.join(MOVE_IN_CODE_BY_NAME)}. 반복하거나 쉼표로 구분")
    ] = None,
    loan: Annotated[
        str | None,
        typer.Option('--loan', help=f"융자금: {', '.join(LOAN_CODE_BY_NAME)}. 없음은 중개사가 융자 없음을 명시한 매물만이라 많이 줄어든다")
    ] = None,
    photo_only: Annotated[bool, typer.Option('--photo-only', help='사진 있는 매물만')] = False,
    household_min: Annotated[int | None, typer.Option(min=0, help='단지 세대수 하한. 단지가 없는 빌라 대부분이 빠진다')] = None,
    household_max: Annotated[int | None, typer.Option(min=0, help='단지 세대수 상한. 단지가 없는 빌라 대부분이 빠진다')] = None,
    parking: Annotated[
        list[str] | None,
        typer.Option('--complex-parking', help=f"단지 주차: {', '.join(PARKING_CODE_BY_NAME)}. 반복하거나 쉼표로 구분. 여러 개면 모두 해당. 단지가 없는 빌라 대부분이 빠진다")
    ] = None,
    entrance: Annotated[
        list[str] | None,
        typer.Option('--entrance', help=f"현관 구조: {', '.join(ENTRANCE_CODE_BY_NAME)}. 반복하거나 쉼표로 구분. 현관 구조가 등록된 매물만 걸려 등록되지 않은 매물이 빠진다 (단지가 아닌 빌라도 등록돼 있으면 나온다)")
    ] = None,
    building_age_min: Annotated[int | None, typer.Option(min=0, help='사용승인 후 지난 햇수 하한 (년). 5면 5년 이상')] = None,
    building_age_max: Annotated[int | None, typer.Option(min=0, help='사용승인 후 지난 햇수 상한 (년). 5 면 5년 이내 건물')] = None,
    subway_minutes: Annotated[
        int | None,
        typer.Option('--walk-minutes-max', min=1, max=25, help='역세권: 지하철역까지 걸어서 이 분 안인 매물만 (분)')
    ] = None,
    owner_verified: Annotated[bool, typer.Option(help='집주인 확인 매물만')] = False,
    sort: Annotated[
        str,
        typer.Option(
            '--sort',
            help=f"정렬: {', '.join(SORT_TYPE_BY_NAME)}. 네이버 정렬 그대로 준다 (네이버에는 거리순이 없어 distance_km 순이 아님)",
        )
    ] = '랭킹순',
    next_: NextOption = None,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """매물을 조회한다. 주소·역·단지는 그 지점 반경 안을, 동·구·군·구 없는 시·세종 이름은 그 경계 전체를 네이버 정렬(기본 랭킹순)로 찾는다.

    결과에 boundary(동·구·군·구 없는 시·세종 이름)가 있으면 그 법정동·시·군·구 경계 안 매물이고 전체 수(total)도 정확하다. radius_km 가 있으면
    그 반경 안이다 (zigbang search 와 같다). 같은 이름의 동·주소가 여러 곳이면 REGION_AMBIGUOUS 로 멈추니 시·구를 붙여 다시 검색한다.
    '○가' 로 나뉜 동의 앞 이름(성수동 → 성수동1가·성수동2가)이나 여러 단지에 맞는 단지 이름도 REGION_AMBIGUOUS 로 후보를 알린다.
    결과의 title 에 단지명이 들어 있다.

    조건은 모두 네이버 서버 필터로 거른다. 목록에는 방 수가 없어 room_type 은 null 이다
    (토지·사무실·상가·건물처럼 방 칸이 없는 유형은 키가 없다) (방 수는 listing 의 room_count). 빌라에는 단지로 등록된 연립·다세대도 들어간다.

    address 는 동까지다 (네이버 목록이 번지를 주지 않음). 번지까지 있는 주소는 listing 에서.

    예: jibsa naver search listings 역삼동 -t 오피스텔 --trade 월세 --deposit-max 3000 --rent-max 150
    예: jibsa naver search listings --redevelopment 성수전략정비구역제3지구 --trade 매매   # 재개발 구역 이름 (같은 이름이 여러 구역이면 후보의 번호)

    결과에 next 가 있으면 같은 지역·조건에 --next <결과의 next 값> 을 붙여 이어 받는다. 이어 받을 때는 지역을 다시 찾지 않아 네이버 요청이 준다.
    단지·재개발 구역 매물(--complex·--redevelopment)은 이어 받지 않는다.
    """
    position = decode_next(next_)
    # 지역·단지·재개발 구역 모드가 같은 정렬 표를 쓴다 (다듬은 값을 넘겨야 서비스의 표 조회가 맞는다). 가까운순 안내는
    # 지역 검색 모드에만 붙인다 (단지·재개발 모드는 --radius 를 받지 않고 distance_km 도 없다)
    sort = check_choice(
        sort, SORT_TYPE_BY_NAME, '--sort', hints=LISTING_HINTS if complex_ is None and redevelopment is None else None,
    )
    # 단지·재개발 구역 매물 목록이 받지 않는 지역 검색 조건 (기본값이면 주지 않은 것으로 None)
    area_options = {
        '--lat': lat, '--lng': lng, '--radius': radius,
        '--type': property_type, '--manage-cost-min': manage_cost_min, '--manage-cost-max': manage_cost_max,
        '--room': room, '--area-min': area_min, '--area-max': area_max,
        '--floor': floor, '--direction': direction, '--bathroom': bathroom,
        '--facility': facility, '--structure': one_room_shape, '--move-in': move_in,
        '--loan': loan, '--household-min': household_min, '--household-max': household_max,
        '--complex-parking': parking, '--entrance': entrance,
        '--building-age-min': building_age_min, '--building-age-max': building_age_max,
        '--walk-minutes-max': subway_minutes,
        '--area-basis': None if area_basis == '전용' else area_basis,
        '--photo-only': photo_only or None,
        '--owner-verified': owner_verified or None,
    }
    if redevelopment is not None:
        _reject_options('--redevelopment', {
            '지역 이름(query)': query, '--complex': complex_, '--pyeong-id': pyeong, '--building-dong': dong, **area_options,
        })
        conditions, trade_notes = _trade_conditions(
            trade, deposit_min, deposit_max, rent_min, rent_max, price_min, price_max,
        )
        _search_redevelopment_listings(
            redevelopment, conditions, trade_notes, sort=sort, limit=limit, pretty=pretty, fields=fields,
        )
        return
    if complex_ is not None:
        _reject_options('--complex', {'지역 이름(query)': query, **area_options})
        conditions, trade_notes = _trade_conditions(
            trade, deposit_min, deposit_max, rent_min, rent_max, price_min, price_max,
        )
        _search_complex_listings(
            complex_, conditions, trade_notes, pyeong=split_ints(pyeong, '--pyeong-id'), dong=dong, sort=sort, limit=limit,
            pretty=pretty,
            fields=fields,
        )
        return
    if pyeong is not None or dong is not None:
        raise typer.BadParameter('--pyeong-id·--building-dong 옵션은 --complex 와 함께 사용하세요', param_hint='--complex')
    require_location(query, lat, lng)
    require_finite('--radius', radius)
    conditions, trade_notes = _listing_conditions(
        property_type=property_type, trade=trade,
        deposit_min=deposit_min, deposit_max=deposit_max, rent_min=rent_min, rent_max=rent_max,
        price_min=price_min, price_max=price_max, manage_cost_min=manage_cost_min, manage_cost_max=manage_cost_max,
        room=room, area_min=area_min, area_max=area_max, area_basis=area_basis, floor=floor, direction=direction,
        bathroom=bathroom, facility=facility, one_room_shape=one_room_shape, move_in=move_in, loan=loan,
        photo_only=photo_only, household_min=household_min, household_max=household_max, parking=parking,
        entrance=entrance, building_age_min=building_age_min, building_age_max=building_age_max,
        subway_minutes=subway_minutes, owner_verified=owner_verified,
    )

    # 지역 이름을 찾는 요청과 매물 요청이 같은 클라이언트를 쓴다
    with handle_errors(SOURCE), NaverClient() as client:
        if position is not None:
            # 앞 결과가 찾은 지역·경계·정렬로 바로 이어 받는다. 지역을 찾는 요청과 그 안내는 첫 결과에만 있다
            target = position['target']
            resumed_region = NaverRegion.model_validate(target['region'])
            # 이어 받기 표의 지역은 좌표로 찾은 것이라 좌표가 있다 (`area_location` 은 좌표를 요구해 찾는다)
            assert resumed_region.lat is not None and resumed_region.lng is not None
            result = search_area(
                client, resumed_region.lat, resumed_region.lng, conditions=conditions, radius_km=radius or DEFAULT_RADIUS_KM,
                sort=target['sort'], legal_division_code=target['code'],
                limit=limit, start=position,
            )
            emit(
                result,
                pretty,
                notes=trade_notes,
                next_token=encode_next({'target': target, **result.next_position}) if result.next_position else None,
                fields=fields,
                head={'region': target['region'], **target['scope']},
            )
            return
        # 동·구·군·구 없는 시·세종 이름이면 그 경계 전체를 찾는다. 반경을 직접 주면 그 뜻대로 중심 반경으로 찾는다.
        # '○가' 로 나뉜 동(성수동)은 위치 해석에서 REGION_AMBIGUOUS 로 멈춰 동 경계는 늘 동 하나다 (네이버 웹도 동 하나씩 연다)
        region, notes, code, scope = area_location(client, query, lat, lng, radius, listing_search=True)
        # 좌표를 요구해 찾아(`resolve_location` 의 `radius_search`) 좌표 없는 후보는 위치 해석에서 REGION_NOT_FOUND 로 멈췄다
        assert region.lat is not None and region.lng is not None
        result = search_area(
            client,
            region.lat,
            region.lng,
            conditions=conditions,
            radius_km=radius or DEFAULT_RADIUS_KM,
            sort=sort,
            legal_division_code=code,
            limit=limit,
        )
        # 직방처럼 어디를 얼마나 찾았는지(scope) 함께 준다. 서비스는 좌표만 받아
        # 지역을 모르므로(단지 매물 목록과 결과 모델을 같이 쓴다) 지역을 아는 여기서 붙인다.
        # 이어 받기 표에는 찾은 지역·경계(동·시·군·구)·정렬을 담아 다음에 지역을 다시 찾지 않는다
        target = {
            'region': region.model_dump(mode='json'), 'scope': scope, 'sort': sort, 'code': code,
        }
        emit(
            result,
            pretty,
            notes=trade_notes + notes,
            next_token=encode_next({'target': target, **result.next_position}) if result.next_position else None,
            fields=fields,
            head={'region': region.model_dump(mode='json'), **scope},
        )
