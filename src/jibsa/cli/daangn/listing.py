"""당근 `jibsa daangn listing` 명령: 매물 상세."""

import typer

from jibsa.cli.common.options import PrettyOption, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import TRADE_TYPES
from jibsa.providers.daangn.service.listing.listing import get_listing

from typing import Annotated


@app.command('listing')
def item_command(
    listing_id: Annotated[int, typer.Argument(min=1, help='당근 매물 ID (search listings 결과의 id)')],
    trade: Annotated[
        str | None,
        typer.Option(
            '--trade',
            help='보여 줄 거래 조건: 매매, 전세, 월세, 단기임대, 연세. search listings 결과의 trade_type 을 넘기면 목록과 같은 가격이 나온다. 기본은 대표 조건이고, 매물에 없는 조건이면 대표 조건을 보여 주고 notes 로 알린다',
        )
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """매물 상세 (옵션·관리비·입주일·주차). 사진·상세 설명·문의는 url 의 원 사이트에서."""
    trade_type = split_csv([trade], TRADE_TYPES, '--trade') if trade is not None else []
    if len(trade_type) > 1:
        raise typer.BadParameter(f"거래 조건은 하나만 받습니다 ({', '.join(TRADE_TYPES)} 중 하나)", param_hint='--trade')
    with handle_errors(SOURCE), DaangnClient() as client:
        detail = get_listing(client, listing_id, trade_type[0] if trade_type else None)
        emit(detail, pretty)
