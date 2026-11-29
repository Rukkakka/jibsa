"""`nearby.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from jibsa.core.listing import Page
from jibsa.providers.daangn.service.common.models import (
    DaangnRegion,
)

from typing import (
    Annotated,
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

    `total`: 기준 단지를 뺀 같은 동 단지 수 (limit 적용 전). 같은 동 단지가 1200곳보다 많아(jibsa 는 하나 더 받아 본다) 앞 1200곳만 받았거나,
    당근이 빈 항목을 줘 셀 수 없으면 null.
    `has_more`: 단지가 limit 보다 많거나 같은 동 단지가 1200곳보다 많아 앞 1200곳만 받았으면 true. null 은 빈 자리까지 세어야 1200곳을 넘어
    더 있는지 모를 때뿐이다.
    `items`: 세대수 많은 순 단지.
    `notes`: 조회 한도 안내. CLI 가 결과 위에 붙인다
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    complex_id: Annotated[str, Field(description='기준 단지 ID')]
    region: Annotated[DaangnRegion, Field(description='기준 단지가 있는 동')]
    sort: Annotated[str, Field(description="정렬. 늘 '세대수' (많은 순. jibsa 정렬이며 웹 검색 엔진용 본문은 단지 ID 순 10곳이다. 1200곳보다 많으면 받은 1200곳 안에서 세대수 순)")]
