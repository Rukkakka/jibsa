"""위치 찾기의 결과 모델 (docs/development/provider-conventions.md '모듈 구성')."""
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from typing import (
    Annotated,
    Literal,
)


class PeterpanzPlace(BaseModel):
    """찾은 위치 (동·역·대학·좌표). 동·역·대학 번호는 피터팬 요청에만 쓰고 출력하지 않는다."""

    model_config = ConfigDict(
        extra='forbid',
    )

    kind: Annotated[
        Literal['dong', 'station', 'university', 'point'],
        Field(description='위치 종류')
    ]
    name: Annotated[
        str,
        Field(description="이름 (동·역·대학은 피터팬 후보 이름, 좌표는 '위도, 경도')")
    ]
    # 역·대학·좌표도 어느 동 안에 있지만 피터팬이 주지 않은 모름(null)이다 (해당 없음(키 삭제)이 아니다)
    address: Annotated[
        str | None,
        Field(description='시·도부터 이은 이름 (동). 역·대학·좌표는 피터팬이 주지 않아 null')
    ] = None
    lat: Annotated[
        float | None,
        Field(description='중심 위도. 피터팬이 주지 않으면 null')
    ]
    lng: Annotated[
        float | None,
        Field(description='중심 경도. 피터팬이 주지 않으면 null')
    ]
    place_id: Annotated[
        int | None,
        Field(exclude=True, description='역 sidx·동 dong_idx·대학 id. 피터팬 요청에만 쓰고 출력하지 않는다')
    ] = None
