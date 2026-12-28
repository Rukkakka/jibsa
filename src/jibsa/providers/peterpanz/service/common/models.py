"""두 기능 이상이 쓰는 피터팬 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""
from pydantic import Field

from jibsa.core.listing import (
    Listing,
    TradeType,
)
from jibsa.core.schema import RequestModel

from typing import Annotated


class PeterpanzListing(Listing):
    """피터팬 매물 (목록). 금액은 원 단위 응답을 만원으로 바꾼 값이다.

    집주인이 층을 숨긴 매물은 웹처럼 저층·중층·고층으로만 낸다 (실제 층은 받지도 않는다).
    """

    section: Annotated[
        str | None,
        Field(description="피터팬 웹 목록 묶음 이름 ('추천매물'·'THE 클린매물'·'이 지역 좋은 방'). 모르는 묶음이면 null")
    ] = None
    deal_type: Annotated[
        str | None,
        Field(description="'직거래'(집주인이 직접 올린 매물)·'중개거래'. 모르면 null")
    ] = None
    complex_name: Annotated[
        str | None,
        Field(description='아파트 단지 이름. 아파트 매물에만 키가 있다 (건물 종류를 모르면 null)')
    ] = None
    supply_area_m2: Annotated[
        float | None,
        Field(description='공급면적 (㎡). 피터팬이 주지 않으면 null')
    ] = None
    apartment: Annotated[
        bool | None,
        Field(exclude=True, description="아파트 매물인지. 건물 종류를 모르면(없음·빈 값·'-') None. 출력하지 않는다. 거짓이면 complex_name 키를 빼고, 모르면 키를 두고 null 이다")
    ] = False

    def not_applicable_fields(self) -> frozenset[str]:
        fields = super().not_applicable_fields()
        if self.apartment is False:
            fields = fields | {'complex_name'}
        return fields


class PeterpanzListingConditions(RequestModel):
    """피터팬 매물 검색 조건 (이름표는 피터팬 웹 이름표 그대로·금액은 만원). 모두 피터팬 서버가 거른다."""

    trade_types: Annotated[
        list[TradeType],
        Field(description='거래 유형 (비면 그 유형의 전체)')
    ] = []
    deposit_min: Annotated[
        int | None,
        Field(ge=0, description='보증금·전세금 하한 (만원)')
    ] = None
    deposit_max: Annotated[
        int | None,
        Field(ge=1, description='보증금·전세금 상한 (만원). 상한 0 은 서버가 상한 없음으로 읽어 1 이상만 받는다 (2026-12-23 실측)')
    ] = None
    rent_min: Annotated[
        int | None,
        Field(ge=0, description='월세 하한 (만원)')
    ] = None
    rent_max: Annotated[
        int | None,
        Field(ge=1, description='월세 상한 (만원). 1 이상만 받는다')
    ] = None
    price_min: Annotated[
        int | None,
        Field(ge=0, description='매매가 하한 (만원)')
    ] = None
    price_max: Annotated[
        int | None,
        Field(ge=1, description='매매가 상한 (만원). 1 이상만 받는다')
    ] = None
    rent_includes_manage_cost: Annotated[
        bool,
        Field(description='월세 범위를 월세 + 관리비로 볼지')
    ] = False
    area_min: Annotated[
        int | None,
        Field(ge=0, description='전용면적 하한 (㎡)')
    ] = None
    area_max: Annotated[
        int | None,
        Field(ge=1, description='전용면적 상한 (㎡). 1 이상만 받는다')
    ] = None
    floors: Annotated[
        list[str],
        Field(description='층 이름표 (피터팬 이름표 그대로)')
    ] = []
    rooms: Annotated[
        list[str],
        Field(description='방 구조(아파트는 방 수) 이름표')
    ] = []
    conditions: Annotated[
        list[str],
        Field(description='세부 조건 이름표')
    ] = []
    multilayer: Annotated[
        bool,
        Field(description='복층만 보기')
    ] = False
    household: Annotated[
        str | None,
        Field(description='세대수 이름표 (아파트)')
    ] = None
    building_age: Annotated[
        str | None,
        Field(description='사용승인 연차 이름표 (아파트)')
    ] = None
