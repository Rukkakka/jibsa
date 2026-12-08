"""다방 `jibsa dabang trade-ranking` 명령: 거래 랭킹."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app, one
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import COMPLEX_KINDS
from jibsa.providers.dabang.service.ranking.constants import (
    TRADE_PERIOD_BY_LABEL,
    WATCH_RANKING_MAX_LIMIT,
)
from jibsa.providers.dabang.service.ranking.trade import get_trade_rankings

from typing import Annotated


TRADE_RANKING_TRADES: tuple[str, ...] = ('매매', '전세')

@app.command('trade-ranking')
def trade_rankings_command(
    complex_type: Annotated[list[str] | None, typer.Option('--type', '-t', help='단지 유형: 아파트, 오피스텔. 기본 아파트')] = None,
    trade: Annotated[list[str] | None, typer.Option('--trade', help='매매 또는 전세. 기본 매매')] = None,
    period: Annotated[
        list[str] | None, typer.Option('--period', help=f"기간: {', '.join(TRADE_PERIOD_BY_LABEL)}. 기본 이번주"),
    ] = None,
    limit: Annotated[int, typer.Option(min=1, max=WATCH_RANKING_MAX_LIMIT, help='최대 순위 수')] = 20,
    pretty: PrettyOption = None,
) -> None:
    """전국에서 기간 안 실거래(국토교통부 신고)가 많은 단지 순위 (요청 1회).

    예: jibsa dabang trade-ranking
        jibsa dabang trade-ranking --trade 전세 --period 이번달
    """
    chosen_type = one(complex_type, COMPLEX_KINDS, '--type', '아파트')
    chosen_trade = one(trade, TRADE_RANKING_TRADES, '--trade', '매매')
    chosen_period = one(period, tuple(TRADE_PERIOD_BY_LABEL), '--period', '이번주')
    with handle_errors(SOURCE), DabangClient() as client:
        result = get_trade_rankings(client, complex_type=chosen_type, trade=chosen_trade, period=chosen_period, limit=limit)
        emit(result, pretty)
