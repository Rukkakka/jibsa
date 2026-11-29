"""요청 모델: 역 이름 검색 (search locations 의 역)."""

from pydantic import Field

from jibsa.core.schema import RequestModel
from jibsa.providers.daangn.api.models.request.region.common import (
    DaangnQueryInputModel,
)

from typing import Annotated


class DaangnSearchSubwayStationPoisRequestPayloadModel(RequestModel):
    """GraphQL `searchSubwayStationPois` 쿼리 변수 (웹의 `fetchSubwayResultQuery`, 역 이름 검색).

    이름이 들어간 역을 50곳까지 준다 ('강남' → 강남, 강남구청, 강남대. 받을 수·다음 쪽 인자가 없다. 2026-11-29 실측: '서'·'대' 모두 50곳). 이름이 똑같은 역 → 앞부분이 같은 역 → 이름 중간에 든 역 순이다 (같은 날 실측: '신' → 신논현·신림·신사·신설동·성신여대입구 …). 역 이름에는 '역' 이 붙지 않는다.
    """

    input: Annotated[
        DaangnQueryInputModel,
        Field(description='역 이름 (예: 역삼역, 역삼)')
    ]
