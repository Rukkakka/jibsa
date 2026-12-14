"""당근 `jibsa daangn price-trend` 명령: 단지 시세 추이."""

import typer

from jibsa.cli.common.options import PrettyOption, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app, complex_id_value
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.real_price.constants import (
    PRICE_CHART_TRADE_BY_TRADE_TYPE,
    PRICE_TREND_PERIODS,
)
from jibsa.providers.daangn.service.real_price.trend import get_price_trend

from typing import Annotated


@app.command('price-trend')
def price_trend_command(
    complex_id: Annotated[
        int,
        typer.Argument(
            parser=complex_id_value,
            help='단지 ID (complexes·school·search locations <단지 이름> 결과, 아파트·오피스텔 listing 의 complex_id)',
        )
    ],
    pyeong: Annotated[
        int | None,
        typer.Option('--pyeong', min=1, help='공급 평형 묶음 (complex 결과의 pyeongs[].pyeong, 예: 32). 공급 평 묶음이 있는 아파트형 단지만. 기본 대표 평형')
    ] = None,
    area: Annotated[
        int | None,
        typer.Option('--area-group', min=1, help='공급 평 묶음이 없는 단지(아파트형이 아닌 단지 등)의 전용면적 묶음 (complex 결과의 pyeongs[].area_group, 예: 84). 공급 평 묶음이 있는 아파트형은 당근 웹처럼 --pyeong 으로만 고른다. 기본 대표 평형')
    ] = None,
    trade: Annotated[
        str,
        typer.Option('--trade', help=f"{', '.join(PRICE_CHART_TRADE_BY_TRADE_TYPE)} 중 하나 (월세 시세 그래프는 없다)")
    ] = '매매',
    period: Annotated[
        str,
        typer.Option('--period', help=f"{', '.join(PRICE_TREND_PERIODS)} 중 하나 (당근 웹 시세 그래프 탭). 보여 줄 기간이자 변화율을 보는 기간")
    ] = '1년',
    pretty: PrettyOption = None,
) -> None:
    """단지 시세 추이: 당근 웹 단지 화면 시세 그래프의 월별 평균 실거래가(국토부 신고 기준)와 기간 변화율. 평형 하나로 본다. 요청 2회.

    예: jibsa daangn price-trend 10667600 --pyeong 33 --trade 매매 --period 3년
    """
    trade_types = split_csv([trade], tuple(PRICE_CHART_TRADE_BY_TRADE_TYPE), '--trade')
    if len(trade_types) != 1:
        raise typer.BadParameter('시세 추이는 매매, 전세 중 하나만 받습니다', param_hint='--trade')
    periods = split_csv([period], tuple(PRICE_TREND_PERIODS), '--period')
    if len(periods) != 1:
        raise typer.BadParameter(f"기간은 하나만 받습니다 ({', '.join(PRICE_TREND_PERIODS)} 중 하나)", param_hint='--period')
    if area is not None and pyeong is not None:
        raise typer.BadParameter('--area-group(전용면적 묶음)과 --pyeong(공급 평형) 중 하나만 주세요', param_hint='--area-group / --pyeong')
    with handle_errors(SOURCE), DaangnClient() as client:
        result = get_price_trend(
            client, complex_id, trade_type=trade_types[0], pyeong=pyeong, area_group=area, period=periods[0],
        )
        emit(result, pretty)
