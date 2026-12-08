"""다방 `jibsa dabang sale` 명령: 분양 상세."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SALE_ID_HELP, SOURCE, app, require_sale_id
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.sale.detail import get_sale

from typing import Annotated


@app.command('sale')
def sale_command(
    presale_id: Annotated[str, typer.Argument(help=SALE_ID_HELP)],
    pretty: PrettyOption = None,
) -> None:
    """분양 단지 하나: 상태·공급 유형·세대수·시공사/시행사, 일정(모집공고~입주), 평형별 분양가·세대수, 모집공고·청약홈 주소.

    상담 전화는 주지 않는다. 확인·문의는 url 의 원 사이트나 모집공고에서.

    예: jibsa dabang sale 6a7a774cf962bc11cafe5cd6d0f1
    """
    value = require_sale_id(presale_id)
    with handle_errors(SOURCE), DabangClient() as client:
        detail = get_sale(client, value)
        emit(detail, pretty)
