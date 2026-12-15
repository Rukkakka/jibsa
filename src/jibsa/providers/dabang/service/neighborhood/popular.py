"""동 안 인기 매물 (region-popular-listings)."""
from jibsa.core.listing import (
    Listing,
    listing_as,
)
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    limit_notes,
    note,
    null_items_note,
)
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.neighborhood.popular import (
    POPULAR_ROOM_PAGE_LIMIT,
    DabangRegionInfoRoomRegionalPopularRoomV5RequestParameterModel,
)
from jibsa.providers.dabang.service.common.constants import (
    POPULAR_BUILDING_BY_LABEL,
    ListingKind,
)
from jibsa.providers.dabang.service.common.paging import (
    more_after,
    unknown_more_note,
)
from jibsa.providers.dabang.service.common.room import (
    room_item_to_listing,
    unreadable_note,
)
from jibsa.providers.dabang.service.neighborhood.constants import (
    POPULAR_KIND_BY_BUILDING,
    POPULAR_KIND_BY_ROOM_TYPE,
    POPULAR_MAX_LIMIT,
    POPULAR_PRICE_BY_TRADE,
    POPULAR_VILLA_ROOM_SUFFIX,
)
from jibsa.providers.dabang.service.neighborhood.models.popular import (
    DabangPopularResult,
    DabangRankedListing,
)
from jibsa.providers.dabang.service.region.models import DabangDong


