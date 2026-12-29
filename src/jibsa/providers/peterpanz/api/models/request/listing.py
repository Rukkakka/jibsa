from pydantic import Field

from jibsa.core.schema import RequestModel

from typing import (
    Annotated,
    Literal,
)


class PeterpanzHousesRequestParameterModel(RequestModel):
    """`GET /houses/area`·`GET /houses/area/apt/agency` 쿼리의 공통 칸 (매물 지도 목록, 모바일 웹 `SendAreaApi`·`SendHouseListApi`).

    Args:
        filter: 조건 글자. 조각을 '||' 로 잇는다 (`service/common/filters.py` 의 `build_filter`).
        zoom_level: 웹이 늘 보내는 값. Defaults to 15.
        page_size: 한 쪽 크기 (웹 50).
        page_index: 쪽 번호 (1부터).
        response_version: 응답 모양 버전. Defaults to '5.3'.
        filter_version: 조건 글자 버전. Defaults to '5.1'.
        order_by: 정렬. 'latest' 최신순, 'random' 웹 기본순(섞기).
        order_id: 섞기 순서 번호. 'random' 의 2쪽부터 1쪽 응답의 `orderId` 를 보낸다. Defaults to None.
        search: 웹이 늘 보내는 빈 값. Defaults to ''.
        sidx: 역 번호. 주면 서버는 filter 의 위도·경도 범위를 무시한다. Defaults to None.
        dong_idx: 동 번호. 주면 서버는 filter 의 위도·경도 범위를 무시한다. Defaults to None.
    """

    filter: Annotated[
        str,
        Field(description='조건 글자 (조각을 ||로 잇는다). 건물 종류 조각이 없으면 웹은 목록을 부르지 않는다')
    ]
    zoom_level: Annotated[
        int,
        Field(description='웹이 늘 보내는 값', alias='zoomLevel')
    ] = 15
    page_size: Annotated[
        int,
        Field(ge=1, description='한 쪽 크기 (웹 50)', alias='pageSize')
    ]
    page_index: Annotated[
        int,
        Field(ge=1, description='쪽 번호 (1부터)', alias='pageIndex')
    ]
    response_version: Annotated[
        str,
        Field(description='응답 모양 버전. 빼면 응답 모양이 바뀐다 (orderId 가 없어지고 agency 묶음이 따로 온다)')
    ] = '5.3'
    filter_version: Annotated[
        str,
        Field(description='조건 글자 버전. 이 값이 없거나 다르면 에러 없이 0건이 온다 (2026-12-23 실측)')
    ] = '5.1'
    order_by: Annotated[
        Literal['latest', 'random'],
        Field(description='정렬. latest 최신순, random 웹 기본순(섞기)')
    ]
    order_id: Annotated[
        int | str | None,
        Field(description='섞기(random) 순서 번호. 2쪽부터 1쪽 응답의 orderId 를 보낸다. 최신순은 붙여도 빼도 같다')
    ] = None
    search: Annotated[
        str,
        Field(description='웹이 늘 보내는 빈 값')
    ] = ''
    sidx: Annotated[
        int | None,
        Field(description='역 번호 (`search locations` 의 subway id). 주면 서버는 filter 의 위도·경도 범위를 완전히 무시한다')
    ] = None
    dong_idx: Annotated[
        int | None,
        Field(description='동 번호 (`search locations` 의 region id). 주면 서버는 filter 의 위도·경도 범위를 완전히 무시한다')
    ] = None


class PeterpanzHousesAreaRequestParameterModel(PeterpanzHousesRequestParameterModel):
    """`GET /houses/area` 쿼리 (원룸·빌라·오피스텔·상가 지도 목록)."""


class PeterpanzHousesAreaAptAgencyRequestParameterModel(PeterpanzHousesRequestParameterModel):
    """`GET /houses/area/apt/agency` 쿼리 (아파트 지도 목록)."""


class PeterpanzAptHousesV5RequestParameterModel(RequestModel):
    """`GET /v5/apt/{apt_id}/houses` 쿼리 (웹 단지 화면의 매물 목록).

    Args:
        apt_id: 단지 번호. 주소와 쿼리에 모두 들어간다.
        page: 쪽 번호 (1부터).
        per_page: 한 쪽 크기. Defaults to 50.
        order_id: 섞기 순서 번호. 1쪽은 0, 2쪽부터 1쪽 응답의 `orderId`. Defaults to 0.
        ad: 광고 요청 여부. 웹이 따로 부르는 광고 요청은 1 이고 일반 목록은 0. Defaults to 0.
    """

    apt_id: Annotated[
        int,
        Field(description='단지 번호', alias='aptId')
    ]
    page: Annotated[
        int,
        Field(ge=1, description='쪽 번호 (1부터)')
    ]
    per_page: Annotated[
        int,
        Field(description='한 쪽 크기 (웹 50)', alias='perPage')
    ] = 50
    order_id: Annotated[
        int | str,
        Field(description='섞기 순서 번호. 1쪽은 0, 2쪽부터 1쪽 응답의 orderId', alias='orderId')
    ] = 0
    ad: Annotated[
        int,
        Field(description='광고 요청 여부 (일반 목록 0)')
    ] = 0


class PeterpanzHouseRequestParameterModel(RequestModel):
    """`GET /house/{hidx}` (상세 HTML 페이지) 요청.

    Args:
        hidx: 매물 번호.
    """

    hidx: Annotated[
        int,
        Field(ge=1, description='매물 번호')
    ]
