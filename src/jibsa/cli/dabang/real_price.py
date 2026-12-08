"""다방 `jibsa dabang real-price` 명령: 실거래가."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, PrimaryPyeongOption, app, require_complex_id
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.listing.constants import LISTING_ID_PATTERN
from jibsa.providers.dabang.service.real_price.constants import (
    REAL_PRICE_MAX_LIMIT,
    REAL_PRICE_PERIOD_YEARS,
    SEARCH_TYPE_BY_TRADE,
    RealPriceTrade,
)
from jibsa.providers.dabang.service.real_price.trades import (
    get_listing_real_prices,
    get_real_prices,
)

from typing import Annotated


REAL_PRICE_TRADES: tuple[RealPriceTrade, ...] = tuple(SEARCH_TYPE_BY_TRADE)

@app.command('real-price')
def real_price_command(
    complex_id: Annotated[str | None, typer.Argument(help='단지 ID. 단지 없는 매물은 빼고 --listing')] = None,
    listing: Annotated[
        str | None,
        typer.Option(
            '--listing',
            help='단지 없는 매물(빌라·주택·원룸)의 매물 ID. 다방 매물 화면처럼 이 집(같은 지번) 또는 같은 동의 같은 건물 유형 실거래를 준다',
        ),
    ] = None,
    pyeong: PrimaryPyeongOption = None,
    trade: Annotated[
        str | None,
        typer.Option('--trade', help=(
            f"{' 또는 '.join(REAL_PRICE_TRADES)} (전세·월세를 함께 준다). 기본: 단지는 매매, --listing 은 다방 매물 화면처럼 매물의 거래 유형 "
            '(매매 매물은 매매, 월세·전세 매물은 전월세)'
        )),
    ] = None,
    period: Annotated[
        str, typer.Option('--period', help=f"기간: {', '.join(REAL_PRICE_PERIOD_YEARS)} (다방 웹 단지 실거래 탭, 이번 달까지). 기본 3년"),
    ] = '3년',
    limit: Annotated[int, typer.Option(min=1, max=REAL_PRICE_MAX_LIMIT, help='최대 거래 수')] = 30,
    pretty: PrettyOption = None,
) -> None:
    """실거래가 (국토부 신고 기준, 최근 계약 순). cancelled: true 는 해제된 거래.

    예: jibsa dabang real-price 58291f830ff9bd73a07ca123c632 --trade 매매
        jibsa dabang real-price 58291f830ff9bd73a07ca123c632 --pyeong-id 817 --trade 전월세 --period 1년
        jibsa dabang real-price --listing 6abb32f72f9f803f9c6f3830
    """
    if (complex_id is None) == (listing is None):
        raise typer.BadParameter('단지 ID 와 --listing 중 하나만 주세요', param_hint='complex_id')
    given_trade = check_choice(trade, REAL_PRICE_TRADES, '--trade') if trade is not None else None
    years = REAL_PRICE_PERIOD_YEARS[check_choice(period, REAL_PRICE_PERIOD_YEARS, '--period')]
    if listing is not None:
        if pyeong is not None:
            raise typer.BadParameter('--pyeong-id 는 단지 실거래에만 씁니다', param_hint='--pyeong-id')
        listing_id = listing.strip()
        if LISTING_ID_PATTERN.fullmatch(listing_id) is None:
            raise typer.BadParameter(f"다방 매물 ID(24자리)가 아닙니다: '{listing}'", param_hint='--listing')
        with handle_errors(SOURCE), DabangClient() as client:
            result = get_listing_real_prices(client, listing_id, trade=given_trade, years=years, limit=limit)
            emit(result, pretty)
        return
    value = require_complex_id(complex_id or '')
    with handle_errors(SOURCE), DabangClient() as client:
        result = get_real_prices(client, value, space_seq=pyeong, trade=given_trade or '매매', years=years, limit=limit)
        emit(result, pretty)
