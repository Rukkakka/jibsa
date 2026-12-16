"""다방 `jibsa dabang region-popular-listings` 명령: 동네 인기 매물."""

import typer

from jibsa.cli.common.options import FieldsOption, PrettyOption, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import POPULAR_BUILDING_BY_LABEL
from jibsa.providers.dabang.service.neighborhood.constants import (
    POPULAR_MAX_LIMIT,
    POPULAR_PRICE_BY_TRADE,
)
from jibsa.providers.dabang.service.neighborhood.popular import get_popular_listings
from jibsa.providers.dabang.service.region.region import resolve_dong

from typing import Annotated


@app.command('region-popular-listings')
def popular_listings_command(
    region: Annotated[str, typer.Argument(help="법정동 이름 (예: 역삼동, '강남구 신사동')")],
    building_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"매물 유형: {', '.join(POPULAR_BUILDING_BY_LABEL)}. 반복하거나 쉼표로 구분. 기본 전체"),
    ] = None,
    trade: Annotated[
        list[str] | None,
        typer.Option('--trade', help=f"거래 유형: {', '.join(POPULAR_PRICE_BY_TRADE)}. 반복하거나 쉼표로 구분. 기본 전체"),
    ] = None,
    limit: Annotated[int, typer.Option(min=1, max=POPULAR_MAX_LIMIT, help='받을 매물 수 (다방은 50건씩 준다)')] = 20,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """동 안 인기 매물 순위. 다방 선호도(조회수·찜수·문의수를 합친 점수) 높은 순이다 (rank 1 이 가장 높다).

    예: jibsa dabang region-popular-listings 역삼동 -t 빌라,오피스텔 --trade 월세 --limit 10
    """
    building_types = split_csv(building_type, tuple(POPULAR_BUILDING_BY_LABEL), '--type')
    trade_types = split_csv(trade, tuple(POPULAR_PRICE_BY_TRADE), '--trade')
    with handle_errors(SOURCE), DabangClient() as client:
        result = get_popular_listings(
            client, resolve_dong(client, region, subject='인기 매물', elsewhere='jibsa dabang search listings room <역>'),
            building_types=building_types, trade_types=trade_types, limit=limit,
        )
        emit(result, pretty, fields=fields)
