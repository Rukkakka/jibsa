"""직방 `jibsa zigbang search listings` 그룹 객체와 매물 검색 명령이 함께 쓰는 옵션·헬퍼."""

import typer

from jibsa.cli.common.options import require_korea, split_csv, validate_ranges
from jibsa.cli.zigbang.hints import ROOM_HINTS
from jibsa.core.geo import DEFAULT_RADIUS_KM, multipolygon_bounds
from jibsa.core.notes import note
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.api.models.response.common import ZigbangSearchItemModel
from jibsa.providers.zigbang.service.common.constants import (
    CONDITIONS,
    FLOOR_FILTERS,
    MAX_LIST_LIMIT,
    OPTION_FILTERS,
    ROOM_TYPES,
)
from jibsa.providers.zigbang.service.common.models import (
    ZigbangBoundary,
    ZigbangRegion,
    ZigbangRoomConditions,
)
from jibsa.providers.zigbang.service.region import (
    MAX_RADIUS_KM,
    dong_boundary,
    merge_dong_boundaries,
    merged_dong_region,
    region_from_search_item,
    resolve_region_scope,
    resolve_region_with_notes,
    wide_area_note,
    wide_boundary_note,
)

from typing import Annotated


QueryArgument = Annotated[
    str | None,
    typer.Argument(help='검색 중심 지역·역 이름 (예: 역삼동, 강남역). --lat/--lng 를 주면 생략')
]


LatOption = Annotated[float | None, typer.Option(help='중심 위도 (query 대신)')]


LngOption = Annotated[float | None, typer.Option(help='중심 경도 (query 대신)')]


LimitOption = Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help='최대 결과 수')]


AreaMinOption = Annotated[float | None, typer.Option(min=0, help='면적 하한 (㎡)')]


ScopeRadiusOption = Annotated[
    float | None,
    typer.Option(
        min=0.1,
        max=MAX_RADIUS_KM,
        help=f'검색 반경 (km, 기본 {DEFAULT_RADIUS_KM:g}). 동 이름에 --radius 를 주지 않으면 반경 대신 그 동 안을 찾는다. 반경 안 매물이 모자라도 반경 밖 매물로 채우지 않는다',
    ),
]


# 이 그룹의 --help 는 콜백(`complex.py` 의 `complex_listings_command`) docstring 이 아니라 이 help 를 보여 준다. 콜백 docstring 의 안내를 여기에도 둔다
listings_app = typer.Typer(
    help=(
        '매물 유형별 검색 또는 --complex로 단지 매물 검색.\n\n'
        '--complex 결과의 상세는 id 로 jibsa zigbang listing <id>. 아파트의 가격 범위(mixed_prices true) 줄은 가격이 묶음 '
        '최저가라 매물별 가격은 jibsa zigbang catalog <catalog_id>.'
    ),
    invoke_without_command=True,
)


def resolve_search_center(
    client: ZigbangClient,
    query: str | None,
    lat: float | None,
    lng: float | None,
    radius: float,
    items: list[ZigbangSearchItemModel] | None = None,
) -> tuple[ZigbangRegion, list[str]]:
    """지역 이름이나 좌표를 검색 중심점으로 바꾼다. `items` 는 같은 검색어로 이미 받은 지역 검색 결과다."""
    if lat is not None and lng is not None:
        return ZigbangRegion(name=query or f'{lat},{lng}', lat=lat, lng=lng), []
    return resolve_region_with_notes(client, query or '', radius_km=radius, items=items)


def scope(
    client: ZigbangClient,
    query: str | None,
    lat: float | None,
    lng: float | None,
    radius: float | None,
    precision: int,
    items: list[ZigbangSearchItemModel] | None = None,
) -> tuple[ZigbangRegion, list[str], ZigbangBoundary | None, float]:
    """검색 중심과 범위를 정한다. 동 이름에 --radius·좌표가 없으면 반경 대신 그 동 경계를 쓴다.

    경계에 닿는 지도 칸(`precision`)이 반경 5km 원보다 많으면(큰 읍·면) 경계 대신 중심 반경으로 찾는다.
    `items` 는 같은 검색어로 이미 받은 지역 검색 결과다.

    Returns:
        (검색 중심, 안내, 동 경계 또는 None, 반경 km).
    """
    radius_km = radius or DEFAULT_RADIUS_KM
    if lat is not None and lng is not None:
        region, notes = resolve_search_center(client, query, lat, lng, radius_km)
        return region, notes, None, radius_km
    region, split_note, split_items = resolve_region_scope(client, query or '', items=items)
    notes = []
    boundary = None
    if radius is None:
        # '○가' 동의 좌표는 동 안을 찾을 때만 쓴다 (반경 검색은 쓰지 않아 좌표가 없어도 막히지 않게 여기서 바꾼다)
        split = [region_from_search_item(item) for item in split_items]
        # '○가' 로만 나뉜 동(성수동 → 성수동1가·2가)은 경계를 합쳐 그 안의 핀을 모두 찾는다 (room, stay 의 지도 대체 경로)
        boundary = merge_dong_boundaries(client, split) if split else dong_boundary(client, region)
        if split and boundary is not None:
            # 첫 동 중심에서 재면 다른 '○가' 매물이 늘 멀게 나와, 합친 범위의 가운데를 검색 중심으로 쓴다.
            # 경계를 받은 동만 이름에 넣는다 (못 받은 동은 아래 split_note 로 알린다)
            center_lat, center_lng, _ = multipolygon_bounds(boundary.polygons)
            merged = [part for part in split if part.name in boundary.name.split('·')] or split
            region = merged_dong_region(region, merged, (center_lat, center_lng))
            if boundary.name.count('·') + 1 == len(split):
                split_note = None
    if boundary is not None and (wide_note := wide_boundary_note(region, boundary, precision, radius_km)):
        notes.append(wide_note)
        boundary = None
    if boundary is None and (wide_note := wide_area_note(query or '', region, radius_km)):
        notes.append(wide_note)
    if split_note:
        notes.append(split_note)
    if boundary is not None:
        notes.append(note('범위', f'{boundary.name} 경계 안을 찾았습니다 (반경으로 찾으려면 --radius)'))
    return region, notes, boundary, radius_km


