"""당근 `jibsa daangn complex` 명령: 단지 정보."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app, complex_id_value
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.complex.detail import get_complex

from typing import Annotated


@app.command('complex')
def complex_command(
    complex_id: Annotated[
        int,
        typer.Argument(
            parser=complex_id_value, help='단지 ID (search locations <단지 이름> 의 complexes, 아파트·오피스텔 listing 의 complex_id)'
        )
    ],
    pretty: PrettyOption = None,
) -> None:
    """단지 정보·평형·가까운 역·학교·현재 매물 수. 거주 후기는 수만 주고 내용은 url 의 원 사이트에서."""
    with handle_errors(SOURCE), DaangnClient() as client:
        result = get_complex(client, complex_id)
        emit(result, pretty)
