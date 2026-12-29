from pydantic import Field

from jibsa.core.schema import RequestModel

from typing import Annotated


class PeterpanzLocationSearchRequestParameterModel(RequestModel):
    """`GET /houses/search/{keyword}`·`GET /v5/apt/search?keyword=` 요청의 공통 칸 (지도 검색창의 장소·단지 후보).

    Args:
        keyword: 검색어.
    """

    keyword: Annotated[
        str,
        Field(min_length=1, description='검색어')
    ]


class PeterpanzHousesSearchRequestParameterModel(PeterpanzLocationSearchRequestParameterModel):
    """`GET /houses/search/{keyword}` 요청 (원룸·빌라·오피스텔·상가 지도 검색창)."""


class PeterpanzAptSearchV5RequestParameterModel(PeterpanzLocationSearchRequestParameterModel):
    """`GET /v5/apt/search?keyword=` 요청 (아파트 지도 검색창)."""
