"""다방 `jibsa dabang price-trend` 명령: 단지 시세 추이."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, PrimaryPyeongOption, app, require_complex_id
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.real_price.trend import get_price_trend

from typing import Annotated


@app.command('price-trend')
def price_trend_command(
    complex_id: Annotated[str, typer.Argument(help='단지 ID')],
    pyeong: PrimaryPyeongOption = None,
    pretty: PrettyOption = None,
) -> None:
    """평형 하나의 36달 시세 흐름: 달마다 매매·전세 평균 실거래가와 거래 수, 전세가율, 1년·3년 최고·최저 (요청 1회).

    예: jibsa dabang price-trend 58291f830ff9bd73a07ca123c632 --pyeong-id 817
    """
    value = require_complex_id(complex_id)
    with handle_errors(SOURCE), DabangClient() as client:
        result = get_price_trend(client, value, space_seq=pyeong)
        emit(result, pretty)
