"""폴더 안 명령 둘 이상이나 `common.py` 가 같이 쓰는 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from jibsa.core.result import Result

from typing import (
    Annotated,
)


class DaangnComplexCandidate(BaseModel):
    """이름으로 찾은 단지 후보. 좌표는 담지 않는다."""

    model_config = ConfigDict(
        extra='forbid',
    )

    complex_id: Annotated[
        str,
        Field(description='단지 ID (daangn complex 에 넘긴다)')
    ]
    complex_type: Annotated[
        str | None,
        Field(description='단지 유형 (아파트, 오피스텔, 주상복합 ...)')
    ] = None
    name: Annotated[
        str | None,
        Field(description='단지 이름. 당근이 주지 않으면 null')
    ]
    address: Annotated[
        str | None,
        Field(description='주소 (지번, 없으면 도로명)')
    ] = None


class DaangnComplexCandidatesResult(Result):
    """파이썬 정문 `daangn.search_complexes` 의 결과.

    notes: 뺀 빈 항목 `[제외]`, 단지 검색이 실패하거나 일부만 받았을 때의 안내.
    """

    items: Annotated[
        list[DaangnComplexCandidate] | None,
        Field(description='단지 후보. 단지 검색이 실패해 모르면 null')
    ]
