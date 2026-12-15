"""`trade.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from jibsa.core.result import OptionalPage

from typing import (
    Annotated,
)


class DabangTradeRanking(BaseModel):
    """거래 순위 한 칸."""

    model_config = ConfigDict(
        extra='forbid',
    )

    rank: Annotated[
        int | None,
        Field(description='순위 (1 이 가장 높다). 다방이 주지 않으면 null')
    ]
    complex_id: Annotated[
        str | None,
        Field(description='단지 ID')
    ] = None
    name: Annotated[
        str | None,
        Field(description='단지 이름')
    ] = None
    trade_count: Annotated[
        int | None,
        Field(description='기간 안 거래 수 (국토교통부 신고)')
    ] = None
    occupancy_years: Annotated[
        int | None,
        Field(description='입주 N년차 (사용승인한 해를 1년차로 센다)')
    ] = None
    household_count: Annotated[
        int | None,
        Field(description='세대수')
    ] = None
    address: Annotated[
        str | None,
        Field(description='동까지의 주소')
    ] = None


class DabangTradeRankings(OptionalPage[DabangTradeRanking]):
    """전국 거래 순위.

    `total` 은 다방이 준 순위 수다 (다방은 50곳까지 준다). 응답 순위에 빈 항목이 섞여 뺐으면 셀 수 없어 null 이다.
    `has_more` 는 `--limit` 을 넘는 순위가 있는지다.

    `notes`: 순위를 못 받았다는 `[실패]`(`items`·`has_more`·`total` 도 null), 빈 항목을 뺐다는 `[제외]`, `--limit` 에서 멈췄다는 `[일부]`,
    순위가 비었을 때 기간이 막 시작돼 다방이 아직 세지 않았을 수 있다는 `[참고]`
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    complex_type: Annotated[
        str,
        Field(description='아파트 / 오피스텔')
    ]
    trade_type: Annotated[
        str,
        Field(description='매매 / 전세')
    ]
    period: Annotated[
        str,
        Field(description='기간')
    ]
    base_period: Annotated[
        str | None,
        Field(description="다방이 센 기간 ('26.10.19 ~ 26.10.25')")
    ] = None
