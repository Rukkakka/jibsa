"""직방 service 공통(아파트 목록·묶음): 매물 ID, 묶음 ID, 카탈로그 → 매물 변환, 쪽 넘김 루프와 안내. 아파트 매물 모델은 common.models 에 있다."""

from collections.abc import Callable

from jibsa.core.address import (
    join_address,
    normalize_address,
)
from jibsa.core.korean import particle
from jibsa.core.notes import (
    NEXT_HINT,
    UPDATE_MAYBE_NEEDED,
    more_hint,
    note,
    null_items_note,
)
from jibsa.core.numbers import m2_to_pyeong
from jibsa.providers.zigbang.api.models.request.common import (
    ZigbangAptItemSource,
)
from jibsa.providers.zigbang.api.models.response.common import ZigbangItemCatalogModel
from jibsa.providers.zigbang.service.common.constants import (
    APT_CATALOG_URL,
    APT_ID_PREFIXES,
    APT_ITEM_SOURCES,
    APT_ITEM_URL,
    APT_LISTING_KIND_LABELS,
    MAX_LIST_LIMIT,
    TRADE_BY_APT_TRAN_TYPE,
    UNEXPECTED_FORMAT_TEXT,
)
from jibsa.providers.zigbang.service.common.ids import apt_complex_id
from jibsa.providers.zigbang.service.common.models import ZigbangAptListing
from jibsa.providers.zigbang.service.common.text import text_or_none

from typing import (
    Literal,
    NamedTuple,
)


def apt_catalog_id(area_ho_id: int, tran_type: str) -> str:
    """아파트 목록 줄의 `catalog_id` (`zigbang catalog` 에 넘긴다). 읽는 쪽은 `parse_catalog_id` 다."""
    return f'{area_ho_id}-{tran_type}'


def apt_listing_kind(item_type: str | None) -> str | None:
    """아파트 매물 종류 코드를 말로 바꾼다. 코드가 없으면 모름(None), 모르는 코드는 직방 코드 그대로 둔다."""
    return None if item_type is None else APT_LISTING_KIND_LABELS.get(item_type, item_type)


def apt_listing_id(item_id: int, item_source: ZigbangAptItemSource) -> str:
    """아파트 매물의 jibsa ID (목록 `id`·`listing_ids` 와 상세 `id`). 직방 매물은 숫자 그대로, 제휴 매물은 `coalition-<id>`.

    접두어를 다시 출처로 읽는 쪽은 `apt_item_source` 다 (접두어가 곧 출처 이름이다).
    """
    return f'{item_source}-{item_id}' if item_source in APT_ID_PREFIXES else str(item_id)


def apt_item_source(name: str | None) -> ZigbangAptItemSource | None:
    """출처 이름(응답의 매물 출처, 또는 ID 접두어) → 상세를 볼 수 있는 아파트 매물 출처. 그 밖의 출처(상세를 볼 수 없음)면 None."""
    return next((source for source in APT_ITEM_SOURCES if source == name), None)


def _detail_entries(catalog: ZigbangItemCatalogModel) -> list[tuple[int, ZigbangAptItemSource]]:
    """묶인 매물 중 상세를 볼 수 있는 것 (매물 ID, 출처)을 응답 순서 그대로 낸다."""
    return [
        (entry.item_id, source)
        for entry in catalog.item_id_list if (source := apt_item_source(entry.item_source)) is not None
    ]


def catalog_skip_reason(catalog: ZigbangItemCatalogModel) -> Literal['source', 'trade'] | None:
    """`catalog_to_listing` 이 None 을 돌려주는 까닭. 상세를 볼 수 있는 출처가 없으면 `source`, 거래 유형(`tranType`)을 모르면 `trade`,
    줄이 되면 None 이다. 둘 다 해당하면 `source` 다."""
    if not _detail_entries(catalog):
        return 'source'
    return 'trade' if TRADE_BY_APT_TRAN_TYPE.get(catalog.tran_type) is None else None


