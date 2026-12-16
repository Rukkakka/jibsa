"""다방 `jibsa dabang search listings` 그룹 객체와 매물 검색 명령이 함께 쓰는 옵션·헬퍼."""

import typer

from jibsa.cli.common.options import (
    infer_trade_types,
    require_finite,
    split_csv,
    validate_ranges,
)
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.common.paging import decode_next, encode_next
from jibsa.cli.dabang.common import SOURCE
from jibsa.cli.dabang.hints import LISTING_HINTS_BY_KIND
from jibsa.cli.dabang.search.common import radius_option, require_center, search_place
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.core.notes import note
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.common import UNBOUNDED_MAX
from jibsa.providers.dabang.service.common.constants import (
    CONDITIONS_BY_KIND,
    FLOOR_FILTER_BY_LABEL,
    MAX_LIST_LIMIT,
    ROOM_LABELS_BY_KIND,
    TRADE_TYPES_BY_KIND,
    ListingKind,
)
from jibsa.providers.dabang.service.common.models import (
    DabangListingConditions,
    DabangPlace,
)
from jibsa.providers.dabang.service.listing.detail import attach_details
from jibsa.providers.dabang.service.listing.models.common import DabangListPosition
from jibsa.providers.dabang.service.listing.search import search_listings

from typing import Annotated


# 방 크기 조건(pyeongRange)의 기준 면적. 다방 웹 필터 이름표를 따른다 (room-size-type-chunk, 2026-11-13). 목록의 area_m2 는 전용이고
# 아파트는 supply_area_m2 가 공급이다. 오피스텔 강남역 --contract-area-pyeong-min 17 은 23건 모두 전용 17평 미만이었다 (같은 날 실측)
AREA_BASIS_BY_KIND: dict[ListingKind, str] = {
    'room': '원룸·투룸 매물은 전용면적, 함께 나오는 오피스텔 매물은 계약면적 기준이라 오피스텔은 결과 area_m2(전용)가 기준보다 작을 수 있다',
    'villa': '전용면적 기준',
    'officetel': '계약면적 기준. 결과 area_m2 는 전용이라 더 작게 나온다',
    'apt': '공급면적 기준 (결과 supply_area_m2)',
}
# 방 크기 옵션 이름 (--{이름}-min/max). 기준 면적이 유형마다 달라 이름도 유형별이다. 요청에 보내는 값(pyeongRange)은 같다
AREA_OPTION_BY_KIND: dict[ListingKind, str] = {
    'room': 'area-pyeong',
    'villa': 'area-pyeong',
    'officetel': 'contract-area-pyeong',
    'apt': 'supply-area-pyeong',
}

listings_app = typer.Typer(
    help='매물 유형별 검색(room 원룸·투룸, villa 주택·빌라, officetel, apt) 또는 --complex 로 단지 매물',
    invoke_without_command=True,
)

LimitOption = Annotated[
    int, typer.Option(min=1, max=MAX_LIST_LIMIT, help=f'받을 매물 수 (제외 전, 다방은 24건씩 준다, 최대 {MAX_LIST_LIMIT})'),
]

RentIncludesManageOption = Annotated[
    bool, typer.Option('--rent-includes-manage-cost', help='--rent-min/--rent-max 를 월세 + 관리비로 본다 (다방 필터)'),
]
DetailsOption = Annotated[
    bool,
    typer.Option(
        '--details',
        help='매물마다 상세를 1회씩 더 받아 사용승인일(approved_date)과 건물 용도(residence_type)를 붙인다. 요청이 매물 수만큼 늘어난다 (앞 30건)',
    ),
]
BuiltWithinOption = Annotated[
    int | None,
    typer.Option(
        '--building-age-max', min=0, max=100,
        help='사용승인 뒤 이 햇수 이내 건물만 (년, 최대 100). 다방은 연도로 세어 10 이면 10년 전 해의 1월 1일 이후 승인',
    ),
]
FloorOption = Annotated[
    list[str] | None,
    typer.Option('--floor', help=f"층: {', '.join(FLOOR_FILTER_BY_LABEL)}. 반복하거나 쉼표로 구분 (OR). 기본 전체"),
]
ParkingMinOption = Annotated[
    int | None,
    typer.Option(
        '--parking-min',
        min=1,
        help=(
            "단지 세대당 주차 대수 하한 (대, 정수). 다방 웹 주차 필터의 '세대당 1대 이상'·'2대 이상'. "
            '이 매물에 주차할 수 있는지와는 다른 조건이다'
        ),
    ),
]

RadiusOption = Annotated[
    float | None,
    radius_option(
        f'반경 (km). 주면 이름의 중심에서 반경을 덮는 사각형으로 받고 반경 밖은 뺀다. 없으면 동은 그 동 안, 역은 다방이 정한 '
        f'역 반경, 대학은 대학 둘레, 좌표는 {DEFAULT_RADIUS_KM:g}km'
    ),
]

