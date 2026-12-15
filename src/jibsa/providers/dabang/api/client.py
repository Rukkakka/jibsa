from functools import cached_property

from httpx import (
    AsyncClient,
    Client,
    HTTPStatusError,
    Request,
)
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
)

from jibsa.core.browser import EntryOpenError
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
from jibsa.providers.dabang.api.models.request.common import (
    DabangComplexV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.complex.detail import (
    DabangComplexLoanCalcConditionV5RequestParameterModel,
    DabangComplexSummaryV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.complex.listings import (
    DabangRoomListCategoryComplexV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.complex.search import (
    DabangComplexListCategoryV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.listing import (
    DabangNewRoomDetailV3RequestParameterModel,
    DabangRoomGetRoomIdV3RequestParameterModel,
    DabangRoomListCategoryV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.nearby.places import (
    DabangNearV5RequestParameterModel,
    DabangPetPlacesV5RequestParameterModel,
    DabangPublicDataCarShareZoneV5RequestParameterModel,
    DabangTransitNearV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.nearby.station import (
    DabangMarkersCategoryV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.neighborhood.hot_places import (
    DabangRegionInfoHotPlacesV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.neighborhood.info import (
    DabangRegionInfoRegionalCountV5RequestParameterModel,
    DabangRegionInfoRegionalSummaryV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.neighborhood.popular import (
    DabangRegionInfoRoomRegionalPopularRoomV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.ranking.region import (
    DabangRegionInfoRankingV5RequestParameterModel,
    DabangRegionInfoRealEstateRankingV5RequestParameterModel,
    DabangRegionInfoRoomRankingV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.ranking.trade import (
    DabangRealPriceTradeRankingsComplexV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.ranking.trending import (
    DabangRealTimeWatchRankingsV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.real_price.nearby import (
    DabangRealPriceComplexPricePerPyV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.real_price.trades import (
    DabangRealPriceComplexHistoriesV5RequestParameterModel,
    DabangRealPriceHouseHistoryV5RequestParameterModel,
    DabangRealPriceHouseInitV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.real_price.trend import (
    DabangRealPriceComplexChartsV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.region import (
    DabangGeojsonRegionRequestParameterModel,
    DabangLocSearchV5RequestParameterModel,
    DabangRegionCitiesV5RequestParameterModel,
    DabangRegionStatesV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.sale.detail import (
    DabangSaleInLotsDetail2V3RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.sale.schedule import (
    DabangSaleInLotsListScheduleSearchV3RequestParameterModel,
    DabangSaleInLotsListScheduleV3RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.sale.search import (
    DabangSaleInLotsListSearch3V3RequestParameterModel,
    DabangSaleListCategoryBboxV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.school.detail import (
    DabangEducationKinderSchoolV3RequestParameterModel,
    DabangEducationNurserySchoolV3RequestParameterModel,
    DabangEducationV3RequestParameterModel,
)
from jibsa.providers.dabang.api.models.request.school.search import (
    DabangRegionInfoSchoolRegionalV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.response.common import (
    DabangComplexV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.complex.detail import (
    DabangComplexLoanCalcConditionV5ResponseModel,
    DabangComplexSummaryV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.complex.listings import (
    DabangRoomListCategoryComplexV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.complex.search import (
    DabangComplexListCategoryV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.listing import (
    DabangNewRoomDetailV3ResponseModel,
    DabangRoomGetRoomIdV3ResponseModel,
    DabangRoomListCategoryV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.nearby.places import (
    DabangNearV5ResponseModel,
    DabangPetPlacesV5ResponseModel,
    DabangPublicDataCarShareZoneV5ResponseModel,
    DabangTransitNearV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.nearby.station import (
    DabangMarkersCategoryV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.neighborhood.hot_places import (
    DabangRegionInfoHotPlacesV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.neighborhood.info import (
    DabangRegionInfoRegionalCountV5ResponseModel,
    DabangRegionInfoRegionalSummaryV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.neighborhood.popular import (
    DabangRegionInfoRoomRegionalPopularRoomV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.ranking.region import (
    DabangRegionInfoRankingV5ResponseModel,
    DabangRegionInfoRealEstateRankingV5ResponseModel,
    DabangRegionInfoRoomRankingV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.ranking.trade import (
    DabangRealPriceTradeRankingsComplexV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.ranking.trending import (
    DabangRealTimeWatchRankingsV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.real_price.nearby import (
    DabangRealPriceComplexPricePerPyV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.real_price.trades import (
    DabangRealPriceComplexHistoriesV5ResponseModel,
    DabangRealPriceHouseHistoryV5ResponseModel,
    DabangRealPriceHouseInitV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.real_price.trend import (
    DabangRealPriceComplexChartsV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.region import (
    DabangGeojsonRegionResponseModel,
    DabangLocSearchV5ResponseModel,
    DabangRegionCitiesV5ResponseModel,
    DabangRegionStatesV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.sale.detail import (
    DabangSaleInLotsDetail2V3ResponseModel,
)
from jibsa.providers.dabang.api.models.response.sale.schedule import (
    DabangSaleInLotsListScheduleSearchV3ResponseModel,
    DabangSaleInLotsListScheduleV3ResponseModel,
)
from jibsa.providers.dabang.api.models.response.sale.search import (
    DabangSaleInLotsListSearch3V3ResponseModel,
    DabangSaleListCategoryBboxV5ResponseModel,
)
from jibsa.providers.dabang.api.models.response.school.detail import (
    DabangEducationV3ResponseModel,
    DabangKinderEducationV3ResponseModel,
    DabangNurseryEducationV3ResponseModel,
)
from jibsa.providers.dabang.api.models.response.school.search import (
    DabangRegionInfoSchoolRegionalV5ResponseModel,
)

from typing import ClassVar


dabang_retry = retry(
    retry=retry_if_exception(should_retry_idempotent),
    stop=stop_after_attempt(3),
    wait=wait_retry_after,
    reraise=True,
    before_sleep=log_retry_before_sleep,
)
"""조회 전용 엔드포인트 공통 재시도: 최대 3회, 1초(또는 `Retry-After`) 간격, 5xx·429·timeout·transport 오류만."""

# 새 방식(`/api/v5/`) 요청에 웹이 붙이는 헤더 (fetch 청크 `requestHeaders`, 2026-10-25. 2026-11-12 실측도 같다). 웹은 v5 용
# axios 인스턴스만 이 헤더를 더 붙인다. 옛 방식(`/api/3/`)은 헤더 대신 쿼리에 버전을 붙인다 (`DabangV3RequestParameterModel`)
V5_HEADERS: dict[str, str] = {
    'D-Api-Version': '5.0.0',
    'D-App-Version': '1',
    'D-Call-Type': 'web',
}


def should_retry_education(exc: BaseException) -> bool:
    """학교·유치원·어린이집 상세 재시도 술어. 500 만 빼고 `should_retry_idempotent` 와 같다.

    학교 상세는 단계와 코드가 맞지 않거나 없는 코드면 늘 500 이다 (2026-10-25 실측: 휘문중 S010000736 을 고등학교로, 없는
    코드 S999999999 를 중학교로. 2026-11-14 실측: 없는 어린이집·유치원 코드도). 다시 보내도 같은 응답이라 요청 제한 몫과 대기만 쓴다. 첫 화면(다방 홈)의 500
    (`EntryStatusError`)은 학교 상세 응답이 아니라 사이트 장애라 다른 5xx 처럼 재시도한다.
    """
    if isinstance(exc, HTTPStatusError) and exc.response.status_code == 500 and not isinstance(exc, EntryOpenError):
        return False
    return should_retry_idempotent(exc)


dabang_education_retry = retry(
    retry=retry_if_exception(should_retry_education),
    stop=stop_after_attempt(3),
    wait=wait_retry_after,
    reraise=True,
    before_sleep=log_retry_before_sleep,
)
"""학교·유치원·어린이집 상세 전용 재시도: `dabang_retry` 와 같고 500 은 다시 보내지 않는다 (`should_retry_education`)."""


# 웹 사이트와 API 가 같은 호스트다. 출력 url 칸의 링크는 바꿀 수 있는 클라이언트 `host` 가 아니라 이 웹 주소로 만든다
DABANG_HOST: str = 'www.dabangapp.com'
DABANG_WEB_URL: str = create_base_url(DABANG_HOST)


class DabangClient(BaseHTTPClient):
    """다방 (www.dabangapp.com) 비공식 웹 API 클라이언트.

    로그인·토큰 없이 장소 검색, 매물 지도 목록(원룸·투룸, 주택·빌라, 오피스텔, 아파트), 매물 상세, 단지 목록·상세·요약·대출 계산
    조건, 단지 매물, 실거래, 시세 흐름, 평형대 평당가와 주변 단지 비교, 동네정보(요약·시설 수·인기 매물·동 안 학교 목록·핫플레이스), 매물·단지·분양
    주변 교통·시설과 단지 반려동물 장소·매물·단지 카셰어링 존, 지도 집계(역 둘레 평균 매물가)와 동 경계 파일, 분양(지도 목록·지역 목록·상세·청약 일정과 그 하루 상세), 학교·유치원·
    어린이집 상세(학교알리미·유치원알리미·어린이집정보공개포털 공시), 전국 조회·거래 순위, 범위 안 동·단지 순위(부동산·매물정보·학교·인구·시설), 시·도·시·군·구 목록을
    조회한다. 금액은 **만원** 이지만 상세 관리비(`maintenance_cost`)와 단지
    평형 관리비(`maintenanceTotalPrice`)는 원이다. 목록 가격은 숫자 없이 글자('1000/63', '3억9000')로만 온다.

    API 가 두 방식이다. 새 방식 `/api/v5/` 는 `D-Api-Version` 등 헤더(`V5_HEADERS`)를 붙이고 응답 봉투
    `{code, msg, result}` 에 camelCase 로 온다. 옛 방식 `/api/3/`(상세·매물번호)은 쿼리에 `api_version=3.0.1` 등을 붙이고
    봉투 없이 snake_case 로 온다. 없는 주소는 404 대신 **403 빈 응답** 이다 (아무 주소나 넣어도 같다, 2026-10-25 실측).
    그래서 403 은 요청 제한이 아니라 주소·경로 값이 틀린 것으로 본다.

    엔드포인트 action id 는 `/api` 를 버리고 경로 파라미터를 뺀 세그먼트를 `_` 로 이은 뒤 버전(`v5`, `3`)을 끝으로 옮긴다
    (`/api/v5/loc/search` → `loc_search_v5`, `/api/3/new-room/detail` → `new_room_detail_v3`,
    `/api/v5/room-list/category/{category}/{search_type}` → `room_list_category_v5`,
    `/api/v5/room-list/category/{category}/complex` → `room_list_category_complex_v5`, `/api/v5/{target}/{target_id}/near` →
    `near_v5`, `/api/3/education/{level}/{school_code}` → `education_v3`, `/api/3/education/nursery-school/{school_code}` →
    `education_nursery_school_v3`, `/api/v5/region-info/{topic}/ranking/{metric}` → `region_info_ranking_v5`,
    `/api/v5/region-info/school/regional/{level}` → `region_info_school_regional_v5`,
    `/api/v5/complex/{complex_id}/loan-calc-condition` → `complex_loan_calc_condition_v5`,
    `/api/v5/region-info/room/ranking/{metric}` → `region_info_room_ranking_v5`, `/api/v5/public-data/{target}/car-share-zone` →
    `public_data_car_share_zone_v5`). 동 경계는 지도 집계가 주는 CDN
    (`geojson_host`) 파일이라 버전이 없다 (`geojson_region`).

    Args:
        host: 웹·API 호스트 (스킴 제외). Defaults to 'www.dabangapp.com'.
        geojson_host: 동 경계 파일 CDN 호스트. Defaults to 'd2pi55cyzoqmrc.cloudfront.net'.
        rate_limit: 요청 제한 정책. Defaults to 0.5초 간격·분당 60회·429 후 5분 쿨다운.

    Attributes:
        base_url: `host` 로 만든 https 베이스 URL.
        geojson_base_url: 동 경계 파일 베이스 URL.

    Example:
        >>> with DabangClient() as client:
        ...     client.run_request_loc_search_v5(DabangLocSearchV5RequestParameterModel(search_keyword='역삼동'))
    """

    loc_search_v5_endpoint: ClassVar[str] = '/api/v5/loc/search'
    room_list_category_v5_endpoint: ClassVar[str] = '/api/v5/room-list/category/{category}/{search_type}'
    room_list_category_complex_v5_endpoint: ClassVar[str] = '/api/v5/room-list/category/{category}/complex'
    complex_list_category_v5_endpoint: ClassVar[str] = '/api/v5/complex-list/category/{category}/{search_type}'
    complex_v5_endpoint: ClassVar[str] = '/api/v5/complex/{complex_id}'
    complex_summary_v5_endpoint: ClassVar[str] = '/api/v5/complex/{complex_type}/summary'
    complex_loan_calc_condition_v5_endpoint: ClassVar[str] = '/api/v5/complex/{complex_id}/loan-calc-condition'
    real_price_complex_histories_v5_endpoint: ClassVar[str] = '/api/v5/real-price/complex/histories'
    real_price_house_history_v5_endpoint: ClassVar[str] = '/api/v5/real-price/house/history'
    real_price_house_init_v5_endpoint: ClassVar[str] = '/api/v5/real-price/house/init'
    real_price_complex_charts_v5_endpoint: ClassVar[str] = '/api/v5/real-price/complex/charts'
    real_price_complex_price_per_py_v5_endpoint: ClassVar[str] = '/api/v5/real-price/complex/price-per-py'
    new_room_detail_v3_endpoint: ClassVar[str] = '/api/3/new-room/detail'
    room_get_room_id_v3_endpoint: ClassVar[str] = '/api/3/room/get-room-id'
    education_v3_endpoint: ClassVar[str] = '/api/3/education/{level}/{school_code}'
    education_nursery_school_v3_endpoint: ClassVar[str] = '/api/3/education/nursery-school/{school_code}'
    education_kinder_school_v3_endpoint: ClassVar[str] = '/api/3/education/kinder-school/{school_code}'
    region_info_school_regional_v5_endpoint: ClassVar[str] = '/api/v5/region-info/school/regional/{level}'
    geojson_region_endpoint: ClassVar[str] = '/geojson/region/{code}'
    region_info_regional_summary_v5_endpoint: ClassVar[str] = '/api/v5/region-info/{topic}/regional/summary'
    region_info_regional_count_v5_endpoint: ClassVar[str] = '/api/v5/region-info/{topic}/regional/count'
    region_info_room_regional_popular_room_v5_endpoint: ClassVar[str] = '/api/v5/region-info/room/regional/popular-room'
    region_info_hot_places_v5_endpoint: ClassVar[str] = '/api/v5/region-info/hot-places'
    transit_near_v5_endpoint: ClassVar[str] = '/api/v5/transit/near/{target}'
    near_v5_endpoint: ClassVar[str] = '/api/v5/{target}/{target_id}/near'
    pet_places_v5_endpoint: ClassVar[str] = '/api/v5/pet-places'
    public_data_car_share_zone_v5_endpoint: ClassVar[str] = '/api/v5/public-data/{target}/car-share-zone'
    markers_category_v5_endpoint: ClassVar[str] = '/api/v5/markers/category/{category}'
    region_states_v5_endpoint: ClassVar[str] = '/api/v5/region/states'
    region_cities_v5_endpoint: ClassVar[str] = '/api/v5/region/cities'
    sale_list_category_bbox_v5_endpoint: ClassVar[str] = '/api/v5/sale-list/category/bbox'
    real_time_watch_rankings_v5_endpoint: ClassVar[str] = '/api/v5/real-time-watch-rankings/{unit}'
    real_price_trade_rankings_complex_v5_endpoint: ClassVar[str] = '/api/v5/real-price/trade/rankings/complex'
    region_info_real_estate_ranking_v5_endpoint: ClassVar[str] = '/api/v5/region-info/real-estate/ranking/{unit}/{metric}'
    region_info_ranking_v5_endpoint: ClassVar[str] = '/api/v5/region-info/{topic}/ranking/{metric}'
    region_info_room_ranking_v5_endpoint: ClassVar[str] = '/api/v5/region-info/room/ranking/{metric}'
    sale_in_lots_detail2_v3_endpoint: ClassVar[str] = '/api/3/sale-in-lots/detail2'
    sale_in_lots_list_schedule_v3_endpoint: ClassVar[str] = '/api/3/sale-in-lots/list/schedule'
    sale_in_lots_list_schedule_search_v3_endpoint: ClassVar[str] = '/api/3/sale-in-lots/list/schedule/search'
    sale_in_lots_list_search3_v3_endpoint: ClassVar[str] = '/api/3/sale-in-lots/list/search3'

    source_name: ClassVar[str] = 'dabang'
    default_rate_limit: ClassVar[RateLimitPolicy] = RateLimitPolicy(
        min_interval=0.5,
        max_per_minute=60,
        cooldown=300,
    )

    browser_entry_url: ClassVar[str] = f'{DABANG_WEB_URL}/'
    # 다방 API 는 쿠키 없이도 응답하고, 첫 화면에서 다방이 심는 쿠키는 분석·광고용뿐이라 기다릴 쿠키가 없다 (2026-11-09 실측)
    browser_ready_cookie: ClassVar[str | None] = None
    # 다방은 없는 주소에 404 대신 403 빈 응답을 준다. 거부가 아니라 쿠키를 버리지 않는다. 다방 API 는 쿠키를 보지 않아(위 줄,
    # 쿠키는 분석·광고용뿐) 정말 막힌 403 이어도 쿠키를 버려서 풀릴 것이 없다. 다방이 방문자 쿠키(WAF 토큰 등)를 요구하기
    # 시작하면 그때 본문이 있는 403 만 버리게 바꾼다
    browser_discard_statuses: ClassVar[frozenset[int]] = frozenset()

    host: str = DABANG_HOST

    geojson_host: str = 'd2pi55cyzoqmrc.cloudfront.net'

    @property
    def base_url(self) -> str:
        return create_base_url(self.host)

    @property
    def geojson_base_url(self) -> str:
        return create_base_url(self.geojson_host)

    @property
    def base_header(self) -> dict[str, str]:
        # 웹의 axios 인스턴스(v5·v3 둘 다)가 모든 요청에 붙이는 기본 헤더 (fetch 청크 2026-10-25, 2026-11-12 웹 화면 8개 요청
        # 109건 실측). 번들의 Content-Type 은 axios 가 본문 없는 GET 에서 지워 넣지 않는다 (본문이 있으면 httpx 가 붙인다).
        # UA·Referer·쿠키·언어는 브라우저가 연 첫 화면 기준으로 붙인다 (`core/browser/`)
        return {
            'Accept': 'application/json, text/plain, */*',
            'csrf': 'token',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
            'Expires': '-1',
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

    def _geojson_request(self, client: Client | AsyncClient, code: str) -> Request:
        request = client.build_request('GET', self.geojson_base_url + self.geojson_region_endpoint.format(code=code))
        # 웹은 이 파일을 axios 가 아니라 `fetch(url)` 로 받아 헤더를 하나도 붙이지 않는다 (2026-11-12 실측, Accept 는 fetch 기본값
        # `*/*`). 그래서 기본 헤더를 모두 지운다. 동 경계 CDN 은 csrf 헤더를 허용하지 않아, 다른 출처라 브라우저가 먼저 보내는
        # 사전 확인(OPTIONS)이 403 이 된다 (2026-11-09 실측)
        for name in self.base_header:
            # 클라이언트를 다른 헤더로 만들었으면 없는 헤더도 있어 del 은 KeyError 로 끝난다 (2026-11-12 리뷰)
            request.headers.pop(name, None)
        return request

    @dabang_retry
    def run_request_loc_search_v5(
        self,
        parameter: DabangLocSearchV5RequestParameterModel
    ) -> DabangLocSearchV5ResponseModel:
        """Search dongs, stations, universities and complexes via `GET /api/v5/loc/search`.

        Retries up to 3 attempts on HTTP 5xx/429 responses and httpx
        timeout/transport errors, waiting for the server's `Retry-After` on a
        5xx/429 (1s when the header is absent; a `Retry-After` over 60s stops
        retrying instead of waiting); any other error, and the
        final failed attempt, is raised. 요청 제한이 켜져 있으면(기본) 429 는
        재시도 없이 곧바로 `RateLimitedError` (쿨다운) 로 끝난다.

        Args:
            parameter: 검색어와 찾을 종류.

        Returns:
            DabangLocSearchV5ResponseModel: 동(법정동 코드 8자리·동 번호)·역(번호·반경)·대학·단지 후보.
        """
        response = self._client.get(
            url=self.loc_search_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangLocSearchV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_loc_search_v5(
        self,
        parameter: DabangLocSearchV5RequestParameterModel
    ) -> DabangLocSearchV5ResponseModel:
        """Async variant of `run_request_loc_search_v5` (`GET /api/v5/loc/search`)."""
        response = await self._async_client.get(
            url=self.loc_search_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangLocSearchV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_geojson_region(
        self,
        parameter: DabangGeojsonRegionRequestParameterModel
    ) -> DabangGeojsonRegionResponseModel:
        """Fetch a dong boundary via `GET /geojson/region/{code}` on `geojson_host`.

        Same retry behaviour as `run_request_loc_search_v5`. 다방 지도 집계(`markers`)가 동마다 주는 경계 파일 주소다.
        다방 API 와 같은 요청 제한을 거친다.

        Args:
            parameter: 법정동 코드 앞 8자리.

        Returns:
            DabangGeojsonRegionResponseModel: 동 경계 (MultiPolygon).
        """
        response = self._client.send(self._geojson_request(self._client, parameter.code))
        raise_for_status(response=response)
        return DabangGeojsonRegionResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_geojson_region(
        self,
        parameter: DabangGeojsonRegionRequestParameterModel
    ) -> DabangGeojsonRegionResponseModel:
        """Async variant of `run_request_geojson_region` (`GET /geojson/region/{code}`)."""
        response = await self._async_client.send(self._geojson_request(self._async_client, parameter.code))
        raise_for_status(response=response)
        return DabangGeojsonRegionResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_room_list_category_v5(
        self,
        parameter: DabangRoomListCategoryV5RequestParameterModel
    ) -> DabangRoomListCategoryV5ResponseModel:
        """List one page (24) of listings via `GET /api/v5/room-list/category/{category}/{search_type}`.

        Same retry behaviour as `run_request_loc_search_v5`. 유형(`one-two`·`house-villa`·`officetel`·`apt`)마다 필터 항목이
        다르고, 아파트는 동·대학 검색이 없다 (요청 모델이 막는다).

        Args:
            parameter: 유형·찾는 방식·필터·쪽.

        Returns:
            DabangRoomListCategoryV5ResponseModel: 매물과 광고, 조건에 맞는 매물 수.
        """
        response = self._client.get(
            url=self.room_list_category_v5_endpoint.format(category=parameter.category, search_type=parameter.search_type),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRoomListCategoryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_room_list_category_v5(
        self,
        parameter: DabangRoomListCategoryV5RequestParameterModel
    ) -> DabangRoomListCategoryV5ResponseModel:
        """Async variant of `run_request_room_list_category_v5`."""
        response = await self._async_client.get(
            url=self.room_list_category_v5_endpoint.format(category=parameter.category, search_type=parameter.search_type),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRoomListCategoryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_room_list_category_complex_v5(
        self,
        parameter: DabangRoomListCategoryComplexV5RequestParameterModel
    ) -> DabangRoomListCategoryComplexV5ResponseModel:
        """List one page (24) of a complex's listings via `GET /api/v5/room-list/category/{category}/complex`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 단지 ID·유형 필터·거래 유형과 평형·쪽.

        Returns:
            DabangRoomListCategoryComplexV5ResponseModel: 단지 매물과 광고.
        """
        response = self._client.get(
            url=self.room_list_category_complex_v5_endpoint.format(category=parameter.category),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRoomListCategoryComplexV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_room_list_category_complex_v5(
        self,
        parameter: DabangRoomListCategoryComplexV5RequestParameterModel
    ) -> DabangRoomListCategoryComplexV5ResponseModel:
        """Async variant of `run_request_room_list_category_complex_v5`."""
        response = await self._async_client.get(
            url=self.room_list_category_complex_v5_endpoint.format(category=parameter.category),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRoomListCategoryComplexV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_complex_list_category_v5(
        self,
        parameter: DabangComplexListCategoryV5RequestParameterModel
    ) -> DabangComplexListCategoryV5ResponseModel:
        """List one page (24) of complexes via `GET /api/v5/complex-list/category/{category}/{search_type}`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 아파트·오피스텔, 찾는 방식, 필터, 쪽.

        Returns:
            DabangComplexListCategoryV5ResponseModel: 단지마다 거래 유형별 매물 수와 최근 실거래 글.
        """
        response = self._client.get(
            url=self.complex_list_category_v5_endpoint.format(category=parameter.category, search_type=parameter.search_type),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangComplexListCategoryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_complex_list_category_v5(
        self,
        parameter: DabangComplexListCategoryV5RequestParameterModel
    ) -> DabangComplexListCategoryV5ResponseModel:
        """Async variant of `run_request_complex_list_category_v5`."""
        response = await self._async_client.get(
            url=self.complex_list_category_v5_endpoint.format(category=parameter.category, search_type=parameter.search_type),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangComplexListCategoryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_complex_v5(
        self,
        parameter: DabangComplexV5RequestParameterModel
    ) -> DabangComplexV5ResponseModel:
        """Fetch a complex via `GET /api/v5/complex/{complex_id}`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 단지 ID.

        Returns:
            DabangComplexV5ResponseModel: 단지 정보·평형·평당가 비교·근처 학교·매물 수.
        """
        response = self._client.get(
            url=self.complex_v5_endpoint.format(complex_id=parameter.complex_id),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangComplexV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_complex_v5(
        self,
        parameter: DabangComplexV5RequestParameterModel
    ) -> DabangComplexV5ResponseModel:
        """Async variant of `run_request_complex_v5` (`GET /api/v5/complex/{complex_id}`)."""
        response = await self._async_client.get(
            url=self.complex_v5_endpoint.format(complex_id=parameter.complex_id),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangComplexV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_complex_summary_v5(
        self,
        parameter: DabangComplexSummaryV5RequestParameterModel
    ) -> DabangComplexSummaryV5ResponseModel:
        """Fetch a complex summary via `GET /api/v5/complex/{complex_type}/summary`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 단지 유형(경로)과 단지 ID.

        Returns:
            DabangComplexSummaryV5ResponseModel: 최근 매매·전세 실거래 한 건씩.
        """
        response = self._client.get(
            url=self.complex_summary_v5_endpoint.format(complex_type=parameter.complex_type),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangComplexSummaryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_complex_summary_v5(
        self,
        parameter: DabangComplexSummaryV5RequestParameterModel
    ) -> DabangComplexSummaryV5ResponseModel:
        """Async variant of `run_request_complex_summary_v5`."""
        response = await self._async_client.get(
            url=self.complex_summary_v5_endpoint.format(complex_type=parameter.complex_type),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangComplexSummaryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_complex_loan_calc_condition_v5(
        self,
        parameter: DabangComplexLoanCalcConditionV5RequestParameterModel
    ) -> DabangComplexLoanCalcConditionV5ResponseModel:
        """Fetch a complex's loan-calculator condition via `GET /api/v5/complex/{complex_id}/loan-calc-condition`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 단지 화면이 단지 상세 뒤에 부른다. 다방 대출 계산기가
        대출 비율을 50%로 묶는 지역인지(`isOverheatedDistrict`)와 계산기의 기본 금리를 준다. 웹 대출 계산기는 이 값이 true 면
        대출 가능액을 집값의 절반으로 셈하고(ic_24_cook_gray600 청크 `Ni`), 자본금이 모자랄 때 '투기지역 (대출 비율 50% 제한)
        입니다.' 라고 알린다 (dong-info 청크, 2026-11-14). '투기과열지구' 라는 말은 웹에 없다.

        Args:
            parameter: 단지 ID.

        Returns:
            DabangComplexLoanCalcConditionV5ResponseModel: 대출 비율을 50%로 묶는 지역인지.
        """
        response = self._client.get(
            url=self.complex_loan_calc_condition_v5_endpoint.format(complex_id=parameter.complex_id),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangComplexLoanCalcConditionV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_complex_loan_calc_condition_v5(
        self,
        parameter: DabangComplexLoanCalcConditionV5RequestParameterModel
    ) -> DabangComplexLoanCalcConditionV5ResponseModel:
        """Async variant of `run_request_complex_loan_calc_condition_v5`."""
        response = await self._async_client.get(
            url=self.complex_loan_calc_condition_v5_endpoint.format(complex_id=parameter.complex_id),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangComplexLoanCalcConditionV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_real_price_complex_histories_v5(
        self,
        parameter: DabangRealPriceComplexHistoriesV5RequestParameterModel
    ) -> DabangRealPriceComplexHistoriesV5ResponseModel:
        """List a complex pyeong's real transactions via `GET /api/v5/real-price/complex/histories`.

        Same retry behaviour as `run_request_loc_search_v5`. 기간은 최대 36달이다 (요청 모델이 막는다).

        Args:
            parameter: 단지 ID·평형·기간·매매/전월세·쪽.

        Returns:
            DabangRealPriceComplexHistoriesV5ResponseModel: 최근 계약 순 실거래.
        """
        response = self._client.get(
            url=self.real_price_complex_histories_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceComplexHistoriesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_real_price_complex_histories_v5(
        self,
        parameter: DabangRealPriceComplexHistoriesV5RequestParameterModel
    ) -> DabangRealPriceComplexHistoriesV5ResponseModel:
        """Async variant of `run_request_real_price_complex_histories_v5`."""
        response = await self._async_client.get(
            url=self.real_price_complex_histories_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceComplexHistoriesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_real_price_house_history_v5(
        self,
        parameter: DabangRealPriceHouseHistoryV5RequestParameterModel
    ) -> DabangRealPriceHouseHistoryV5ResponseModel:
        """List real transactions around a non-complex listing via `GET /api/v5/real-price/house/history`.

        Same retry behaviour as `run_request_loc_search_v5`. 응답의 `historyBaseType` 이 `JIBUN` 이면 이 집(같은 지번) 거래,
        `DONG` 이면 같은 동의 같은 건물 유형 거래다.

        Args:
            parameter: 매물 ID·기간·매매/전월세·쪽.

        Returns:
            DabangRealPriceHouseHistoryV5ResponseModel: 최근 계약 순 실거래와 모은 범위.
        """
        response = self._client.get(
            url=self.real_price_house_history_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceHouseHistoryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_real_price_house_history_v5(
        self,
        parameter: DabangRealPriceHouseHistoryV5RequestParameterModel
    ) -> DabangRealPriceHouseHistoryV5ResponseModel:
        """Async variant of `run_request_real_price_house_history_v5`."""
        response = await self._async_client.get(
            url=self.real_price_house_history_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceHouseHistoryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_real_price_house_init_v5(
        self,
        parameter: DabangRealPriceHouseInitV5RequestParameterModel
    ) -> DabangRealPriceHouseInitV5ResponseModel:
        """Fetch a non-complex listing's real-price header via `GET /api/v5/real-price/house/init`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 매물 화면이 실거래 목록보다 먼저 부른다. 매물의 거래 유형으로
        고른 매매·전월세(`searchType`), 거래를 모은 범위(`historyBaseType`), 건물 유형(`buildingViewType`)과 첫 거래를 준다.
        매물 ID 가 쿼리로 가서 없는 매물에도 에러가 아니라 값이 모두 null 인 결과가 온다 (2026-11-13 실측).

        Args:
            parameter: 매물 ID·기간·거래 수.

        Returns:
            DabangRealPriceHouseInitV5ResponseModel: 거래 유형·범위·건물 유형과 첫 거래.
        """
        response = self._client.get(
            url=self.real_price_house_init_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceHouseInitV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_real_price_house_init_v5(
        self,
        parameter: DabangRealPriceHouseInitV5RequestParameterModel
    ) -> DabangRealPriceHouseInitV5ResponseModel:
        """Async variant of `run_request_real_price_house_init_v5`."""
        response = await self._async_client.get(
            url=self.real_price_house_init_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceHouseInitV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_real_price_complex_charts_v5(
        self,
        parameter: DabangRealPriceComplexChartsV5RequestParameterModel
    ) -> DabangRealPriceComplexChartsV5ResponseModel:
        """Fetch a pyeong's 36-month price trend via `GET /api/v5/real-price/complex/charts`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 단지 ID·평형.

        Returns:
            DabangRealPriceComplexChartsV5ResponseModel: 달마다 평균가·거래 수, 전세가율, 1년·3년 최고·최저.
        """
        response = self._client.get(
            url=self.real_price_complex_charts_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceComplexChartsV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_real_price_complex_charts_v5(
        self,
        parameter: DabangRealPriceComplexChartsV5RequestParameterModel
    ) -> DabangRealPriceComplexChartsV5ResponseModel:
        """Async variant of `run_request_real_price_complex_charts_v5`."""
        response = await self._async_client.get(
            url=self.real_price_complex_charts_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceComplexChartsV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_real_price_complex_price_per_py_v5(
        self,
        parameter: DabangRealPriceComplexPricePerPyV5RequestParameterModel
    ) -> DabangRealPriceComplexPricePerPyV5ResponseModel:
        """Compare a pyeong range's price per pyeong via `GET /api/v5/real-price/complex/price-per-py`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 단지 화면 평당가 칸의 기본 탭('N평대 비교')이다: 이 단지·동·구의
        그 평형대 매매·전세 평당가와 반경 1km 주변 단지 10곳씩(매매·전월세). 탭 이름이 비면 웹은 이 탭을 그리지 않는다.

        Args:
            parameter: 단지 ID·평형.

        Returns:
            DabangRealPriceComplexPricePerPyV5ResponseModel: 탭 이름, 평당가 비교, 주변 단지.
        """
        response = self._client.get(
            url=self.real_price_complex_price_per_py_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceComplexPricePerPyV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_real_price_complex_price_per_py_v5(
        self,
        parameter: DabangRealPriceComplexPricePerPyV5RequestParameterModel
    ) -> DabangRealPriceComplexPricePerPyV5ResponseModel:
        """Async variant of `run_request_real_price_complex_price_per_py_v5`."""
        response = await self._async_client.get(
            url=self.real_price_complex_price_per_py_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceComplexPricePerPyV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_new_room_detail_v3(
        self,
        parameter: DabangNewRoomDetailV3RequestParameterModel
    ) -> DabangNewRoomDetailV3ResponseModel:
        """Fetch a listing via `GET /api/3/new-room/detail`.

        Same retry behaviour as `run_request_loc_search_v5`. 옛 방식이라 헤더 대신 쿼리에 버전을 붙인다. 없는 매물은
        400 `"존재하지 않는 매물입니다."` 다.

        Args:
            parameter: 매물 ID.

        Returns:
            DabangNewRoomDetailV3ResponseModel: 숫자 가격·관리비(원)·면적·층·옵션 등.
        """
        response = self._client.get(
            url=self.new_room_detail_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangNewRoomDetailV3ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_new_room_detail_v3(
        self,
        parameter: DabangNewRoomDetailV3RequestParameterModel
    ) -> DabangNewRoomDetailV3ResponseModel:
        """Async variant of `run_request_new_room_detail_v3` (`GET /api/3/new-room/detail`)."""
        response = await self._async_client.get(
            url=self.new_room_detail_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangNewRoomDetailV3ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_room_get_room_id_v3(
        self,
        parameter: DabangRoomGetRoomIdV3RequestParameterModel
    ) -> DabangRoomGetRoomIdV3ResponseModel:
        """Turn a listing number into a listing ID via `GET /api/3/room/get-room-id`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 매물번호.

        Returns:
            DabangRoomGetRoomIdV3ResponseModel: 매물 ID.
        """
        response = self._client.get(
            url=self.room_get_room_id_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangRoomGetRoomIdV3ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_room_get_room_id_v3(
        self,
        parameter: DabangRoomGetRoomIdV3RequestParameterModel
    ) -> DabangRoomGetRoomIdV3ResponseModel:
        """Async variant of `run_request_room_get_room_id_v3` (`GET /api/3/room/get-room-id`)."""
        response = await self._async_client.get(
            url=self.room_get_room_id_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangRoomGetRoomIdV3ResponseModel.model_validate(response.json())

    @dabang_education_retry
    def run_request_education_v3(
        self,
        parameter: DabangEducationV3RequestParameterModel
    ) -> DabangEducationV3ResponseModel:
        """Fetch a school's public disclosure via `GET /api/3/education/{level}/{school_code}`.

        Same retry behaviour as `run_request_loc_search_v5` except HTTP 500, which is raised at once. 옛 방식이라 쿼리에
        버전을 붙인다. 단계와 코드가 맞지 않거나 없는 코드면 늘 500 이라 다시 보내지 않는다 (`dabang_education_retry`).

        Args:
            parameter: 단계(초·중·고)와 학교 코드.

        Returns:
            DabangEducationV3ResponseModel: 학급당·교원당 학생 수(시·도·시·군·구 평균과 함께), 진학 수·비율.
        """
        response = self._client.get(
            url=self.education_v3_endpoint.format(level=parameter.level, school_code=parameter.school_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangEducationV3ResponseModel.model_validate(response.json())

    @dabang_education_retry
    async def arun_request_education_v3(
        self,
        parameter: DabangEducationV3RequestParameterModel
    ) -> DabangEducationV3ResponseModel:
        """Async variant of `run_request_education_v3` (`GET /api/3/education/{level}/{school_code}`)."""
        response = await self._async_client.get(
            url=self.education_v3_endpoint.format(level=parameter.level, school_code=parameter.school_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangEducationV3ResponseModel.model_validate(response.json())

    @dabang_education_retry
    def run_request_education_nursery_school_v3(
        self,
        parameter: DabangEducationNurserySchoolV3RequestParameterModel
    ) -> DabangNurseryEducationV3ResponseModel:
        """Fetch a daycare centre's public disclosure via `GET /api/3/education/nursery-school/{school_code}`.

        Same retry behaviour as `run_request_education_v3` (HTTP 500 is raised at once). 없는 코드도 늘 500 이다.

        Args:
            parameter: 어린이집 코드.

        Returns:
            DabangNurseryEducationV3ResponseModel: 유형·운영 시간·통학버스·반별 원아 수·교사 급수별 수·제공 서비스.
        """
        response = self._client.get(
            url=self.education_nursery_school_v3_endpoint.format(school_code=parameter.school_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangNurseryEducationV3ResponseModel.model_validate(response.json())

    @dabang_education_retry
    async def arun_request_education_nursery_school_v3(
        self,
        parameter: DabangEducationNurserySchoolV3RequestParameterModel
    ) -> DabangNurseryEducationV3ResponseModel:
        """Async variant of `run_request_education_nursery_school_v3`."""
        response = await self._async_client.get(
            url=self.education_nursery_school_v3_endpoint.format(school_code=parameter.school_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangNurseryEducationV3ResponseModel.model_validate(response.json())

    @dabang_education_retry
    def run_request_education_kinder_school_v3(
        self,
        parameter: DabangEducationKinderSchoolV3RequestParameterModel
    ) -> DabangKinderEducationV3ResponseModel:
        """Fetch a kindergarten's public disclosure via `GET /api/3/education/kinder-school/{school_code}`.

        Same retry behaviour as `run_request_education_v3` (HTTP 500 is raised at once). 없는 코드도 늘 500 이다.

        Args:
            parameter: 유치원 코드 (UUID).

        Returns:
            DabangKinderEducationV3ResponseModel: 설립·운영 시간·통학 차량 수·나이별 원아 수·교사 자격별 수.
        """
        response = self._client.get(
            url=self.education_kinder_school_v3_endpoint.format(school_code=parameter.school_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangKinderEducationV3ResponseModel.model_validate(response.json())

    @dabang_education_retry
    async def arun_request_education_kinder_school_v3(
        self,
        parameter: DabangEducationKinderSchoolV3RequestParameterModel
    ) -> DabangKinderEducationV3ResponseModel:
        """Async variant of `run_request_education_kinder_school_v3`."""
        response = await self._async_client.get(
            url=self.education_kinder_school_v3_endpoint.format(school_code=parameter.school_code),
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangKinderEducationV3ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_info_school_regional_v5(
        self,
        parameter: DabangRegionInfoSchoolRegionalV5RequestParameterModel
    ) -> DabangRegionInfoSchoolRegionalV5ResponseModel:
        """List schools, kindergartens or daycare centres of a dong via `GET /api/v5/region-info/school/regional/{level}`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 동네정보 '학군' 상세 목록이다. 한 쪽은 30곳까지다 (31 이면 400).

        Args:
            parameter: 단계·동 번호·설립 구분·쪽.

        Returns:
            DabangRegionInfoSchoolRegionalV5ResponseModel: 학교 코드·이름·설립 구분·주소 (중·고등학교는 진학률도), 전체 수.
        """
        response = self._client.get(
            url=self.region_info_school_regional_v5_endpoint.format(level=parameter.level),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoSchoolRegionalV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_info_school_regional_v5(
        self,
        parameter: DabangRegionInfoSchoolRegionalV5RequestParameterModel
    ) -> DabangRegionInfoSchoolRegionalV5ResponseModel:
        """Async variant of `run_request_region_info_school_regional_v5`."""
        response = await self._async_client.get(
            url=self.region_info_school_regional_v5_endpoint.format(level=parameter.level),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoSchoolRegionalV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_info_regional_summary_v5(
        self,
        parameter: DabangRegionInfoRegionalSummaryV5RequestParameterModel
    ) -> DabangRegionInfoRegionalSummaryV5ResponseModel:
        """Fetch one neighbourhood-info summary via `GET /api/v5/region-info/{topic}/regional/summary`.

        Same retry behaviour as `run_request_loc_search_v5`. 탭(매물정보·시세정보·인구·학군·편의시설·교통/차량·생활안전) 종류 하나의
        요약과 전국·시도·구 순위다. 학군·편의·교통·안전은 종류마다 합계와 구성이 온다.

        Args:
            parameter: 탭·동 번호·요약 항목(학군·편의·교통·안전은 그 탭의 종류).

        Returns:
            DabangRegionInfoRegionalSummaryV5ResponseModel: 매물 유형별 값, 인구 또는 종류의 합계·구성, 순위, 기준 달.
        """
        response = self._client.get(
            url=self.region_info_regional_summary_v5_endpoint.format(topic=parameter.topic),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRegionalSummaryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_info_regional_summary_v5(
        self,
        parameter: DabangRegionInfoRegionalSummaryV5RequestParameterModel
    ) -> DabangRegionInfoRegionalSummaryV5ResponseModel:
        """Async variant of `run_request_region_info_regional_summary_v5`."""
        response = await self._async_client.get(
            url=self.region_info_regional_summary_v5_endpoint.format(topic=parameter.topic),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRegionalSummaryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_info_regional_count_v5(
        self,
        parameter: DabangRegionInfoRegionalCountV5RequestParameterModel
    ) -> DabangRegionInfoRegionalCountV5ResponseModel:
        """Fetch facility or school counts of a dong via `GET /api/v5/region-info/{topic}/regional/count`.

        Same retry behaviour as `run_request_loc_search_v5`. 탭(학군·편의시설·교통/차량·생활안전) 하나의 항목별 수를 한 번에 준다.

        Args:
            parameter: 탭·동 번호.

        Returns:
            DabangRegionInfoRegionalCountV5ResponseModel: 묶음별 시설·학교 수 (글자).
        """
        response = self._client.get(
            url=self.region_info_regional_count_v5_endpoint.format(topic=parameter.topic),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRegionalCountV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_info_regional_count_v5(
        self,
        parameter: DabangRegionInfoRegionalCountV5RequestParameterModel
    ) -> DabangRegionInfoRegionalCountV5ResponseModel:
        """Async variant of `run_request_region_info_regional_count_v5`."""
        response = await self._async_client.get(
            url=self.region_info_regional_count_v5_endpoint.format(topic=parameter.topic),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRegionalCountV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_info_room_regional_popular_room_v5(
        self,
        parameter: DabangRegionInfoRoomRegionalPopularRoomV5RequestParameterModel
    ) -> DabangRegionInfoRoomRegionalPopularRoomV5ResponseModel:
        """List popular listings in a dong via `GET /api/v5/region-info/room/regional/popular-room`.

        Same retry behaviour as `run_request_loc_search_v5`. 선호도(조회수·찜수·문의수를 합친 점수) 높은 순이다.

        Args:
            parameter: 동 번호·매물 유형·거래 유형·쪽.

        Returns:
            DabangRegionInfoRoomRegionalPopularRoomV5ResponseModel: 인기 매물과 순위가 있는 매물 수.
        """
        response = self._client.get(
            url=self.region_info_room_regional_popular_room_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRoomRegionalPopularRoomV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_info_room_regional_popular_room_v5(
        self,
        parameter: DabangRegionInfoRoomRegionalPopularRoomV5RequestParameterModel
    ) -> DabangRegionInfoRoomRegionalPopularRoomV5ResponseModel:
        """Async variant of `run_request_region_info_room_regional_popular_room_v5`."""
        response = await self._async_client.get(
            url=self.region_info_room_regional_popular_room_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRoomRegionalPopularRoomV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_info_hot_places_v5(
        self,
        parameter: DabangRegionInfoHotPlacesV5RequestParameterModel
    ) -> DabangRegionInfoHotPlacesV5ResponseModel:
        """List restaurants of a dong via `GET /api/v5/region-info/hot-places`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 동네정보 '핫플레이스' 로, 미쉐린·블루리본 가이드에 오른 식당이다
        (웹 출처 '미쉐린 : 미쉐린', '블루리본 : 블루리본'). 사진 주소(`thumbnail`)도 오지만 쓰지 않는다.

        Args:
            parameter: 동 번호·가이드 종류·쪽.

        Returns:
            DabangRegionInfoHotPlacesV5ResponseModel: 식당 이름·주소·꼬리표·가이드, 기준 달, 전체 수.
        """
        response = self._client.get(
            url=self.region_info_hot_places_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoHotPlacesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_info_hot_places_v5(
        self,
        parameter: DabangRegionInfoHotPlacesV5RequestParameterModel
    ) -> DabangRegionInfoHotPlacesV5ResponseModel:
        """Async variant of `run_request_region_info_hot_places_v5`."""
        response = await self._async_client.get(
            url=self.region_info_hot_places_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoHotPlacesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_transit_near_v5(
        self,
        parameter: DabangTransitNearV5RequestParameterModel
    ) -> DabangTransitNearV5ResponseModel:
        """Fetch subway stations (1km) and bus routes (500m) around a listing, complex or sale via `GET /api/v5/transit/near/{target}`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 대상(매물·단지·분양)과 ID.

        Returns:
            DabangTransitNearV5ResponseModel: 가까운 순 역과 버스 노선.
        """
        response = self._client.get(
            url=self.transit_near_v5_endpoint.format(target=parameter.target),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangTransitNearV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_transit_near_v5(
        self,
        parameter: DabangTransitNearV5RequestParameterModel
    ) -> DabangTransitNearV5ResponseModel:
        """Async variant of `run_request_transit_near_v5`."""
        response = await self._async_client.get(
            url=self.transit_near_v5_endpoint.format(target=parameter.target),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangTransitNearV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_near_v5(
        self,
        parameter: DabangNearV5RequestParameterModel
    ) -> DabangNearV5ResponseModel:
        """Fetch the nearest facilities around a listing, complex or sale via `GET /api/v5/{target}/{target_id}/near`.

        Same retry behaviour as `run_request_loc_search_v5`. 편의(편의점·카페·은행·공공기관·버스정류장)·안전(경찰·CCTV)·교육(어린이집~고등학교) 시설을 종류마다 가까운 순으로 준다.

        Args:
            parameter: 대상(매물·단지·분양)과 ID.

        Returns:
            DabangNearV5ResponseModel: 종류별 가까운 시설과 거리.
        """
        response = self._client.get(
            url=self.near_v5_endpoint.format(target=parameter.target, target_id=parameter.target_id),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangNearV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_near_v5(
        self,
        parameter: DabangNearV5RequestParameterModel
    ) -> DabangNearV5ResponseModel:
        """Async variant of `run_request_near_v5`."""
        response = await self._async_client.get(
            url=self.near_v5_endpoint.format(target=parameter.target, target_id=parameter.target_id),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangNearV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_pet_places_v5(
        self,
        parameter: DabangPetPlacesV5RequestParameterModel
    ) -> DabangPetPlacesV5ResponseModel:
        """List pet places (2km) around a complex via `GET /api/v5/pet-places`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 단지 화면 '펫세권' 이다. 종류(동물병원·미용실·카페·호텔)마다 가까운 순
        10곳까지 온다 (2026-11-14 실측). 전화(`phone`)도 오지만 쓰지 않는다.

        Args:
            parameter: 단지 ID.

        Returns:
            DabangPetPlacesV5ResponseModel: 반경과 종류별 장소 이름·도로명 주소·거리·분류.
        """
        response = self._client.get(
            url=self.pet_places_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangPetPlacesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_pet_places_v5(
        self,
        parameter: DabangPetPlacesV5RequestParameterModel
    ) -> DabangPetPlacesV5ResponseModel:
        """Async variant of `run_request_pet_places_v5`."""
        response = await self._async_client.get(
            url=self.pet_places_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangPetPlacesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_public_data_car_share_zone_v5(
        self,
        parameter: DabangPublicDataCarShareZoneV5RequestParameterModel
    ) -> DabangPublicDataCarShareZoneV5ResponseModel:
        """List car-sharing zones (2km) around a listing or complex via `GET /api/v5/public-data/{target}/car-share-zone`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 매물·단지 화면 'Car세권' 이다 (쏘카존·그린존). 분양은 403 이다
        (2026-11-14 실측).

        Args:
            parameter: 대상(매물·단지)과 ID.

        Returns:
            DabangPublicDataCarShareZoneV5ResponseModel: 반경과 가까운 순 존 업체·이름·주소·거리.
        """
        response = self._client.get(
            url=self.public_data_car_share_zone_v5_endpoint.format(target=parameter.target),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangPublicDataCarShareZoneV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_public_data_car_share_zone_v5(
        self,
        parameter: DabangPublicDataCarShareZoneV5RequestParameterModel
    ) -> DabangPublicDataCarShareZoneV5ResponseModel:
        """Async variant of `run_request_public_data_car_share_zone_v5`."""
        response = await self._async_client.get(
            url=self.public_data_car_share_zone_v5_endpoint.format(target=parameter.target),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangPublicDataCarShareZoneV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_markers_category_v5(
        self,
        parameter: DabangMarkersCategoryV5RequestParameterModel
    ) -> DabangMarkersCategoryV5ResponseModel:
        """Fetch map markers via `GET /api/v5/markers/category/{category}`.

        Same retry behaviour as `run_request_loc_search_v5`. 원룸·투룸 집계의 역 표시에 역 둘레 평균 매물가(건물 유형 × 원룸·투룸)가 붙는다.

        Args:
            parameter: 유형·필터·지도 범위·확대 수준.

        Returns:
            DabangMarkersCategoryV5ResponseModel: 역 표시와 평균 매물가.
        """
        response = self._client.get(
            url=self.markers_category_v5_endpoint.format(category=parameter.category),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangMarkersCategoryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_markers_category_v5(
        self,
        parameter: DabangMarkersCategoryV5RequestParameterModel
    ) -> DabangMarkersCategoryV5ResponseModel:
        """Async variant of `run_request_markers_category_v5`."""
        response = await self._async_client.get(
            url=self.markers_category_v5_endpoint.format(category=parameter.category),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangMarkersCategoryV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_states_v5(
        self,
        parameter: DabangRegionStatesV5RequestParameterModel
    ) -> DabangRegionStatesV5ResponseModel:
        """List provinces via `GET /api/v5/region/states`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 없음 (빈 모델).

        Returns:
            DabangRegionStatesV5ResponseModel: 시·도 목록.
        """
        response = self._client.get(
            url=self.region_states_v5_endpoint,
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionStatesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_states_v5(
        self,
        parameter: DabangRegionStatesV5RequestParameterModel
    ) -> DabangRegionStatesV5ResponseModel:
        """Async variant of `run_request_region_states_v5`."""
        response = await self._async_client.get(
            url=self.region_states_v5_endpoint,
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionStatesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_cities_v5(
        self,
        parameter: DabangRegionCitiesV5RequestParameterModel
    ) -> DabangRegionCitiesV5ResponseModel:
        """List districts of a province via `GET /api/v5/region/cities`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 랭킹·분양 지역 고르기의 시·군·구 목록이다. 구가 있는 시는 구마다 한 줄이다
        ('성남시 분당구').

        Args:
            parameter: 시·도 코드.

        Returns:
            DabangRegionCitiesV5ResponseModel: 시·군·구 목록 (다방 번호·코드 5자리·이름).
        """
        response = self._client.get(
            url=self.region_cities_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionCitiesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_cities_v5(
        self,
        parameter: DabangRegionCitiesV5RequestParameterModel
    ) -> DabangRegionCitiesV5ResponseModel:
        """Async variant of `run_request_region_cities_v5`."""
        response = await self._async_client.get(
            url=self.region_cities_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionCitiesV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_sale_list_category_bbox_v5(
        self,
        parameter: DabangSaleListCategoryBboxV5RequestParameterModel
    ) -> DabangSaleListCategoryBboxV5ResponseModel:
        """List sale-in-lots complexes in a map box via `GET /api/v5/sale-list/category/bbox`.

        Same retry behaviour as `run_request_loc_search_v5`. 24곳씩 준다. 항목에 좌표·동 번호가 없다.

        Args:
            parameter: 분양 필터·지도 범위·쪽.

        Returns:
            DabangSaleListCategoryBboxV5ResponseModel: 분양 단지와 범위 안 수.
        """
        response = self._client.get(
            url=self.sale_list_category_bbox_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangSaleListCategoryBboxV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_sale_list_category_bbox_v5(
        self,
        parameter: DabangSaleListCategoryBboxV5RequestParameterModel
    ) -> DabangSaleListCategoryBboxV5ResponseModel:
        """Async variant of `run_request_sale_list_category_bbox_v5`."""
        response = await self._async_client.get(
            url=self.sale_list_category_bbox_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangSaleListCategoryBboxV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_real_time_watch_rankings_v5(
        self,
        parameter: DabangRealTimeWatchRankingsV5RequestParameterModel
    ) -> DabangRealTimeWatchRankingsV5ResponseModel:
        """Rank complexes or dongs by recent views nationwide via `GET /api/v5/real-time-watch-rankings/{unit}`.

        Same retry behaviour as `run_request_loc_search_v5`. 늘 50곳이다.

        Args:
            parameter: 단지·동, 유형, 기간.

        Returns:
            DabangRealTimeWatchRankingsV5ResponseModel: 기준 기간과 순위.
        """
        response = self._client.get(
            url=self.real_time_watch_rankings_v5_endpoint.format(unit=parameter.unit),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealTimeWatchRankingsV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_real_time_watch_rankings_v5(
        self,
        parameter: DabangRealTimeWatchRankingsV5RequestParameterModel
    ) -> DabangRealTimeWatchRankingsV5ResponseModel:
        """Async variant of `run_request_real_time_watch_rankings_v5`."""
        response = await self._async_client.get(
            url=self.real_time_watch_rankings_v5_endpoint.format(unit=parameter.unit),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealTimeWatchRankingsV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_real_price_trade_rankings_complex_v5(
        self,
        parameter: DabangRealPriceTradeRankingsComplexV5RequestParameterModel
    ) -> DabangRealPriceTradeRankingsComplexV5ResponseModel:
        """Rank complexes by trades nationwide via `GET /api/v5/real-price/trade/rankings/complex`.

        Same retry behaviour as `run_request_loc_search_v5`.

        Args:
            parameter: 유형·매매/전세·기간·수.

        Returns:
            DabangRealPriceTradeRankingsComplexV5ResponseModel: 기준 기간과 순위.
        """
        response = self._client.get(
            url=self.real_price_trade_rankings_complex_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceTradeRankingsComplexV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_real_price_trade_rankings_complex_v5(
        self,
        parameter: DabangRealPriceTradeRankingsComplexV5RequestParameterModel
    ) -> DabangRealPriceTradeRankingsComplexV5ResponseModel:
        """Async variant of `run_request_real_price_trade_rankings_complex_v5`."""
        response = await self._async_client.get(
            url=self.real_price_trade_rankings_complex_v5_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRealPriceTradeRankingsComplexV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_info_real_estate_ranking_v5(
        self,
        parameter: DabangRegionInfoRealEstateRankingV5RequestParameterModel
    ) -> DabangRegionInfoRealEstateRankingV5ResponseModel:
        """Rank dongs or complexes inside a scope via `GET /api/v5/region-info/real-estate/ranking/{unit}/{metric}`.

        Same retry behaviour as `run_request_loc_search_v5`. 값은 항목마다 다른 글자 키로 온다.

        Args:
            parameter: 동·단지, 항목, 범위, 유형·거래 유형, 정렬, 쪽.

        Returns:
            DabangRegionInfoRealEstateRankingV5ResponseModel: 순위 한 쪽.
        """
        response = self._client.get(
            url=self.region_info_real_estate_ranking_v5_endpoint.format(unit=parameter.unit, metric=parameter.metric),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRealEstateRankingV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_info_real_estate_ranking_v5(
        self,
        parameter: DabangRegionInfoRealEstateRankingV5RequestParameterModel
    ) -> DabangRegionInfoRealEstateRankingV5ResponseModel:
        """Async variant of `run_request_region_info_real_estate_ranking_v5`."""
        response = await self._async_client.get(
            url=self.region_info_real_estate_ranking_v5_endpoint.format(unit=parameter.unit, metric=parameter.metric),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRealEstateRankingV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_info_ranking_v5(
        self,
        parameter: DabangRegionInfoRankingV5RequestParameterModel
    ) -> DabangRegionInfoRankingV5ResponseModel:
        """Rank dongs inside a scope by schools, population or facilities via `GET /api/v5/region-info/{topic}/ranking/{metric}`.

        Same retry behaviour as `run_request_loc_search_v5`. 한 쪽은 30곳까지다 (넘으면 400).

        Args:
            parameter: 주제·항목, 범위, 종류(진학 갈래·학원·설립·시설), 정렬, 쪽.

        Returns:
            DabangRegionInfoRankingV5ResponseModel: 순위 한 쪽.
        """
        response = self._client.get(
            url=self.region_info_ranking_v5_endpoint.format(topic=parameter.topic, metric=parameter.metric),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRankingV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_info_ranking_v5(
        self,
        parameter: DabangRegionInfoRankingV5RequestParameterModel
    ) -> DabangRegionInfoRankingV5ResponseModel:
        """Async variant of `run_request_region_info_ranking_v5`."""
        response = await self._async_client.get(
            url=self.region_info_ranking_v5_endpoint.format(topic=parameter.topic, metric=parameter.metric),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRankingV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_region_info_room_ranking_v5(
        self,
        parameter: DabangRegionInfoRoomRankingV5RequestParameterModel
    ) -> DabangRegionInfoRoomRankingV5ResponseModel:
        """List dongs ranked by listings, trades or preference of chosen building types via `GET /api/v5/region-info/room/ranking/{metric}`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 동네정보 '매물정보' 랭킹이다 (주택/빌라·오피스텔·아파트를 함께 고른다).
        부동산 랭킹(`run_request_region_info_real_estate_ranking_v5`)과 다른 화면이다.

        Args:
            parameter: 항목·범위·매물 유형·거래 유형·정렬·쪽.

        Returns:
            DabangRegionInfoRoomRankingV5ResponseModel: 순위와 전체 수.
        """
        response = self._client.get(
            url=self.region_info_room_ranking_v5_endpoint.format(metric=parameter.metric),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRoomRankingV5ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_region_info_room_ranking_v5(
        self,
        parameter: DabangRegionInfoRoomRankingV5RequestParameterModel
    ) -> DabangRegionInfoRoomRankingV5ResponseModel:
        """Async variant of `run_request_region_info_room_ranking_v5`."""
        response = await self._async_client.get(
            url=self.region_info_room_ranking_v5_endpoint.format(metric=parameter.metric),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers=V5_HEADERS
        )
        raise_for_status(response=response)
        return DabangRegionInfoRoomRankingV5ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_sale_in_lots_detail2_v3(
        self,
        parameter: DabangSaleInLotsDetail2V3RequestParameterModel
    ) -> DabangSaleInLotsDetail2V3ResponseModel:
        """Fetch a sale-in-lots complex via `GET /api/3/sale-in-lots/detail2`.

        Same retry behaviour as `run_request_loc_search_v5`. 옛 방식이라 쿼리에 버전을 붙인다.

        Args:
            parameter: 분양 ID.

        Returns:
            DabangSaleInLotsDetail2V3ResponseModel: 단지·일정·평형.
        """
        response = self._client.get(
            url=self.sale_in_lots_detail2_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangSaleInLotsDetail2V3ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_sale_in_lots_detail2_v3(
        self,
        parameter: DabangSaleInLotsDetail2V3RequestParameterModel
    ) -> DabangSaleInLotsDetail2V3ResponseModel:
        """Async variant of `run_request_sale_in_lots_detail2_v3`."""
        response = await self._async_client.get(
            url=self.sale_in_lots_detail2_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangSaleInLotsDetail2V3ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_sale_in_lots_list_schedule_v3(
        self,
        parameter: DabangSaleInLotsListScheduleV3RequestParameterModel
    ) -> DabangSaleInLotsListScheduleV3ResponseModel:
        """List subscription schedules by day via `GET /api/3/sale-in-lots/list/schedule`.

        Same retry behaviour as `run_request_loc_search_v5`. 최대 7일이다 (요청 모델이 막는다).

        Args:
            parameter: 시작·끝 날.

        Returns:
            DabangSaleInLotsListScheduleV3ResponseModel: 날마다 종류별 일정.
        """
        response = self._client.get(
            url=self.sale_in_lots_list_schedule_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangSaleInLotsListScheduleV3ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_sale_in_lots_list_schedule_v3(
        self,
        parameter: DabangSaleInLotsListScheduleV3RequestParameterModel
    ) -> DabangSaleInLotsListScheduleV3ResponseModel:
        """Async variant of `run_request_sale_in_lots_list_schedule_v3`."""
        response = await self._async_client.get(
            url=self.sale_in_lots_list_schedule_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangSaleInLotsListScheduleV3ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_sale_in_lots_list_schedule_search_v3(
        self,
        parameter: DabangSaleInLotsListScheduleSearchV3RequestParameterModel
    ) -> DabangSaleInLotsListScheduleSearchV3ResponseModel:
        """List the sale-in-lots complexes of one schedule day via `GET /api/3/sale-in-lots/list/schedule/search`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 청약 일정 화면에서 날짜를 누르면 부른다. 줄은 분양 지역 목록과
        같은 꼴(주소·유형·세대수·가격)에 그 날 일정의 종류 번호(`grouping`)가 붙는다.

        Args:
            parameter: 그 날.

        Returns:
            DabangSaleInLotsListScheduleSearchV3ResponseModel: 그 날 일정의 분양 단지 (요약과 같은 순서).
        """
        response = self._client.get(
            url=self.sale_in_lots_list_schedule_search_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangSaleInLotsListScheduleSearchV3ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_sale_in_lots_list_schedule_search_v3(
        self,
        parameter: DabangSaleInLotsListScheduleSearchV3RequestParameterModel
    ) -> DabangSaleInLotsListScheduleSearchV3ResponseModel:
        """Async variant of `run_request_sale_in_lots_list_schedule_search_v3`."""
        response = await self._async_client.get(
            url=self.sale_in_lots_list_schedule_search_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangSaleInLotsListScheduleSearchV3ResponseModel.model_validate(response.json())

    @dabang_retry
    def run_request_sale_in_lots_list_search3_v3(
        self,
        parameter: DabangSaleInLotsListSearch3V3RequestParameterModel
    ) -> DabangSaleInLotsListSearch3V3ResponseModel:
        """List sale-in-lots complexes of a state or city via `GET /api/3/sale-in-lots/list/search3`.

        Same retry behaviour as `run_request_loc_search_v5`. 웹 분양 지역 목록(`/sale-in-lots/list`)이 부른다. 시·도
        (`state_code`)·시·군·구(`city_code`) 코드로 찾고, 둘 다 없으면 전국이다. 24곳씩 준다. `total` 은 웹의 '총 N건' 이다.

        Args:
            parameter: 시·도·시·군·구 코드, 필터(번호 목록), 쪽.

        Returns:
            DabangSaleInLotsListSearch3V3ResponseModel: 분양 단지와 범위 안 수.
        """
        response = self._client.get(
            url=self.sale_in_lots_list_search3_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangSaleInLotsListSearch3V3ResponseModel.model_validate(response.json())

    @dabang_retry
    async def arun_request_sale_in_lots_list_search3_v3(
        self,
        parameter: DabangSaleInLotsListSearch3V3RequestParameterModel
    ) -> DabangSaleInLotsListSearch3V3ResponseModel:
        """Async variant of `run_request_sale_in_lots_list_search3_v3`."""
        response = await self._async_client.get(
            url=self.sale_in_lots_list_search3_v3_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True)
        )
        raise_for_status(response=response)
        return DabangSaleInLotsListSearch3V3ResponseModel.model_validate(response.json())
