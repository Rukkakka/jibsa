"""`resolve.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import Field

from jibsa.core.listing import Result

from typing import Annotated


class NaverComplexNumberResult(Result):
    """파이썬 정문 `naver.resolve_complex_number` 의 결과.

    notes: 못 읽은 날짜 `[참고]`, 뺀 빈 항목 `[제외]`, 단지 후보를 고를 때의 안내 (`pick_complex`).
    """

    complex_number: Annotated[
        int,
        Field(description='단지 번호')
    ]
    is_villa: Annotated[
        bool | None,
        Field(description='빌라 단지인지. 모르면 null')
    ]
