"""당근 `jibsa daangn nearby-complexes` 명령: 주변 단지."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app, complex_id_value
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.compare.constants import NEARBY_COMPLEXES_MAX
from jibsa.providers.daangn.service.compare.nearby import list_nearby_complexes

from typing import Annotated


@app.command('nearby-complexes')
def nearby_complexes_command(
    complex_id: Annotated[int, typer.Argument(parser=complex_id_value, help='기준 단지 ID')],
    limit: Annotated[int, typer.Option(min=1, max=NEARBY_COMPLEXES_MAX, help='최대 단지 수')] = 50,
    pretty: PrettyOption = None,
) -> None:
    """기준 단지와 같은 동의 다른 단지 (세대수·거래 유형별 현재 매물 수, 세대수 많은 순). 요청 3회 (당근이 시·도를 비워 주면 지역 검색이 더 든다).

    예: jibsa daangn nearby-complexes 10697092 --limit 20
    """
    with handle_errors(SOURCE), DaangnClient() as client:
        result = list_nearby_complexes(client, complex_id, limit=limit)
        emit(result, pretty)
