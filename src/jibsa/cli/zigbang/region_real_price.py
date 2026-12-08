"""직방 `jibsa zigbang region-real-price` 명령: 동·구 최근 실거래."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE, RegionArgument, app, sort_help
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.common.constants import MAX_LIST_LIMIT
from jibsa.providers.zigbang.service.local.constants import (
    DEFAULT_TRADE_LIMIT,
    LOCAL_TRADES,
    SORT_SPEC_BY_TRADE,
    TRADE_PERIODS,
)
from jibsa.providers.zigbang.service.local.trades import get_region_trades

from typing import Annotated


@app.command('region-real-price')
def region_trades_command(
    region: RegionArgument,
    trade: Annotated[str, typer.Option('--trade', help=f"{', '.join(LOCAL_TRADES)} 중 하나")] = '매매',
    period: Annotated[str, typer.Option('--period', help=f"등록 기간: {', '.join(TRADE_PERIODS)} (7일 = 웹 최근 일주일)")] = '오늘',
    sort: Annotated[
        str | None,
        typer.Option('--sort', help=f'정렬 (거래마다 다르고 첫 정렬이 기본, 빈칸 없이도 받는다). {sort_help(SORT_SPEC_BY_TRADE)}')
    ] = None,
    limit: Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help=f'받을 실거래 수 (최대 {MAX_LIST_LIMIT}건)')] = DEFAULT_TRADE_LIMIT,
    pretty: PrettyOption = None,
) -> None:
    """동·구의 최근 실거래 (직방 웹 지역 화면 '실거래', 등록일 기준 목록이라 계약일 순이 아니다).

    직방 웹은 10건씩 넘겨 보지만 여기서는 --limit 건을 한 번에 받는다 (요청은 지역 검색과 실거래 2회). 정렬마다 웹이 보여 주는 비교가 다르지만
    같은 응답의 비교(직전 거래·직방시세·공시가격·분양가·전세가 대비)를 모두 준다. 직방은 매일 낮 12시에 그날 실거래를 반영해 그 전에는
    오늘이 비고 updated_today 가 false 다. 오늘 등록된 거래가 없으면 --period 로 기간을 넓힌다.
    구 단위 조회는 줄마다 dong 이 있다.

    예: jibsa zigbang region-real-price 송파구 --period 7일 --limit 10
        jibsa zigbang region-real-price 가락동 --trade 전세 --sort 가격높은순 --period 30일
    """
    chosen_trade = check_choice(trade, LOCAL_TRADES, '--trade')
    chosen_period = check_choice(period, TRADE_PERIODS, '--period')
    # 정렬 이름은 거래마다 달라 서비스가 지역 검색 전에 검사한다
    with handle_errors(SOURCE), ZigbangClient() as client:
        result = get_region_trades(client, region, trade=chosen_trade, period=chosen_period, sort=sort, limit=limit)
        emit(result, pretty)
