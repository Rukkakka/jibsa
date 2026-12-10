"""응답 모델: 단지 요약·평형·관리비·시세·실거래 요약 (complex)."""

from pydantic import Field

from jibsa.providers.naver.api.models.response.common import (
    NaverBaseResponseModel,
    NaverComplexArticleStatsModel,
    NaverPriceRangeModel,
    NaverPropertyTaxModel,
    NaverResponseModel,
    NaverSchoolModel,
    NaverTotalRealEstateTaxModel,
)

from typing import Annotated


class NaverComplexMaintenanceFeeModel(NaverBaseResponseModel):
    """평형의 월 관리비 (원). 관리비 자료가 없는 단지는 빈 객체라 모두 None 이다."""

    year_month: Annotated[
        str | None,
        Field(description='가장 최근 달 (YYYY-MM)', alias='yearMonth')
    ] = None
    year_month_fee: Annotated[
        int | None,
        Field(description='가장 최근 달 관리비', alias='yearMonthFee')
    ] = None
    month_average_fee: Annotated[
        float | None,
        Field(description='월평균 관리비. 평균이라 소수로 와도 받는다', alias='monthAverageFee')
    ] = None
    summer_average_fee: Annotated[
        float | None,
        Field(description='여름 평균 관리비. 평균이라 소수로 와도 받는다', alias='summerAverageFee')
    ] = None
    winter_average_fee: Annotated[
        float | None,
        Field(description='겨울 평균 관리비 (난방비 때문에 높다). 평균이라 소수로 와도 받는다', alias='winterAverageFee')
    ] = None


class NaverMarketPriceModel(NaverBaseResponseModel):
    """한 시세 제공처의 최신 시세 (원). 함께 오는 중개사 이름·전화(realtors)는 쓰지 않는다."""

    cp: Annotated[
        str | None,
        Field(description='제공처 (kab 한국부동산원, kbstar KB부동산, neonet 부동산뱅크)')
    ] = None
    base_date: Annotated[
        str | None,
        Field(description='시세 기준일 (YYYY-MM-DD)', alias='baseDate')
    ] = None
    deal_price_range: Annotated[
        NaverPriceRangeModel | None,
        Field(description='매매 시세 범위', alias='dealPriceRange')
    ] = None
    deal_average_price: Annotated[
        float | None,
        Field(description='매매 시세 평균. 평균이라 소수로 와도 받는다', alias='dealAveragePrice')
    ] = None
    lease_average_price: Annotated[
        float | None,
        Field(description='전세 시세 평균. 평균이라 소수로 와도 받는다', alias='leaseAveragePrice')
    ] = None
    deposit_price_range: Annotated[
        NaverPriceRangeModel | None,
        Field(description='전세 시세 범위', alias='depositPriceRange')
    ] = None
    lease_per_deal_rate: Annotated[
        NaverPriceRangeModel | None,
        Field(description='전세가율 범위 (%)', alias='leasePerDealRate')
    ] = None


class NaverRealPriceSummaryTradeModel(NaverBaseResponseModel):
    """실거래 요약의 최저·최고 거래 한 건 (원)."""

    trade_date: Annotated[
        str | None,
        Field(description='계약일 (YYYY-MM-DD)', alias='tradeDate')
    ] = None
    floor: Annotated[
        int | None,
        Field(description='층')
    ] = None
    deal_price: Annotated[
        int | None,
        Field(description='매매가', alias='dealPrice')
    ] = None
    deposit: Annotated[
        int | None,
        Field(description='보증금')
    ] = None
    is_delete: Annotated[
        bool | None,
        Field(description='해제(취소)된 거래', alias='isDelete')
    ] = None
    trade_category: Annotated[
        str | None,
        Field(description='중개거래 / 직거래', alias='tradeCategory')
    ] = None


