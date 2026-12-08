"""당근 `jibsa daangn preschools` 명령: 단지 주변 어린이집·유치원."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app, complex_id_value
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.school.preschool import list_preschools

from typing import Annotated


@app.command('preschools')
def preschools_command(
    complex_id: Annotated[
        int,
        typer.Argument(
            parser=complex_id_value,
            help='단지 ID (search complexes·search locations <단지 이름> 결과, 아파트·오피스텔 listing 의 complex_id)',
        )
    ],
    pretty: PrettyOption = None,
) -> None:
    """단지 근처 어린이집·유치원 (당근 단지 화면 학군의 유치원 탭과 같은 목록·순서). 요청 1회.

    지역·역 이름이나 반경으로는 찾지 않는다. 어린이집·유치원 구분과 운영 정보는 preschool 로 본다.

    예: jibsa daangn preschools 10697092
    """
    with handle_errors(SOURCE), DaangnClient() as client:
        result = list_preschools(client, complex_id)
        emit(result, pretty)
