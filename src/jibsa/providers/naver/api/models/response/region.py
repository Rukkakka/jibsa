"""응답 모델: 지역·역·단지 이름과 좌표 해석, 시·도·시·군·구 목록 (regions, 모든 검색의 지역 해석)."""

from pydantic import Field

from jibsa.providers.naver.api.models.response.common import (
    NaverBaseResponseModel,
    NaverResponseModel,
    OptionalCoordinates,
    T,
)

from typing import (
    Annotated,
    Generic,
)


class NaverAddressElementsModel(NaverBaseResponseModel):
    """주소 구성 요소."""

    sido: Annotated[
        str | None,
        Field(description='시·도')
    ] = None
    sigugun: Annotated[
        str | None,
        Field(description='시·군·구')
    ] = None
    dongmyun: Annotated[
        str | None,
        Field(description='동·읍·면 (행정동일 수도 있다)')
    ] = None
    ri: Annotated[
        str | None,
        Field(description='리')
    ] = None
    jibun: Annotated[
        str | None,
        Field(description='번지')
    ] = None
    build_number: Annotated[
        str | None,
        Field(description='도로명 건물번호', alias='buildNumber')
    ] = None
    bcode: Annotated[
        str | None,
        Field(description='법정동 코드. 행정동(역삼1동 등)은 빈 문자열')
    ] = None


class NaverAddressModel(NaverBaseResponseModel):
    """주소 검색 결과 한 곳."""

    full_address: Annotated[
        str | None,
        Field(description='전체 주소', alias='fullAddress')
    ] = None
    item_level: Annotated[
        int | None,
        Field(description='주소 단위. 5 시·도/시·군·구, 8 동·읍·면, 12 번지·건물', alias='itemLevel')
    ] = None
    x: Annotated[
        float | None,
        Field(description='경도')
    ] = None
    y: Annotated[
        float | None,
        Field(description='위도')
    ] = None
    address_elements: Annotated[
        NaverAddressElementsModel | None,
        Field(description='주소 구성 요소', alias='addressElements')
    ] = None


class NaverAddressListModel(NaverBaseResponseModel):
    """지번 또는 도로명 주소 결과."""

    total_count: Annotated[
        int | None,
        Field(description='전체 결과 수. null 이면 받지 못한 것(모름)', alias='totalCount')
    ] = None
    items: Annotated[
        list[NaverAddressModel] | None,
        Field(description='결과 (앞 페이지). null 이면 받지 못한 것(모름)', alias='list')
    ] = None


class NaverAddressSearchModel(NaverBaseResponseModel):
    """maps-search/address 결과. 못 찾으면 type 과 두 목록이 모두 null 이다."""

    type: Annotated[
        str | None,
        Field(description='jibun-address / road-address')
    ] = None
    jibun_address: Annotated[
        NaverAddressListModel | None,
        Field(description='지번 주소 결과', alias='jibunAddress')
    ] = None
    road_address: Annotated[
        NaverAddressListModel | None,
        Field(description='도로명 주소 결과', alias='roadAddress')
    ] = None


class NaverLegalDivisionInfoModel(NaverBaseResponseModel):
    """지역 목록의 지역 하나 (시·도 목록, 하위 지역 목록)."""

    legal_division_number: Annotated[
        str,
        Field(description='법정동 코드 (10자리)', alias='legalDivisionNumber')
    ]
    legal_division_name: Annotated[
        str | None,
        Field(description='지역 이름 (하위 목록은 그 단위 이름만, 예: 개포동)', alias='legalDivisionName')
    ] = None
    legal_division_level_type: Annotated[
        str | None,
        Field(description='단위 (SI 시·도, GUN 시·군·구, EUP 읍·면·동)', alias='legalDivisionLevelType')
    ] = None
    city_full_name: Annotated[
        str | None,
        Field(description='시·도 정식 이름 (시·도 목록만, 예: 서울특별시)', alias='cityFullName')
    ] = None
    coordinates: Annotated[
        OptionalCoordinates,
        Field(description='중심 좌표')
    ] = None


class NaverAutocompletePageModel(NaverBaseResponseModel, Generic[T]):
    """자동완성 결과 한 페이지. 사이트 검색창과 같은 순서로 온다."""

    has_next_page: Annotated[
        bool | None,
        Field(description='다음 페이지 여부', alias='hasNextPage')
    ] = None
    total_count: Annotated[
        int | None,
        Field(description='전체 결과 수', alias='totalCount')
    ] = None
    items: Annotated[
        list[T] | None,
        Field(description='결과 목록. 못 찾으면 빈 목록이 온다. null 이면 받지 못한 것이라 읽는 쪽이 UPSTREAM_ERROR 로 낸다 (`autocomplete_items`)', alias='list')
    ] = None


class NaverAutocompleteLegalDivisionModel(NaverBaseResponseModel):
    """법정동 자동완성 결과. 시·구 단위도 온다 ('강남구' → 강남구 자신과 그 아래 동들)."""

    legal_division_number: Annotated[
        str,
        Field(description='법정동 코드 (10자리)', alias='legalDivisionNumber')
    ]
    legal_division_name: Annotated[
        str,
        Field(description='전체 이름 (예: 서울시 강남구 역삼동). 마지막 단어가 그 지역 이름', alias='legalDivisionName')
    ]
    legal_division_level_type: Annotated[
        str | None,
        Field(description='단위. EUP 읍·면·동, GUN 시·군·구 (그 위 단위 값은 미확인)', alias='legalDivisionLevelType')
    ] = None
    coordinates: Annotated[
        OptionalCoordinates,
        Field(description='중심 좌표')
    ] = None


