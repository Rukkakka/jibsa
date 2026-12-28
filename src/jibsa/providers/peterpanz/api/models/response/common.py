from pydantic import (
    Field,
    ValidatorFunctionWrapHandler,
    model_validator,
)

from jibsa.core.schema import (
    ResponseModel,
    validate_dropping_nulls,
)

from typing import (
    Annotated,
    Any,
)


class PeterpanzBaseResponseModel(ResponseModel):
    """피터팬 응답 모델의 기반. 목록 칸의 null 은 키가 없는 것과 같게, 객체 목록 안의 null 원소는 빼고 `null_items` 로 센다 (`validate_dropping_nulls`)."""

    @model_validator(mode='wrap')
    @classmethod
    def null_lists_as_missing(cls, data: Any, handler: ValidatorFunctionWrapHandler) -> Any:
        return validate_dropping_nulls(cls, data, handler)


class PeterpanzCoordinateModel(PeterpanzBaseResponseModel):
    """좌표 (`{"latitude": …, "longitude": …}`)."""

    latitude: Annotated[
        float | None,
        Field(description='위도. 피터팬이 주지 않으면 null')
    ] = None
    longitude: Annotated[
        float | None,
        Field(description='경도. 피터팬이 주지 않으면 null')
    ] = None