def catalog_to_listing(catalog: ZigbangItemCatalogModel, local1: str | None) -> ZigbangAptListing | None:
    """카탈로그 한 건을 `ZigbangAptListing` 으로 바꾼다. 상세를 볼 수 있는 매물 ID 가 없거나 거래 유형을 모르면 None (까닭은 `catalog_skip_reason`).

    `depositMin` 은 매매면 매매가, 전세·월세면 보증금이다. 묶인 매물 중 상세를 볼 수 있는 것(직방 매물, 제휴
    매물 = 집주인이 내놓은 매물이나 신규분양, 제휴는 `coalition-123` ID)을 직방 응답(`itemIdList`) 순서 그대로
    `listing_ids` 에 담고 `id` 는 그 맨 앞이다. 둘 다 `zigbang listing` 으로 상세를 볼 수 있다. 그 밖의 출처는 상세를
    볼 수 없어 뺀다. 출처로 다시 정렬하지 않는 까닭은 묶음의 `itemType`·`itemTitle`·`floor` 가 모두 `itemIdList` 맨 앞
    매물의 값이라, 응답 순서를 지켜야 `id` 가 그 값들과 같은 매물을 가리키기 때문이다 (2026-11-17 실측: 서패동(41480119)
    묶음 `itemIdList: [coalition 254486, zigbang 50026248]` 에 `itemType: partner`·숫자 층·제목이 모두 제휴 매물 것이었다).
    응답 맨 앞이 상세를 볼 수 없는 출처라 `id` 가 맨 앞 매물이 아니면 묶음 `itemType` 은 `id` 매물의 종류가 아니므로
    `listing_kind`·`title` 은 null(모름)이다 (`floor` 는 같은 호의 층이라 그대로 둔다). `itemIdList` 에 빈 항목(null)이 와서 뺐을 때도
    같다 (빈 항목이 맨 앞이었는지 알 수 없다, `catalog_null_notes` 가 안내한다). `id` 매물이 맨 앞이면 `title` 은 직방이 준 제목
    (공백뿐이면 단지 이름과 동)이다.

    `isPriceRange` 가 true 면 가격은 묶음의 최저가라 `id` 매물의 가격과 다를 수 있다 (웹 카드는 '최저가 ~').
    웹 카드는 가격 범위와 상관없이 누르면 그 호의 묶음 화면으로 가므로(2026-11-15 번들 ItemCard_AptItemCatalogCard 의
    onPress) `url` 도 호 ID 가 있으면 늘 그 화면이다. 웹 신규분양 카드는 누르면 그 매물의 상세 화면으로 가지만
    (`onPressOfferItem` → `HomeAptItemDetail`), 분양 줄의 묶음 화면 주소도 그 매물 1건과 '일반 매매가 아닌 신규분양
    매물입니다' 를 보여 줘 사실이 어긋나지 않는다. 호 ID 가 없으면 묶음 화면을 만들 수 없어 `id` 매물의 웹 페이지다.
    묶음 화면이 받는 호 ID·거래 유형은 `catalog_id` 로 낸다.

    지역 목록(`/apt/locals/{코드}/item-catalogs`)에는 신규분양 카드가 일반 매물과 같은 목록에 섞여 온다. 서버는
    `includeOfferItem` 이 없으면 `true` 와 똑같이 분양을 넣어 주고(웹 기본 화면의 '신규 분양 포함' 켠 상태와 같다),
    분양 카드도 `count`·`offset` 에 든다 (2026-11-17 실측: 파주시 41480 은 값 없음·true 608건, false 600건). 분양 카드는
    `itemType: offer` 에 출처가 `coalition` 이라 일반 제휴 매물처럼 `coalition-` 줄이 되고 `listing_kind` 가 '신규분양'
    이다 (가격은 분양가). `offerItemCount` 는 단지 요약(`/apt/danjis/{id}/item-catalogs/summary`)의 파라미터라 이 목록과
    상관없다.
    """
    entries = _detail_entries(catalog)
    trade_type = TRADE_BY_APT_TRAN_TYPE.get(catalog.tran_type)
    if not entries or trade_type is None:
        return None
    item_id, item_source = entries[0]
    listing_ids = [apt_listing_id(*entry) for entry in entries]
    # 묶음 종류는 응답 맨 앞 매물의 값이라, 그 매물이 id 가 아니면(상세를 볼 수 없는 출처) id 매물의 종류를 모른다.
    # 빈 항목을 빼고 읽었으면 지금 맨 앞이 응답 맨 앞인지 알 수 없어 마찬가지로 모른다
    leads_bundle = apt_item_source(catalog.item_id_list[0].item_source) is not None and not catalog.null_items('item_id_list')
    is_sale = trade_type == '매매'
    return ZigbangAptListing(
        source='zigbang',
        id=listing_ids[0],
        url=(
            APT_CATALOG_URL.format(catalog.area_ho_id, catalog.tran_type)
            if catalog.area_ho_id is not None
            else APT_ITEM_URL.format(item_id, item_source)
        ),
        trade_type=trade_type,
        property_type='아파트',
        title=(text_or_none(catalog.item_title) or join_address(catalog.area_danji_name, catalog.dong)) if leads_bundle else None,
        price_manwon=catalog.deposit_min if is_sale else None,
        deposit_manwon=None if is_sale else catalog.deposit_min,
        rent_manwon=catalog.rent_min if trade_type == '월세' else None,
        area_m2=catalog.size_m2,
        area_pyeong=m2_to_pyeong(catalog.size_m2),
        floor=catalog.floor,
        address=normalize_address(join_address(local1, catalog.local2, catalog.local3)),
        complex_id=apt_complex_id(catalog.area_danji_id) if catalog.area_danji_id else None,
        complex_name=join_address(catalog.area_danji_name, catalog.dong),
        supply_area_m2=catalog.size_contract_m2,
        mixed_prices=catalog.is_price_range,
        catalog_id=apt_catalog_id(catalog.area_ho_id, catalog.tran_type) if catalog.area_ho_id is not None else None,
        listing_ids=listing_ids,
        realtor_count=catalog.item_count,
        listing_kind=apt_listing_kind(catalog.item_type) if leads_bundle else None,
        pyeong_id=catalog.danji_room_type_id,
        pyeong_name=text_or_none(catalog.room_type_title.p) if catalog.room_type_title else None,
    )