def room_option(kind: ListingKind) -> object:
    return typer.Option('--room', help=f"방 개수: {', '.join(ROOM_LABELS_BY_KIND[kind])}. 반복하거나 쉼표로 구분 (OR). 기본 전체")

def area_option(kind: ListingKind, bound: str) -> object:
    suffix = 'min' if bound == '하한' else 'max'
    return typer.Option(f'--{AREA_OPTION_BY_KIND[kind]}-{suffix}', min=0, help=f'방 크기 {bound} (평, 정수). {AREA_BASIS_BY_KIND[kind]}')

def condition_option(kind: ListingKind) -> object:
    labels = CONDITIONS_BY_KIND[kind]
    # '세안고' 는 다방 웹 필터 이름 그대로라 뜻을 붙인다
    meaning = ' (세안고: 세입자가 있는 채로 파는 매매 매물)' if '세안고' in labels else ''
    return typer.Option('--condition', help=f"기타 조건: {', '.join(labels)}{meaning}. 반복하거나 쉼표로 구분 (AND)")

def trade_option(kind: ListingKind) -> object:
    return typer.Option('--trade', help=f"거래 유형: {', '.join(TRADE_TYPES_BY_KIND[kind])}. 반복하거나 쉼표로 구분. 기본 전체")

def validate_listing_ranges(*ranges: tuple[str, int | None, int | None]) -> None:
    """`validate_ranges` 에 더해 다방이 받지 않는 큰 하한을 조회 전에 막는다.

    다방은 범위 값을 999999 까지만 받는다 (넘으면 400 '최소값은 999999 이하로 입력해주세요', 2026-10-25 실측). 큰 상한은
    `range_of` 가 999999 로 줄여 보낸다.
    """
    validate_ranges(*ranges)
    for name, low, _ in ranges:
        if low is not None and low > UNBOUNDED_MAX:
            raise typer.BadParameter(
                f'다방은 {UNBOUNDED_MAX} 보다 큰 하한을 받지 않습니다 (금액은 만원이라 약 100억): {low}', param_hint=f'--{name}-min',
            )

