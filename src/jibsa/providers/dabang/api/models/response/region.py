from pydantic import (
    Field,
    ValidationInfo,
    field_validator,
)

from jibsa.core.geo import MultiPolygon
from jibsa.providers.dabang.api.models.response.common import (
    DabangBaseResponseModel,
    DabangLocationModel,
    DabangV5ResponseModel,
)

from typing import (
    Annotated,
    Any,
)


class DabangLocRegionModel(DabangBaseResponseModel):
    """장소 검색의 동 하나. 시·군·구는 오지 않는다 ('강남구' 를 찾으면 강남구의 동들이 온다, 2026-10-25 실측).

    Args:
        code: 법정동 코드 앞 8자리 (예: '11680101'). 없으면 그 후보를 쓰지 않는다.
        gid: 다방 동 번호. 매물 목록의 `gid` 와 같다. 없으면 그 후보를 쓰지 않는다.
        name: 동 이름. 없으면 그 후보를 쓰지 않는다.
        full_name: 시·도부터 이은 이름.
        location: 동 중심 좌표.
    """

    code: Annotated[
        str | None,
        Field(description='법정동 코드 앞 8자리. 없으면 그 후보를 쓰지 않는다')
    ] = None
    gid: Annotated[
        int | None,
        Field(description='다방 동 번호. 없으면 그 후보를 쓰지 않는다')
    ] = None
    name: Annotated[
        str | None,
        Field(description='동 이름. 없으면 그 후보를 쓰지 않는다')
    ] = None
    full_name: Annotated[
        str | None,
        Field(description='전체 이름', alias='fullName')
    ] = None
    location: Annotated[
        DabangLocationModel | None,
        Field(description='중심 좌표')
    ] = None


class DabangLocLineModel(DabangBaseResponseModel):
    """역의 노선 하나."""

    full_name: Annotated[
        str | None,
        Field(description="노선 이름 ('2호선')", alias='fullName')
    ] = None


class DabangLocSubwayModel(DabangBaseResponseModel):
    """장소 검색의 역 하나.

    Args:
        id: 다방 역 번호 (강남역 20). 없으면 그 후보를 쓰지 않는다.
        name: 역 이름. 없으면 그 후보를 쓰지 않는다.
        region_gid: 그 역이 있는 동의 다방 동 번호 (장소 검색의 동 `gid` 와 같은 번호).
        radius: 다방이 역 검색에 쓰는 반경 (m, 강남역 750).
        line_list: 노선.
        location: 역 좌표.
    """

    id: Annotated[
        int | None,
        Field(description='역 번호. 없으면 그 후보를 쓰지 않는다')
    ] = None
    name: Annotated[
        str | None,
        Field(description='역 이름. 없으면 그 후보를 쓰지 않는다')
    ] = None
    region_gid: Annotated[
        int | None,
        Field(description='그 역이 있는 동의 다방 동 번호 (장소 검색의 동 gid 와 같은 번호)', alias='regionGid')
    ] = None
    radius: Annotated[
        int | None,
        Field(description='역 검색 반경 (m)')
    ] = None
    line_list: Annotated[
        list[DabangLocLineModel],
        Field(description='노선', alias='lineList')
    ] = []
    location: Annotated[
        DabangLocationModel | None,
        Field(description='역 좌표')
    ] = None


class DabangLocUnivModel(DabangBaseResponseModel):
    """장소 검색의 대학 하나.

    Args:
        id: 다방 대학 번호. 없으면 그 후보를 쓰지 않는다.
        name: 대학 이름. 없으면 그 후보를 쓰지 않는다.
        region_gid: 그 대학이 있는 동의 다방 동 번호 (장소 검색의 동 `gid` 와 같은 번호).
        location: 대학 좌표.
    """

    id: Annotated[
        int | None,
        Field(description='대학 번호. 없으면 그 후보를 쓰지 않는다')
    ] = None
    name: Annotated[
        str | None,
        Field(description='대학 이름. 없으면 그 후보를 쓰지 않는다')
    ] = None
    region_gid: Annotated[
        int | None,
        Field(
            description='그 대학이 있는 동의 다방 동 번호 (장소 검색의 동 gid 와 같은 번호. 2026-12-15 실측: 연세대학교 10357 = 서대문구 신촌동 10357, 홍익대학교 10342 = 마포구 상수동 10342)',
            alias='regionGid'
        )
    ] = None
    location: Annotated[
        DabangLocationModel | None,
        Field(description='대학 좌표')
    ] = None


class DabangLocComplexModel(DabangBaseResponseModel):
    """장소 검색의 단지 하나 (아파트·오피스텔)."""

    id: Annotated[
        str | None,
        Field(description='단지 ID. 없으면 그 후보를 쓰지 않는다')
    ] = None
    name: Annotated[
        str | None,
        Field(description='단지 이름. 없으면 그 후보를 쓰지 않는다')
    ] = None
    type: Annotated[
        str | None,
        Field(description="'APT' 또는 'OFFICETEL'")
    ] = None
    format_type: Annotated[
        str | None,
        Field(description="'아파트' 또는 '오피스텔'", alias='formatType')
    ] = None
    address: Annotated[
        str | None,
        Field(description='동까지의 주소')
    ] = None


