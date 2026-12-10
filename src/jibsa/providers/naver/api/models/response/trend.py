"""응답 모델: 법정동 매물 수·호가·거래 추이 (trend)."""

from pydantic import Field

from jibsa.providers.naver.api.models.response.common import (
    NaverBaseResponseModel,
    NaverResponseModel,
)

from typing import Annotated


class NaverWeeklyPointModel(NaverBaseResponseModel):
    """동네 주간 추이의 한 주. 지표에 따라 averageCount·averagePyeongPrice·tradeCount 중 하나가 온다."""

    first_day_of_week: Annotated[
        str | None,
        Field(description='그 주 첫날 (YYYY-MM-DD)', alias='firstDayOfWeek')
    ] = None
    average_count: Annotated[
        int | float | None,
        Field(description='그 주 평균 매물 수. 평균이라 소수로 와도 받는다', alias='averageCount')
    ] = None
    average_pyeong_price: Annotated[
        float | None,
        Field(description='그 주 평균 평당 호가 (원). 평균이라 소수로 와도 받는다', alias='averagePyeongPrice')
    ] = None
    trade_count: Annotated[
        int | None,
        Field(description='그 주 실거래 건수', alias='tradeCount')
    ] = None


class NaverArticleCountWeeklyInfoModel(NaverBaseResponseModel):
    """동네 주간 매물 수."""

    period_average_count: Annotated[
        int | float | None,
        Field(description='기간 평균 매물 수. 평균이라 소수로 와도 받는다', alias='periodAverageCount')
    ] = None
    min_weekly_count: Annotated[
        int | float | None,
        Field(description='기간 중 가장 적은 주. 평균이라 소수로 와도 받는다', alias='minWeeklyCount')
    ] = None
    max_weekly_count: Annotated[
        int | float | None,
        Field(description='기간 중 가장 많은 주. 평균이라 소수로 와도 받는다', alias='maxWeeklyCount')
    ] = None
    latest_weekly_count: Annotated[
        int | float | None,
        Field(description='최근 주. 평균이라 소수로 와도 받는다', alias='latestWeeklyCount')
    ] = None
    count_change_rate: Annotated[
        float | None,
        Field(description='기간 첫 주 대비 최근 주 증감률 (%)', alias='countChangeRate')
    ] = None
    weekly_counts: Annotated[
        list[NaverWeeklyPointModel] | None,
        Field(description='주별 값. 주지 않으면 null (모름)', alias='weeklyCounts')
    ] = None


class NaverRealTradeCountWeeklyModel(NaverBaseResponseModel):
    """동네 주간 실거래 건수."""

    period_average_trade_count: Annotated[
        int | float | None,
        Field(description='기간 평균 주간 거래 건수. 평균이라 소수로 와도 받는다', alias='periodAverageTradeCount')
    ] = None
    latest_weekly_trade_count: Annotated[
        int | None,
        Field(description='최근 주 거래 건수', alias='latestWeeklyTradeCount')
    ] = None
    weekly_counts: Annotated[
        list[NaverWeeklyPointModel] | None,
        Field(description='주별 값. 주지 않으면 null (모름)', alias='weeklyCounts')
    ] = None


class NaverLegalDivisionArticleCountWeeklyInfoV1ResponseModel(NaverResponseModel[NaverArticleCountWeeklyInfoModel]):
    """`GET /front-api/v1/legalDivision/articleCountWeeklyInfo` 응답."""


class NaverLegalDivisionPyeongPriceWeeklyListV1ResponseModel(NaverResponseModel[list[NaverWeeklyPointModel]]):
    """`GET /front-api/v1/legalDivision/pyeongPriceWeeklyList` 응답."""


class NaverLegalDivisionRealTradeCountWeeklyListV1ResponseModel(NaverResponseModel[NaverRealTradeCountWeeklyModel]):
    """`GET /front-api/v1/legalDivision/realTradeCountWeeklyList` 응답."""