def search(
    kind: ListingKind,
    *,
    query: str | None,
    lat: float | None,
    lng: float | None,
    radius: float | None,
    trade: list[str] | None,
    deposit_min: int | None,
    deposit_max: int | None,
    rent_min: int | None,
    rent_max: int | None,
    price_min: int | None,
    price_max: int | None,
    rent_includes_manage_cost: bool,
    area_pyeong_min: int | None,
    area_pyeong_max: int | None,
    built_within: int | None,
    floor: list[str] | None,
    room: list[str] | None,
    condition: list[str] | None,
    households_min: int | None,
    households_max: int | None,
    parking_per_household_min: int | None,
    limit: int,
    next_: str | None,
    details: bool,
    fields: list[str] | None,
    pretty: bool | None,
) -> None:
    """네 유형 매물 검색이 같이 쓰는 처리. 유형에 없는 옵션은 명령이 열지 않아 None 으로 온다."""
    require_center(query, lat, lng)
    require_finite('--radius', radius)
    position = decode_next(next_)
    validate_listing_ranges(
        ('deposit', deposit_min, deposit_max),
        ('rent', rent_min, rent_max),
        ('price', price_min, price_max),
        (AREA_OPTION_BY_KIND[kind], area_pyeong_min, area_pyeong_max),
        ('household', households_min, households_max),
        ('parking', parking_per_household_min, None),
    )
    hints = LISTING_HINTS_BY_KIND[kind]
    given_trades = split_csv(trade, TRADE_TYPES_BY_KIND[kind], '--trade', hints)
    conditions_ = split_csv(condition, CONDITIONS_BY_KIND[kind], '--condition', hints)
    if conditions_ and '단기임대' in conditions_ and '세안고' in conditions_:
        # 세안고는 매매, 단기임대는 월세 매물 조건이라 함께 맞는 매물이 없다. 단기임대가 거래를 월세로 좁힌 뒤 아래 세안고 검사에
        # 맡기면 --trade 매매 를 이미 줬어도 매매를 넣으라고 안내한다 (2026-11-13 리뷰)
        raise typer.BadParameter(
            '--condition 세안고(매매 매물 조건)와 단기임대(월세 매물 조건)는 함께 쓸 수 없습니다. 둘 중 하나만 주세요',
            param_hint='--condition',
        )
    short_lease_notes: list[str] = []
    if conditions_ and '단기임대' in conditions_:
        # 다방 단기임대는 월세 매물에 붙는 표시라 서버가 이 조건을 월세에만 건다. 거래 유형을 주지 않으면 전세가 그대로 섞여
        # 왔다 (2026-11-11 LLM 사용 시험·실측: 정자동 room --condition 단기임대 10건 중 전세 7건). 거르는 것은 서버라 월세만
        # 묻고 알린다. 월세로 정한 뒤 가격 조건을 견주므로 매매가 조건과 함께 주면 infer_trade_types 가 입력 오류로 막는다
        if given_trades and '월세' not in given_trades:
            raise typer.BadParameter(
                f"--trade {','.join(given_trades)} 에는 단기임대 매물이 없습니다. "
                '다방 단기임대는 월세 매물에 붙는 표시라 --trade 월세 와 함께 쓰세요',
                param_hint='--condition',
            )
        if price_min is not None or price_max is not None:
            # 월세로 정한 뒤 infer_trade_types 에 맡기면 주지 않았거나 매매와 함께 준 '--trade 월세 에는 해당 금액이 없어' 로 막혀 까닭을 알 수 없다
            raise typer.BadParameter(
                '다방 단기임대는 월세 매물이라 매매가 조건(--price-min/--price-max)과 함께 쓸 수 없습니다',
                param_hint='--condition',
            )
        if given_trades != ['월세']:
            given_trades = ['월세']
            short_lease_notes.append(note(
                '거래', '--condition 단기임대 는 다방이 월세 매물에만 걸어 월세만 검색했습니다 (전세·매매는 단기임대로 거를 수 없습니다)',
            ))
    trade_types, trade_notes = infer_trade_types(
        given_trades,
        rent=rent_min is not None or rent_max is not None,
        price=price_min is not None or price_max is not None,
        deposit=deposit_min is not None or deposit_max is not None,
        allowed=TRADE_TYPES_BY_KIND[kind],
    )
    trade_notes = short_lease_notes + trade_notes
    if conditions_ and '세안고' in conditions_ and trade_types and '매매' not in trade_types:
        # 세안고(세입자가 있는 채로 파는 매물)는 매매 조건이다. 다방 웹도 거래 유형에 매매가 있을 때만 이 필터를 보여 주고 매매를
        # 빼면 끈다 (filter 청크 2026-11-13). 매매 없이 보내면 웹에 없는 조합이 된다
        raise typer.BadParameter(
            f"--condition 세안고 는 매매 매물 조건인데 검색할 거래 유형({','.join(trade_types)})에 매매가 없습니다. "
            '다방 웹도 거래 유형에 매매가 있을 때만 세안고를 보여 줍니다. --trade 에 매매를 넣으세요',
            param_hint='--condition',
        )
    floors = split_csv(floor, tuple(FLOOR_FILTER_BY_LABEL), '--floor', hints)
    rooms = split_csv(room, ROOM_LABELS_BY_KIND[kind], '--room', hints)
    with handle_errors(SOURCE), DabangClient() as client:
        conditions = DabangListingConditions(
            trade_types=trade_types,
            deposit_min=deposit_min,
            deposit_max=deposit_max,
            rent_min=rent_min,
            rent_max=rent_max,
            price_min=price_min,
            price_max=price_max,
            rent_includes_manage_cost=rent_includes_manage_cost,
            area_pyeong_min=area_pyeong_min,
            area_pyeong_max=area_pyeong_max,
            built_within_years=built_within,
            floors=floors,
            rooms=rooms,
            conditions=conditions_,
            households_min=households_min,
            households_max=households_max,
            parking_per_household_min=parking_per_household_min,
        )
        if position is not None and 'place' in position:
            # 이어 받기는 첫 결과가 찾은 위치를 그대로 쓴다. 장소 검색을 다시 묻지 않고, 그사이 다방 검색 순서가 바뀌어도
            # 같은 동·역에서 이어 받는다
            place = DabangPlace.model_validate(position['place'])
        else:
            place = search_place(client, query, lat, lng)
        resume = DabangListPosition.model_validate(position['list']) if position is not None and 'list' in position else None
        result = search_listings(
            client, kind, place, conditions=conditions, limit=limit, radius_km=radius, resume=resume,
        )
        next_position = None
        if result.next_position is not None:
            next_position = {'list': result.next_position.model_dump(mode='json'), 'place': {
                # 이어 받기 표에 남길 위치. 출력하지 않는 다방 번호(동 코드·동 번호·역 번호)도 넣어야 장소 검색 없이 이어 받는다
                **place.model_dump(), 'code': place.code, 'gid': place.gid, 'place_id': place.place_id, 'radius_m': place.radius_m,
            }}
        if details:
            result = attach_details(client, result, built_within_years=built_within)
        emit(result, pretty, notes=trade_notes, next_token=encode_next(next_position), fields=fields)
