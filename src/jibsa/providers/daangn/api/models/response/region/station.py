"""응답 모델: 역 이름 검색 (search locations 의 역)."""

from pydantic import Field

from jibsa.providers.daangn.api.models.response.common import (
    DaangnBaseResponseModel,
    DaangnCoordinateModel,
    DaangnGraphQLResponseModel,
)

from typing import Annotated


class DaangnSubwayStationPoiModel(DaangnBaseResponseModel):
    """역 검색 결과 하나. 역 이름에 '역' 이 붙지 않는다 (예: 역삼)."""

    id: Annotated[
        str | None,
        Field(description='역 ID (subwayStationArticleConnection 에 넘긴다). null 이면 쓸 수 없는 항목이라 빈 항목처럼 센다 (`search_stations_counted`)')
    ] = None
    station_name: Annotated[
        str | None,
        Field(description='역 이름. null 이면 쓸 수 없는 항목이라 빈 항목처럼 센다 (`search_stations_counted`)', alias='stationName')
    ] = None
    line_names: Annotated[
        list[str | None],
        Field(description='노선 (예: 서울2호선). null 원소는 빼고 읽는다', alias='lineNames')
    ] = []
    coordinate: Annotated[
        DaangnCoordinateModel | None,
        Field(description='역 좌표')
    ] = None


class DaangnSearchSubwayStationPoisDataModel(DaangnBaseResponseModel):
    """GraphQL `data`."""

    search_subway_station_pois: Annotated[
        list[DaangnSubwayStationPoiModel] | None,
        Field(description='이름이 들어간 역 (최대 50, 이름이 똑같은 역이 맨 앞). null 이거나 키가 없으면 목록이 있는지 모른다 (빈 목록 []과 다르다)', alias='searchSubwayStationPois')
    ] = None


class DaangnSearchSubwayStationPoisResponseModel(DaangnGraphQLResponseModel):
    """GraphQL `searchSubwayStationPois` 응답."""

    data: Annotated[
        DaangnSearchSubwayStationPoisDataModel | None,
        Field(description='결과')
    ] = None
