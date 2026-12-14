"""구 안 인기 매물 순위의 조회·변환 함수. 모델은 같은 폴더의 models 에 있다."""

from jibsa.core.listing import listing_as
from jibsa.core.notes import (
    note,
    null_items_note,
)
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.api.models.request.popular import (
    DaangnGetViewRankingArticlesRequestPayloadModel,
)
from jibsa.providers.daangn.api.models.response.common import DaangnArticleModel
from jibsa.providers.daangn.service.common.constants import SALES_TYPE_BY_PROPERTY_TYPE
from jibsa.providers.daangn.service.common.listing import (
    article_to_listing,
    complex_building_notes,
    is_available,
    listing_budget_notes,
    no_trade_notes,
)
from jibsa.providers.daangn.service.common.models import DaangnRegion
from jibsa.providers.daangn.service.common.response import unwrap_graphql
from jibsa.providers.daangn.service.popular.constants import POPULAR_MAX_LIMIT
from jibsa.providers.daangn.service.popular.models import (
    DaangnPopularListingsResult,
    DaangnRankedListing,
)
from jibsa.providers.daangn.service.region.area import with_center_sido


def list_popular_listings(
    client: DaangnClient,
    region: DaangnRegion,
    *,
    property_type: str | None = None,
    limit: int = POPULAR_MAX_LIMIT,
) -> DaangnPopularListingsResult:
    """동이 속한 구에서 조회수 많은 매물 (`getViewRankingArticles`, 요청 1회). 웹처럼 30위까지다 (`POPULAR_MAX_LIMIT`).

    웹 순위 화면(`PopularArticleRankingPanel`)은 탭 없이 URL(`popular_articles=<지역 ID>:<종류>`)로 종류 하나를 받아
    `salesTypes:[종류]` 로 부르고, 종류는 원룸·투룸·아파트·오피스텔만 받는다 (`POPULAR_PROPERTY_TYPES`, 그 밖은 화면을 열지
    않는다. 이 종류만 주는 것은 CLI 의 `--type` 이 검사한다). 종류를 주지 않으면 빈 목록(전체)을 보낸다. 웹에는 전체 순위 화면이 없지만(홈 CEO 그리드만 구 ID·전체·12건)
    서버가 받아 구 전체 순위를 주어 남겨 둔다 (2026-11-12 번들 대조). 받은 매물 수로 예산을 세고, 거래 불가·거래 조건이 없어 뺀 매물은
    다시 채우지 않는다.

    Raises:
        FeedQueryRejectedError: 쿼리 해시가 거절됐을 때.
        JibsaError: 그 밖의 GraphQL 에러면 UPSTREAM_ERROR.
    """
    response = client.run_request_get_view_ranking_articles(
        DaangnGetViewRankingArticlesRequestPayloadModel(
            region_id=region.region_id,
            sales_types=[SALES_TYPE_BY_PROPERTY_TYPE[property_type]] if property_type else [],
            limit=limit,
        )
    )
    ranking = unwrap_graphql(response, response.data.get_view_ranking_articles if response.data else None, '인기 매물', conditions=False)
    if ranking.articles is None:
        raise ValueError('인기 매물 목록이 없습니다 (null)')
    articles = ranking.articles[:limit]
    # 매물 ID 가 없는 카드는 가리킬 수 없어 빈 항목처럼 뺀다
    usable = [article for article in articles if article.original_id]
    # 서버는 빈 항목(null)도 한 순위로 세어 limit 건까지 준다. 빼고 읽은 수를 받은 자리에 더하고, 순위는 자리를 알 수 없어 모두 모른다 (null)
    dropped = ranking.null_items('articles') + (len(articles) - len(usable))
    # 순위는 그 동이 속한 구 안이라 카드는 모두 그 구 매물이다. 구 이름은 그 동의 시·도로 미리 채워 시·도를 따로 찾지 않는다
    # (`search_dong` 과 같다). 예전에는 카드마다 구 이름으로 찾아 여러 시·도에 있는 구 이름이면 그 이름 검색을 끝까지 받았다
    # (2026-11-13 리뷰·실측: '서울 중구 명동2가' 가 요청 5회. 도움말은 2회). 세종은 구가 없어(sigungu '') `with_center_sido` 가 채운다
    sido_cache: dict[tuple[str, str], str | None] = {(region.sigungu, ''): region.sido} if region.sigungu else {}
    listings: list[DaangnRankedListing] = []
    shown: list[DaangnArticleModel] = []
    for rank, article in enumerate(usable, start=1):
        if not is_available(article):
            continue
        listing = article_to_listing(with_center_sido(client, article, region, sido_cache), None)
        if listing is not None:
            listings.append(listing_as(DaangnRankedListing, listing, rank=None if dropped else rank))
            shown.append(article)
    # 서버가 순위를 limit 건에서 잘라 주므로 limit 건을 다 받았으면 뒤 순위가 남아 있다 (2026-10-14 실측: 역삼동
    # --limit 30 에서 30건을 받고 1건을 빼자 '더 조회할 매물이 없습니다' 라고 했다). 웹 순위 끝(30위)까지 받았으면 더 없다.
    # `[일부]` 안내(`listing_budget_notes`)와 `has_more` 가 같은 값을 쓴다
    has_more = len(usable) + dropped >= limit and limit < POPULAR_MAX_LIMIT
    return DaangnPopularListingsResult(
        region=region,
        # 더 있을 수 있거나 빈 항목을 뺐으면 순위 수를 알 수 없다
        total=None if has_more or dropped else len(usable),
        total_approximate=False,
        limit=limit,
        has_more=has_more,
        items=listings,
        # 순위 범위는 동이 속한 구다. 세종은 시·군·구가 없어(sigungu '') 그 동 안에서만 매긴다 (2026-10-11 실측: 새롬동 7건·
        # 아름동 4건·반곡동 1건·소담동 0건이 모두 그 동 매물. 자곡동은 강남구 다른 동 매물 28건)
        notes=[
            note('범위', f'순위는 {region.sigungu} 전체 조회수 기준입니다') if region.sigungu
            else note('범위', f'구가 없는 지역이라 순위는 {region.dong} 안 조회수 기준입니다')
        ]
        + listing_budget_notes(
            limit, len(usable) + dropped, len(listings), max_limit=POPULAR_MAX_LIMIT,
            has_more=has_more, narrow=None, dropped=dropped,
        )
        # 아는 거래(매매·전세·월세·단기임대·연세)가 없는 매물만 빠진다. 예전에는 연세를 빼 제주 순위가 크게 비었다 (2026-11-12 실측:
        # 연동 30위 중 12건이 연세만 있어 빠졌다)
        + no_trade_notes(usable)
        + complex_building_notes(shown)
        + ([null_items_note('당근 인기 매물', dropped, ('rank', 'total'))] if dropped else []),
    )
