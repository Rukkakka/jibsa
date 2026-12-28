"""피터팬 `jibsa peterpanz search listings` 그룹 객체와 매물 검색 명령이 함께 쓰는 옵션·헬퍼."""

import typer
from typer._click.globals import get_current_context

from jibsa.cli.common.options import (
    UsageHints,
    check_choice,
    infer_trade_types,
    require_finite,
    split_csv,
    validate_ranges,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.common.paging import (
    decode_next,
    encode_next,
)
from jibsa.cli.peterpanz.common import SOURCE
from jibsa.cli.peterpanz.hints import LISTING_HINTS_BY_KIND
from jibsa.cli.peterpanz.search.common import (
    radius_option,
    require_center,
)
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.providers.peterpanz.api.client import PeterpanzClient
from jibsa.providers.peterpanz.service.common.constants import (
    BUILDING_AGE_LABELS,
    CONDITION_LABELS,
    DEFAULT_SORT,
    FLOOR_LABELS,
    HOUSEHOLD_LABELS,
    MAX_LIST_LIMIT,
    MULTILAYER_LABEL,
    PAGE_SIZE,
    ROOM_LABELS,
    SORT_ORDERS,
    STATION_RADIUS_KM,
    TRADE_TYPES,
    ListingKind,
)
from jibsa.providers.peterpanz.service.common.filters import (
    canonical_label,
    compact_label,
)
from jibsa.providers.peterpanz.service.common.models import PeterpanzListingConditions
from jibsa.providers.peterpanz.service.listing.models.search import (
    PeterpanzListPosition,
)
from jibsa.providers.peterpanz.service.listing.search import search_listings
from jibsa.providers.peterpanz.service.location.location import (
    point_place,
    resolve_place,
)
from jibsa.providers.peterpanz.service.location.models import PeterpanzPlace

from typing import Annotated


# 웹 '복층만 보기' 는 원룸·빌라·오피스텔에만 있다
MULTILAYER_KINDS: tuple[ListingKind, ...] = ('room', 'villa', 'officetel')

listings_app = typer.Typer(
    help='매물 유형별 검색 (room 원룸·투룸, villa 빌라·주택, officetel 오피스텔, store 상가·사무실, apt 아파트). 아파트 단지 매물은 apt --complex',
    no_args_is_help=True,
)

TradeOption = Annotated[
    list[str] | None,
    typer.Option('--trade', help=f"거래 유형: {', '.join(TRADE_TYPES)}. 반복하거나 쉼표로 구분. 기본 전체"),
]
DepositMaxOption = Annotated[
    int | None, typer.Option(min=1, help='보증금/전세금 상한 (만원). 0 은 피터팬이 상한 없음으로 읽어 받지 않는다'),
]
RentMaxOption = Annotated[
    int | None, typer.Option(min=1, help='월세 상한 (만원). 0 은 피터팬이 상한 없음으로 읽어 받지 않는다'),
]
PriceMaxOption = Annotated[
    int | None, typer.Option(min=1, help='매매가 상한 (만원). 0 은 피터팬이 상한 없음으로 읽어 받지 않는다'),
]
RentIncludesManageOption = Annotated[
    bool, typer.Option('--rent-includes-manage-cost', help='--rent-min/--rent-max 를 월세 + 관리비로 본다 (피터팬 필터). 월세 범위와 함께 줘야 한다'),
]
AreaMinOption = Annotated[
    int | None, typer.Option('--area-min', min=0, max=998, help='전용면적 하한 (㎡, 정수, 998 이하). 999 는 피터팬이 하한 없음으로 읽어 받지 않는다'),
]
AreaMaxOption = Annotated[
    int | None,
    typer.Option('--area-max', min=1, max=998, help='전용면적 상한 (㎡, 정수, 1~998). 0·999 는 피터팬이 상한 없음으로 읽어 받지 않는다'),
]
SortOption = Annotated[
    str | None,
    typer.Option('--sort', help=f"정렬: {', '.join(SORT_ORDERS)}. 기본 {DEFAULT_SORT} (피터팬 웹 기본은 무작위로 섞는 '기본순')"),
]
LimitOption = Annotated[
    int, typer.Option(min=1, max=MAX_LIST_LIMIT, help=f'받을 매물 수 (피터팬은 {PAGE_SIZE}건씩 준다, 최대 {MAX_LIST_LIMIT})'),
]
RadiusOption = Annotated[
    float | None,
    radius_option(
        f'반경 (km). 주면 이름의 중심에서 반경을 덮는 사각형으로 받고 반경 밖은 뺀다. 없으면 동은 그 동 전체, 역은 피터팬이 정한 역 범위 '
        f'(약 {STATION_RADIUS_KM * 1000:g}m), 대학·좌표는 {DEFAULT_RADIUS_KM:g}km (아파트는 역도 {STATION_RADIUS_KM:g}km)'
    ),
]


# 이름표 옵션(--floor·--room·--condition·--household·--building-age)은 공백을 뺀 꼴('10층이상'·'쓰리룸이상')로 받는다. 값에 공백이 있으면
# 쉘에서 따옴표 없이 쓸 때 다음 낱말이 지역 이름으로 읽히기 때문이다 (당근 `--building-age 10년이내` 와 같은 꼴). 공백이 든 값('10층 이상')도
# 공백을 빼고 비교해 같은 값으로 받고, 도움말·에러가 보여 주는 고를 수 있는 값도 공백 없는 꼴이다. 검사를 지난 값은 피터팬 이름표(공백 있는
# 원래 꼴)로 되돌려 조건에 넣는다
def _compact_labels(labels: tuple[str, ...]) -> str:
    return ', '.join(compact_label(label) for label in labels)


def compact_values(values: list[str] | None) -> list[str] | None:
    """반복해서 받는 이름표 옵션의 값에서 공백을 뺀다 (Typer 옵션 콜백).

    `--next` 는 명령이 받은 값을 앞 검색의 값과 견준다. 콜백이 바꾼 값을 견주므로 '10층 이상'·'10층이상' 이 같은 조건이 된다.
    """
    return None if values is None else [compact_label(value) for value in values]


def compact_value(value: str | None) -> str | None:
    """하나만 받는 이름표 옵션의 값에서 공백을 뺀다 (`compact_values` 와 같은 까닭의 Typer 옵션 콜백)."""
    return None if value is None else compact_label(value)


def floor_option(labels: tuple[str, ...]) -> object:
    return typer.Option('--floor', callback=compact_values, help=f'층: {_compact_labels(labels)}. 반복하거나 쉼표로 구분 (OR). 기본 전체')


def room_option(labels: tuple[str, ...]) -> object:
    return typer.Option('--room', callback=compact_values, help=f'방 구조(아파트는 방 수): {_compact_labels(labels)}. 반복하거나 쉼표로 구분 (OR). 기본 전체')


def condition_option(labels: tuple[str, ...]) -> object:
    return typer.Option('--condition', callback=compact_values, help=f'세부 조건: {_compact_labels(labels)}. 반복하거나 쉼표로 구분 (AND)')


def condition_labels(kind: ListingKind) -> tuple[str, ...]:
    """`--condition` 의 이름표. 원룸·빌라·오피스텔은 웹 '복층만 보기' 를 `복층` 으로 더한다."""
    return (*CONDITION_LABELS[kind], MULTILAYER_LABEL) if kind in MULTILAYER_KINDS else CONDITION_LABELS[kind]


def pick_labels(values: list[str] | None, labels: tuple[str, ...], option: str, hints: UsageHints) -> list[str]:
    """이름표 옵션의 값(반복·쉼표)을 검사해 피터팬 이름표(공백 있는 원래 꼴)의 목록으로 돌려준다.

    값은 옵션 콜백(`compact_values`)이 이미 공백을 뺀 꼴이라 공백 없는 이름표와 견준다.
    """
    chosen = split_csv(values, tuple(compact_label(label) for label in labels), option, hints)
    return [label for value in chosen if (label := canonical_label(value, labels)) is not None]


def pick_label(value: str | None, labels: tuple[str, ...], option: str, hints: UsageHints) -> str | None:
    """하나만 받는 이름표 옵션(`--household`·`--building-age`)의 값을 검사해 피터팬 이름표로 돌려준다 (공백은 콜백 `compact_value` 가 뺐다). 주지 않았으면 None."""
    if value is None:
        return None
    chosen = check_choice(value, tuple(compact_label(label) for label in labels), option, hints=hints)
    return canonical_label(chosen, labels)


def search(
    kind: ListingKind,
    *,
    query: str | None,
    lat: float | None,
    lng: float | None,
    radius: float | None,
    complex_id: int | None,
    trade: list[str] | None,
    deposit_min: int | None,
    deposit_max: int | None,
    rent_min: int | None,
    rent_max: int | None,
    price_min: int | None,
    price_max: int | None,
    rent_includes_manage_cost: bool,
    area_min: int | None,
    area_max: int | None,
    floor: list[str] | None,
    room: list[str] | None,
    condition: list[str] | None,
    household: str | None,
    building_age: str | None,
    sort: str | None,
    limit: int,
    next_: str | None,
    fields: list[str] | None,
    pretty: bool | None,
) -> None:
    """다섯 유형 매물 검색이 같이 쓰는 처리. 유형에 없는 옵션은 명령이 열지 않아 None 으로 온다."""
    if complex_id is not None:
        # 단지 화면에는 거르기·정렬이 없다 (2026-12-23 실측: order_by=latest 를 보내도 서버가 섞는다)
        given = [
            name for name, value in (
                ('이름', query), ('--lat', lat), ('--lng', lng), ('--radius', radius), ('--sort', sort), ('--trade', trade),
                ('--deposit-min', deposit_min), ('--deposit-max', deposit_max), ('--rent-min', rent_min), ('--rent-max', rent_max),
                ('--price-min', price_min), ('--price-max', price_max), ('--rent-includes-manage-cost', rent_includes_manage_cost),
                ('--area-min', area_min), ('--area-max', area_max), ('--floor', floor), ('--room', room), ('--condition', condition),
                ('--household', household), ('--building-age', building_age),
            ) if value is not None and value is not False and value != []
        ]
        if given:
            raise typer.BadParameter(
                f"--complex 는 단지 매물 전체를 피터팬 단지 화면 순서로 받아 다른 조건과 함께 쓸 수 없습니다: {', '.join(given)}",
                param_hint='--complex',
            )
    else:
        require_center(query, lat, lng)
        if sort is None:
            # `--next` 는 명령이 받은 값을 앞 검색의 값과 견준다. 생략한 것과 기본값을 적은 것(`--sort 최신순`)이 같은 조건이 되게 채워 둔다.
            # 옵션 기본값으로 두면 `--complex` 와 함께 준 `--sort` 를 가릴 수 없다
            sort = get_current_context().params['sort'] = DEFAULT_SORT
    if rent_includes_manage_cost and rent_min is None and rent_max is None:
        # 월세 범위의 비교 기준만 바꾸는 옵션이라 혼자서는 서버가 거르지 않는다 (2026-12-24 실측: 신림동 원룸 월세 1,696건·전세 245건이
        # 옵션을 줘도 같음). 받아 두면 관리비까지 따져 거른 줄 안다
        raise typer.BadParameter('월세 범위를 월세 + 관리비로 비교하는 옵션이라 --rent-min/--rent-max 와 함께 주세요', param_hint='--rent-includes-manage-cost')
    require_finite('--radius', radius)
    position = decode_next(next_)
    validate_ranges(
        ('deposit', deposit_min, deposit_max),
        ('rent', rent_min, rent_max),
        ('price', price_min, price_max),
        ('area', area_min, area_max),
    )
    hints = LISTING_HINTS_BY_KIND[kind]
    # 생략은 단지 매물(`--complex`)뿐이고 단지 화면에는 정렬이 없어 이 값을 쓰지 않는다
    sort_name = DEFAULT_SORT if sort is None else check_choice(sort, tuple(SORT_ORDERS), '--sort')
    given_trades = split_csv(trade, TRADE_TYPES, '--trade', hints)
    floors = pick_labels(floor, FLOOR_LABELS[kind], '--floor', hints)
    rooms = pick_labels(room, ROOM_LABELS.get(kind, ()), '--room', hints)
    picked = pick_labels(condition, condition_labels(kind), '--condition', hints)
    household_label = pick_label(household, HOUSEHOLD_LABELS, '--household', hints)
    building_age_label = pick_label(building_age, BUILDING_AGE_LABELS, '--building-age', hints)
    trade_types, trade_notes = infer_trade_types(
        given_trades,
        rent=rent_min is not None or rent_max is not None,
        price=price_min is not None or price_max is not None,
        deposit=deposit_min is not None or deposit_max is not None,
        allowed=TRADE_TYPES,
    )
    with handle_errors(SOURCE), PeterpanzClient() as client:
        conditions = PeterpanzListingConditions(
            trade_types=trade_types,
            deposit_min=deposit_min,
            deposit_max=deposit_max,
            rent_min=rent_min,
            rent_max=rent_max,
            price_min=price_min,
            price_max=price_max,
            rent_includes_manage_cost=rent_includes_manage_cost,
            area_min=area_min,
            area_max=area_max,
            floors=floors,
            rooms=rooms,
            # 복층은 조건 목록이 아니라 따로 보내는 조건이다 (웹 '복층만 보기')
            conditions=[label for label in picked if label != MULTILAYER_LABEL],
            multilayer=MULTILAYER_LABEL in picked,
            household=household_label,
            building_age=building_age_label,
        )
        place: PeterpanzPlace | None
        if position is not None:
            # 이어 받기는 앞 결과가 찾은 위치를 그대로 쓴다. 위치를 다시 묻지 않고(요청 0), 그사이 피터팬 검색 순서가 바뀌어도 같은 곳에서 이어 받는다
            place = PeterpanzPlace.model_validate(position['place']) if position['place'] is not None else None
            complex_number = position['complex_id']
        else:
            complex_number = complex_id
            if complex_id is not None:
                place = None
            elif lat is not None and lng is not None:
                place = point_place(lat, lng)
            else:
                place = resolve_place(client, query or '', apartment=kind == 'apt')
        resume = PeterpanzListPosition.model_validate(position['list']) if position is not None else None
        result = search_listings(
            client, kind, place, conditions=conditions, sort=sort_name, limit=limit, radius_km=radius,
            complex_id=complex_number, resume=resume,
        )
        next_position = None
        if result.next_position is not None:
            next_position = {
                'list': result.next_position.model_dump(mode='json'),
                # 이어 받기 표에 남길 위치. 출력하지 않는 피터팬 번호(place_id)도 넣어야 위치 검색 없이 이어 받는다
                'place': None if place is None else {**place.model_dump(mode='json'), 'place_id': place.place_id},
                'complex_id': complex_number,
            }
        emit(result, pretty, notes=trade_notes, next_token=encode_next(next_position), fields=fields)
