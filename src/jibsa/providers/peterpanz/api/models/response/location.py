from pydantic import Field

from jibsa.providers.peterpanz.api.models.response.common import (
    PeterpanzBaseResponseModel,
    PeterpanzCoordinateModel,
)

from typing import Annotated


class PeterpanzSearchAddressModel(PeterpanzBaseResponseModel):
    """위치 후보의 주소 (지역 후보는 시·도·시군구·동, 단지 후보는 `total` 뿐이다)."""

    sido: Annotated[
        str | None,
        Field(description='시·도')
    ] = None
    gungu: Annotated[
        str | None,
        Field(description='시·군·구')
    ] = None
    dong: Annotated[
        str | None,
        Field(description='동·읍·면')
    ] = None
    total: Annotated[
        str | None,
        Field(description='이어 붙인 주소 글자')
    ] = None


class PeterpanzSearchLocationModel(PeterpanzBaseResponseModel):
    """위치 후보의 `location` (주소와 좌표)."""

    address: Annotated[
        PeterpanzSearchAddressModel | None,
        Field(description='주소')
    ] = None
    coordinate: Annotated[
        PeterpanzCoordinateModel | None,
        Field(description='좌표')
    ] = None


class PeterpanzSubwayModel(PeterpanzBaseResponseModel):
    """역 후보. `id` 가 목록의 `sidx` 다."""

    id: Annotated[
        int | None,
        Field(description='역 번호 (목록의 sidx)')
    ] = None
    title: Annotated[
        str | None,
        Field(description="역 이름 ('신림역')")
    ] = None
    line: Annotated[
        str | None,
        Field(description="노선 이름 ('2호선,신림선')")
    ] = None
    location: Annotated[
        PeterpanzSearchLocationModel | None,
        Field(description='좌표')
    ] = None


class PeterpanzUniversityModel(PeterpanzBaseResponseModel):
    """대학 후보."""

    id: Annotated[
        int | None,
        Field(description='대학 번호')
    ] = None
    title: Annotated[
        str | None,
        Field(description="대학 이름 ('홍익대학교 서울캠퍼스')")
    ] = None
    location: Annotated[
        PeterpanzSearchLocationModel | None,
        Field(description='좌표')
    ] = None


class PeterpanzRegionModel(PeterpanzBaseResponseModel):
    """지역 후보 (법정동만). `id` 가 목록의 `dong_idx` 다."""

    id: Annotated[
        int | None,
        Field(description='동 번호 (목록의 dong_idx)')
    ] = None
    title: Annotated[
        str | None,
        Field(description="동 이름 ('신림동')")
    ] = None
    location: Annotated[
        PeterpanzSearchLocationModel | None,
        Field(description='주소·좌표')
    ] = None


class PeterpanzAptModel(PeterpanzBaseResponseModel):
    """아파트 단지 후보. `id` 가 `search listings apt --complex` 의 단지 번호다."""

    id: Annotated[
        int | None,
        Field(description='단지 번호')
    ] = None
    title: Annotated[
        str | None,
        Field(description='단지 이름')
    ] = None
    location: Annotated[
        PeterpanzSearchLocationModel | None,
        Field(description='주소·좌표')
    ] = None


class PeterpanzLocationSearchResponseModel(PeterpanzBaseResponseModel):
    """`GET /houses/search/{keyword}`·`GET /v5/apt/search` 응답의 공통 칸. 서버는 없는 종류를 null 로 준다 (`apt` 는 아파트 검색에만 온다)."""

    subway: Annotated[
        list[PeterpanzSubwayModel],
        Field(description='역 후보')
    ] = []
    university: Annotated[
        list[PeterpanzUniversityModel],
        Field(description='대학 후보')
    ] = []
    region: Annotated[
        list[PeterpanzRegionModel],
        Field(description='지역(법정동) 후보')
    ] = []
    apt: Annotated[
        list[PeterpanzAptModel],
        Field(description='아파트 단지 후보 (최대 100). 아파트 검색(`/v5/apt/search`)에만 온다')
    ] = []


class PeterpanzHousesSearchResponseModel(PeterpanzLocationSearchResponseModel):
    """`GET /houses/search/{keyword}` 응답."""


class PeterpanzAptSearchV5ResponseModel(PeterpanzLocationSearchResponseModel):
    """`GET /v5/apt/search` 응답."""