class NaverRealPriceSummaryModel(NaverBaseResponseModel):
    """기간 안 실거래 최저·최고·평균. 거래가 없으면 빈 객체라 모두 None 이다."""

    min_price: Annotated[
        NaverRealPriceSummaryTradeModel | None,
        Field(description='최저가 거래', alias='minPrice')
    ] = None
    max_price: Annotated[
        NaverRealPriceSummaryTradeModel | None,
        Field(description='최고가 거래', alias='maxPrice')
    ] = None
    avg_price: Annotated[
        float | None,
        Field(description='평균가 (매매는 매매가, 전세는 보증금). 평균이라 소수로 와도 받는다', alias='avgPrice')
    ] = None


class NaverReconstructionStepModel(NaverBaseResponseModel):
    """재건축 사업 단계 하나. 아직 거치지 않은 단계는 날짜가 없다."""

    step_type: Annotated[
        str | None,
        Field(description='단계 코드 (사이트 COMPLEX_RECONSTRUCTION_STEP: 01 기본계획수립 … 11 이전고지)', alias='stepType')
    ] = None
    implementation_date: Annotated[
        str | None,
        Field(description='그 단계에 이른 날 (YYYY-MM-DD)', alias='implementationDate')
    ] = None


class NaverComplexReconstructionModel(NaverBaseResponseModel):
    """재건축 단지의 사업 정보."""

    construction_company: Annotated[
        str | None,
        Field(description='시공사 (선정된 곳)', alias='constructionCompany')
    ] = None
    current_business_step: Annotated[
        NaverReconstructionStepModel | None,
        Field(description='현재 단계', alias='currentBusinessStep')
    ] = None
    business_steps: Annotated[
        list[NaverReconstructionStepModel] | None,
        Field(description='단계 전체 (01~11 순서, 지나지 않은 단계는 날짜 없음). 주지 않으면 null (모름)', alias='businessSteps')
    ] = None
    household_count: Annotated[
        int | None,
        Field(description='재건축 후 계획 세대수', alias='householdCount')
    ] = None
    building_area_to_land_ratio: Annotated[
        float | None,
        Field(
            description=(
                '재건축 계획 용적률 (%). 키 이름은 건폐율 같지만 웹 ComplexReconstruction.tsx(청크 b042d8aace_1okty1145x932)가 '
                "'예상 용적률' 로 그린다 (2026-11-24 리뷰 오탐: 건폐율이 아니다)"
            ),
            alias='buildingAreaToLandRatio',
        )
    ] = None


class NaverDeclaredValueModel(NaverBaseResponseModel):
    """공시가격 (원)."""

    base_date: Annotated[
        str | None,
        Field(description='기준일', alias='baseDate')
    ] = None
    min_price: Annotated[
        int | None,
        Field(description='최저 공시가격 (원)', alias='minPrice')
    ] = None
    max_price: Annotated[
        int | None,
        Field(description='최고 공시가격 (원)', alias='maxPrice')
    ] = None


class NaverHoldingTaxRangeModel(NaverBaseResponseModel):
    """보유세 한쪽 끝 (최소 또는 최대 공시가 기준)."""

    property_tax: Annotated[
        NaverPropertyTaxModel | None,
        Field(description='재산세', alias='propertyTax')
    ] = None
    total_real_estate_tax: Annotated[
        NaverTotalRealEstateTaxModel | None,
        Field(description='종합부동산세', alias='totalRealEstateTax')
    ] = None


class NaverHoldingTaxModel(NaverBaseResponseModel):
    """보유세 범위 (원, 1주택 기준 추정)."""

    min: Annotated[
        NaverHoldingTaxRangeModel | None,
        Field(description='최저 공시가 기준')
    ] = None
    max: Annotated[
        NaverHoldingTaxRangeModel | None,
        Field(description='최고 공시가 기준')
    ] = None


class NaverComplexArticleStatsV1ResponseModel(NaverResponseModel[NaverComplexArticleStatsModel]):
    """`GET /front-api/v1/complex/article/stats` 응답."""


class NaverComplexVillaArticleStatsV1ResponseModel(NaverResponseModel[NaverComplexArticleStatsModel]):
    """`GET /front-api/v1/complex/villa/article/stats` 응답. 아파트 단지 통계와 같은 키로 월세 호가(`rentMonthlyLease*`·`rentMonthly*`)도 오고 읽는다 (빌라 572549, 2026-12-09)."""