def catalog_null_notes(what: str, dropped_catalogs: int, dropped_id_lists: int) -> list[str]:
    """아파트 매물 카탈로그 목록(`list`)과 카탈로그의 묶인 매물 ID 목록(`itemIdList`)에서 빈 항목(null)을 빼고 읽었을 때의 안내.

    목록에서 뺀 빈 항목(`dropped_catalogs`)은 받은 자리 수(offset·inspected)에 더해 셌다는 안내이고, 묶인 매물 ID 목록에서 뺀 빈
    항목(`dropped_id_lists`)은 그 묶음의 맨 앞 매물을 알 수 없어 `listing_kind` 를 모름(null)으로 뒀다는 안내다. 둘 다 없으면 빈 목록이다.

    Args:
        what: 사이트 이름을 붙인 목록 이름 (예: '직방 지역 아파트'). 뒤에 ' 매물'·' 묶음의 매물 ID' 가 붙는다.
        dropped_catalogs: 카탈로그 목록에서 뺀 빈 항목 수 (받은 쪽 전부의 합).
        dropped_id_lists: 카탈로그의 묶인 매물 ID 목록에서 뺀 빈 항목 수 (받은 카탈로그 전부의 합).
    """
    notes: list[str] = []
    if dropped_catalogs:
        notes.append(null_items_note(f'{what} 매물', dropped_catalogs))
    if dropped_id_lists:
        notes.append(null_items_note(f'{what} 묶음의 매물 ID', dropped_id_lists, ('listing_kind', 'title')))
    return notes


class CatalogPage(NamedTuple):
    """카탈로그 목록 한 쪽 (`scan_catalogs` 의 `fetch` 가 돌려준다). 지역 목록과 단지 목록의 응답 모양을 같은 꼴로 맞춘다."""

    catalogs: list[ZigbangItemCatalogModel]
    null_catalogs: int
    total: int | None
    local1: str | None


# 훑기를 멈춘 까닭: limit(조회 예산을 다 씀) / end(직방이 알린 전체 수까지 받음) / empty(빈 쪽) / short(전체 수를 모르는데 쪽이 덜 참)
CatalogStop = Literal['limit', 'end', 'empty', 'short']


