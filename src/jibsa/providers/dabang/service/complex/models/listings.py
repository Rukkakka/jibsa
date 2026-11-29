"""`listings.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    ConfigDict,
    Field,
)

from jibsa.core.listing import (
    OptionalPage,
)
from jibsa.providers.dabang.service.common.models import (
    DabangListing,
)
from jibsa.providers.dabang.service.complex.constants import (
    DEFAULT_COMPLEX_SORT,
)

from typing import (
    Annotated,
)


class DabangComplexListingsResult(OptionalPage[DabangListing]):
    """단지 하나의 매물.

    `total` 은 조건에 맞는 매물 수 (limit 적용 전). `has_more` 는 더 받을 매물이 있는지다.

    `notes`: 평형·제외·일부 안내. 첫 쪽을 받지 못하면 `[실패]` 이고 `items`·`total`·`has_more` 가 null 이다.
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    complex_id: Annotated[
        str,
        Field(description='단지 ID')
    ]
    name: Annotated[
        str,
        Field(description='단지 이름')
    ]
    pyeong_ids: Annotated[
        list[int] | None,
        Field(description='고른 평형 ID. null 이면 전체 평형')
    ] = None
    sort: Annotated[
        str,
        Field(description="매물 순서 (다방 웹 단지 매물 정렬: '랭킹순'·'최신순'·'높은가격순'·'낮은가격순'·'면적넓은순'·'면적좁은순')")
    ] = DEFAULT_COMPLEX_SORT