class NaverComplexMaintenanceFeeV1ResponseModel(NaverResponseModel[NaverComplexMaintenanceFeeModel]):
    """`GET /front-api/v1/complex/maintenanceFee` 응답."""


class NaverComplexMarketPriceRecentV1ResponseModel(NaverResponseModel[list[NaverMarketPriceModel]]):
    """`GET /front-api/v1/complex/marketPrice/recent` 응답."""


class NaverComplexPyeongRealPriceSummaryV1ResponseModel(NaverResponseModel[NaverRealPriceSummaryModel]):
    """`GET /front-api/v1/complex/pyeong/realPrice/summary` 응답."""


class NaverComplexDeclaredValuePyeongTypeV1ResponseModel(NaverResponseModel[NaverDeclaredValueModel]):
    """`GET /front-api/v1/complex/declaredValue/pyeongType` 응답."""


class NaverComplexHoldingTaxV1ResponseModel(NaverResponseModel[NaverHoldingTaxModel]):
    """`GET /front-api/v1/complex/holdingTax` 응답."""


class NaverEducationComplexSchoolV1ResponseModel(NaverResponseModel[list[NaverSchoolModel]]):
    """`GET /front-api/v1/education/complex/school` 응답."""


class NaverComplexReconstructionV1ResponseModel(NaverResponseModel[NaverComplexReconstructionModel]):
    """`GET /front-api/v1/complex/reconstruction` 응답."""


class NaverLegalDivisionPricePerPyeongModel(NaverBaseResponseModel):
    """지역(시·구·동)의 평당 호가 (원). 평형이 속한 지역을 큰 단위부터 서울시(SI)·송파구(GUN)·가락동(EUP) 순으로 준다."""

    price_per_pyeong: Annotated[
        float | None,
        Field(description='평당 호가 (원). 평균이라 소수로 와도 받는다', alias='pricePerPyeong')
    ] = None
    first_day_of_week: Annotated[
        str | None,
        Field(description='기준 주 첫날 (YYYY-MM-DD)', alias='firstDayOfWeek')
    ] = None
    legal_division_number: Annotated[
        str | None,
        Field(description='법정동 코드 (10자리)', alias='legalDivisionNumber')
    ] = None
    legal_division_name: Annotated[
        str | None,
        Field(description='지역 이름 (서울시, 송파구, 가락동)', alias='legalDivisionName')
    ] = None
    legal_division_level_type: Annotated[
        str | None,
        Field(description='단위. SI 시·도, GUN 시·군·구, EUP 읍·면·동', alias='legalDivisionLevelType')
    ] = None
    trade_type: Annotated[
        str | None,
        Field(description='거래 유형', alias='tradeType')
    ] = None


class NaverComplexPyeongPriceModel(NaverBaseResponseModel):
    """평형의 평당 호가. 월세(B2)나 없는 값은 `pricePerPyeong` 키가 없고 목록이 비어 온다."""

    price_per_pyeong: Annotated[
        float | None,
        Field(description='평당 호가 (원, 공급 평수 기준, 매물 호가 기준 주간값). 나눗셈 값이라 소수로 와도 받는다', alias='pricePerPyeong')
    ] = None
    legal_division_price_per_pyeong_list: Annotated[
        list[NaverLegalDivisionPricePerPyeongModel] | None,
        Field(description='시·구·동 평균 평당 호가 (서울시·송파구·가락동 순). 서버가 null 로 줄 수 있어 모름이다 (평당가는 그대로 내고 지역·기준일만 모름으로 낸다)', alias='legalDivisionPricePerPyeongList')
    ] = None


class NaverComplexPyeongPricePyeongTypeV1ResponseModel(NaverResponseModel[NaverComplexPyeongPriceModel]):
    """`GET /front-api/v1/complex/pyeongPrice/pyeongType` 응답."""
