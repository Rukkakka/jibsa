"""당근 `jibsa daangn preschool` 명령: 어린이집·유치원 상세."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.school.preschool import get_preschool

from typing import Annotated


@app.command('preschool')
def preschool_command(
    preschool_id: Annotated[int, typer.Argument(min=1, help='시설 번호 (preschools 결과의 preschool_id)')],
    pretty: PrettyOption = None,
) -> None:
    """어린이집·유치원 하나의 운영 시간·설립 유형·정원·학급·교사 수. 정원은 지금 다니는 원아 수가 아니다. 전화번호는 주지 않는다. 요청 1회.

    예: jibsa daangn preschool 33710
    """
    with handle_errors(SOURCE), DaangnClient() as client:
        emit(get_preschool(client, preschool_id), pretty)