class CatalogScan(NamedTuple):
    """`scan_catalogs` 의 결과.

    Attributes:
        listings: 줄로 바꿔 `accept` 를 통과한 매물 (앞 `limit` 건).
        local3s: `listings` 와 같은 순서의 카탈로그 동 이름 (`local3`, 빈 글자·없음은 None).
        inspected: 받은 자리 수 (조회 예산. 빈 항목 자리 포함).
        offset: 다음에 받을 직방 offset (시작 offset + 받은 자리 수).
        total: 직방이 알린 전체 수 (`count`·`totalCount`). 주지 않았는데 첫 쪽부터 끝까지 받았고 빈 항목을 빼지 않았으면 받은 자리 수,
            그 밖은 None.
        total_missing: 직방이 전체 수를 주지 않았는지 (마지막으로 받은 쪽의 전체 수가 없음). `total` 을 받은 수로 냈어도 True 다.
        reported_total: 직방이 받은 자리 수(빈 항목 포함)보다 작은 전체 수를 줘 `total` 을 모름으로 둔 그 수. 어긋나지 않았으면 None.
        dropped_catalogs: 목록에서 뺀 빈 항목 수.
        dropped_id_lists: 카탈로그의 묶인 매물 ID 목록에서 뺀 빈 항목 수.
        no_source: 상세를 볼 수 있는 출처가 없어 뺀 카탈로그 수.
        unknown_trade: 거래 유형(`tranType`)을 몰라 뺀 카탈로그 수.
        filtered: `accept` 가 거절해 뺀 줄 수.
        stop: 훑기를 멈춘 까닭.
    """

    listings: list[ZigbangAptListing]
    local3s: list[str | None]
    inspected: int
    offset: int
    total: int | None
    total_missing: bool
    reported_total: int | None
    dropped_catalogs: int
    dropped_id_lists: int
    no_source: int
    unknown_trade: int
    filtered: int
    stop: CatalogStop

    @property
    def stalled(self) -> bool:
        """직방이 전체 수보다 적게 주고 빈 쪽을 줘서 멈췄는지 (서버가 더 있다면서 주지 않음)."""
        return self.stop == 'empty' and self.total is not None and self.offset < self.total

    @property
    def has_more(self) -> bool | None:
        """같은 조건으로 더 받을 매물이 있는지 (결과의 `has_more`). 조회 예산에서 멈췄는데 전체 수를 모르면 None(모름)이다."""
        if self.stop == 'limit':
            return None if self.total is None else self.offset < self.total
        return False


