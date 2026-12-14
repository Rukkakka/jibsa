"""`nearby.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
)

from jibsa.core.result import Page
from jibsa.providers.daangn.service.common.models import (
    DaangnRegion,
)

from typing import (
    Annotated,
    Any,
)


class DaangnNearbyComplex(BaseModel):
    """같은 동 단지 하나."""

    model_config = ConfigDict(
        extra='forbid',
    )

    complex_id: Annotated[str, Field(description='단지 ID')]
    name: Annotated[
        str | None,
        Field(description='단지 이름')
    ] = None
    complex_type: Annotated[
        str | None,
        Field(description='아파트 / 오피스텔 / 주상복합 ...')
    ] = None
    household_count: Annotated[
        int | None,
        Field(description='세대수')
    ] = None
    listing_counts: Annotated[
        dict[str, int | None],
        Field(description='당근에 올라온 거래 유형별 현재 매물 수 (sale·jeonse·wolse)')
    ]


class DaangnNearbyComplexesResult(Page[DaangnNearbyComplex]):
    """같은 동 단지 목록.

    `total`: 기준 단지·기타 유형을 뺀 같은 동 단지 수 (limit 적용 전). 끝까지 받았으면(2401자리가 꽉 차지 않고 빈 항목·빠진 카드가 없으면)
    1200곳보다 많아도 그 수다. 아니면 null.
    `has_more`: limit 보다 많거나 1200곳보다 많아 앞 1200곳만 받았으면 true. 빈 자리까지 세어야 1200곳을 넘거나 2401자리가 꽉 찼는데
    1200곳 이하라 더 있는지 모르면 null.
    `items`: 세대수 많은 순 단지.
    `notes`: 조회 한도 안내. CLI 가 결과 위에 붙인다
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    complex_id: Annotated[str, Field(description='기준 단지 ID')]
    region: Annotated[DaangnRegion, Field(description='기준 단지가 있는 동. 당근이 시·도를 주지 않고 지역 검색으로도 정하지 못하면 sido 는 null')]
    sort: Annotated[str, Field(description="정렬. 늘 '세대수' (많은 순. jibsa 정렬이며 웹 검색 엔진용 본문은 단지 ID 순 10곳이다. 1200곳보다 많으면 받은 1200곳 안에서 세대수 순)")]

    @field_serializer('region')
    def _serialize_region(self, value: DaangnRegion) -> dict[str, Any]:
        """시·도를 정하지 못해 빈 글자면 null 로 낸다."""
        dumped = value.model_dump()
        if not dumped.get('sido'):
            dumped['sido'] = None
        return dumped
