from functools import cached_property

from httpx import (
    AsyncClient,
    Client,
)
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
)

from jibsa.core.http.client import (
    BaseHTTPClient,
    create_base_url,
)
from jibsa.core.http.errors import raise_for_status
from jibsa.core.http.retry import (
    log_retry_before_sleep,
    should_retry_idempotent,
    wait_retry_after,
)
from jibsa.core.ratelimit import RateLimitPolicy
from jibsa.providers.zigbang.api.models.request.apt.detail import (
    ZigbangItemCatalogsHoInfoRequestParameterModel,
    ZigbangItemCatalogsItemsRequestParameterModel,
    ZigbangItemCatalogsRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.apt.search import (
    ZigbangLocalsItemCatalogsRequestParameterModel,
    ZigbangLocalsPolygonRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.common import (
    ZigbangDanjisRequestParameterModel,
    ZigbangItemsListV1RequestPayloadModel,
)
from jibsa.providers.zigbang.api.models.request.complex.common import (
    ZigbangDanjisItemCatalogsRequestParameterModel,
    ZigbangDanjisRoomTypesRequestParameterModel,
    ZigbangItemsOfficetelsBuildingV1RequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.complex.info import (
    ZigbangDanjisSchoolsRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.complex.search import (
    ZigbangDanjisDetailsRequestParameterModel,
    ZigbangDanjisIdsRequestParameterModel,
    ZigbangSchoolsRequestParameterModel,
    ZigbangSubwaysRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.complex.trend import (
    ZigbangDanjisPriceChartRelatedDanjisRequestParameterModel,
    ZigbangDanjisPriceChartRequestParameterModel,
    ZigbangDanjisRoomTypesPriceChartRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.local.info import (
    ZigbangLocalsPynChartPriceRequestParameterModel,
    ZigbangLocalsRequestParameterModel,
    ZigbangLocalsTotalHouseholdsTimeRequestParameterModel,
    ZigbangLocalsTotalPeopleTimeRequestParameterModel,
    ZigbangLocalsTradingVolumeChartRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.local.ranking import (
    ZigbangLocalsDanjiRankingRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.local.trades import (
    ZigbangLocalsTradingHistoriesRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.real_price import (
    ZigbangDanjisRoomTypesRtPricesRequestParameterModel,
    ZigbangDanjisRtPricesRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.region import (
    ZigbangLocalPolygonV2RequestParameterModel,
    ZigbangSearchV2RequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.room.common import (
    ZigbangItemsDetailV1RequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.room.detail import (
    ZigbangBlsRtsV2RequestParameterModel,
    ZigbangBlsSchoolZonesV1RequestParameterModel,
    ZigbangItemsV3RequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.room.search import (
    ZigbangItemsOfficetelsV1RequestParameterModel,
    ZigbangItemsOneroomsV1RequestParameterModel,
    ZigbangItemsSubwaysOfficetelsV1RequestParameterModel,
    ZigbangItemsSubwaysOneroomsV1RequestParameterModel,
    ZigbangItemsSubwaysVillasV1RequestParameterModel,
    ZigbangItemsVillasV1RequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.stay.common import (
    ZigbangGuestItemsByIdsRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.stay.detail import (
    ZigbangGuestItemsHostRequestParameterModel,
    ZigbangGuestItemsRequestParameterModel,
    ZigbangGuestItemsReviewsRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.stay.search import (
    ZigbangGuestItemsMarkersRequestParameterModel,
    ZigbangGuestItemsSearchRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.request.store import (
    ZigbangStoreArticleStoresListV2RequestPayloadModel,
    ZigbangStoreArticleStoresV2RequestPayloadModel,
    ZigbangStoreArticleStoreV2RequestParameterModel,
)
from jibsa.providers.zigbang.api.models.response.apt.detail import (
    ZigbangItemCatalogsHoInfoResponseModel,
    ZigbangItemCatalogsItemsResponseModel,
    ZigbangItemCatalogsResponseModel,
)
from jibsa.providers.zigbang.api.models.response.apt.search import (
    ZigbangLocalsItemCatalogsResponseModel,
    ZigbangLocalsPolygonResponseModel,
)
from jibsa.providers.zigbang.api.models.response.common import (
    ZigbangDanjisResponseModel,
    ZigbangItemsListV1ResponseModel,
)
from jibsa.providers.zigbang.api.models.response.complex.common import (
    ZigbangDanjisItemCatalogsResponseModel,
    ZigbangDanjisRoomTypesResponseModel,
    ZigbangItemsOfficetelsBuildingV1ResponseModel,
)
from jibsa.providers.zigbang.api.models.response.complex.info import (
    ZigbangDanjisSchoolsResponseModel,
)
from jibsa.providers.zigbang.api.models.response.complex.search import (
    ZigbangDanjisDetailsResponseModel,
    ZigbangDanjisIdsResponseModel,
    ZigbangSchoolsResponseModel,
    ZigbangSubwaysResponseModel,
)
from jibsa.providers.zigbang.api.models.response.complex.trend import (
    ZigbangDanjisPriceChartRelatedDanjisResponseModel,
    ZigbangDanjisPriceChartResponseModel,
    ZigbangDanjisRoomTypesPriceChartResponseModel,
)
from jibsa.providers.zigbang.api.models.response.local.info import (
    ZigbangLocalsPynChartPriceResponseModel,
    ZigbangLocalsResponseModel,
    ZigbangLocalsTotalHouseholdsTimeResponseModel,
    ZigbangLocalsTotalPeopleTimeResponseModel,
    ZigbangLocalsTradingVolumeChartResponseModel,
)
from jibsa.providers.zigbang.api.models.response.local.ranking import (
    ZigbangLocalsDanjiRankingResponseModel,
)
from jibsa.providers.zigbang.api.models.response.local.trades import (
    ZigbangLocalsTradingHistoriesResponseModel,
)
from jibsa.providers.zigbang.api.models.response.real_price import (
    ZigbangDanjisRoomTypesRtPricesResponseModel,
    ZigbangDanjisRtPricesResponseModel,
)
from jibsa.providers.zigbang.api.models.response.region import (
    ZigbangLocalPolygonV2ResponseModel,
    ZigbangSearchV2ResponseModel,
)
from jibsa.providers.zigbang.api.models.response.room.common import (
    ZigbangItemsDetailV1ResponseModel,
)
from jibsa.providers.zigbang.api.models.response.room.detail import (
    ZigbangBlsRtsV2ResponseModel,
    ZigbangBlsSchoolZonesV1ResponseModel,
    ZigbangItemsV3ResponseModel,
)
from jibsa.providers.zigbang.api.models.response.room.search import (
    ZigbangItemsOfficetelsV1ResponseModel,
    ZigbangItemsOneroomsV1ResponseModel,
    ZigbangItemsSubwaysOfficetelsV1ResponseModel,
    ZigbangItemsSubwaysOneroomsV1ResponseModel,
    ZigbangItemsSubwaysVillasV1ResponseModel,
    ZigbangItemsVillasV1ResponseModel,
)
from jibsa.providers.zigbang.api.models.response.stay.common import (
    ZigbangGuestItemsByIdsResponseModel,
)
from jibsa.providers.zigbang.api.models.response.stay.detail import (
    ZigbangGuestItemsHostResponseModel,
    ZigbangGuestItemsResponseModel,
    ZigbangGuestItemsReviewsResponseModel,
)
from jibsa.providers.zigbang.api.models.response.stay.search import (
    ZigbangGuestItemsMarkersResponseModel,
    ZigbangGuestItemsSearchResponseModel,
)
from jibsa.providers.zigbang.api.models.response.store import (
    ZigbangStoreArticleStoresListV2ResponseModel,
    ZigbangStoreArticleStoresV2ResponseModel,
    ZigbangStoreArticleStoreV2ResponseModel,
)

from typing import ClassVar


zigbang_retry = retry(
    retry=retry_if_exception(should_retry_idempotent),
    stop=stop_after_attempt(3),
    wait=wait_retry_after,
    reraise=True,
    before_sleep=log_retry_before_sleep,
)
"""조회 전용 엔드포인트 공통 재시도: 최대 3회, 1초(또는 `Retry-After`) 간격, 5xx·429·timeout·transport 오류만."""


# 직방 웹 axios 인스턴스가 붙이는 헤더 (2026-11-12 웹 화면 8개 요청 137건 실측과 번들). 웹은 API 묶음마다 인스턴스가 달라
# 헤더도 다르다. 모든 요청에 붙는 `Accept` 는 `base_header` 에 있고, 옛 API(`/v2/search`·`/v2/local/polygon`)는 그것만 붙인다.
# 로그인하지 않은 웹은 `Authorization` 을 붙이지 않는다. UA·Origin·Referer 는 브라우저가, content-type 은 httpx 가 본문에 맞춰
# 붙인다 (`core/browser/`)
# 주거·상가 API (`/house/property`, `/v3/items`, `/v2/store`). 없으면 일부 매물(오피스텔 등) 상세가 "x-zigbang-platform 를
# 확인해 주세요" 404 를 준다
PLATFORM_HEADERS: dict[str, str] = {
    'x-zigbang-platform': 'www',
}
# 아파트 API (`/apt`). 웹 아파트 SDK 가 자기 버전을 붙여, 직방 웹이 새로 배포되면 값이 바뀐다 (2026-12-04 실측 0.135.0,
# 0.128.0 에서 올랐다). 서버는 이 값을 보지 않아(2026-11-12 실측: 지금 값·옛 값·헤더 없음이 같은 결과) 낡아도 고장은 나지 않지만
# 웹과 헤더가 달라진다. 매일 API 감시가 첫 화면 _app 번들의 값과 대조해 바뀌면 경고로 알린다 (`scripts/monitor/api_check.py` 의
# `check_zigbang_sdk_versions`)
APT_HEADERS: dict[str, str] = {
    **PLATFORM_HEADERS,
    'sdk-version': '0.135.0',
}
# 단기임대 API (`stay-apis`). 웹 단기임대 SDK 가 자기 버전을 붙인다 (2026-11-18 실측 zigbang-stay-sdk:0.12.0, 0.11.0 에서 올랐다). 감시는 위와 같다
STAY_HEADERS: dict[str, str] = {
    **PLATFORM_HEADERS,
    'sdk-version': 'zigbang-stay-sdk:0.12.0',
}


# 웹 사이트 주소. API 는 다른 호스트(`host`, apis.zigbang.com)다. 첫 화면과 출력 url 칸의 링크가 이 주소를 쓴다
ZIGBANG_WEB_URL: str = 'https://www.zigbang.com'


class ZigbangClient(BaseHTTPClient):
    """직방 (apis.zigbang.com) 비공식 API 클라이언트.

    로그인 없이 원룸·오피스텔·빌라 매물 목록, 요약, 상세, 건물 실거래와 지역 검색과 역 반경 매물, 아파트 지역 매물·좌표가 속한 동·상세·같은 호
    묶음과 호 정보, 단지 평형·학교·역/학교/동 주변 단지 카드, 지역 정보·거래량·평당가 추이·인구·최근 실거래·단지 랭킹, 단지 직방시세 추이, 상가, 단기임대(stay-apis.zigbang.com)의 매물·후기·임대인의 다른 방을
    조회한다. 로그인하지 않은 웹처럼 토큰 없이 부르고, 웹이 API 묶음마다 붙이는 헤더(`PLATFORM_HEADERS`·`APT_HEADERS`·`STAY_HEADERS`)를 붙인다. 금액은 대부분 **만원** 단위로 오지만,
    원룸·빌라 요약 응답의 `manage_cost`, 아파트 상세의 관리비, 단기임대 응답의 금액은 원 단위다.

    엔드포인트 action id 는 버전 앞의 서비스 접두(`/house/property`, `/apt`)와 경로
    파라미터를 빼고 남은 세그먼트를 `_` 로 잇고 버전을 끝으로 옮겨 만든다.
    (`/house/property/v1/items/onerooms` → `items_onerooms_v1`,
    `/v3/items/{itemId}` → `items_v3`, `/apt/locals/{localCode}/item-catalogs` →
    `locals_item_catalogs`) 상가 상세 `/v2/store/article/stores/{itemId}` 는 규칙대로면
    위치 조회 `/v2/store/article/stores` 와 이름이 겹쳐, 웹 클라이언트 이름(`articleStore`)을
    따라 `store_article_store_v2` 로 부른다. 오피스텔 건물 매물 `/house/property/v1/items/officetels/{buildingId}`
    도 지도 목록 `/house/property/v1/items/officetels` 와 이름이 겹쳐 `items_officetels_building_v1` 로
    부른다. 단기임대 엔드포인트는 `stay_host` 의 경로다.

    Args:
        host: API 호스트 (스킴 제외). Defaults to 'apis.zigbang.com'.
        stay_host: 단기임대 API 호스트. Defaults to 'stay-apis.zigbang.com'.
        rate_limit: 요청 제한 정책. Defaults to 0.2초 간격·분당 120회·429 후 2분 쿨다운.

    Attributes:
        base_url: `host` 로 만든 https API 베이스 URL.
        stay_base_url: 단기임대 API 베이스 URL.

    Example:
        >>> with ZigbangClient() as client:
        ...     client.run_request_items_onerooms_v1(
        ...         ZigbangItemsOneroomsV1RequestParameterModel(geohash='wydm6')
        ...     )
    """

    search_v2_endpoint: ClassVar[str] = '/v2/search'
    local_polygon_v2_endpoint: ClassVar[str] = '/v2/local/polygon'
    items_onerooms_v1_endpoint: ClassVar[str] = '/house/property/v1/items/onerooms'
    items_subways_onerooms_v1_endpoint: ClassVar[str] = '/house/property/v1/items/subways/{subway_id}/onerooms'
    items_subways_officetels_v1_endpoint: ClassVar[str] = '/house/property/v1/items/subways/{subway_id}/officetels'
    items_subways_villas_v1_endpoint: ClassVar[str] = '/house/property/v1/items/subways/{subway_id}/villas'
    items_officetels_v1_endpoint: ClassVar[str] = '/house/property/v1/items/officetels'
    items_villas_v1_endpoint: ClassVar[str] = '/house/property/v1/items/villas'
    items_list_v1_endpoint: ClassVar[str] = '/house/property/v1/items/list'
    locals_item_catalogs_endpoint: ClassVar[str] = '/apt/locals/{local_code}/item-catalogs'
    locals_polygon_endpoint: ClassVar[str] = '/apt/locals/polygon'
    locals_endpoint: ClassVar[str] = '/apt/locals/{local_code}'
    locals_trading_volume_chart_endpoint: ClassVar[str] = '/apt/locals/trading-volume-chart'
    locals_pyn_chart_price_endpoint: ClassVar[str] = '/apt/locals/pyn-chart-price'
    locals_total_people_time_endpoint: ClassVar[str] = '/apt/locals/{local_code}/total_people_time'
    locals_total_households_time_endpoint: ClassVar[str] = '/apt/locals/{local_code}/total_households_time'
    locals_trading_histories_endpoint: ClassVar[str] = '/apt/locals/trading-histories'
    locals_danji_ranking_endpoint: ClassVar[str] = '/apt/locals/danji/ranking'
    item_catalogs_items_endpoint: ClassVar[str] = '/apt/item-catalogs/items/{item_id}'
    item_catalogs_endpoint: ClassVar[str] = '/apt/item-catalogs/{area_ho_id}'
    item_catalogs_ho_info_endpoint: ClassVar[str] = '/apt/item-catalogs/{area_ho_id}/ho-info'
    danjis_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}'
    danjis_ids_endpoint: ClassVar[str] = '/apt/danjis/ids'
    danjis_details_endpoint: ClassVar[str] = '/apt/danjis/details'
    danjis_room_types_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}/room_types'
    schools_endpoint: ClassVar[str] = '/apt/schools/{school_code}'
    subways_endpoint: ClassVar[str] = '/apt/subways/{subway_id}'
    danjis_schools_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}/schools'
    bls_school_zones_v1_endpoint: ClassVar[str] = '/house/property/v1/bls/{pnu}/school_zones'
    bls_rts_v2_endpoint: ClassVar[str] = '/v2/bls/{pnu}/rts'
    danjis_item_catalogs_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}/item-catalogs'
    danjis_rt_prices_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}/rt-prices'
    danjis_room_types_rt_prices_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}/room-types/{room_type_id}/rt-prices'
    danjis_price_chart_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}/price-chart'
    danjis_price_chart_related_danjis_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}/price-chart/related-danjis'
    danjis_room_types_price_chart_endpoint: ClassVar[str] = '/apt/danjis/{danji_id}/room-types/{room_type_id}/price-chart'
    items_officetels_building_v1_endpoint: ClassVar[str] = '/house/property/v1/items/officetels/{building_id}'
    store_article_stores_v2_endpoint: ClassVar[str] = '/v2/store/article/stores'
    store_article_stores_list_v2_endpoint: ClassVar[str] = '/v2/store/article/stores/list'
    store_article_store_v2_endpoint: ClassVar[str] = '/v2/store/article/stores/{item_id}'
    guest_items_search_endpoint: ClassVar[str] = '/guest/items/search'
    guest_items_markers_endpoint: ClassVar[str] = '/guest/items/markers'
    guest_items_by_ids_endpoint: ClassVar[str] = '/guest/items/by-ids'
    guest_items_endpoint: ClassVar[str] = '/guest/items/{item_id}'
    guest_items_reviews_endpoint: ClassVar[str] = '/guest/items/{item_id}/reviews'
    guest_items_host_endpoint: ClassVar[str] = '/guest/items/host/{host_id}'
    items_detail_v1_endpoint: ClassVar[str] = '/house/property/v1/items/{item_id}/detail'
    items_v3_endpoint: ClassVar[str] = '/v3/items/{item_id}'

    source_name: ClassVar[str] = 'zigbang'
    default_rate_limit: ClassVar[RateLimitPolicy] = RateLimitPolicy(
        min_interval=0.2,
        max_per_minute=120,
        cooldown=120,
    )

    browser_entry_url: ClassVar[str] = f'{ZIGBANG_WEB_URL}/'
    # 직방 API 는 다른 출처(apis·stay-apis)라 원래 쿠키 없이 응답해 기다릴 쿠키가 없다. 두 호스트 모두
    # www.zigbang.com 에서 부르는 것을 CORS 로 허용한다 (2026-11-09 실측: 첫 화면이 apis 를 4번 부른다)
    browser_ready_cookie: ClassVar[str | None] = None

    host: str = 'apis.zigbang.com'

    stay_host: str = 'stay-apis.zigbang.com'

    @property
    def base_url(self) -> str:
        return create_base_url(self.host)

    @property
    def browser_api_hosts(self) -> frozenset[str]:
        # 첫 화면(www.zigbang.com)이 부르는 API 호스트. 두 호스트 모두 www.zigbang.com 출처를 CORS 로 허용한다
        return frozenset({self.host, self.stay_host})

    @property
    def stay_base_url(self) -> str:
        return create_base_url(self.stay_host)

    @property
    def base_header(self) -> dict[str, str]:
        # 웹 axios 의 기본 Accept 로, 모든 요청에 붙는다. 묶음마다 다른 헤더는 요청마다 `headers=` 로 붙인다 (2026-11-12 실측).
        # UA·Origin·Referer 는 브라우저가 연 첫 화면(www.zigbang.com) 기준으로 붙인다 (`core/browser/`)
        return {
            'Accept': 'application/json, text/plain, */*',
        }

    @cached_property
    def _client(self) -> Client:
        # 프록시는 브라우저가 쓴다. httpx 에 프록시를 넘기면 그 mount 가 transport 를 건너뛴다
        return Client(
            base_url=self.base_url,
            headers=self.base_header,
            event_hooks=self.rate_limit_hooks(),
            timeout=self.timeout,
            transport=self.browser_transport()
        )

    @cached_property
    def _async_client(self) -> AsyncClient:
        return AsyncClient(
            base_url=self.base_url,
            headers=self.base_header,
            event_hooks=self.async_rate_limit_hooks(),
            timeout=self.timeout,
            transport=self.async_browser_transport()
        )

    @zigbang_retry
    def run_request_search_v2(
        self,
        parameter: ZigbangSearchV2RequestParameterModel
    ) -> ZigbangSearchV2ResponseModel:
        """Search regions, stations and complexes via `GET /v2/search`.

        Retries up to 3 attempts on HTTP 5xx/429 responses and httpx
        timeout/transport errors, waiting for the server's `Retry-After` on a
        5xx/429 (1s when the header is absent; a `Retry-After` over 60s stops
        retrying instead of waiting); any other error, and the
        final failed attempt, is raised. 요청 제한이 켜져 있으면(기본) 429 는
        재시도 없이 곧바로 `RateLimitedError` (쿨다운) 로 끝난다. 웹의 옛 API 클라이언트처럼 `Accept` 만
        붙이고 플랫폼 헤더는 붙이지 않는다 (2026-11-12 실측).

        Args:
            parameter: 검색 쿼리 — `q` (검색어) plus optional `service_type`
                and `lease_yn`.

        Returns:
            ZigbangSearchV2ResponseModel: 관련도 순 검색 결과. 지역 결과는
                `type='address'` 이며 중심 좌표와 법정동코드를 담는다.
        """
        response = self._client.get(
            url=self.search_v2_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return ZigbangSearchV2ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_search_v2(
        self,
        parameter: ZigbangSearchV2RequestParameterModel
    ) -> ZigbangSearchV2ResponseModel:
        """Async variant of `run_request_search_v2` (`GET /v2/search`)."""
        response = await self._async_client.get(
            url=self.search_v2_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return ZigbangSearchV2ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_local_polygon_v2(
        self,
        parameter: ZigbangLocalPolygonV2RequestParameterModel
    ) -> ZigbangLocalPolygonV2ResponseModel:
        """Fetch the administrative area containing a geohash cell via `GET /v2/local/polygon`.

        Same retry behaviour as `run_request_items_onerooms_v1`. `polygon=true` 면 경계(GeoJSON
        MultiPolygon)를 함께 준다.

        Args:
            parameter: `geohash`, `level` (local1~3), `polygon`.

        Returns:
            ZigbangLocalPolygonV2ResponseModel: 지역 코드·이름과 경계.
        """
        response = self._client.get(
            url=self.local_polygon_v2_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return ZigbangLocalPolygonV2ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_local_polygon_v2(
        self,
        parameter: ZigbangLocalPolygonV2RequestParameterModel
    ) -> ZigbangLocalPolygonV2ResponseModel:
        """Async variant of `run_request_local_polygon_v2`."""
        response = await self._async_client.get(
            url=self.local_polygon_v2_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return ZigbangLocalPolygonV2ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_onerooms_v1(
        self,
        parameter: ZigbangItemsOneroomsV1RequestParameterModel
    ) -> ZigbangItemsOneroomsV1ResponseModel:
        """List one-room pins in a geohash tile via `GET /house/property/v1/items/onerooms`.

        Retries up to 3 attempts on HTTP 5xx/429 responses and httpx
        timeout/transport errors, waiting for the server's `Retry-After` on a
        5xx/429 (1s when the header is absent; a `Retry-After` over 60s stops
        retrying instead of waiting); any other error, and the
        final failed attempt, is raised. 요청 제한이 켜져 있으면(기본) 429 는
        재시도 없이 곧바로 `RateLimitedError` (쿨다운) 로 끝난다.

        Args:
            parameter: `geohash` plus optional `sales_types` (전세/월세/단기) and
                만원 단위 가격 필터.

        Returns:
            ZigbangItemsOneroomsV1ResponseModel: 타일 안의 매물 핀(ID·좌표),
                노출 구역, 지하철역.
        """
        response = self._client.get(
            url=self.items_onerooms_v1_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsOneroomsV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_onerooms_v1(
        self,
        parameter: ZigbangItemsOneroomsV1RequestParameterModel
    ) -> ZigbangItemsOneroomsV1ResponseModel:
        """Async variant of `run_request_items_onerooms_v1`."""
        response = await self._async_client.get(
            url=self.items_onerooms_v1_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsOneroomsV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_officetels_v1(
        self,
        parameter: ZigbangItemsOfficetelsV1RequestParameterModel
    ) -> ZigbangItemsOfficetelsV1ResponseModel:
        """List officetel pins in a geohash tile via `GET /house/property/v1/items/officetels`.

        Same retry behaviour as `run_request_items_onerooms_v1`.

        Args:
            parameter: `geohash` plus optional `sales_types` (전세/월세/매매/단기)
                and 만원 단위 가격 필터.

        Returns:
            ZigbangItemsOfficetelsV1ResponseModel: 타일 안의 매물 핀, 노출
                구역, 지하철역.
        """
        response = self._client.get(
            url=self.items_officetels_v1_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsOfficetelsV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_officetels_v1(
        self,
        parameter: ZigbangItemsOfficetelsV1RequestParameterModel
    ) -> ZigbangItemsOfficetelsV1ResponseModel:
        """Async variant of `run_request_items_officetels_v1`."""
        response = await self._async_client.get(
            url=self.items_officetels_v1_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsOfficetelsV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_villas_v1(
        self,
        parameter: ZigbangItemsVillasV1RequestParameterModel
    ) -> ZigbangItemsVillasV1ResponseModel:
        """List villa pins in a geohash tile via `GET /house/property/v1/items/villas`.

        Same retry behaviour as `run_request_items_onerooms_v1`.

        Args:
            parameter: `geohash` plus optional `sales_types` (전세/월세/매매/단기)
                and 만원 단위 가격 필터.

        Returns:
            ZigbangItemsVillasV1ResponseModel: 타일 안의 매물 핀, 노출 구역,
                지하철역.
        """
        response = self._client.get(
            url=self.items_villas_v1_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsVillasV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_villas_v1(
        self,
        parameter: ZigbangItemsVillasV1RequestParameterModel
    ) -> ZigbangItemsVillasV1ResponseModel:
        """Async variant of `run_request_items_villas_v1`."""
        response = await self._async_client.get(
            url=self.items_villas_v1_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsVillasV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_list_v1(
        self,
        payload: ZigbangItemsListV1RequestPayloadModel
    ) -> ZigbangItemsListV1ResponseModel:
        """Fetch item summaries in a batch via `POST /house/property/v1/items/list`.

        POST 지만 조회 전용이라 idempotent 재시도를 쓴다. Retries up to 3
        attempts on HTTP 5xx/429 responses and httpx timeout/transport errors,
        waiting for the server's `Retry-After` on a 5xx/429 (1s when the
        header is absent; a `Retry-After` over 60s stops retrying instead of
        waiting); any other error, and the final failed attempt, is raised.
        요청 제한이 켜져 있으면(기본) 429 는 재시도 없이 곧바로
        `RateLimitedError` (쿨다운) 로 끝난다.

        Args:
            payload: `item_ids` — 최대 15개.

        Returns:
            ZigbangItemsListV1ResponseModel: 가격·면적·층·주소가 담긴 요약.
                서버에서 내려간 매물은 결과에서 빠진다.
        """
        response = self._client.post(
            url=self.items_list_v1_endpoint,
            json=payload.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsListV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_list_v1(
        self,
        payload: ZigbangItemsListV1RequestPayloadModel
    ) -> ZigbangItemsListV1ResponseModel:
        """Async variant of `run_request_items_list_v1`."""
        response = await self._async_client.post(
            url=self.items_list_v1_endpoint,
            json=payload.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsListV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_detail_v1(
        self,
        parameter: ZigbangItemsDetailV1RequestParameterModel
    ) -> ZigbangItemsDetailV1ResponseModel:
        """Fetch the structured house detail via `GET /house/property/v1/items/{itemId}/detail`.

        Same retry behaviour as `run_request_items_onerooms_v1`. `/v3/items` 와 응답 구조가 다르다.
        원룸·빌라·오피스텔만 준다. 없는 매물이면 404 로 `ResponseStatusError` 가 나고(본문에 `code` 없음), 아파트 매물도
        404 지만 본문 `code` 가 `ITEM_QUERY_DETAIL_SERVICE_TYPE_NOT_SUPPORTED` 다 (2026-11-15 실측). 내려간 매물은 200 에
        `status` 가 open 이 아니다.

        Args:
            parameter: `item_id` (경로).

        Returns:
            ZigbangItemsDetailV1ResponseModel: 주소·면적·층·입주일·관리비(부과 방식별 내역과 기준 포함)·옵션과 인근 지하철역,
                배지·주변 시설·배송 업체. 입주일(`moveInAt`)은 null 일 수 있다.
        """
        response = self._client.get(
            url=self.items_detail_v1_endpoint.format(item_id=parameter.item_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsDetailV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_detail_v1(
        self,
        parameter: ZigbangItemsDetailV1RequestParameterModel
    ) -> ZigbangItemsDetailV1ResponseModel:
        """Async variant of `run_request_items_detail_v1`."""
        response = await self._async_client.get(
            url=self.items_detail_v1_endpoint.format(item_id=parameter.item_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsDetailV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_v3(
        self,
        parameter: ZigbangItemsV3RequestParameterModel
    ) -> ZigbangItemsV3ResponseModel:
        """Fetch the full item detail via `GET /v3/items/{itemId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 새 주거 상세의 입주일이 null 일 때
        입주 문구·주차를 보완하는 데 쓴다. 없는 매물과 아파트 매물은 404 로 `ResponseStatusError` 가 난다
        (2026-11-15 실측).

        Args:
            parameter: `item_id` (경로) plus `domain`.

        Returns:
            ZigbangItemsV3ResponseModel: 매물 상세, 중개사, 인근 지하철역.
        """
        response = self._client.get(
            url=self.items_v3_endpoint.format(item_id=parameter.item_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsV3ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_v3(
        self,
        parameter: ZigbangItemsV3RequestParameterModel
    ) -> ZigbangItemsV3ResponseModel:
        """Async variant of `run_request_items_v3`."""
        response = await self._async_client.get(
            url=self.items_v3_endpoint.format(item_id=parameter.item_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsV3ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals_item_catalogs(
        self,
        parameter: ZigbangLocalsItemCatalogsRequestParameterModel
    ) -> ZigbangLocalsItemCatalogsResponseModel:
        """List apartment listings in a region via `GET /apt/locals/{localCode}/item-catalogs`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 아파트 지도의 지역 매물 목록과
        같은 엔드포인트다. 지역 코드가 법정동코드 10자리면 에러 없이 0건이므로 8·5·2자리로 줄여 보낸다.

        Args:
            parameter: `local_code` (경로) plus 거래 유형(`tranTypeIn`), 만원 단위 가격,
                공급면적 필터와 `offset`/`limit` (최대 20).

        Returns:
            ZigbangLocalsItemCatalogsResponseModel: 전체 수(`count`)와 이번 페이지의 카탈로그.
        """
        response = self._client.get(
            url=self.locals_item_catalogs_endpoint.format(local_code=parameter.local_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsItemCatalogsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals_item_catalogs(
        self,
        parameter: ZigbangLocalsItemCatalogsRequestParameterModel
    ) -> ZigbangLocalsItemCatalogsResponseModel:
        """Async variant of `run_request_locals_item_catalogs`."""
        response = await self._async_client.get(
            url=self.locals_item_catalogs_endpoint.format(local_code=parameter.local_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsItemCatalogsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals_polygon(
        self,
        parameter: ZigbangLocalsPolygonRequestParameterModel
    ) -> ZigbangLocalsPolygonResponseModel:
        """Find the dong containing a geohash cell via `GET /apt/locals/polygon`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 아파트 지도가 지도 가운데의 동을 정해
        '○○동 주변 매물보기' 를 띄우는 엔드포인트다 (2026-11-15 캡처). 웹은 geohash 를 암호화해 보내지만 평문도 받는다.
        geohash 칸이 크면 옆 동을 주므로 정밀도 10 으로 보낸다.

        Args:
            parameter: `geohash`, `level` (local3), `polygon` (false 면 경계 없이).

        Returns:
            ZigbangLocalsPolygonResponseModel: 동의 직방 지역 코드(8자리)와 이름.
        """
        response = self._client.get(
            url=self.locals_polygon_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsPolygonResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals_polygon(
        self,
        parameter: ZigbangLocalsPolygonRequestParameterModel
    ) -> ZigbangLocalsPolygonResponseModel:
        """Async variant of `run_request_locals_polygon`."""
        response = await self._async_client.get(
            url=self.locals_polygon_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsPolygonResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals(
        self,
        parameter: ZigbangLocalsRequestParameterModel
    ) -> ZigbangLocalsResponseModel:
        """Fetch the region information of a dong, gu or si/do via `GET /apt/locals/{localCode}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 아파트 지도의 지역 정보 화면(`/home/apt/locals/{코드}`)이 부른다
        (2026-11-19 캡처). 코드는 동 8자리·구 5자리·시도 2자리다. 구가 있는 시(예: 41130)의 5자리 코드는 404 'INVALID LOCAL ID' 다.
        로그인이 필요 없다.

        Args:
            parameter: `local_code` (경로).

        Returns:
            ZigbangLocalsResponseModel: 지역 이름·주소·행정 단계·단지 수·세대수·평균 평당가(만원/3.3㎡)와 평형대별 시세.
        """
        response = self._client.get(
            url=self.locals_endpoint.format(local_code=parameter.local_code),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals(
        self,
        parameter: ZigbangLocalsRequestParameterModel
    ) -> ZigbangLocalsResponseModel:
        """Async variant of `run_request_locals`."""
        response = await self._async_client.get(
            url=self.locals_endpoint.format(local_code=parameter.local_code),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals_trading_volume_chart(
        self,
        parameter: ZigbangLocalsTradingVolumeChartRequestParameterModel
    ) -> ZigbangLocalsTradingVolumeChartResponseModel:
        """Fetch the monthly trade counts of a region via `GET /apt/locals/trading-volume-chart`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 지역 정보 화면의 거래량 그래프다. 응답이 `data` 봉투에 싸여 온다.
        로그인이 필요 없다.

        Args:
            parameter: `localCd` (지역 코드).

        Returns:
            ZigbangLocalsTradingVolumeChartResponseModel: 월별 매매·전세·월세 건수 (2026-11-22 표본은 37개월).
        """
        response = self._client.get(
            url=self.locals_trading_volume_chart_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsTradingVolumeChartResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals_trading_volume_chart(
        self,
        parameter: ZigbangLocalsTradingVolumeChartRequestParameterModel
    ) -> ZigbangLocalsTradingVolumeChartResponseModel:
        """Async variant of `run_request_locals_trading_volume_chart`."""
        response = await self._async_client.get(
            url=self.locals_trading_volume_chart_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsTradingVolumeChartResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals_pyn_chart_price(
        self,
        parameter: ZigbangLocalsPynChartPriceRequestParameterModel
    ) -> ZigbangLocalsPynChartPriceResponseModel:
        """Fetch the price per 3.3㎡ trend of a region via `GET /apt/locals/pyn-chart-price`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 지역 정보 화면의 평당가 그래프다 (평형 탭마다 `pynAreaType` 이 다르다).
        응답이 `data` 봉투에 싸여 온다. 구가 있는 시의 5자리 코드는 404 다. 로그인이 필요 없다.

        Args:
            parameter: `localCd` (지역 코드)와 `pynAreaType` (평형 탭).

        Returns:
            ZigbangLocalsPynChartPriceResponseModel: 단지·지역 줄의 월별 평당가(만원/3.3㎡)와 시세 흐름.
        """
        response = self._client.get(
            url=self.locals_pyn_chart_price_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsPynChartPriceResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals_pyn_chart_price(
        self,
        parameter: ZigbangLocalsPynChartPriceRequestParameterModel
    ) -> ZigbangLocalsPynChartPriceResponseModel:
        """Async variant of `run_request_locals_pyn_chart_price`."""
        response = await self._async_client.get(
            url=self.locals_pyn_chart_price_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsPynChartPriceResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals_total_people_time(
        self,
        parameter: ZigbangLocalsTotalPeopleTimeRequestParameterModel
    ) -> ZigbangLocalsTotalPeopleTimeResponseModel:
        """Fetch the monthly population by age of a region via `GET /apt/locals/{localCode}/total_people_time`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 지역 정보 화면의 인구 그래프다. 최상위가 배열이고 동 코드면 빈 배열이다.
        로그인이 필요 없다.

        Args:
            parameter: `local_code` (경로)와 `startDate`·`endDate` (YYYYMM).

        Returns:
            ZigbangLocalsTotalPeopleTimeResponseModel: 월별 전체·연령대별 인구(명). 항목은 `.root`.
        """
        response = self._client.get(
            url=self.locals_total_people_time_endpoint.format(local_code=parameter.local_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsTotalPeopleTimeResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals_total_people_time(
        self,
        parameter: ZigbangLocalsTotalPeopleTimeRequestParameterModel
    ) -> ZigbangLocalsTotalPeopleTimeResponseModel:
        """Async variant of `run_request_locals_total_people_time`."""
        response = await self._async_client.get(
            url=self.locals_total_people_time_endpoint.format(local_code=parameter.local_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsTotalPeopleTimeResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals_total_households_time(
        self,
        parameter: ZigbangLocalsTotalHouseholdsTimeRequestParameterModel
    ) -> ZigbangLocalsTotalHouseholdsTimeResponseModel:
        """Fetch the monthly households by size of a region via `GET /apt/locals/{localCode}/total_households_time`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 지역 정보 화면의 세대 그래프다. 최상위가 배열이고 동 코드면 빈 배열이다.
        로그인이 필요 없다.

        Args:
            parameter: `local_code` (경로)와 `startDate`·`endDate` (YYYYMM).

        Returns:
            ZigbangLocalsTotalHouseholdsTimeResponseModel: 월별 전체·가구원 수별 세대(세대). 항목은 `.root`.
        """
        response = self._client.get(
            url=self.locals_total_households_time_endpoint.format(local_code=parameter.local_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsTotalHouseholdsTimeResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals_total_households_time(
        self,
        parameter: ZigbangLocalsTotalHouseholdsTimeRequestParameterModel
    ) -> ZigbangLocalsTotalHouseholdsTimeResponseModel:
        """Async variant of `run_request_locals_total_households_time`."""
        response = await self._async_client.get(
            url=self.locals_total_households_time_endpoint.format(local_code=parameter.local_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsTotalHouseholdsTimeResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals_trading_histories(
        self,
        parameter: ZigbangLocalsTradingHistoriesRequestParameterModel
    ) -> ZigbangLocalsTradingHistoriesResponseModel:
        """List the recent real transactions of a region via `GET /apt/locals/trading-histories`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 지역 정보 화면의 '최근 실거래' 목록이다. 응답이 `data` 봉투에 싸여 온다.
        `page=0` 은 서버 500 이고 끝 쪽을 넘기면 빈 목록이다. 로그인이 필요 없다.

        Args:
            parameter: `page`, `localCd`, `dealType`, `sortSpec`, `periodType`, `limit`.

        Returns:
            ZigbangLocalsTradingHistoriesResponseModel: 이번 쪽의 실거래(금액은 만원)와 기간 안 전체 건수.
        """
        response = self._client.get(
            url=self.locals_trading_histories_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsTradingHistoriesResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals_trading_histories(
        self,
        parameter: ZigbangLocalsTradingHistoriesRequestParameterModel
    ) -> ZigbangLocalsTradingHistoriesResponseModel:
        """Async variant of `run_request_locals_trading_histories`."""
        response = await self._async_client.get(
            url=self.locals_trading_histories_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsTradingHistoriesResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_locals_danji_ranking(
        self,
        parameter: ZigbangLocalsDanjiRankingRequestParameterModel
    ) -> ZigbangLocalsDanjiRankingResponseModel:
        """List the apartment complex ranking of a region via `GET /apt/locals/danji/ranking`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 지역 정보 화면의 단지 랭킹이다. 봉투가 없다. `limit` 은 10 까지,
        200위를 넘는 쪽은 서버가 400 으로 거절한다. 로그인이 필요 없다.

        Args:
            parameter: `page`, `limit`, `bjdCode`, `viewPeriod`, `sortType`, `tranType`.

        Returns:
            ZigbangLocalsDanjiRankingResponseModel: 집계 기간·전체 순위 수와 이번 쪽의 단지 순위.
        """
        response = self._client.get(
            url=self.locals_danji_ranking_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsDanjiRankingResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_locals_danji_ranking(
        self,
        parameter: ZigbangLocalsDanjiRankingRequestParameterModel
    ) -> ZigbangLocalsDanjiRankingResponseModel:
        """Async variant of `run_request_locals_danji_ranking`."""
        response = await self._async_client.get(
            url=self.locals_danji_ranking_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangLocalsDanjiRankingResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_item_catalogs_items(
        self,
        parameter: ZigbangItemCatalogsItemsRequestParameterModel
    ) -> ZigbangItemCatalogsItemsResponseModel:
        """Fetch an apartment item detail via `GET /apt/item-catalogs/items/{itemId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 아파트 매물 페이지(v2)가 부르는 유일한
        상세다 (2026-11-15 실측). 주거 상세·`/v3/items` 는 아파트에 404 라 아파트 매물(직방·제휴)의 상세는 이것 하나로
        만든다. 없는 매물이나 아파트가 아닌 매물(원룸 ID)이면 404 다. 상태 필드는 없다.

        Args:
            parameter: `item_id` (경로) plus `item_source`.

        Returns:
            ZigbangItemCatalogsItemsResponseModel: 아파트 매물 상세 (관리비는 원 단위, 층은 직방 매물이면 저·중·고).
        """
        response = self._client.get(
            url=self.item_catalogs_items_endpoint.format(item_id=parameter.item_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemCatalogsItemsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_item_catalogs_items(
        self,
        parameter: ZigbangItemCatalogsItemsRequestParameterModel
    ) -> ZigbangItemCatalogsItemsResponseModel:
        """Async variant of `run_request_item_catalogs_items`."""
        response = await self._async_client.get(
            url=self.item_catalogs_items_endpoint.format(item_id=parameter.item_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemCatalogsItemsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_item_catalogs(
        self,
        parameter: ZigbangItemCatalogsRequestParameterModel
    ) -> ZigbangItemCatalogsResponseModel:
        """Fetch one page of an apartment listing bundle via `GET /apt/item-catalogs/{areaHoId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 같은 호·거래 유형을 올린 매물(중개사별) 묶음으로, 웹 아파트
        목록 카드가 가격 범위(`isPriceRange`)일 때 누르면 가는 묶음 화면(`/home/apt/item-catalog?areaHoId=…&tranType=…`)이
        부른다 (번들 `getItemCatalog`·`useItemCatalogDetail`: 20건씩 `itemCount` 까지, 첫 쪽은 서버가 그려 넣는다. 2026-11-15).
        매물마다 아파트 상세(`/apt/item-catalogs/items/{itemId}`)와 같은 꼴이라 묶음 매물의 가격·상세를 매물마다 따로 부르지
        않고 받는다. 묶음에 매물이 없거나 그 호에 그 거래 유형 매물이 없으면 404 (`not found item in catalog`)다.

        Args:
            parameter: `area_ho_id` (경로) plus 거래 유형(`tranType`), `offset`/`limit`.

        Returns:
            ZigbangItemCatalogsResponseModel: 묶음의 매물 수와 이 쪽의 매물 (관리비는 원 단위, 층은 직방 매물이면 저·중·고).
        """
        response = self._client.get(
            url=self.item_catalogs_endpoint.format(area_ho_id=parameter.area_ho_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemCatalogsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_item_catalogs(
        self,
        parameter: ZigbangItemCatalogsRequestParameterModel
    ) -> ZigbangItemCatalogsResponseModel:
        """Async variant of `run_request_item_catalogs`."""
        response = await self._async_client.get(
            url=self.item_catalogs_endpoint.format(area_ho_id=parameter.area_ho_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemCatalogsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_item_catalogs_ho_info(
        self,
        parameter: ZigbangItemCatalogsHoInfoRequestParameterModel
    ) -> ZigbangItemCatalogsHoInfoResponseModel:
        """Fetch the price information of an apartment unit via `GET /apt/item-catalogs/{areaHoId}/ho-info`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 아파트 묶음 화면의 호 정보(직방 시세·공시가격·분양가)다
        (2026-11-19 웹 대조 조사). 로그인이 필요 없다. 응답에는 사진·VR·평면도·좌표도 있지만 모델이 읽지 않는다.

        Args:
            parameter: `area_ho_id` (경로, 목록 카탈로그의 호 ID).

        Returns:
            ZigbangItemCatalogsHoInfoResponseModel: 직방 시세(만원)·공시가격(**원**, 해마다)·분양가(만원).
        """
        response = self._client.get(
            url=self.item_catalogs_ho_info_endpoint.format(area_ho_id=parameter.area_ho_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemCatalogsHoInfoResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_item_catalogs_ho_info(
        self,
        parameter: ZigbangItemCatalogsHoInfoRequestParameterModel
    ) -> ZigbangItemCatalogsHoInfoResponseModel:
        """Async variant of `run_request_item_catalogs_ho_info`."""
        response = await self._async_client.get(
            url=self.item_catalogs_ho_info_endpoint.format(area_ho_id=parameter.area_ho_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemCatalogsHoInfoResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis(
        self,
        parameter: ZigbangDanjisRequestParameterModel
    ) -> ZigbangDanjisResponseModel:
        """Fetch an apartment complex via `GET /apt/danjis/{danjiId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 없는 단지면 404 다.

        Args:
            parameter: `danji_id` (경로).

        Returns:
            ZigbangDanjisResponseModel: 단지 이름·주소·세대수·사용승인일·시공사, 구·동 순위, 관련 단지, 토지거래허가 일별 건수 등.
        """
        response = self._client.get(
            url=self.danjis_endpoint.format(danji_id=parameter.danji_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis(
        self,
        parameter: ZigbangDanjisRequestParameterModel
    ) -> ZigbangDanjisResponseModel:
        """Async variant of `run_request_danjis`."""
        response = await self._async_client.get(
            url=self.danjis_endpoint.format(danji_id=parameter.danji_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_subways(
        self,
        parameter: ZigbangSubwaysRequestParameterModel
    ) -> ZigbangSubwaysResponseModel:
        """Fetch a station and the apartment complexes around it via `GET /apt/subways/{subwayId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 아파트 지도에서 역을 고르면(`/home/apt/subways/{id}`)
        부른다 (2026-11-15 캡처). 역 ID 는 지역 검색(`/v2/search`) 결과의 역 id 와 같다. `aptList` 는 역에서 1.5km 안
        단지를 가까운 순으로 주고 단지마다 역에서의 거리(m)가 있다.

        Args:
            parameter: `subway_id` (경로).

        Returns:
            ZigbangSubwaysResponseModel: 역 이름과 주변 단지 (이름·지번 주소·세대수 문구·거리).
        """
        response = self._client.get(
            url=self.subways_endpoint.format(subway_id=parameter.subway_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangSubwaysResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_subways(
        self,
        parameter: ZigbangSubwaysRequestParameterModel
    ) -> ZigbangSubwaysResponseModel:
        """Async variant of `run_request_subways`."""
        response = await self._async_client.get(
            url=self.subways_endpoint.format(subway_id=parameter.subway_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangSubwaysResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_ids(
        self,
        parameter: ZigbangDanjisIdsRequestParameterModel
    ) -> ZigbangDanjisIdsResponseModel:
        """List apartment complex IDs around a station, school or dong via `GET /apt/danjis/ids`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 아파트 지도의 '<역> 주변단지' 패널(조회수 순 5곳)과
        더보기 화면(`limit` 없이 모두)이 부른다 (2026-11-15 캡처·번들 `getAPTTypedListIds`). 쪽 넘김은 없다. 학교 화면
        (`/home/apt/schools/{학교코드}`)은 학교 상세 응답의 `detail.id` 로 `type=school`, 동 화면(`/home/apt/locals/{법정동코드}`)의 최근입주 패널은
        `type=local&order=newest` 로 부른다 (2026-11-19 캡처). 로그인이 필요 없다. 학교 `id` 에 학교 코드를 넣으면 500 이다.

        Args:
            parameter: `type`(subway·school·local)·`id`(역 ID·학교 ID·법정동 코드)·`order`(viewCount·newest·priceChange·areaPrice)·
                `limit`·`serviceType` 배열.

        Returns:
            ZigbangDanjisIdsResponseModel: 주변 단지 전체 수(`count`)와 요청한 순서의 단지 ID.
        """
        response = self._client.get(
            url=self.danjis_ids_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisIdsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_ids(
        self,
        parameter: ZigbangDanjisIdsRequestParameterModel
    ) -> ZigbangDanjisIdsResponseModel:
        """Async variant of `run_request_danjis_ids`."""
        response = await self._async_client.get(
            url=self.danjis_ids_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisIdsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_details(
        self,
        parameter: ZigbangDanjisDetailsRequestParameterModel
    ) -> ZigbangDanjisDetailsResponseModel:
        """Fetch apartment complex cards via `GET /apt/danjis/details`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 단지 더보기 화면이 `danjis/ids` 로 받은 ID 를 15곳씩 보내
        카드(이름·구동·세대수·탭별 둘째 줄)를 그린다 (2026-11-19 캡처). 로그인이 필요 없다.

        Args:
            parameter: `apts` (단지 ID 1~15개)와 `danjis/ids` 요청과 같은 `type`·`id`·`order`.

        Returns:
            ZigbangDanjisDetailsResponseModel: 단지 카드. 둘째 줄(`desc2`)은 `order` 탭마다 뜻이 다르다.
        """
        response = self._client.get(
            url=self.danjis_details_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisDetailsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_details(
        self,
        parameter: ZigbangDanjisDetailsRequestParameterModel
    ) -> ZigbangDanjisDetailsResponseModel:
        """Async variant of `run_request_danjis_details`."""
        response = await self._async_client.get(
            url=self.danjis_details_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisDetailsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_room_types(
        self,
        parameter: ZigbangDanjisRoomTypesRequestParameterModel
    ) -> ZigbangDanjisRoomTypesResponseModel:
        """Fetch the floor plans of an apartment complex via `GET /apt/danjis/{danjiId}/room_types`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 단지 화면의 평형 정보(공급·전용면적, 방·욕실, 관리비, 직방 시세)다
        (2026-11-19 웹 대조 조사). 경로가 하이픈이 아니라 밑줄이다. 로그인이 필요 없다. 분양예정 단지는 평형이 빈 목록이다.

        Args:
            parameter: `danji_id` (경로).

        Returns:
            ZigbangDanjisRoomTypesResponseModel: 평형 목록과 단지 평균 시세 (만원, 평당은 만원/3.3㎡).
        """
        response = self._client.get(
            url=self.danjis_room_types_endpoint.format(danji_id=parameter.danji_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisRoomTypesResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_room_types(
        self,
        parameter: ZigbangDanjisRoomTypesRequestParameterModel
    ) -> ZigbangDanjisRoomTypesResponseModel:
        """Async variant of `run_request_danjis_room_types`."""
        response = await self._async_client.get(
            url=self.danjis_room_types_endpoint.format(danji_id=parameter.danji_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisRoomTypesResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_schools(
        self,
        parameter: ZigbangSchoolsRequestParameterModel
    ) -> ZigbangSchoolsResponseModel:
        """Fetch a school and the apartment complexes around it via `GET /apt/schools/{schoolCode}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 아파트 지도에서 학교를 고르면(`/home/apt/schools/{학교코드}`)
        부른다 (2026-11-19 캡처). 학교 코드는 지역 검색 학교 결과의 `_source.school_code` 다 (결과의 `id` 는 다른 값이고, 직방이 학교 번호를
        다시 매기면서(2026-11) 학교 상세의 `detail.id` 와 어긋날 수 있어 쓰지 않는다).
        로그인이 필요 없다.

        Args:
            parameter: `school_code` (경로)와 `genderNullable` (웹은 늘 true).

        Returns:
            ZigbangSchoolsResponseModel: 학교 정보(`detail.id` 는 단지 ID 목록 조회에 넘기는 학교 ID)와 주변 단지 (가까운 순).
        """
        response = self._client.get(
            url=self.schools_endpoint.format(school_code=parameter.school_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangSchoolsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_schools(
        self,
        parameter: ZigbangSchoolsRequestParameterModel
    ) -> ZigbangSchoolsResponseModel:
        """Async variant of `run_request_schools`."""
        response = await self._async_client.get(
            url=self.schools_endpoint.format(school_code=parameter.school_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangSchoolsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_rt_prices(
        self,
        parameter: ZigbangDanjisRtPricesRequestParameterModel
    ) -> ZigbangDanjisRtPricesResponseModel:
        """List complex real-transaction prices via `GET /apt/danjis/{danjiId}/rt-prices`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 국토부 신고 실거래가, 최근 계약 순이다.
        `offset` 은 쪽 번호다.

        Args:
            parameter: `danji_id` (경로) plus `deal_type` (sales·rent·all), `offset`, `limit`.

        Returns:
            ZigbangDanjisRtPricesResponseModel: 이번 쪽의 실거래와 다음 쪽 여부.
        """
        response = self._client.get(
            url=self.danjis_rt_prices_endpoint.format(danji_id=parameter.danji_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisRtPricesResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_rt_prices(
        self,
        parameter: ZigbangDanjisRtPricesRequestParameterModel
    ) -> ZigbangDanjisRtPricesResponseModel:
        """Async variant of `run_request_danjis_rt_prices`."""
        response = await self._async_client.get(
            url=self.danjis_rt_prices_endpoint.format(danji_id=parameter.danji_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisRtPricesResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_room_types_rt_prices(
        self,
        parameter: ZigbangDanjisRoomTypesRtPricesRequestParameterModel
    ) -> ZigbangDanjisRoomTypesRtPricesResponseModel:
        """List real-transaction prices of one floor plan via `GET /apt/danjis/{danjiId}/room-types/{danjiRoomTypeId}/rt-prices`.

        Same retry behaviour as `run_request_danjis_rt_prices`.

        Args:
            parameter: `danji_id`·`room_type_id` (경로) plus `deal_type`, `offset`, `limit`.

        Returns:
            ZigbangDanjisRoomTypesRtPricesResponseModel: 이번 쪽의 실거래와 다음 쪽 여부.
        """
        response = self._client.get(
            url=self.danjis_room_types_rt_prices_endpoint.format(danji_id=parameter.danji_id, room_type_id=parameter.room_type_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisRoomTypesRtPricesResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_room_types_rt_prices(
        self,
        parameter: ZigbangDanjisRoomTypesRtPricesRequestParameterModel
    ) -> ZigbangDanjisRoomTypesRtPricesResponseModel:
        """Async variant of `run_request_danjis_room_types_rt_prices`."""
        response = await self._async_client.get(
            url=self.danjis_room_types_rt_prices_endpoint.format(danji_id=parameter.danji_id, room_type_id=parameter.room_type_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisRoomTypesRtPricesResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_price_chart(
        self,
        parameter: ZigbangDanjisPriceChartRequestParameterModel
    ) -> ZigbangDanjisPriceChartResponseModel:
        """Fetch the Zigbang price trend of a complex via `GET /apt/danjis/{danjiId}/price-chart`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 단지 화면의 직방시세 그래프(기간 탭 최근1년·최근3년·전체)다.
        '+ 단지 비교하기' 는 `addDanjiIds[0]=…` 로 비교 단지를 붙이고, 응답에 그 단지들과 같은 구의 줄이 더해진다. 없는 단지도 200 에
        빈 목록이 온다. 로그인이 필요 없다.

        Args:
            parameter: `danji_id` (경로), `period`, 선택으로 `addDanjiIds`.

        Returns:
            ZigbangDanjisPriceChartResponseModel: 줄(단지·비교 단지·구)마다 월별 시세(만원/3.3㎡)와 그래프 범위.
        """
        response = self._client.get(
            url=self.danjis_price_chart_endpoint.format(danji_id=parameter.danji_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisPriceChartResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_price_chart(
        self,
        parameter: ZigbangDanjisPriceChartRequestParameterModel
    ) -> ZigbangDanjisPriceChartResponseModel:
        """Async variant of `run_request_danjis_price_chart`."""
        response = await self._async_client.get(
            url=self.danjis_price_chart_endpoint.format(danji_id=parameter.danji_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisPriceChartResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_price_chart_related_danjis(
        self,
        parameter: ZigbangDanjisPriceChartRelatedDanjisRequestParameterModel
    ) -> ZigbangDanjisPriceChartRelatedDanjisResponseModel:
        """List the complexes to compare in the price chart via `GET /apt/danjis/{danjiId}/price-chart/related-danjis`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 단지 화면의 '+ 단지 비교하기' 가 고르는 후보다. 로그인이 필요 없다.

        Args:
            parameter: `danji_id` (경로).

        Returns:
            ZigbangDanjisPriceChartRelatedDanjisResponseModel: 비교 후보 단지 (이름·입주 연차·세대수·주소).
        """
        response = self._client.get(
            url=self.danjis_price_chart_related_danjis_endpoint.format(danji_id=parameter.danji_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisPriceChartRelatedDanjisResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_price_chart_related_danjis(
        self,
        parameter: ZigbangDanjisPriceChartRelatedDanjisRequestParameterModel
    ) -> ZigbangDanjisPriceChartRelatedDanjisResponseModel:
        """Async variant of `run_request_danjis_price_chart_related_danjis`."""
        response = await self._async_client.get(
            url=self.danjis_price_chart_related_danjis_endpoint.format(danji_id=parameter.danji_id),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisPriceChartRelatedDanjisResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_room_types_price_chart(
        self,
        parameter: ZigbangDanjisRoomTypesPriceChartRequestParameterModel
    ) -> ZigbangDanjisRoomTypesPriceChartResponseModel:
        """Fetch the monthly price trend of one floor plan via `GET /apt/danjis/{danjiId}/room-types/{danjiRoomTypeId}/price-chart`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 단지 화면에서 평형 탭을 고르면 나오는 평형 그래프다. 서버는 평형 ID 가
        그 단지 것인지 보지 않는다 (없는 ID 는 200 에 빈 `list`, 다른 단지의 평형 ID 도 그 평형의 값을 준다). 로그인이 필요 없다.

        Args:
            parameter: `danji_id`·`room_type_id` (경로), `dealType`, `period`.

        Returns:
            ZigbangDanjisRoomTypesPriceChartResponseModel: 거래 탭별(`trade`·`deposit`) 월별 시세·거래 건수(만원)와 그래프 범위.
        """
        response = self._client.get(
            url=self.danjis_room_types_price_chart_endpoint.format(danji_id=parameter.danji_id, room_type_id=parameter.room_type_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisRoomTypesPriceChartResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_room_types_price_chart(
        self,
        parameter: ZigbangDanjisRoomTypesPriceChartRequestParameterModel
    ) -> ZigbangDanjisRoomTypesPriceChartResponseModel:
        """Async variant of `run_request_danjis_room_types_price_chart`."""
        response = await self._async_client.get(
            url=self.danjis_room_types_price_chart_endpoint.format(danji_id=parameter.danji_id, room_type_id=parameter.room_type_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisRoomTypesPriceChartResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_schools(
        self,
        parameter: ZigbangDanjisSchoolsRequestParameterModel
    ) -> ZigbangDanjisSchoolsResponseModel:
        """Fetch the school zones of an apartment complex via `GET /apt/danjis/{danjiId}/schools`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 초등은 통학구역, 중·고는 학교군과 그 안의
        학교를 가까운 순으로 준다 (교육청 학구도 기준).

        Args:
            parameter: `danji_id` (경로).

        Returns:
            ZigbangDanjisSchoolsResponseModel: 초·중·고 학구와 학교.
        """
        response = self._client.get(url=self.danjis_schools_endpoint.format(danji_id=parameter.danji_id), headers=APT_HEADERS)
        raise_for_status(response=response)
        return ZigbangDanjisSchoolsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_schools(
        self,
        parameter: ZigbangDanjisSchoolsRequestParameterModel
    ) -> ZigbangDanjisSchoolsResponseModel:
        """Async variant of `run_request_danjis_schools`."""
        response = await self._async_client.get(url=self.danjis_schools_endpoint.format(danji_id=parameter.danji_id), headers=APT_HEADERS)
        raise_for_status(response=response)
        return ZigbangDanjisSchoolsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_bls_school_zones_v1(
        self,
        parameter: ZigbangBlsSchoolZonesV1RequestParameterModel
    ) -> ZigbangBlsSchoolZonesV1ResponseModel:
        """Fetch the school zones of a building lot via `GET /house/property/v1/bls/{pnu}/school_zones`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 원룸·빌라·오피스텔 매물 상세의 `pnu` 로
        조회한다. 거리는 m 정수다.

        Args:
            parameter: `pnu` (경로, 19자리).

        Returns:
            ZigbangBlsSchoolZonesV1ResponseModel: 초·중·고 학구와 학교.
        """
        response = self._client.get(url=self.bls_school_zones_v1_endpoint.format(pnu=parameter.pnu), headers=PLATFORM_HEADERS)
        raise_for_status(response=response)
        return ZigbangBlsSchoolZonesV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_bls_school_zones_v1(
        self,
        parameter: ZigbangBlsSchoolZonesV1RequestParameterModel
    ) -> ZigbangBlsSchoolZonesV1ResponseModel:
        """Async variant of `run_request_bls_school_zones_v1`."""
        response = await self._async_client.get(url=self.bls_school_zones_v1_endpoint.format(pnu=parameter.pnu), headers=PLATFORM_HEADERS)
        raise_for_status(response=response)
        return ZigbangBlsSchoolZonesV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_bls_rts_v2(
        self,
        parameter: ZigbangBlsRtsV2RequestParameterModel
    ) -> ZigbangBlsRtsV2ResponseModel:
        """Fetch the real transactions of a building lot via `GET /v2/bls/{pnu}/rts`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 원룸·빌라·오피스텔 매물 화면의 건물 실거래다. 옛 API
        클라이언트처럼 `Accept` 만 붙이고 플랫폼 헤더는 붙이지 않는다 (2026-11-19 웹 캡처). 로그인이 필요 없다. 거래가 없는
        필지는 빈 목록이다.

        Args:
            parameter: `pnu` (경로, 19자리).

        Returns:
            ZigbangBlsRtsV2ResponseModel: 실거래 (최근 거래부터, 금액은 만원).
        """
        response = self._client.get(url=self.bls_rts_v2_endpoint.format(pnu=parameter.pnu))
        raise_for_status(response=response)
        return ZigbangBlsRtsV2ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_bls_rts_v2(
        self,
        parameter: ZigbangBlsRtsV2RequestParameterModel
    ) -> ZigbangBlsRtsV2ResponseModel:
        """Async variant of `run_request_bls_rts_v2`."""
        response = await self._async_client.get(url=self.bls_rts_v2_endpoint.format(pnu=parameter.pnu))
        raise_for_status(response=response)
        return ZigbangBlsRtsV2ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_danjis_item_catalogs(
        self,
        parameter: ZigbangDanjisItemCatalogsRequestParameterModel
    ) -> ZigbangDanjisItemCatalogsResponseModel:
        """List apartment listings in a complex via `GET /apt/danjis/{danjiId}/item-catalogs`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 단지 페이지의 매물 목록과 같은
        엔드포인트다.

        Args:
            parameter: `danji_id` (경로) plus 거래 유형(`tranTypeIn`), 평형 ID, 만원 단위 가격 필터와
                `offset`/`limit` (최대 50).

        Returns:
            ZigbangDanjisItemCatalogsResponseModel: 전체 수, 거래 유형별 수, 평형 목록과 이번 페이지의 카탈로그.
        """
        response = self._client.get(
            url=self.danjis_item_catalogs_endpoint.format(danji_id=parameter.danji_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisItemCatalogsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_danjis_item_catalogs(
        self,
        parameter: ZigbangDanjisItemCatalogsRequestParameterModel
    ) -> ZigbangDanjisItemCatalogsResponseModel:
        """Async variant of `run_request_danjis_item_catalogs`."""
        response = await self._async_client.get(
            url=self.danjis_item_catalogs_endpoint.format(danji_id=parameter.danji_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=APT_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangDanjisItemCatalogsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_officetels_building_v1(
        self,
        parameter: ZigbangItemsOfficetelsBuildingV1RequestParameterModel
    ) -> ZigbangItemsOfficetelsBuildingV1ResponseModel:
        """List officetel pins in a building via `GET /house/property/v1/items/officetels/{buildingId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 없는 건물이면 400
        ("오피스텔 건물을 찾을 수 없습니다") 이다.

        Args:
            parameter: `building_id` (경로) plus `sales_types`, 가격·관리비(만원),
                구조·면적·층·욕실·옵션·시설 조건 (지도 목록과 같은 필터).

        Returns:
            ZigbangItemsOfficetelsBuildingV1ResponseModel: 건물 안 매물 핀과 건물 정보.
        """
        response = self._client.get(
            url=self.items_officetels_building_v1_endpoint.format(building_id=parameter.building_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsOfficetelsBuildingV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_officetels_building_v1(
        self,
        parameter: ZigbangItemsOfficetelsBuildingV1RequestParameterModel
    ) -> ZigbangItemsOfficetelsBuildingV1ResponseModel:
        """Async variant of `run_request_items_officetels_building_v1`."""
        response = await self._async_client.get(
            url=self.items_officetels_building_v1_endpoint.format(building_id=parameter.building_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsOfficetelsBuildingV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_store_article_stores_v2(
        self,
        payload: ZigbangStoreArticleStoresV2RequestPayloadModel
    ) -> ZigbangStoreArticleStoresV2ResponseModel:
        """List store locations in a circle or legal dongs via `POST /v2/store/article/stores`.

        POST 지만 조회 전용이라 idempotent 재시도를 쓴다. Same retry behaviour as
        `run_request_items_onerooms_v1`. 응답 최상위가 배열이라 `sections` 로 감싸 검증한다.

        Args:
            payload: `상권`(원: 중심·반경 m) 또는 `지역`(법정동 코드 10자리) 중 하나와 거래 유형, 1층 여부,
                업종, 면적(㎡) 조건.

        Returns:
            ZigbangStoreArticleStoresV2ResponseModel: 위치 묶음(조건에 맞는 상가, 공실).
        """
        response = self._client.post(
            url=self.store_article_stores_v2_endpoint,
            json=payload.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangStoreArticleStoresV2ResponseModel.model_validate({'sections': response.json()})

    @zigbang_retry
    async def arun_request_store_article_stores_v2(
        self,
        payload: ZigbangStoreArticleStoresV2RequestPayloadModel
    ) -> ZigbangStoreArticleStoresV2ResponseModel:
        """Async variant of `run_request_store_article_stores_v2`."""
        response = await self._async_client.post(
            url=self.store_article_stores_v2_endpoint,
            json=payload.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangStoreArticleStoresV2ResponseModel.model_validate({'sections': response.json()})

    @zigbang_retry
    def run_request_store_article_stores_list_v2(
        self,
        payload: ZigbangStoreArticleStoresListV2RequestPayloadModel
    ) -> ZigbangStoreArticleStoresListV2ResponseModel:
        """Fetch store summaries in a batch via `POST /v2/store/article/stores/list`.

        POST 지만 조회 전용이라 idempotent 재시도를 쓴다. Same retry behaviour as
        `run_request_items_onerooms_v1`. 응답 최상위가 배열이라 `items` 로 감싸 검증한다.

        Args:
            payload: `item_ids`.

        Returns:
            ZigbangStoreArticleStoresListV2ResponseModel: 가격·면적·층·업종이 담긴 요약.
        """
        response = self._client.post(
            url=self.store_article_stores_list_v2_endpoint,
            json=payload.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangStoreArticleStoresListV2ResponseModel.model_validate({'items': response.json()})

    @zigbang_retry
    async def arun_request_store_article_stores_list_v2(
        self,
        payload: ZigbangStoreArticleStoresListV2RequestPayloadModel
    ) -> ZigbangStoreArticleStoresListV2ResponseModel:
        """Async variant of `run_request_store_article_stores_list_v2`."""
        response = await self._async_client.post(
            url=self.store_article_stores_list_v2_endpoint,
            json=payload.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangStoreArticleStoresListV2ResponseModel.model_validate({'items': response.json()})

    @zigbang_retry
    def run_request_store_article_store_v2(
        self,
        parameter: ZigbangStoreArticleStoreV2RequestParameterModel
    ) -> ZigbangStoreArticleStoreV2ResponseModel:
        """Fetch a store detail via `GET /v2/store/article/stores/{itemId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 없는 매물이면 404 다.

        Args:
            parameter: `item_id` (경로).

        Returns:
            ZigbangStoreArticleStoreV2ResponseModel: 상가 상세와 인근 지하철역.
        """
        response = self._client.get(
            url=self.store_article_store_v2_endpoint.format(item_id=parameter.item_id),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangStoreArticleStoreV2ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_store_article_store_v2(
        self,
        parameter: ZigbangStoreArticleStoreV2RequestParameterModel
    ) -> ZigbangStoreArticleStoreV2ResponseModel:
        """Async variant of `run_request_store_article_store_v2`."""
        response = await self._async_client.get(
            url=self.store_article_store_v2_endpoint.format(item_id=parameter.item_id),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangStoreArticleStoreV2ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_guest_items_search(
        self,
        parameter: ZigbangGuestItemsSearchRequestParameterModel
    ) -> ZigbangGuestItemsSearchResponseModel:
        """Search short-term stay IDs via `GET stay-apis.zigbang.com/guest/items/search`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 잘못된 필터 값은 400
        `VALIDATION_ERROR` 다 (허용 값은 요청 모델의 Literal). 요약은 by-ids 로 따로 받는다.

        Args:
            parameter: 검색 유형(`type`)과 지역(`local1~3`) 또는 역·학교 좌표(`lat`·`lng`),
                정렬, 그리고 지도 검색과 같은 요금·옵션·입주·퇴거일 조건.

        Returns:
            ZigbangGuestItemsSearchResponseModel: 조건에 맞는 매물 ID 목록 (노출 중인 매물만).
        """
        response = self._client.get(
            url=self.stay_base_url + self.guest_items_search_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsSearchResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_guest_items_search(
        self,
        parameter: ZigbangGuestItemsSearchRequestParameterModel
    ) -> ZigbangGuestItemsSearchResponseModel:
        """Async variant of `run_request_guest_items_search`."""
        response = await self._async_client.get(
            url=self.stay_base_url + self.guest_items_search_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsSearchResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_guest_items_markers(
        self,
        parameter: ZigbangGuestItemsMarkersRequestParameterModel
    ) -> ZigbangGuestItemsMarkersResponseModel:
        """List short-term stay pins via `GET stay-apis.zigbang.com/guest/items/markers`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 잘못된 필터 값은 400
        `VALIDATION_ERROR` 다 (허용 값은 요청 모델의 Literal).

        Args:
            parameter: `geohash` plus 주당 요금(만원), 방 수, 방 종류, 면적, 할인, 옵션,
                층, 입주·퇴거일 조건.

        Returns:
            ZigbangGuestItemsMarkersResponseModel: 칸 안의 매물 핀(ID·좌표·주당 요금).
        """
        response = self._client.get(
            url=self.stay_base_url + self.guest_items_markers_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsMarkersResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_guest_items_markers(
        self,
        parameter: ZigbangGuestItemsMarkersRequestParameterModel
    ) -> ZigbangGuestItemsMarkersResponseModel:
        """Async variant of `run_request_guest_items_markers`."""
        response = await self._async_client.get(
            url=self.stay_base_url + self.guest_items_markers_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsMarkersResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_guest_items_by_ids(
        self,
        parameter: ZigbangGuestItemsByIdsRequestParameterModel
    ) -> ZigbangGuestItemsByIdsResponseModel:
        """Fetch short-term stay summaries via `GET stay-apis.zigbang.com/guest/items/by-ids`.

        Same retry behaviour as `run_request_items_onerooms_v1`.

        Args:
            parameter: `item_ids` (같은 키 반복, 최대 100).

        Returns:
            ZigbangGuestItemsByIdsResponseModel: 주당 요금(원)·면적·층·할인이 담긴 요약.
        """
        response = self._client.get(
            url=self.stay_base_url + self.guest_items_by_ids_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsByIdsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_guest_items_by_ids(
        self,
        parameter: ZigbangGuestItemsByIdsRequestParameterModel
    ) -> ZigbangGuestItemsByIdsResponseModel:
        """Async variant of `run_request_guest_items_by_ids`."""
        response = await self._async_client.get(
            url=self.stay_base_url + self.guest_items_by_ids_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsByIdsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_guest_items(
        self,
        parameter: ZigbangGuestItemsRequestParameterModel
    ) -> ZigbangGuestItemsResponseModel:
        """Fetch a short-term stay detail via `GET stay-apis.zigbang.com/guest/items/{itemId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 없는 매물이면 404 다.

        Args:
            parameter: `item_id` (경로).

        Returns:
            ZigbangGuestItemsResponseModel: 단기임대 매물 상세 (금액은 원 단위. `hostId` 로 임대인의 다른 방을 찾는다).
        """
        response = self._client.get(
            url=self.stay_base_url + self.guest_items_endpoint.format(item_id=parameter.item_id),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_guest_items(
        self,
        parameter: ZigbangGuestItemsRequestParameterModel
    ) -> ZigbangGuestItemsResponseModel:
        """Async variant of `run_request_guest_items`."""
        response = await self._async_client.get(
            url=self.stay_base_url + self.guest_items_endpoint.format(item_id=parameter.item_id),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_guest_items_reviews(
        self,
        parameter: ZigbangGuestItemsReviewsRequestParameterModel
    ) -> ZigbangGuestItemsReviewsResponseModel:
        """Fetch the review summary of a short-term stay via `GET stay-apis.zigbang.com/guest/items/{itemId}/reviews`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 단기임대 상세 화면의 후기·평점이다 (2026-11-19 웹 대조
        조사). 로그인이 필요 없다. 없는 매물도 200 에 후기 0건 요약이 오고, `limit` 이 51 이상이면 400 이다 (2026-11-19 실측).
        후기 글·닉네임·사진은 읽지 않는다.

        Args:
            parameter: `item_id` (경로) plus `limit` (1~50).

        Returns:
            ZigbangGuestItemsReviewsResponseModel: 평균 평점과 후기 수 요약.
        """
        response = self._client.get(
            url=self.stay_base_url + self.guest_items_reviews_endpoint.format(item_id=parameter.item_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsReviewsResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_guest_items_reviews(
        self,
        parameter: ZigbangGuestItemsReviewsRequestParameterModel
    ) -> ZigbangGuestItemsReviewsResponseModel:
        """Async variant of `run_request_guest_items_reviews`."""
        response = await self._async_client.get(
            url=self.stay_base_url + self.guest_items_reviews_endpoint.format(item_id=parameter.item_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsReviewsResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_guest_items_host(
        self,
        parameter: ZigbangGuestItemsHostRequestParameterModel
    ) -> ZigbangGuestItemsHostResponseModel:
        """List the other short-term stays of a host via `GET stay-apis.zigbang.com/guest/items/host/{hostId}`.

        Same retry behaviour as `run_request_items_onerooms_v1`. 웹 단기임대 상세 화면의 임대인의 다른 방이다 (2026-11-19 웹 대조
        조사). 로그인이 필요 없다. 없는 임대인은 404 ('임대인을 찾을 수 없습니다') 다 (2026-11-19 실측).

        Args:
            parameter: `host_id` (경로) plus `excludeItemId`, `page`, `limit` (1~50).

        Returns:
            ZigbangGuestItemsHostResponseModel: 임대인의 매물 요약(`by-ids` 와 같은 꼴)과 전체 수.
        """
        response = self._client.get(
            url=self.stay_base_url + self.guest_items_host_endpoint.format(host_id=parameter.host_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsHostResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_guest_items_host(
        self,
        parameter: ZigbangGuestItemsHostRequestParameterModel
    ) -> ZigbangGuestItemsHostResponseModel:
        """Async variant of `run_request_guest_items_host`."""
        response = await self._async_client.get(
            url=self.stay_base_url + self.guest_items_host_endpoint.format(host_id=parameter.host_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=STAY_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangGuestItemsHostResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_subways_onerooms_v1(
        self,
        parameter: ZigbangItemsSubwaysOneroomsV1RequestParameterModel
    ) -> ZigbangItemsSubwaysOneroomsV1ResponseModel:
        """List one-room pins around a station via `GET /house/property/v1/items/subways/{subwayId}/onerooms`.

        Same retry behaviour as `run_request_items_onerooms_v1`.

        Args:
            parameter: 경로의 `subway_id`, km 단위 `radius`, 선택 `sales_types` (전세/월세/단기) 와
                지도 목록과 같은 만원 단위 가격·관리비·상세 필터.

        Returns:
            ZigbangItemsSubwaysOneroomsV1ResponseModel: 역 반경 안의 매물 핀(ID·좌표). 지도 목록과
                같은 응답 모양이다.
        """
        response = self._client.get(
            url=self.items_subways_onerooms_v1_endpoint.format(subway_id=parameter.subway_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsSubwaysOneroomsV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_subways_onerooms_v1(
        self,
        parameter: ZigbangItemsSubwaysOneroomsV1RequestParameterModel
    ) -> ZigbangItemsSubwaysOneroomsV1ResponseModel:
        """Async variant of `run_request_items_subways_onerooms_v1`."""
        response = await self._async_client.get(
            url=self.items_subways_onerooms_v1_endpoint.format(subway_id=parameter.subway_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsSubwaysOneroomsV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_subways_officetels_v1(
        self,
        parameter: ZigbangItemsSubwaysOfficetelsV1RequestParameterModel
    ) -> ZigbangItemsSubwaysOfficetelsV1ResponseModel:
        """List officetel pins around a station via `GET /house/property/v1/items/subways/{subwayId}/officetels`.

        Same retry behaviour as `run_request_items_onerooms_v1`.

        Args:
            parameter: 경로의 `subway_id`, km 단위 `radius`, 선택 `sales_types` (전세/월세/매매/단기) 와
                지도 목록과 같은 만원 단위 가격·관리비·상세 필터.

        Returns:
            ZigbangItemsSubwaysOfficetelsV1ResponseModel: 역 반경 안의 매물 핀(ID·좌표). 지도 목록과
                같은 응답 모양이다.
        """
        response = self._client.get(
            url=self.items_subways_officetels_v1_endpoint.format(subway_id=parameter.subway_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsSubwaysOfficetelsV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_subways_officetels_v1(
        self,
        parameter: ZigbangItemsSubwaysOfficetelsV1RequestParameterModel
    ) -> ZigbangItemsSubwaysOfficetelsV1ResponseModel:
        """Async variant of `run_request_items_subways_officetels_v1`."""
        response = await self._async_client.get(
            url=self.items_subways_officetels_v1_endpoint.format(subway_id=parameter.subway_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsSubwaysOfficetelsV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    def run_request_items_subways_villas_v1(
        self,
        parameter: ZigbangItemsSubwaysVillasV1RequestParameterModel
    ) -> ZigbangItemsSubwaysVillasV1ResponseModel:
        """List villa pins around a station via `GET /house/property/v1/items/subways/{subwayId}/villas`.

        Same retry behaviour as `run_request_items_onerooms_v1`.

        Args:
            parameter: 경로의 `subway_id`, km 단위 `radius`, 선택 `sales_types` (전세/월세/매매/단기) 와
                지도 목록과 같은 만원 단위 가격·관리비·상세 필터.

        Returns:
            ZigbangItemsSubwaysVillasV1ResponseModel: 역 반경 안의 매물 핀(ID·좌표). 지도 목록과
                같은 응답 모양이다.
        """
        response = self._client.get(
            url=self.items_subways_villas_v1_endpoint.format(subway_id=parameter.subway_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsSubwaysVillasV1ResponseModel.model_validate(response.json())

    @zigbang_retry
    async def arun_request_items_subways_villas_v1(
        self,
        parameter: ZigbangItemsSubwaysVillasV1RequestParameterModel
    ) -> ZigbangItemsSubwaysVillasV1ResponseModel:
        """Async variant of `run_request_items_subways_villas_v1`."""
        response = await self._async_client.get(
            url=self.items_subways_villas_v1_endpoint.format(subway_id=parameter.subway_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=PLATFORM_HEADERS
        )
        raise_for_status(response=response)
        return ZigbangItemsSubwaysVillasV1ResponseModel.model_validate(response.json())