def scan_catalogs(
    fetch: Callable[[int, int], CatalogPage],
    accept: Callable[[ZigbangAptListing], bool],
    *,
    limit: int,
    page_size: int,
    start_offset: int = 0,
) -> CatalogScan:
    """카탈로그 목록을 `limit` 자리까지 쪽으로 넘기며 받아 줄로 바꾼다 (지역 아파트 목록·단지 매물 목록이 함께 쓴다).

    직방 offset 은 빈 항목(null)도 한 자리로 세므로 빼고 읽어도 받은 자리 수(`offset`·`inspected`)에 더해 센다 (같은 매물을 다시 받거나
    일찍 멈추지 않게). 아래 중 하나면 멈춘다 (앞의 것이 먼저): 받은 자리가 0(빈 쪽) / 받은 수가 직방이 알린 전체 수에 닿음 /
    `inspected >= limit` / 전체 수를 모르는데 쪽이 덜 참 (받은 자리 수 < 요청한 쪽 크기). 전체 수를 주지 않았어도 첫 쪽부터 빈 쪽·덜 찬 쪽까지
    받았고 빈 항목을 빼지 않았으면 `total` 은 받은 자리 수다. 직방이 준 전체 수가 이번 호출에서 받은 자리 수보다 작으면 어긋난 값이라 그 수로 멈추거나
    `total` 로 내지 않고 모름으로 두며(`reported_total`), 받은 자리 수로 채우지도 않는다 (`region-ranking` 의 순위 수와 같다, contract-22).

    Args:
        fetch: (직방 offset, 요청할 쪽 크기)로 한 쪽을 받는다. 요청 모델이 소스마다 달라 부르는 쪽이 만든다.
        accept: 줄 하나를 목록에 넣을지. 거절한 수는 `filtered` 다 (지역 목록은 전용면적 조건, 단지 매물은 같은 `id` 중복).
        limit: 조회 예산 (받는 자리 수 상한).
        page_size: 한 번에 요청하는 쪽 크기 상한.
        start_offset: 이어 받기(`--next`)의 시작 offset.
    """
    listings: list[ZigbangAptListing] = []
    local3s: list[str | None] = []
    total: int | None = None
    reported_total: int | None = None
    offset = start_offset
    inspected = 0
    dropped_catalogs = 0
    dropped_id_lists = 0
    no_source = 0
    unknown_trade = 0
    filtered = 0
    stop: CatalogStop = 'limit'
    while inspected < limit:
        size = min(page_size, limit - inspected)
        page = fetch(offset, size)
        total = page.total
        received = len(page.catalogs) + page.null_catalogs
        dropped_catalogs += page.null_catalogs
        dropped_id_lists += sum(catalog.null_items('item_id_list') for catalog in page.catalogs)
        inspected += received
        offset += received
        if total is not None and total < offset - start_offset:
            reported_total = total
        if reported_total is not None:
            # 한 번 어긋난 전체 수는 뒤 쪽이 다른 수를 줘도 믿지 않는다
            total = None
        for catalog in page.catalogs:
            listing = catalog_to_listing(catalog, page.local1)
            if listing is None:
                if catalog_skip_reason(catalog) == 'trade':
                    unknown_trade += 1
                else:
                    no_source += 1
            elif accept(listing):
                listings.append(listing)
                local3s.append(text_or_none(catalog.local3))
            else:
                filtered += 1
        if not received:
            stop = 'empty'
        elif total is not None and offset >= total:
            stop = 'end'
        elif inspected >= limit:
            stop = 'limit'
        elif total is None and received < size:
            stop = 'short'
        else:
            continue
        break
    total_missing = total is None and reported_total is None
    # 첫 쪽부터 빈 쪽·덜 찬 쪽까지 받았고 빈 항목을 빼지 않았으면 받은 자리 수가 전체 수다. 이어 받기는 앞 쪽의 빈 항목을 몰라 세지 않는다
    if total_missing and stop in ('empty', 'short') and start_offset == 0 and not dropped_catalogs:
        total = offset
    return CatalogScan(
        listings[:limit], local3s[:limit], inspected, offset, total, total_missing, reported_total, dropped_catalogs, dropped_id_lists, no_source, unknown_trade, filtered, stop,
    )


def catalog_scan_notes(
    scan: CatalogScan,
    *,
    list_name: str,
    limit: int,
    resumable: bool,
    resumed: bool,
    filtered_reason: str | None,
    narrow: str,
) -> list[str]:
    """`scan_catalogs` 결과의 안내: 쪽 넘김(`apt_pagination_notes`), 빈 항목, 뺀 이유별 `[제외]`, 전체 수를 모르거나 직방이 매물을 덜 줬다는 `[참고]`.

    Args:
        scan: `scan_catalogs` 의 결과.
        list_name: 목록 이름 ('지역 아파트'·'단지'). 빈 항목 안내는 '직방 지역 아파트 매물', 전체 수 안내는 '지역 아파트 매물' 로 쓴다.
        limit: 조회한 `--limit`.
        resumable: 결과의 `next` 로 이어 받을 수 있는지 (더 있는지 모를 때도 `--limit` 에서 멈췄으면 이어 받는다).
        resumed: 이어 받은 결과인지.
        filtered_reason: `accept` 가 거절하는 이유 (예: '전용면적 조건 불일치'). 거절할 일이 없으면 None.
        narrow: 더 남았을 때 좁히라고 권할 것 (`apt_pagination_notes`).
    """
    unlisted = scan.no_source + scan.unknown_trade
    notes = apt_pagination_notes(
        len(scan.listings), limit, scan.inspected, has_more=scan.has_more, stalled=scan.stalled, resumable=resumable, resumed=resumed,
        dropped=scan.dropped_catalogs, unlisted=unlisted, filtered_reason=filtered_reason, narrow=narrow,
    ) + catalog_null_notes(f'직방 {list_name}', scan.dropped_catalogs, scan.dropped_id_lists)
    if scan.unknown_trade:
        notes.append(note(
            '제외', f'직방이 jibsa 가 모르는 거래 유형으로 준 매물 묶음 {scan.unknown_trade}건은 뺐습니다. {UPDATE_MAYBE_NEEDED}',
        ))
    if scan.no_source:
        notes.append(note('제외', f'상세를 볼 수 없는 출처의 매물 묶음 {scan.no_source}건을 뺐습니다'))
    if scan.total_missing:
        total_text = ' 을 모릅니다' if scan.total is None else ' 은 끝까지 받은 수입니다'
        notes.append(note('참고', f'직방이 {list_name} 매물 전체 수를 주지 않아 total{total_text}. {UNEXPECTED_FORMAT_TEXT}'))
    elif scan.reported_total is not None:
        notes.append(note(
            '참고', f'직방이 {list_name} 매물 전체 수를 {scan.reported_total}건이라면서 그보다 많이 줘 total 을 모릅니다. {UNEXPECTED_FORMAT_TEXT}',
        ))
    elif scan.stalled:
        notes.append(note(
            '참고', f'직방이 전체 {scan.total}건이라면서 {scan.offset}건 뒤로 매물을 더 주지 않아 받은 데까지입니다. {UNEXPECTED_FORMAT_TEXT}',
        ))
    return notes