def get_popular_listings(
    client: DabangClient,
    dong: DabangDong,
    *,
    building_types: list[str],
    trade_types: list[str],
    limit: int,
) -> DabangPopularResult:
    """동 안 인기 매물 (다방 선호도 높은 순, 50건마다 요청 1회).

    매물 유형을 하나만 고르면 그 유형으로, 여럿이면 칸의 표시로 `property_type` 을 붙인다 (방 개수 '원룸'·'투룸' 표시는 빌라, 그 밖의 표시는 그 글자, 표시가 없으면 유형·면적이 null).
    """
    place, gid = dong
    labels = building_types or list(POPULAR_BUILDING_BY_LABEL)
    kind: ListingKind | None = POPULAR_KIND_BY_BUILDING[labels[0]] if len(labels) == 1 else None
    listings: list[Listing] = []
    received = unreadable = dropped = 0
    total: int | None = None
    has_more: bool | None = False
    page = 1
    # 첫 쪽을 못 받았다 (결과가 0건이어도 다방은 result 를 null 로 주지 않고 빈 list 를 준다. 2026-11-29 실측)
    failed = False
    # 앞 쪽이 hasMore 인데 다음 쪽을 못 받아 멈췄다
    cut_short = False
    # 다방은 (page - 1) × limit 번째부터 준다. 쪽마다 크기를 바꾸면 앞 쪽과 겹쳐 쪽 크기를 고정하고 넘치는 건 자른다
    # (2026-10-25 실측: 50건 다음 20건을 물으니 21~40위를 다시 줬다)
    page_size = min(POPULAR_ROOM_PAGE_LIMIT, limit)
    while received < limit:
        result = client.run_request_region_info_room_regional_popular_room_v5(
            DabangRegionInfoRoomRegionalPopularRoomV5RequestParameterModel(
                region_gid=gid,
                building_category_list=[POPULAR_BUILDING_BY_LABEL[label] for label in labels],
                price_type_list=[POPULAR_PRICE_BY_TRADE[trade] for trade in trade_types or POPULAR_PRICE_BY_TRADE],
                limit=page_size,
                page=page,
            )
        ).result
        # 목록(list)이 null 이어도 못 받은 것이다 (0건이면 다방은 빈 목록을 준다)
        if result is None or result.list_ is None:
            failed = page == 1
            cut_short = not failed
            break
        total = result.total if total is None else total
        rows = result.list_[:limit - received]
        # 이 쪽에서 빈 항목을 뺐으면 어느 자리가 빠졌는지 몰라 쪽 안 순위를 셀 수 없다 (다음 쪽은 쪽 번호로 세어 영향이 없다)
        page_dropped = result.null_items('list_')
        dropped += page_dropped
        for index, item in enumerate(rows):
            received += 1
            label = (item.room_type_name or '').partition('•')[0].strip()
            item_kind: ListingKind | None = kind or POPULAR_KIND_BY_ROOM_TYPE.get(label) or ('villa' if label.endswith(POPULAR_VILLA_ROOM_SUFFIX) else None)
            # 인기 매물 칸에는 동 번호(gid)가 없다 (모두 그 동 매물이다). 동 번호 자리 0 에 찾은 동 주소를 두어 주소를 채운다
            # 유형을 모르는 매물(표시 없음)은 유형·면적·공급면적을 모름(null)으로 두고, 방 개수가 아닌 그 밖의 표시는 그 글자로 읽는다
            listing = room_item_to_listing(item, item_kind or 'room', addresses={0: place.address or place.name})
            if listing is None:
                unreadable += 1
                continue
            # 순위는 받은 수가 아니라 읽은 쪽과 칸으로 센다. 다방이 한 쪽을 덜 채워도 다음 쪽은 (page - 1) × 쪽 크기 번째부터라
            # 받은 수로 세면 그 뒤 순위가 앞으로 당겨진다
            listings.append(listing_as(
                DabangRankedListing, listing, rank=None if page_dropped else (page - 1) * page_size + index + 1,
            ))
        # 잘라 낸 줄이 있으면 더 있고, 빈 쪽이면 hasMore 가 와도 더 없다. 빈 항목만 온 쪽은 빈 쪽이 아니라 뺀 칸을 더해 센다.
        # 다방이 hasMore 를 주지 않으면 None 이고 거기서 멈춘다 (`more_after`)
        has_more = more_after(result.has_more, len(result.list_) + page_dropped, cut=len(result.list_) - len(rows))
        if has_more is not True:
            break
        page += 1
    notes: list[str] = []
    if failed:
        notes.append(note('실패', f'다방이 인기 매물을 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
        return DabangPopularResult(
            region=place, total=None, total_approximate=False, limit=limit, has_more=None, items=None, notes=notes,
        )
    notes += unreadable_note(unreadable)
    if dropped:
        notes.append(null_items_note('다방 인기 매물', dropped, ('rank',)))
    # 동 하나(resolve_dong)의 순위라 좁힐 지역이 없어 이 명령의 -t·--trade 만 권한다 (2026-11-10 리뷰·실측: 역삼동 --limit 100
    # 600건에 '조건·지역을 좁히세요'). 이미 하나씩 골랐으면 더 좁힐 조건이 없어 권하지 않고, 한쪽만 골랐으면 다른 쪽만 권한다
    one_building = len(building_types or []) == 1
    one_trade = len(trade_types or []) == 1
    narrow = (
        None if one_building and one_trade
        else '거래 유형 조건' if one_building
        else '매물 유형 조건' if one_trade
        else '매물 유형·거래 유형 조건'
    )
    if cut_short:
        notes.append(note(
            '일부', f'다방이 다음 쪽 결과를 주지 않아 {received}건에서 멈췄습니다 (요청 {limit}건, 다방은 더 있다고 했음). 다시 찾아 보세요',
        ))
    elif has_more is None:
        notes.append(unknown_more_note())
    else:
        notes += limit_notes(
            total, len(listings), limit, max_limit=POPULAR_MAX_LIMIT, order='선호도 높은', narrow=narrow,
            inspected=received, has_more=has_more,
        )
    # 다방이 total 을 주지 않았어도 끝까지 받았으면(더 없음, 멈춤·빈 항목 없음) 받은 수가 전체다 (체크리스트 contract-22)
    if total is None and has_more is False and not cut_short and not dropped:
        total = received
    return DabangPopularResult(region=place, total=total, total_approximate=False, limit=limit, has_more=has_more, items=listings, notes=notes)
