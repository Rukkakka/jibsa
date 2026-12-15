"""분양 단지 목록 (search sales)."""


from jibsa.core.address import normalize_address
from jibsa.core.geo import (
    DEFAULT_RADIUS_KM,
    box_around,
)
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    note,
    null_items_note,
)
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.sale.search import (
    ALL_SALE_BUILDING_TYPES,
    ALL_SALE_STATES,
    ALL_SALE_SUPPLY_TYPES,
    SALE_BUILDING_TYPE_NUMBERS,
    SALE_SEARCH_PAGE_SIZE,
    SALE_STATE_NUMBERS,
    SALE_SUPPLY_TYPE_NUMBERS,
    DabangSaleInLotsFiltersModel,
    DabangSaleInLotsListSearch3V3RequestParameterModel,
    DabangSaleInLotsSearchFiltersModel,
    DabangSaleListCategoryBboxV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.response.sale.search import (
    DabangSaleInLotsItemModel,
    DabangSaleItemModel,
)
from jibsa.providers.dabang.service.common.bbox import bbox_of
from jibsa.providers.dabang.service.common.constants import MAX_LIST_LIMIT, SALE_URL
from jibsa.providers.dabang.service.common.models import (
    DabangPage,
    DabangPages,
    DabangPlace,
)
from jibsa.providers.dabang.service.common.paging import (
    fetch_pages,
    finished_total,
    more_list_notes,
)
from jibsa.providers.dabang.service.common.text import (
    household_count,
    manwon_from_text,
)
from jibsa.providers.dabang.service.region.models import DabangScope
from jibsa.providers.dabang.service.region.region import (
    dong_bbox,
)
from jibsa.providers.dabang.service.sale.common import in_lots_fields
from jibsa.providers.dabang.service.sale.constants import (
    RENTAL_PRICE_KINDS,
    SALE_BUILDING_TYPE_BY_LABEL,
    SALE_STATE_BY_LABEL,
    SALE_SUPPLY_BY_LABEL,
)
from jibsa.providers.dabang.service.sale.models.search import (
    DabangSaleListResult,
    DabangSaleSummary,
)

from typing import (
    Any,
)


def _summary(item: DabangSaleItemModel, presale_id: str) -> DabangSaleSummary:
    """지도 목록(`sale-list/category/bbox`)의 한 줄. 총세대수가 오지 않는다."""
    amount = manwon_from_text(item.price_title)
    return DabangSaleSummary(
        presale_id=presale_id,
        name=item.building_name,
        status=item.state_name,
        complex_type=item.building_type_title,
        supply_type=item.supply_type_name,
        address=normalize_address(item.address),
        presale_household_count=household_count(item.household_num_title),
        price_kind=item.supply_price_type_name,
        **({'deposit_manwon': amount} if item.supply_price_type_name in RENTAL_PRICE_KINDS else {'price_manwon': amount}),
        next_schedule=item.schedule_title,
        url=SALE_URL.format(presale_id),
    )


def _sale_list_notes(pages: DabangPages[Any], limit: int, *, in_box: bool, narrow_end: str | None) -> list[str]:
    """분양 목록(지도·지역)의 [일부] 안내.

    Args:
        in_box: 지도 목록(범위 사각형)이면 True. 다방이 센 수가 사각형 안 수라 '약' 을 붙인다.
        narrow_end: 좁히라고 권할 범위 ('반경' 또는 '지역'). 동 안(이미 동 하나)이면 None.
    """
    total, received = pages.total, len(pages.rows)
    narrow = '건물 유형·분양 상태·공급 유형 조건' + (f'·{narrow_end}' if narrow_end else '')
    among = f" {'약 ' if in_box else ''}{total}곳 중" if total is not None else ''
    # --limit 이 이미 최대값이면 늘리라고 하지 않고 좁힐 조건을 권한다 (2026-11-10 리뷰: --limit 120 에도 '--limit 을 늘리세요' 뿐)
    seen = f'범위 사각형 안 분양 단지{among} 다방 목록 순 앞 {received}곳을 봤습니다' if in_box else (
        f'분양 단지{among} 다방 목록 순 앞 {received}곳입니다'
    )
    dropped = [null_items_note('다방 분양 단지', pages.dropped)] if pages.dropped else []
    return dropped + more_list_notes(pages, limit, seen=seen, max_limit=MAX_LIST_LIMIT, narrow=narrow)


def _missing_notes(no_id: int, no_name: int) -> list[str]:
    """다방이 분양 번호를 주지 않아 뺀 줄과 단지 이름을 비워 준 줄의 안내."""
    result = []
    if no_id:
        result.append(note('제외', f'다방이 번호를 주지 않은 분양 {no_id}곳은 넣지 못하고 뺐습니다. {UPDATE_MAYBE_NEEDED}'))
    if no_name:
        result.append(note('참고', f'다방이 단지 이름을 비워 준 분양이 있어 name 이 null 입니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    return result


def search_sales(
    client: DabangClient,
    *,
    place: DabangPlace | None = None,
    scope: DabangScope | None = None,
    dong: DabangPlace | None = None,
    radius_km: float | None = None,
    building_types: list[str] | None = None,
    states: list[str] | None = None,
    supply_types: list[str] | None = None,
    limit: int,
) -> DabangSaleListResult:
    """분양 단지 (다방 목록 순, 24곳씩).

    전국·시·도·시·군·구(`scope`)는 웹 분양 지역 목록(`list/search3`)과 같은 주소로 받아 목록·순서·`total` 이 웹과 같다.
    동·역·대학·좌표는 지도 목록(`sale-list/category/bbox`)이다. 웹도 그 범위는 지도에서 본다. 지도 목록은 범위(사각형)만
    받아, 동은 경계를 덮는 사각형으로 받고 주소가 그 동인 단지만 남긴다 (분양 칸에는 좌표·동 번호가 없어 주소로 본다).
    역·대학·좌표는 반경을 덮는 사각형이다 (좌표가 없어 반경 밖을 뺄 수 없다). 추천 칸(지도 목록 `recommendList`, 지역 목록
    `features`)은 웹 목록에 없어 넣지 않는다.

    Args:
        place: 역·대학·좌표 (반경 사각형).
        scope: 전국·시·도·시·군·구 (지역 목록).
        dong: 동 (경계 사각형).
    """
    if scope is not None:
        # 지역 목록 필터. 고르지 않은 항목은 웹 초기값처럼 빈 목록(전체)으로 보낸다
        region_filters = DabangSaleInLotsSearchFiltersModel(
            building_type=[SALE_BUILDING_TYPE_NUMBERS[SALE_BUILDING_TYPE_BY_LABEL[label]] for label in building_types or []],
            state=[SALE_STATE_NUMBERS[SALE_STATE_BY_LABEL[label]] for label in states or []],
            supply_type=[SALE_SUPPLY_TYPE_NUMBERS[SALE_SUPPLY_BY_LABEL[label]] for label in supply_types or []],
        )
        return _search_region_sales(client, scope, region_filters, limit)
    notes: list[str] = []
    prefixes: list[str] = []
    if dong is not None:
        bbox = dong_bbox(client, dong)
        # 다방이 동의 전체 이름을 주지 않으면(address None) 주소로 그 동인지 가를 수 없어 거르지 않는다. 동 이름('역삼동')만으로
        # 견주면 '서울특별시 …' 주소와 하나도 맞지 않아 모든 단지를 뺐다 (2026-12-14 리뷰)
        prefixes = [dong.address] if dong.address and dong.address.strip() else []
        scope_name = f'{dong.name} 안' if prefixes else f'{dong.name} 경계를 덮는 사각형'
        if not prefixes:
            notes.append(note(
                '범위',
                f'다방이 {dong.name}의 전체 주소를 주지 않아 경계를 덮는 사각형 안 분양 단지를 주소로 거르지 않고 모두 냈습니다 (다른 동 단지가 섞일 수 있습니다)',
            ))
    else:
        assert place is not None  # CLI 가 셋 중 하나를 준다
        radius = radius_km or DEFAULT_RADIUS_KM
        bbox = bbox_of(*box_around(place.lat, place.lng, radius))
        scope_name = f'{place.name} 반경 {radius:g}km (사각형)'
    filters = DabangSaleInLotsFiltersModel(
        building_type_list=[SALE_BUILDING_TYPE_BY_LABEL[label] for label in building_types or []] or list(ALL_SALE_BUILDING_TYPES),
        state_list=[SALE_STATE_BY_LABEL[label] for label in states or []] or list(ALL_SALE_STATES),
        supply_type_list=[SALE_SUPPLY_BY_LABEL[label] for label in supply_types or []] or list(ALL_SALE_SUPPLY_TYPES),
    )

    def fetch(page: int) -> DabangPage[DabangSaleItemModel] | None:
        result = client.run_request_sale_list_category_bbox_v5(
            DabangSaleListCategoryBboxV5RequestParameterModel(filters=filters, bbox=bbox, page=page)
        ).result
        if result is None or result.sale_list is None:
            return None
        return DabangPage(result.sale_list, result.total, result.has_more, result.null_items('sale_list'))

    # 쪽 수는 limit 을 24건으로 나눠 정하지 않고 limit 이 찰 때까지 받는다 (`fetch_pages`). limit 은 받은 단지 수로 센다
    pages = fetch_pages(fetch, limit)
    sales: list[DabangSaleSummary] = []
    outside = unknown_address = no_id = no_name = 0
    for item in pages.rows:
        if not item.id:
            no_id += 1
            continue
        if prefixes:
            address = normalize_address(item.address) or ''
            if not address:
                # 주소가 없는 단지는 그 동인지 알 수 없다 ('주소가 다른' 으로 세지 않는다)
                unknown_address += 1
                continue
            if not any(address == prefix or address.startswith(f'{prefix} ') for prefix in prefixes):
                outside += 1
                continue
        no_name += item.building_name is None
        sales.append(_summary(item, item.id))
    if outside:
        notes.append(note('제외', f'경계를 덮는 사각형에서 받은 단지 중 주소가 다른 {outside}곳을 뺐습니다 (뺀 만큼 다시 채우지 않음)'))
    if unknown_address and dong is not None:
        notes.append(note('제외', f'주소가 없어 {dong.name} 안인지 알 수 없는 {unknown_address}곳을 뺐습니다 (뺀 만큼 다시 채우지 않음)'))
    notes += _missing_notes(no_id, no_name)
    # 역·대학·좌표(place)는 반경 사각형이라 반경을 좁히라고 한다. 동 안은 이미 동 하나라 좁힐 범위가 없다
    notes += _sale_list_notes(pages, limit, in_box=True, narrow_end='반경' if place is not None else None)
    return DabangSaleListResult(
        scope=scope_name, total=finished_total(pages), total_approximate=True, limit=limit,
        has_more=None if pages.failed else pages.has_more, items=None if pages.failed else sales, notes=notes,
    )


def _search_region_sales(
    client: DabangClient, scope: DabangScope, filters: DabangSaleInLotsSearchFiltersModel, limit: int,
) -> DabangSaleListResult:
    """전국·시·도·시·군·구 안 분양 단지 (웹 분양 지역 목록 `list/search3`, 24곳씩). 거르지 않고 다방 목록 그대로 낸다.

    웹은 시·군·구를 고르면 시·도 코드와 시·군·구 코드를 함께 보낸다 (2026-11-13 캡처: 강남구 `state_code=11&city_code=11680`).
    두 값은 범위를 찾은 시·도 목록·시·군·구 목록(`resolve_scope`)의 `code` 다. 웹 지역 고르기도 같은 목록의 값을 보낸다.
    """
    state_code = scope.state_code if scope.kind in ('state', 'district') else None
    city_code = scope.code if scope.kind == 'district' else None
    recommended = recommended_dropped = 0

    def fetch(page: int) -> DabangPage[DabangSaleInLotsItemModel] | None:
        nonlocal recommended, recommended_dropped
        result = client.run_request_sale_in_lots_list_search3_v3(DabangSaleInLotsListSearch3V3RequestParameterModel(
            page=page, state_code=state_code, city_code=city_code, filters=filters,
        ))
        if page == 1:
            features = result.features or []
            recommended = sum(feature is not None for feature in features)
            recommended_dropped = len(features) - recommended
        # 줄 목록이 null 이면 그 쪽을 받지 못한 것이다 (0곳이면 다방은 빈 목록을 준다, 2026-11-29 실측. 예전에는 빈 쪽으로 읽었다,
        # 2026-12-14 사용자 결정). fetch_pages 가 첫 쪽이면 failed([실패]), 뒤 쪽이면 cut_short([일부])로 알린다
        if result.sale_in_lotses is None:
            return None
        return DabangPage(result.sale_in_lotses, result.total, result.has_more, result.null_items('sale_in_lotses'))

    # 지역 목록의 쪽 크기는 분양 검색 요청의 값이다 (지도 목록은 매물 목록과 같은 기본값)
    pages = fetch_pages(fetch, limit, page_size=SALE_SEARCH_PAGE_SIZE)
    notes: list[str] = []
    if recommended:
        notes.append(note('제외', f'다방 추천 칸(features) {recommended}곳은 웹 분양 목록에 없어 넣지 않았습니다'))
    if recommended_dropped:
        notes.append(null_items_note('다방 분양 추천 칸(features)', recommended_dropped))
    no_id = sum(not item.id for item in pages.rows)
    no_name = sum(bool(item.id) and item.building_name is None for item in pages.rows)
    notes += _missing_notes(no_id, no_name)
    notes += _sale_list_notes(pages, limit, in_box=False, narrow_end='지역')
    # 리뷰 오탐 (2026-12-16): 번호 없는 분양을 빼도 uncounted 로 넘기지 않는다. 이 목록은 쪽 번호로 받는 지역 목록이라 쪽끼리 겹치지 않아
    # 그 줄도 그 지역 분양 단지 하나이고(다방 total 도 센다), uncounted 는 쪽끼리 겹쳐 한 곳으로 셀 수 없는 줄(단지 지도 검색)만이다 (finished_total)
    return DabangSaleListResult(
        scope=scope.name if scope.kind == 'national' else f'{scope.name} 안', total=finished_total(pages), total_approximate=False,
        limit=limit, has_more=None if pages.failed else pages.has_more, items=None if pages.failed else [
            DabangSaleSummary(
                presale_id=item.id, name=item.building_name, **in_lots_fields(item), next_schedule=item.title, url=SALE_URL.format(item.id),
            )
            for item in pages.rows
            if item.id
        ],
        notes=notes,
    )