def apt_pagination_notes(
    returned: int,
    limit: int,
    inspected: int,
    *,
    # 리뷰 오탐 (2026-12-16): 부르는 곳은 catalog_scan_notes 하나이고 scan.has_more 를 넘긴다. 빠뜨려야만 생기는 문제다
    has_more: bool | None = False,
    stalled: bool,
    resumable: bool = False,
    resumed: bool = False,
    dropped: int,
    unlisted: int,
    filtered_reason: str | None,
    narrow: str,
) -> list[str]:
    """실제로 받은 원본 매물 수를 조회 예산으로 세고 추가 조회 없이 안내한다.

    `has_more` 는 같은 조건으로 더 받을 매물이 남았다는 뜻이다 (결과의 `has_more`). 그러면 '이 N건이 전부' 라고 하지
    않는다 (2026-10-17 리뷰: 반경 안 단지 204곳 중 30곳만 훑은 결과에 '전부입니다' 와 '30곳만 조회' 가 함께 나갔다).
    더 있다는 안내도 이 값으로만 정한다. 서버 수(total)는 받은 뒤 뺀 매물까지 세어 돌려준 수와 견주면, 다 받고 일부를
    뺐을 뿐인데도 '더 있다' 고 했다 (2026-10-23 리뷰: 단지 매물 3건 중 1건을 뺀 --limit 3 에 has_more false 와 '[일부]').
    `has_more` 가 None(직방이 전체 수를 주지 않아 더 있는지 모름)이거나 `stalled`(직방이 전체 수보다 적게 주고 빈 쪽을 줘 멈춤, 호출한
    쪽이 `[참고]` 로 따로 알린다)면 서버가 더 줄 것이 없다고 안 것이 아니므로 '전부'·'더 받을 매물 없음'·`[일부]` 를 내지 않는다.
    당근 `listing_budget_notes`·네이버의 같은 역할 함수와 문구는 비슷하지만 공통 헬퍼로 합치지 않는다. 제외 수를 세는
    방식(직방 받은 수 − 반환 수, 네이버 min(받은 수, limit) − 반환 수, 당근 eligible)과 더 받을 매물 판단(당근 has_more,
    네이버 truncated)이 소스마다 달라 합치면 그 옵션을 모두 받는 함수가 된다.
    `resumable` 이면 결과의 `next` 로 이어 받으라고 권하고, `resumed`(이어 받은 결과)면 '전부' 대신 '남은 매물' 이라 한다.
    `dropped` 는 `inspected` 중 빈 항목(null)으로 와서 빼고 읽은 수, `unlisted` 는 상세를 볼 수 없는 출처이거나 거래 유형을 몰라 줄이 되지
    못해 호출한 쪽이 이유별로 따로 알리는 수다. 둘 다 예산(`inspected`)에는 세지만 `[제외]` 의 '`filtered_reason` 을 빼고' 수에서는
    뺀다 (빈 항목은 `catalog_null_notes` 가 따로 알린다. 넣으면 다른 이유로 뺀 것을 그 이유로 뺀 것처럼 읽힌다). 빈 항목을 뺐으면 뺀
    자리가 무엇이었는지 몰라 '전부' 라고 하지 않고 빈 항목을 빼고 받은 수만 알린다.
    `filtered_reason` 은 그 명령에서 줄을 빼는 이유다 (지역 목록은 전용면적 조건을 줬을 때만 '전용면적 조건 불일치', 단지 매물은 '같은 매물
    중복'). 줄을 뺄 일이 없으면 None. 빠뜨리면 없는 이유를 말하는 틀린 안내가 나가므로 기본값을 두지 않는다.
    `narrow` 는 더 남았을 때 좁히라고 권할 것이다 (`more_hint`). 동·구 검색은 '조건·지역', 반경 검색은 '조건·반경', 단지
    하나의 매물은 좁힐 지역이 없어 그 단지 매물의 조건만 준다 (2026-11-10 리뷰·실측: 헬리오시티 apt-38487 434건 --limit 120
    에 '조건·지역을 좁히세요'). 빠뜨리면 틀린 말이 나가므로 기본값을 두지 않는다 (네이버 `pagination_notes` 와 같다).
    """
    notes: list[str] = []
    # 빈 항목과 이유별로 따로 알리는 자리를 뺀 실제 줄 후보 수. 예산을 다 썼는지는 아래에서 `inspected` 로 본다
    received = inspected - dropped - unlisted
    # 서버가 더 줄 것이 없다고 아는 경우 (마지막 쪽·빈 쪽·짧은 쪽). 직방이 더 있다면서 주지 않았거나(stalled) 더 있는지 모르면(None) 아니다
    settled = has_more is False and not stalled
    if returned < limit:
        if received > returned:
            reason = f'{filtered_reason}{particle(filtered_reason, "을/를")} 빼고 ' if filtered_reason else ''
            tail = '(뺀 만큼 다시 채우지 않음)' if has_more else '(더 받을 매물 없음)' if settled else ''
            notes.append(note('제외', f'{received}건을 받아 {reason}{returned}건입니다' + (f' {tail}' if tail else '')))
        elif settled:
            if dropped:
                # 빈 항목을 빼고 읽었으면 서버가 센 전체 수를 모르는데 '전부' 라고 하면 뺀 자리까지 없는 것처럼 읽힌다
                kept = '이어 받은' if resumed else '받은'
                notes.append(
                    f'빈 항목을 빼고 {kept} 매물은 {returned}건이고, 더 받을 매물은 없습니다'
                    if returned else f'빈 항목을 빼면 {kept} 매물이 없고, 더 받을 매물은 없습니다'
                )
            else:
                # 0건이면 '이 0건이 전부입니다' 대신 없다고 한다 (2026-11-11 LLM 사용 시험: 네이버·당근·직방이 같은 꼴로 냈다)
                what = '남은' if resumed else '조건에 맞는'
                notes.append(f'{what} 매물은 이 {returned}건이 전부입니다' if returned else f'{what} 매물이 없습니다')
    # 리뷰 오탐 (2026-12-17): has_more 가 None 이어도 이어 받을 수 있으면(결과가 next 를 낸다) '더 있을 수 있습니다' [일부] 를 낸다.
    # 이어 받을 수 없는데 None 이면 [일부] 를 내지 않는다 (아래 elif 는 has_more 가 참일 때만. output-contract.md 는 has_more 가 true
    # 이면 [일부] 를 요구할 뿐 null 일 때 막지 않는다). 직방이 전체 수를 주지 않았다는 것은 `total_missing` 의 [참고] 가 알린다
    if resumable:
        # 더 있는지 모르는데(None) 이어 받을 수 있으면 더 있다고 단정하지 않는다
        notes.append(note('일부', f"매물이 더 {'있습니다' if has_more else '있을 수 있습니다'}. {NEXT_HINT}"))
    elif limit >= MAX_LIST_LIMIT and has_more:
        notes.append(note('일부', more_hint(limit, MAX_LIST_LIMIT, narrow)))
    elif inspected >= limit and has_more:
        notes.append(note('일부', f'매물이 더 있습니다. {more_hint(limit, MAX_LIST_LIMIT, narrow)}'))
    return notes