class DabangLocSaleModel(DabangBaseResponseModel):
    """장소 검색의 분양 단지 하나."""

    id: Annotated[
        str | None,
        Field(description='분양 ID. 없으면 그 후보를 쓰지 않는다')
    ] = None
    name: Annotated[
        str | None,
        Field(description='분양 단지 이름. 없으면 그 후보를 쓰지 않는다')
    ] = None
    address: Annotated[
        str | None,
        Field(description='동까지의 주소')
    ] = None
    format_state: Annotated[
        str | None,
        Field(description="분양 상태 ('입주예정')", alias='formatState')
    ] = None


class DabangLocSearchResultModel(DabangBaseResponseModel):
    """장소 검색 `result`. 종류마다 목록이 null 이면 그 종류를 못 받은 것이다 (0건이면 다방은 빈 목록을 준다)."""

    region_list: Annotated[
        list[DabangLocRegionModel] | None,
        Field(description='동. null 이면 못 받은 것 (0건이면 다방은 빈 목록을 준다)', alias='regionList')
    ] = None
    subway_list: Annotated[
        list[DabangLocSubwayModel] | None,
        Field(description='역. null 이면 못 받은 것 (0건이면 다방은 빈 목록을 준다)', alias='subwayList')
    ] = None
    univ_list: Annotated[
        list[DabangLocUnivModel] | None,
        Field(description='대학. null 이면 못 받은 것 (0건이면 다방은 빈 목록을 준다)', alias='univList')
    ] = None
    complex_list: Annotated[
        list[DabangLocComplexModel] | None,
        Field(description='단지. null 이면 못 받은 것 (0건이면 다방은 빈 목록을 준다)', alias='complexList')
    ] = None
    sale_in_lots_list: Annotated[
        list[DabangLocSaleModel] | None,
        Field(description='분양 단지. null 이면 못 받은 것 (0건이면 다방은 빈 목록을 준다)', alias='saleInLotsList')
    ] = None


class DabangLocSearchV5ResponseModel(DabangV5ResponseModel[DabangLocSearchResultModel]):
    """`GET /api/v5/loc/search` 응답."""


class DabangGeojsonRegionResponseModel(DabangBaseResponseModel):
    """동 경계 파일. 응답은 GeoJSON geometry 하나다 (역삼동은 `MultiPolygon`, 2026-10-25 실측). `Polygon` 이 와도
    `MultiPolygon` 좌표로 맞춘다.

    Args:
        type: 'MultiPolygon' 또는 'Polygon'.
        coordinates: MultiPolygon 좌표 ([폴리곤[링[[경도, 위도], ...]]]).
    """

    type: Annotated[
        str,
        Field(description='GeoJSON 종류')
    ]
    coordinates: Annotated[
        MultiPolygon,
        Field(description='MultiPolygon 좌표')
    ]

    @field_validator('coordinates', mode='before')
    @classmethod
    def as_multipolygon(cls, value: Any, info: ValidationInfo) -> Any:
        if info.data.get('type') == 'Polygon':
            return [value]
        return value


class DabangRegionModel(DabangBaseResponseModel):
    """다방 지역 하나 (시·도·시·군·구). 시·도·시·군·구 목록은 중심 좌표(`location`)를 비워 준다 (2026-11-13 캡처).

    Args:
        gid: 다방 지역 번호. 순위의 범위(`scopeRegionGid`)로 쓴다. null 이면 그 지역을 쓸 수 없어 뺀다.
        code: 법정동 코드 앞자리 (시·도 2, 시·군·구 5자리). null 이면 그 지역을 쓸 수 없어 뺀다.
        name: 이름. null 이면 그 지역을 쓸 수 없어 뺀다. 시·군·구는 구가 있는 시면 시를 붙인다 ('성남시 분당구', 2026-11-13 캡처: 경기도 47곳).
        short_name: 줄인 이름 ('서울').
    """

    gid: Annotated[
        int | None,
        Field(description='다방 지역 번호. null 이면 그 지역을 쓸 수 없어 뺀다')
    ] = None
    code: Annotated[
        str | None,
        Field(description='법정동 코드 앞자리. null 이면 그 지역을 쓸 수 없어 뺀다')
    ] = None
    name: Annotated[
        str | None,
        Field(description='이름. null 이면 그 지역을 쓸 수 없어 뺀다')
    ] = None
    short_name: Annotated[
        str | None,
        Field(description='줄인 이름', alias='shortName')
    ] = None


class DabangRegionStatesV5ResponseModel(DabangV5ResponseModel[list[DabangRegionModel]]):
    """`GET /api/v5/region/states` 응답 (시·도 목록. 광주·전남은 '전남광주통합특별시' 코드 12)."""


class DabangRegionCitiesV5ResponseModel(DabangV5ResponseModel[list[DabangRegionModel]]):
    """`GET /api/v5/region/cities` 응답 (시·도 하나의 시·군·구 목록)."""
