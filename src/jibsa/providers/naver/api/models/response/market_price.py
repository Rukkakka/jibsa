"""응답 모델: 단지·평형별 기관 시세 추이 (market-price)."""

from pydantic import Field, field_validator

from jibsa.providers.naver.api.models.response.common import (
    NaverBaseResponseModel,
    NaverPriceRangeModel,
    NaverResponseModel,
)

from typing import Annotated


class NaverMarketPriceHistoryModel(NaverBaseResponseModel):
    """한 시세 제공처의 기간 안 주별 시세 (원). 키는 시세 기준일 (YYYY-MM-DD)."""

    cp: Annotated[
        str | None,
        Field(description='제공처 (kab 한국부동산원, kbstar KB부동산, neonet 부동산뱅크)')
    ] = None
    deal_prices: Annotated[
        dict[str, int | float | None] | None,
        Field(description='기준일별 매매 시세 평균. null 은 기간 값을 주지 않은 것(모름)이라 빈 dict(시세 없음)와 가른다', alias='dealPrices')
    ] = {}
    deposit_prices: Annotated[
        dict[str, int | float | None] | None,
        Field(description='기준일별 전세 시세 평균. null 은 기간 값을 주지 않은 것(모름)이라 빈 dict(시세 없음)와 가른다', alias='depositPrices')
    ] = {}
    deal_price_ranges: Annotated[
        dict[str, NaverPriceRangeModel | None],
        Field(description='기준일별 매매 시세 범위', alias='dealPriceRanges')
    ] = {}
    deposit_price_ranges: Annotated[
        dict[str, NaverPriceRangeModel | None],
        Field(description='기준일별 전세 시세 범위', alias='depositPriceRanges')
    ] = {}
    lease_per_deal_rates: Annotated[
        dict[str, NaverPriceRangeModel | None],
        Field(description='기준일별 전세가율 범위 (%)', alias='leasePerDealRates')
    ] = {}

    # null 은 키 없음과 같다: 그 기간 값을 주지 않은 것이라 주마다 그 거래가 null (`drop_null_lists` 는 목록만 다룬다).
    # 날짜를 정하는 평균 칸(dealPrices·depositPrices)은 null 을 그대로 둔다. 빈 dict 로 바꾸면 날짜를 모르는 기관이 시세 없는 기관과 같아진다
    @field_validator('deal_price_ranges', 'deposit_price_ranges', 'lease_per_deal_rates', mode='before')
    @classmethod
    def _null_as_empty(cls, value: object) -> object:
        return {} if value is None else value


class NaverComplexMarketPriceListV1ResponseModel(NaverResponseModel[list[NaverMarketPriceHistoryModel]]):
    """`GET /front-api/v1/complex/marketPrice/list` 응답."""
