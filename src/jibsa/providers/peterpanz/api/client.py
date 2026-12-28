from functools import cached_property
from urllib.parse import quote

from httpx import (
    AsyncClient,
    Client,
    Request,
)
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
)

from jibsa.core.browser import NAVIGATION_EXTENSION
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
from jibsa.providers.peterpanz.api.models.request.listing import (
    PeterpanzAptHousesV5RequestParameterModel,
    PeterpanzHouseRequestParameterModel,
    PeterpanzHousesAreaAptAgencyRequestParameterModel,
    PeterpanzHousesAreaRequestParameterModel,
)
from jibsa.providers.peterpanz.api.models.request.location import (
    PeterpanzAptSearchV5RequestParameterModel,
    PeterpanzHousesSearchRequestParameterModel,
)
from jibsa.providers.peterpanz.api.models.response.listing import (
    PeterpanzAptHousesV5ResponseModel,
    PeterpanzHouseResponseModel,
    PeterpanzHousesAreaAptAgencyResponseModel,
    PeterpanzHousesAreaResponseModel,
)
from jibsa.providers.peterpanz.api.models.response.location import (
    PeterpanzAptSearchV5ResponseModel,
    PeterpanzHousesSearchResponseModel,
)
from jibsa.providers.peterpanz.api.parser import parse_house_html

from typing import ClassVar


peterpanz_retry = retry(
    retry=retry_if_exception(should_retry_idempotent),
    stop=stop_after_attempt(3),
    wait=wait_retry_after,
    reraise=True,
    before_sleep=log_retry_before_sleep,
)
"""조회 전용 엔드포인트 공통 재시도: 최대 3회, 1초(또는 `Retry-After`) 간격, 5xx·429·timeout·transport 오류만."""

# 웹 사이트(상세 페이지·첫 화면)와 API 의 호스트가 다르다. 출력 url 칸의 링크는 바꿀 수 있는 클라이언트 필드가 아니라 이 웹 주소로 만든다
PETERPANZ_API_HOST: str = 'api.peterpanz.com'
PETERPANZ_WEB_HOST: str = 'www.peterpanz.com'
PETERPANZ_WEB_URL: str = f'https://{PETERPANZ_WEB_HOST}'

# 모바일 웹이 요청에 붙이는 화면 표시 `x-peterpanz-page-id` 값 (2026-12-22 실측 47건). 서버는 이 값으로 결과를 바꾸지 않는다
PAGE_ID_HOUSE_LIST: str = 'PAGE_HOUSE_LIST'
PAGE_ID_HOUSE_SEARCH: str = 'PAGE_HOUSE_SEARCH'
PAGE_ID_APT_INFO: str = 'PAGE_APT_INFO'

# 페이지 HTML 요청(매물 상세)에 다는 표시. 웹에서는 API 요청이 아니라 페이지 열기라, transport 가 크롬이 페이지를 열 때 붙이는
# `accept`·`upgrade-insecure-requests` 를 붙인다 (`core/browser/fetch.py` 의 `NAVIGATION_EXTENSION`)
PAGE_REQUEST_EXTENSIONS: dict[str, object] = {NAVIGATION_EXTENSION: True}