class NaverSubwayLineModel(NaverBaseResponseModel):
    """지하철 노선."""

    name: Annotated[
        str,
        Field(description='노선 이름 (예: 2호선, 신분당)')
    ]


class NaverAutocompleteSubwayStationModel(NaverBaseResponseModel):
    """지하철역 자동완성 결과."""

    station_name: Annotated[
        str,
        Field(description='역 이름 (예: 강남역)', alias='stationName')
    ]
    coordinates: Annotated[
        OptionalCoordinates,
        Field(description='역 좌표')
    ] = None
    # 리뷰 오탐 (2026-12-10): 후보 이름표(`service/region/search.py` `_station_label`)에만 쓰여 null 과 [] 의 출력이 같다
    line_infos: Annotated[
        list[NaverSubwayLineModel],
        Field(description='지나는 노선', alias='lineInfos')
    ] = []


class NaverAutocompleteComplexModel(NaverBaseResponseModel):
    """단지 자동완성 결과."""

    complex_number: Annotated[
        int,
        Field(description='단지 번호', alias='complexNumber')
    ]
    complex_name: Annotated[
        str,
        Field(description='단지 이름', alias='complexName')
    ]
    type: Annotated[
        str | None,
        Field(description='매물 유형 코드 (A01 아파트 등)')
    ] = None
    legal_division_name: Annotated[
        str | None,
        Field(description='단지가 있는 법정동 전체 이름', alias='legalDivisionName')
    ] = None
    legal_division_number: Annotated[
        str | None,
        Field(description='법정동 코드 (10자리)', alias='legalDivisionNumber')
    ] = None
    coordinates: Annotated[
        OptionalCoordinates,
        Field(description='단지 좌표')
    ] = None


class NaverAutocompleteRedevelopmentAreaModel(NaverBaseResponseModel):
    """재개발 구역 자동완성 결과. 좌표도 오지만 쓰지 않는다."""

    redevelopment_area_number: Annotated[
        int,
        Field(description='재개발 구역 번호', alias='redevelopmentAreaNumber')
    ]
    name: Annotated[
        str,
        Field(description='구역 이름 (예: 성수전략정비구역제3지구)')
    ]
    legal_division_name: Annotated[
        str | None,
        Field(description='구역이 있는 법정동 전체 이름 (예: 서울시 용산구 한남동)', alias='legalDivisionName')
    ] = None
    legal_division_number: Annotated[
        str | None,
        Field(description='법정동 코드 (10자리)', alias='legalDivisionNumber')
    ] = None


class NaverSearchAutocompleteLegalDivisionsV1ResponseModel(
    NaverResponseModel[NaverAutocompletePageModel[NaverAutocompleteLegalDivisionModel]]
):
    """`GET /front-api/v1/search/autocomplete/legalDivisions` 응답."""


class NaverSearchAutocompleteSubwayStationsV1ResponseModel(
    NaverResponseModel[NaverAutocompletePageModel[NaverAutocompleteSubwayStationModel]]
):
    """`GET /front-api/v1/search/autocomplete/subwayStations` 응답."""


class NaverSearchAutocompleteComplexesV1ResponseModel(
    NaverResponseModel[NaverAutocompletePageModel[NaverAutocompleteComplexModel]]
):
    """`GET /front-api/v1/search/autocomplete/complexes` 응답."""


class NaverSearchAutocompleteRedevelopmentAreasV1ResponseModel(
    NaverResponseModel[NaverAutocompletePageModel[NaverAutocompleteRedevelopmentAreaModel]]
):
    """`GET /front-api/v1/search/autocomplete/redevelopmentAreas` 응답."""


class NaverMapsSearchAddressV1ResponseModel(NaverResponseModel[NaverAddressSearchModel]):
    """`GET /front-api/v1/maps-search/address` 응답."""


class NaverLegalDivisionInfoListByLevelV1ResponseModel(NaverResponseModel[list[NaverLegalDivisionInfoModel]]):
    """`GET /front-api/v1/legalDivision/infoListByLevel` 응답."""


class NaverLegalDivisionSubInfoListV1ResponseModel(NaverResponseModel[list[NaverLegalDivisionInfoModel]]):
    """`GET /front-api/v1/legalDivision/subInfoList` 응답."""


class NaverLegalDivisionModel(NaverBaseResponseModel):
    """좌표가 속한 법정동."""

    legal_division_number: Annotated[
        str,
        Field(description='법정동 코드 (10자리)', alias='legalDivisionNumber')
    ]
    legal_division_name: Annotated[
        str | None,
        Field(description='법정동 전체 이름', alias='legalDivisionName')
    ] = None
    city_name: Annotated[
        str | None,
        Field(description='시/도', alias='cityName')
    ] = None
    division_name: Annotated[
        str | None,
        Field(description='시/군/구', alias='divisionName')
    ] = None
    sector_name: Annotated[
        str | None,
        Field(description='읍/면/동', alias='sectorName')
    ] = None


class NaverLegalDivisionSearchByCoordinateV1ResponseModel(NaverResponseModel[NaverLegalDivisionModel]):
    """`GET /front-api/v1/legalDivision/searchByCoordinate` 응답."""
