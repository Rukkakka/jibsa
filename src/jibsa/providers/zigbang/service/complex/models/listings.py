"""`listings.py` 의 결과 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    ConfigDict,
    Field,
    SerializeAsAny,
)

from jibsa.core.listing import Listing
from jibsa.core.result import Page

from typing import (
    Annotated,
)


class ZigbangComplexListingsResult(Page[SerializeAsAny[Listing]]):
    """단지 하나의 매물 목록.

    `notes`: 일부만 보여 준다는 안내
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    complex_id: Annotated[
        str,
        Field(description='조회한 단지 ID')
    ]
