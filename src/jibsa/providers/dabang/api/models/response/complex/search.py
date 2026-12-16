"""응답 모델: 지역 안 단지 목록 (search complexes)."""
from pydantic import Field

from jibsa.providers.dabang.api.models.response.common import (
    DabangBaseResponseModel,
    DabangV5ResponseModel,
)

from typing import Annotated


class DabangComplexListRealPriceModel(DabangBaseResponseModel):
    """단지 목록의 최근 실거래 글 ('31억 3,000', 만원)."""

    sale: Annotated[
        str | None,
        Field(description='매매')
    ] = None
    lease: Annotated[
        str | None,
        Field(description='전세')
    ] = None


class DabangComplexListRoomCountModel(DabangBaseResponseModel):
    """단지 목록의 거래 유형별 매물 수."""

    total_count: Annotated[
        int | None,
        Field(description='전체', alias='totalCount')
    ] = None
    monthly_rent_count: Annotated[
        int | None,
        Field(description='월세', alias='monthlyRentCount')
    ] = None
    lease_count: Annotated[
        int | None,
        Field(description='전세', alias='leaseCount')
    ] = None
    sell_count: Annotated[
        int | None,
        Field(description='매매', alias='sellCount')
    ] = None


class DabangComplexListItemModel(DabangBaseResponseModel):
    """단지 지도 목록의 단지 하나. 매물이 없는 단지도 온다 (`roomCount.totalCount: 0`, 2026-10-25 실측).

    Args:
        complex_desc: '아파트 · 48년차 · 615세대'.
    """

    complex_type: Annotated[
        str | None,
        Field(description="'APT' 또는 'OFFICETEL'", alias='complexType')
    ] = None
    complex_id: Annotated[
        str | None,
        Field(description='단지 ID. 비었으면(null·빈 글자) 줄을 가리킬 수 없어 서비스가 그 줄을 뺀다', alias='complexId')
    ] = None
    complex_name: Annotated[
        str | None,
        Field(description='단지 이름', alias='complexName')
    ] = None
    complex_desc: Annotated[
        str | None,
        Field(description='종류 · 연차 · 세대수', alias='complexDesc')
    ] = None
    address: Annotated[
        str | None,
        Field(description='동까지의 주소')
    ] = None
    gid: Annotated[
        int | None,
        Field(description='동 번호')
    ] = None
    dong_name: Annotated[
        str | None,
        Field(description='동 이름', alias='dongName')
    ] = None
    real_price: Annotated[
        DabangComplexListRealPriceModel | None,
        Field(description='최근 실거래', alias='realPrice')
    ] = None
    room_count: Annotated[
        DabangComplexListRoomCountModel | None,
        Field(description='매물 수', alias='roomCount')
    ] = None


class DabangComplexListResultModel(DabangBaseResponseModel):
    """단지 지도 목록 `result` (24곳씩)."""

    list_: Annotated[
        list[DabangComplexListItemModel] | None,
        Field(description='단지. null 이면 그 쪽을 받지 못한 것 (0곳이면 다방은 빈 목록과 total 0 을 준다)', alias='list')
    ] = None
    total: Annotated[
        int | None,
        Field(description='단지 수')
    ] = None
    has_more: Annotated[
        bool | None,
        Field(description='다음 쪽이 있는지', alias='hasMore')
    ] = None


class DabangComplexListCategoryV5ResponseModel(DabangV5ResponseModel[DabangComplexListResultModel]):
    """`GET /api/v5/complex-list/category/{category}/{search_type}` 응답."""
