"""`search.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from jibsa.core.result import Page
from jibsa.core.schema import RequestModel
from jibsa.providers.daangn.service.common.models import (
    DaangnRegion,
    DaangnRegionComplex,
)
from jibsa.providers.daangn.service.complex.constants import (
    COMPLEX_TRADE_BY_TRADE_TYPE,
    DEFAULT_COMPLEX_TRADE_TYPE,
)
from jibsa.providers.daangn.service.region.models.area import DaangnRealsaleRegion

from typing import (
    Annotated,
    Self,
)


class DaangnRegionComplexesResult(Page[DaangnRegionComplex]):
    """동·구의 단지 목록.

    `total`: 당근은 전체 수를 주지 않는다. 끝까지 받았고(더 없음·멈춤 없음·첫 쪽 페이지 정보 있음) 빈 항목을 빼지 않았으면 받은 서로 다른 단지 수(ID 없어 뺀 단지 포함), 아니면 `null`.
    `items`: 정렬 순 단지.
    `notes`: 지역을 고른 방법, 정렬·후기 안내. CLI 가 결과 위에 붙인다
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    region: Annotated[
        DaangnRealsaleRegion,
        Field(description='조회한 지역')
    ]
    trade_type: Annotated[
        str,
        Field(description='대표 평형 가격(representative_price)과 가격 조건의 거래 유형')
    ]
    sort: Annotated[
        str,
        Field(description='정렬 (세대수, 가격높은순, 가격낮은순, 입주최신순, 입주오래된순)')
    ]


class DaangnComplexConditions(RequestModel):
    """지역 단지 목록 조건 (search complexes). 웹 지도 단지 탭 필터와 같고 당근 서버에서 건다.

    가격 조건은 지금 매물 가격이 아니라 단지의 과거 실거래 가격으로 거른다 (`list_region_complexes`).
    """

    complex_types: Annotated[
        list[str],
        Field(description='단지 유형 (COMPLEX_TYPE_FILTER_BY_LABEL). 비면 전체 (도시형 생활주택도 섞인다)')
    ] = []
    trade_type: Annotated[
        str | None,
        Field(description='가격 조건과 단지마다 붙는 대표 평형 가격의 거래 유형 (매매·전세·월세). 없으면 매매로 보여 주고, 필터로는 가격 조건이 있을 때만 보낸다 (거래 유형 없이 쓸 수 있는 가격 조건은 매매가뿐이라 그때는 기본 매매)')
    ] = None
    deposit_min: Annotated[
        int | None,
        Field(description='보증금·전세금 하한 (만원, 과거 실거래 기준)')
    ] = None
    deposit_max: Annotated[
        int | None,
        Field(description='보증금·전세금 상한 (만원, 과거 실거래 기준)')
    ] = None
    rent_min: Annotated[
        int | None,
        Field(description='월세 하한 (만원, 과거 실거래 기준)')
    ] = None
    rent_max: Annotated[
        int | None,
        Field(description='월세 상한 (만원, 과거 실거래 기준)')
    ] = None
    price_min: Annotated[
        int | None,
        Field(description='매매가 하한 (만원, 과거 실거래 기준)')
    ] = None
    price_max: Annotated[
        int | None,
        Field(description='매매가 상한 (만원, 과거 실거래 기준)')
    ] = None
    area_min: Annotated[
        float | None,
        Field(description='면적 하한 (㎡). 단지 조건과 대표 평형을 고르는 데 함께 건다')
    ] = None
    area_max: Annotated[
        float | None,
        Field(description='면적 상한 (㎡). 단지 조건과 대표 평형을 고르는 데 함께 건다')
    ] = None
    building_approval: Annotated[
        str | None,
        Field(description='사용승인일 (BUILDING_APPROVAL_FILTER_BY_LABEL)')
    ] = None
    household_min: Annotated[
        int | None,
        Field(description='세대수 하한')
    ] = None
    household_max: Annotated[
        int | None,
        Field(description='세대수 상한')
    ] = None
    parking_min: Annotated[
        float | None,
        Field(description='세대당 주차 대수 하한')
    ] = None

    @field_validator('trade_type')
    @classmethod
    def trade_type_known(cls, value: str | None) -> str | None:
        if value is not None and value not in COMPLEX_TRADE_BY_TRADE_TYPE:
            raise ValueError('거래 유형은 매매, 전세, 월세 중 하나입니다')
        return value

    @model_validator(mode='after')
    def price_conditions_match_trade_type(self) -> Self:
        # 당근은 거래 유형에 없는 가격 조건을 무시해 조건이 걸린 줄 알게 되므로 막는다
        trade_type = self.trade_type or DEFAULT_COMPLEX_TRADE_TYPE
        if trade_type != '매매' and (self.price_min is not None or self.price_max is not None):
            raise ValueError('매매가 조건은 거래 유형이 매매일 때만 씁니다')
        if trade_type == '매매' and (self.deposit_min is not None or self.deposit_max is not None):
            raise ValueError('보증금 조건은 거래 유형이 전세 또는 월세일 때만 씁니다')
        if trade_type != '월세' and (self.rent_min is not None or self.rent_max is not None):
            raise ValueError('월세 조건은 거래 유형이 월세일 때만 씁니다')
        return self


class DaangnBoundsComplexesResult(Page[DaangnRegionComplex]):
    """지도 화면 범위의 단지 목록 (웹 지도 단지 탭의 '이 영역 단지').

    `total`: 당근은 전체 수를 주지 않는다. 끝까지 받았고(더 없음·멈춤 없음·첫 쪽 페이지 정보 있음) 빈 항목을 빼지 않았으면 받은 서로 다른 단지 수(ID 없어 뺀 단지 포함), 아니면 `null`.
    `items`: 정렬 순 단지.
    `notes`: 범위·정렬·후기 안내. CLI 가 결과 위에 붙인다
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    region: Annotated[
        DaangnRegion | None,
        Field(description='화면 가운데가 속한 동. 모르면 null')
    ] = None
    zoom: Annotated[
        int,
        Field(description='웹 지도 줌. 범위는 데스크톱 지도 화면(1440×900 창에서 목록 패널을 뺀 영역) 기준이다')
    ]
    width_km: Annotated[
        float,
        Field(description='화면 범위의 가로 (km)')
    ]
    height_km: Annotated[
        float,
        Field(description='화면 범위의 세로 (km)')
    ]
    trade_type: Annotated[
        str,
        Field(description='대표 평형 가격(representative_price)과 가격 조건의 거래 유형')
    ]
    sort: Annotated[
        str,
        Field(description='정렬 (세대수, 가격높은순, 가격낮은순, 입주최신순, 입주오래된순)')
    ]