class PeterpanzClient(BaseHTTPClient):
    """피터팬 (www.peterpanz.com) 비공식 웹 API 클라이언트. 뼈대는 모바일 웹(`/remobile`)이다.

    로그인·토큰 없이 매물 지도 목록(원룸·투룸, 빌라·주택, 오피스텔, 상가·사무실, 아파트), 아파트 단지 매물, 위치 검색(역·대학·법정동·단지
    후보), 매물 상세(HTML 페이지)를 조회한다. 금액은 **원** 이다.

    엔드포인트 (모두 2026-12-21~23 실측. 응답 헤더 `access-control-allow-origin: *`):

    - `GET /houses/area` (`houses_area`): 원룸·빌라·오피스텔·상가 지도 목록. 쿼리 `filter`(조건 글자, `service/common/filters.py`),
      `zoomLevel=15`, `pageSize`, `pageIndex`(1부터), `response_version=5.3`, `filter_version=5.1`, `order_by`(`latest`·`random`),
      `search=`(빈 값), 역 `sidx`·동 `dong_idx`. `filter_version` 을 빼거나 바꾸면 에러 없이 `totalCount: 0`, `response_version` 을
      빼면 응답 모양이 바뀐다. 번호(`sidx`·`dong_idx`)를 주면 서버는 filter 의 위도·경도 범위를 완전히 무시한다. 응답 `houses` 는
      묶음(`recommend`·`hasOwner`·`withoutFee`) → `{image, noImage}` 이고 서버가 이 순서로 이어 붙여 `pageSize` 건씩 자른다.
      `totalCount` 는 묶음 합이다. 섞기(`random`)는 2쪽부터 1쪽 응답의 `orderId` 를 `order_id` 로 보낸다.
    - `GET /houses/area/apt/agency` (`houses_area_apt_agency`): 아파트 지도 목록. 쿼리는 위와 같다. `dong_idx` 를 받고 `sidx` 는 무시한다. 첫 쪽에만
      광고 묶음(`agencyApt`)이 먼저 오고 그 매물은 일반 목록에 다시 들어 있다 (14/14).
    - `GET /v5/apt/{apt_id}/houses` (`apt_houses_v5`): 웹 단지 화면의 단지 매물. 쿼리 `aptId`·`page`·`perPage=50`·`orderId`·`ad=0`,
      헤더 `x-peterpanz-page-id: PAGE_APT_INFO` 와 `content-type: application/json`. 정렬 선택이 없고, 없는 단지는 200 에
      `houses` 키 없이 `totalCount: 0` 이다.
    - `GET /houses/search/{keyword}` (`houses_search`): 원룸·빌라·오피스텔·상가 지도의 검색창. 응답 `subway`·`university`·`region`
      (법정동만)·`saleNum`, 없으면 null.
    - `GET /v5/apt/search?keyword=` (`apt_search_v5`): 아파트 지도의 검색창. 위 응답에 단지 `apt`(최대 100)가 더 있다. 두 검색의 번호는
      같다 (신림역 subway id 261, 신림동 region id 21236).
    - `GET https://www.peterpanz.com/house/{hidx}` (`house`): 매물 상세 HTML. 웹·앱이 쓰는 JSON 상세 API 는 없고 페이지 안
      `var aptInfo = {...};` 가 매물 데이터다 (`api/parser.py`). 거래 완료·비공개는 200 에 제목으로만 알리고, 없는 번호는 404 다.

    모바일 웹이 목록·검색에 붙이는 헤더는 `base_header` 에 있다. 요청 제한 헤더·429 는 본 적이 없다.

    Args:
        host: API 호스트 (스킴 제외). Defaults to 'api.peterpanz.com'.
        web_host: 상세 페이지·첫 화면 호스트. Defaults to 'www.peterpanz.com'.
        rate_limit: 요청 제한 정책. Defaults to 0.5초 간격·분당 60회·429 후 5분 쿨다운.

    Attributes:
        base_url: `host` 로 만든 https 베이스 URL.
        web_base_url: `web_host` 로 만든 https 베이스 URL.

    Example:
        >>> with PeterpanzClient() as client:
        ...     client.run_request_houses_search(PeterpanzHousesSearchRequestParameterModel(keyword='신림역'))
    """

    houses_area_endpoint: ClassVar[str] = '/houses/area'
    houses_area_apt_agency_endpoint: ClassVar[str] = '/houses/area/apt/agency'
    apt_houses_v5_endpoint: ClassVar[str] = '/v5/apt/{apt_id}/houses'
    houses_search_endpoint: ClassVar[str] = '/houses/search/{keyword}'
    apt_search_v5_endpoint: ClassVar[str] = '/v5/apt/search'
    house_endpoint: ClassVar[str] = '/house/{hidx}'

    source_name: ClassVar[str] = 'peterpanz'
    # 요청 제한 헤더·429 를 본 적이 없어 다방과 같은 값으로 둔다
    default_rate_limit: ClassVar[RateLimitPolicy] = RateLimitPolicy(
        min_interval=0.5,
        max_per_minute=60,
        cooldown=300,
    )

    # 첫 화면은 OS 와 상관없이 /remobile 하나다. `/` 는 `navigator.platform` 이 윈도·맥이 아니면 /remobile 로 넘어가 OS 마다 화면이
    # 갈린다 (`deviceChecked`). /remobile 은 윈도·맥으로 보여도 PC 화면으로 돌아가지 않고, 스스로 부르는 목록 API XHR 이 0 이다 (2026-12-22 실측)
    browser_entry_url: ClassVar[str] = f'{PETERPANZ_WEB_URL}/remobile'
    # 피터팬 API 는 쿠키 없이 응답한다. 헤더 없이·쿠키 없이 보낸 요청 수십 건이 모두 정상이었다 (2026-12-23 실측)
    browser_ready_cookie: ClassVar[str | None] = None
    # 쿠키를 보지 않는 API 라 쿠키를 버려서 풀릴 것이 없다 (다방과 같은 이유). 없는 상세는 404 다
    browser_discard_statuses: ClassVar[frozenset[int]] = frozenset()

    host: str = PETERPANZ_API_HOST
    web_host: str = PETERPANZ_WEB_HOST

    @property
    def base_url(self) -> str:
        return create_base_url(self.host)

    @property
    def web_base_url(self) -> str:
        return create_base_url(self.web_host)

    @property
    def browser_api_hosts(self) -> frozenset[str]:
        # 호스트 필드에서 만든다 (`BaseHTTPClient.browser_api_hosts`). 첫 화면이 `api.peterpanz.com` 의 스크립트를 받으므로 두 호스트를 다 센다
        return frozenset({self.host, self.web_host})

    @property
    def base_header(self) -> dict[str, str]:
        # 모바일 웹이 목록·검색 요청에 붙이는 헤더 (2026-12-22 실측 47건 모두 같다). 서버는 버전·os 값을 보지 않는다 (빼거나 `abc` 를 넣어도 같은
        # 결과). 웹이 함께 붙이는 `x-identifier-id`(`_peterpanz_id` 쿠키 값, 방문자 식별)는 넣지 않는다. 헤더 없이도 같은 응답이다 (2026-12-23 실측).
        # `x-peterpanz-page-id` 는 요청마다 붙인다. UA·Referer·쿠키·언어는 브라우저가 연 첫 화면 기준으로 붙인다 (`core/browser/`)
        return {
            'Accept': '*/*',
            'x-peterpanz-os': 'web',
            'x-peterpanz-version': '2.28.10',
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

    def _house_request(self, client: Client | AsyncClient, parameter: PeterpanzHouseRequestParameterModel) -> Request:
        request = client.build_request(
            'GET',
            self.web_base_url + self.house_endpoint.format(hidx=parameter.hidx),
            extensions=PAGE_REQUEST_EXTENSIONS,
        )
        # 상세는 API 요청이 아니라 페이지 열기라 모바일 웹의 API 헤더(`x-peterpanz-*`·`Accept: */*`)를 붙이지 않는다. 크롬이 페이지를
        # 열 때 붙이는 헤더(`navigation_headers`)만 나간다
        for name in self.base_header:
            # 클라이언트를 다른 헤더로 만들었으면 없는 헤더도 있어 del 은 KeyError 로 끝난다
            request.headers.pop(name, None)
        return request

    @peterpanz_retry
    def run_request_houses_area(
        self,
        parameter: PeterpanzHousesAreaRequestParameterModel
    ) -> PeterpanzHousesAreaResponseModel:
        """List one page (50) of room·villa·officetel·store listings via `GET /houses/area`.

        Retries up to 3 attempts on HTTP 5xx/429 responses and httpx
        timeout/transport errors, waiting for the server's `Retry-After` on a
        5xx/429 (1s when the header is absent; a `Retry-After` over 60s stops
        retrying instead of waiting); any other error, and the
        final failed attempt, is raised. 요청 제한이 켜져 있으면(기본) 429 는
        재시도 없이 곧바로 `RateLimitedError` (쿨다운) 로 끝난다.

        Args:
            parameter: 조건 글자·쪽·정렬, 역·동 번호.

        Returns:
            PeterpanzHousesAreaResponseModel: 묶음별 매물과 묶음 합 `totalCount`. 끝을 지난 쪽은 `houses` 가 없다.
        """
        response = self._client.get(
            url=self.houses_area_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers={'x-peterpanz-page-id': PAGE_ID_HOUSE_LIST}
        )
        raise_for_status(response=response)
        return PeterpanzHousesAreaResponseModel.model_validate(response.json())

    @peterpanz_retry
    async def arun_request_houses_area(
        self,
        parameter: PeterpanzHousesAreaRequestParameterModel
    ) -> PeterpanzHousesAreaResponseModel:
        """Async variant of `run_request_houses_area` (`GET /houses/area`)."""
        response = await self._async_client.get(
            url=self.houses_area_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers={'x-peterpanz-page-id': PAGE_ID_HOUSE_LIST}
        )
        raise_for_status(response=response)
        return PeterpanzHousesAreaResponseModel.model_validate(response.json())

    @peterpanz_retry
    def run_request_houses_area_apt_agency(
        self,
        parameter: PeterpanzHousesAreaAptAgencyRequestParameterModel
    ) -> PeterpanzHousesAreaAptAgencyResponseModel:
        """List one page of apartment listings via `GET /houses/area/apt/agency`.

        Same retry behaviour as `run_request_houses_area`. 첫 쪽에만 광고 묶음(`agencyApt`)이 먼저 온다.

        Args:
            parameter: 조건 글자·쪽·정렬, 동 번호 (`sidx` 는 서버가 무시한다).

        Returns:
            PeterpanzHousesAreaAptAgencyResponseModel: 묶음별 매물과 묶음 합 `totalCount`.
        """
        response = self._client.get(
            url=self.houses_area_apt_agency_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers={'x-peterpanz-page-id': PAGE_ID_HOUSE_LIST}
        )
        raise_for_status(response=response)
        return PeterpanzHousesAreaAptAgencyResponseModel.model_validate(response.json())

    @peterpanz_retry
    async def arun_request_houses_area_apt_agency(
        self,
        parameter: PeterpanzHousesAreaAptAgencyRequestParameterModel
    ) -> PeterpanzHousesAreaAptAgencyResponseModel:
        """Async variant of `run_request_houses_area_apt_agency` (`GET /houses/area/apt/agency`)."""
        response = await self._async_client.get(
            url=self.houses_area_apt_agency_endpoint,
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers={'x-peterpanz-page-id': PAGE_ID_HOUSE_LIST}
        )
        raise_for_status(response=response)
        return PeterpanzHousesAreaAptAgencyResponseModel.model_validate(response.json())

    @peterpanz_retry
    def run_request_apt_houses_v5(
        self,
        parameter: PeterpanzAptHousesV5RequestParameterModel
    ) -> PeterpanzAptHousesV5ResponseModel:
        """List one page (50) of an apartment complex's listings via `GET /v5/apt/{apt_id}/houses`.

        Same retry behaviour as `run_request_houses_area`. 없는 단지는 200 에 `houses` 키 없이 `totalCount: 0` 이라 매물 0건 단지와 구별할 수 없다.

        Args:
            parameter: 단지 번호·쪽·섞기 순서 번호.

        Returns:
            PeterpanzAptHousesV5ResponseModel: 묶음별 단지 매물(웹은 `recommend`·`withoutFee` 만 그린다)과 `totalCount`, 다음 쪽에 보낼 `orderId`.
        """
        response = self._client.get(
            url=self.apt_houses_v5_endpoint.format(apt_id=parameter.apt_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers={'x-peterpanz-page-id': PAGE_ID_APT_INFO, 'Content-Type': 'application/json'}
        )
        raise_for_status(response=response)
        return PeterpanzAptHousesV5ResponseModel.model_validate(response.json())

    @peterpanz_retry
    async def arun_request_apt_houses_v5(
        self,
        parameter: PeterpanzAptHousesV5RequestParameterModel
    ) -> PeterpanzAptHousesV5ResponseModel:
        """Async variant of `run_request_apt_houses_v5` (`GET /v5/apt/{apt_id}/houses`)."""
        response = await self._async_client.get(
            url=self.apt_houses_v5_endpoint.format(apt_id=parameter.apt_id),
            params=parameter.model_dump(by_alias=True, exclude_none=True),
            headers={'x-peterpanz-page-id': PAGE_ID_APT_INFO, 'Content-Type': 'application/json'}
        )
        raise_for_status(response=response)
        return PeterpanzAptHousesV5ResponseModel.model_validate(response.json())

    @peterpanz_retry
    def run_request_houses_search(
        self,
        parameter: PeterpanzHousesSearchRequestParameterModel
    ) -> PeterpanzHousesSearchResponseModel:
        """Search stations, universities and dongs via `GET /houses/search/{keyword}` (원룸·빌라·오피스텔·상가 지도 검색창).

        Same retry behaviour as `run_request_houses_area`. 검색어는 경로 조각이라 `/` 까지 인코딩한다.

        Args:
            parameter: 검색어.

        Returns:
            PeterpanzHousesSearchResponseModel: 역·대학·법정동 후보 (없는 종류는 빈 목록).
        """
        response = self._client.get(
            url=self.houses_search_endpoint.format(keyword=quote(parameter.keyword, safe='')),
            headers={'x-peterpanz-page-id': PAGE_ID_HOUSE_SEARCH}
        )
        raise_for_status(response=response)
        return PeterpanzHousesSearchResponseModel.model_validate(response.json())

    @peterpanz_retry
    async def arun_request_houses_search(
        self,
        parameter: PeterpanzHousesSearchRequestParameterModel
    ) -> PeterpanzHousesSearchResponseModel:
        """Async variant of `run_request_houses_search` (`GET /houses/search/{keyword}`)."""
        response = await self._async_client.get(
            url=self.houses_search_endpoint.format(keyword=quote(parameter.keyword, safe='')),
            headers={'x-peterpanz-page-id': PAGE_ID_HOUSE_SEARCH}
        )
        raise_for_status(response=response)
        return PeterpanzHousesSearchResponseModel.model_validate(response.json())

    @peterpanz_retry
    def run_request_apt_search_v5(
        self,
        parameter: PeterpanzAptSearchV5RequestParameterModel
    ) -> PeterpanzAptSearchV5ResponseModel:
        """Search stations, universities, dongs and complexes via `GET /v5/apt/search` (아파트 지도 검색창).

        Same retry behaviour as `run_request_houses_area`.

        Args:
            parameter: 검색어.

        Returns:
            PeterpanzAptSearchV5ResponseModel: 역·대학·법정동 후보와 단지 후보 (최대 100, 없는 종류는 빈 목록).
        """
        response = self._client.get(
            url=self.apt_search_v5_endpoint,
            params={'keyword': parameter.keyword},
            headers={'x-peterpanz-page-id': PAGE_ID_HOUSE_SEARCH}
        )
        raise_for_status(response=response)
        return PeterpanzAptSearchV5ResponseModel.model_validate(response.json())

    @peterpanz_retry
    async def arun_request_apt_search_v5(
        self,
        parameter: PeterpanzAptSearchV5RequestParameterModel
    ) -> PeterpanzAptSearchV5ResponseModel:
        """Async variant of `run_request_apt_search_v5` (`GET /v5/apt/search`)."""
        response = await self._async_client.get(
            url=self.apt_search_v5_endpoint,
            params={'keyword': parameter.keyword},
            headers={'x-peterpanz-page-id': PAGE_ID_HOUSE_SEARCH}
        )
        raise_for_status(response=response)
        return PeterpanzAptSearchV5ResponseModel.model_validate(response.json())

    @peterpanz_retry
    def run_request_house(
        self,
        parameter: PeterpanzHouseRequestParameterModel
    ) -> PeterpanzHouseResponseModel:
        """Fetch a listing detail page via `GET https://www.peterpanz.com/house/{hidx}` and read its `aptInfo`.

        Same retry behaviour as `run_request_houses_area`. 없는 번호는 404 라 `raise_for_status` 가 던지는 그대로 둔다.

        Args:
            parameter: 매물 번호.

        Returns:
            PeterpanzHouseResponseModel: 상태와 정해 둔 aptInfo 칸, 상세 표 행.

        Raises:
            PeterpanzPageParseError: 페이지에서 aptInfo 를 찾지 못했을 때 (구조 변경).
        """
        response = self._client.send(self._house_request(self._client, parameter))
        raise_for_status(response=response)
        return parse_house_html(response.text, parameter.hidx)

    @peterpanz_retry
    async def arun_request_house(
        self,
        parameter: PeterpanzHouseRequestParameterModel
    ) -> PeterpanzHouseResponseModel:
        """Async variant of `run_request_house` (`GET https://www.peterpanz.com/house/{hidx}`)."""
        response = await self._async_client.send(self._house_request(self._async_client, parameter))
        raise_for_status(response=response)
        return parse_house_html(response.text, parameter.hidx)