def require_center(query: str | None, lat: float | None, lng: float | None) -> None:
    # 좌표를 하나만 줬으면 '지역 이름을 주세요' 보다 '둘 다 주세요' 가 맞는 안내라 먼저 본다
    require_korea(lat, lng)
    if query is None and (lat is None or lng is None):
        raise typer.BadParameter('지역 이름 또는 --lat/--lng 를 주세요', param_hint='query')


def room_conditions(
    *,
    deposit_min: int | None,
    deposit_max: int | None,
    rent_min: int | None,
    rent_max: int | None,
    price_min: int | None,
    price_max: int | None,
    room: list[str] | None,
    manage_cost_min: int | None,
    manage_cost_max: int | None,
    no_manage_cost: bool,
    area_min: float | None,
    area_max: float | None,
    area_pyeong_min: float | None,
    area_pyeong_max: float | None,
    floor: list[str] | None,
    bathroom: int | None,
    option: list[str] | None,
    condition: list[str] | None,
) -> ZigbangRoomConditions:
    """room 과 --complex 가 같이 받는 가격·방·건물 조건을 조회 전에 검사해 조건 모델로 만든다. 거래 유형은 비워 둔다.

    두 명령이 같은 조건을 같은 검사로 받도록 범위(`validate_ranges`)·관리비 없음과 관리비 범위 함께 쓰기·목록 값(`split_csv`)을
    여기 한 곳에서 본다. 인자에 기본값이 없어 한쪽 명령에서 조건을 빠뜨리면 mypy 가 잡는다. 거래 유형은 명령마다 고르는
    방식이 달라(아파트 단지는 단기임대 제외) 부르는 쪽이 `model_copy(update={'trade_types': ...})` 로 넣는다.
    조건 모델 검증 오류가 입력 오류(INVALID_ARGUMENT)로 나가도록 `handle_errors` 안에서 부른다.

    Raises:
        typer.BadParameter: 범위가 거꾸로이거나 유한하지 않을 때, --no-manage-cost 와 관리비 범위를 함께 줬을 때,
            목록 값이 허용 밖일 때.
    """
    validate_ranges(
        ('deposit', deposit_min, deposit_max),
        ('rent', rent_min, rent_max),
        ('price', price_min, price_max),
        ('manage-cost', manage_cost_min, manage_cost_max),
        ('area', area_min, area_max),
        ('area-pyeong', area_pyeong_min, area_pyeong_max),
    )
    if no_manage_cost and (manage_cost_min is not None or manage_cost_max is not None):
        raise typer.BadParameter('--no-manage-cost 는 관리비 범위와 함께 쓸 수 없습니다', param_hint='--no-manage-cost')
    return ZigbangRoomConditions(
        deposit_min=deposit_min,
        deposit_max=deposit_max,
        rent_min=rent_min,
        rent_max=rent_max,
        price_min=price_min,
        price_max=price_max,
        room_types=split_csv(room, ROOM_TYPES, '--room', ROOM_HINTS),
        manage_cost_min=manage_cost_min,
        manage_cost_max=manage_cost_max,
        no_manage_cost=no_manage_cost,
        area_min_m2=area_min,
        area_max_m2=area_max,
        area_min_pyeong=area_pyeong_min,
        area_max_pyeong=area_pyeong_max,
        floors=split_csv(floor, FLOOR_FILTERS, '--floor', ROOM_HINTS),
        bathroom_count=bathroom,
        options=split_csv(option, OPTION_FILTERS, '--option', ROOM_HINTS),
        extra_conditions=split_csv(condition, CONDITIONS, '--condition', ROOM_HINTS),
    )
