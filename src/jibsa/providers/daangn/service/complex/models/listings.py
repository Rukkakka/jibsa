"""`listings.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    ConfigDict,
    Field,
)

from jibsa.core.listing import Listing
from jibsa.core.result import OptionalPage

from typing import (
    Annotated,
)


class DaangnComplexListingsResult(OptionalPage[Listing]):
    """단지 하나의 매물 목록.

    `total`: 당근은 전체 수를 주지 않는다. 끝까지 받았고(더 없음·멈춤·쪽 상한 없음·첫 쪽 페이지 정보 있음) 빈 항목을 빼지 않았으면 받은 서로 다른 매물 수(거래 불가·거래 조건 안 맞음 포함), 아니면 `null`.
    `items`: 단지 매물 (당근 단지 화면 순). 당근이 단지의 매물 목록을 주지 않았으면 모름이라 `null` (매물이 없으면 `[]`).
    `notes`: 일부만 보여 준다·더 받지 못하고 멈췄다는 안내, 거래를 몰라 뺀 매물·빈 항목을 뺐다는 안내, 원룸·투룸으로 올린 단지 매물 안내
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    complex_id: Annotated[
        str,
        Field(description='단지 ID')
    ]
    url: Annotated[
        str,
        Field(description='단지 페이지 URL')
    ]
