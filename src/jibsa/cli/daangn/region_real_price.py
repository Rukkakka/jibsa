"""당근 `jibsa daangn region-real-price` 명령: 동·구 최근 실거래."""

import typer

from jibsa.cli.common.options import PrettyOption, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import REGION_ARGUMENT_HELP, SOURCE, app, complex_name_hint
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import REAL_PRICE_TRADE_TYPES
from jibsa.providers.daangn.service.real_price.constants import REAL_PRICE_MAX_LIMIT
from jibsa.providers.daangn.service.real_price.region import get_region_real_prices

from typing import Annotated


@app.command('region-real-price')
def region_real_price_command(
    region: Annotated[str, typer.Argument(help=REGION_ARGUMENT_HELP)],
    trade: Annotated[str, typer.Option('--trade', help='매매, 전세, 월세 중 하나')] = '매매',
    new_high: Annotated[
        bool, typer.Option('--new-high', help='이전 최고가를 넘은 신고가 매매만 (가격 높은 순). 당근 웹처럼 가장 최근 공개일 것만')
    ] = False,
    previous_days: Annotated[
        bool, typer.Option('--previous-days', help='--new-high 와 함께: 이전 공개일의 신고가까지 (당근 웹은 최근 공개일만)')
    ] = False,
    limit: Annotated[int, typer.Option(min=1, max=REAL_PRICE_MAX_LIMIT, help='최대 거래 수')] = 120,
    pretty: PrettyOption = None,
) -> None:
    """동·구의 최근 실거래 또는 신고가 (국토부 신고 기준). 아파트 외에 빌라·오피스텔 거래도 섞인다.

    정렬은 당근 웹 실거래 화면처럼 매매는 가격 순(최근 공개일부터, 같은 날 안에서 가격 높은 순), 전세·월세는 최신 순이다.
    """
    trade_types = split_csv([trade], REAL_PRICE_TRADE_TYPES, '--trade')
    if len(trade_types) != 1:
        raise typer.BadParameter('실거래가는 거래 유형을 하나만 받습니다 (매매, 전세, 월세 중 하나)', param_hint='--trade')
    if new_high and trade_types[0] != '매매':
        raise typer.BadParameter('신고가는 매매만 있습니다', param_hint='--new-high / --trade')
    if previous_days and not new_high:
        raise typer.BadParameter('--previous-days 는 --new-high 와 함께 씁니다 (일반 실거래는 늘 이전 공개일까지 준다)', param_hint='--previous-days')
    with handle_errors(SOURCE), DaangnClient() as client, complex_name_hint(client, region):
        result = get_region_real_prices(
            client,
            region,
            trade_type=trade_types[0],
            new_high=new_high,
            previous_days=previous_days,
            limit=limit,
        )
        emit(result, pretty)
