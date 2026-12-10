"""`regions.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from jibsa.core.result import Page

from typing import (
    Annotated,
)


class NaverRegionEntry(BaseModel):
    """지역 목록의 지역 하나. 지역 후보라 중심 좌표를 준다."""

    model_config = ConfigDict(
        extra='forbid',
    )

    name: Annotated[
        str,
        Field(description='지역 이름 (예: 강남구, 개포동, 성남시 분당구). 다른 명령의 지역 인자에 넣는다')
    ]
    level: Annotated[
        str | None,
        Field(description="단위 (시·도, 시·군·구, 읍·면·동, 리). 표에 없는 단위는 '알 수 없는 값 (코드)'")
    ] = None
    legal_division_code: Annotated[
        str,
        Field(description='법정동 코드 (10자리)')
    ]
    lat: Annotated[
        float | None,
        Field(description='중심 위도')
    ] = None
    lng: Annotated[
        float | None,
        Field(description='중심 경도')
    ] = None


class NaverRegionList(Page[NaverRegionEntry]):
    """지역 하나의 바로 아래 지역 목록 (지역을 주지 않으면 시·도 전체).

    `items` 는 하위 지역 (네이버 순서, 대개 가나다순). 한 번에 다 와서 `has_more` 는 false, `--limit` 이 없어 `limit` 은 null 이다.

    `notes`: 옛 시·도 이름으로 찾았다는 안내, 시·군·구가 하나뿐이라 그 아래 읍·면·동을 줬다는 안내(세종), 빈 항목을 빼고
    읽었다는 `[제외]` 등. CLI 가 결과 위에 붙인다
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    parent: Annotated[
        str | None,
        Field(description='상위 지역 (예: 서울특별시 강남구). 시·도 전체 목록이면 null')
    ] = None
    parent_legal_division_code: Annotated[
        str | None,
        Field(description='상위 지역 법정동 코드 (10자리). 시·도 전체 목록이거나 구가 있는 시면 null')
    ] = None
