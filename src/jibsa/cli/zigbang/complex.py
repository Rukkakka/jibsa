"""직방 `jibsa zigbang complex` 명령: 단지 정보."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE, app, require_complex_id
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.complex.info import get_complex

from typing import Annotated


ComplexIdArgument = Annotated[
    str,
    typer.Argument(help='단지 ID. search locations 결과의 complexes.items[].complex_id 나 search 결과의 complex_id (예: apt-68579, officetel-20227)'),
]


@app.command('complex')
def complex_command(
    complex_id: ComplexIdArgument,
    pretty: PrettyOption = None,
) -> None:
    """단지 정보와 지금 올라온 매물 수. 아파트는 거래 유형별 매물 수와 평형 목록(search listings --complex --pyeong-id 값), 평형별 면적·관리비·직방시세, 단지 직방시세·순위·함께 보면 좋은 단지·토지거래허가도 준다.

    예: jibsa zigbang complex apt-68579
    """
    require_complex_id(complex_id)
    with handle_errors(SOURCE), ZigbangClient() as client:
        result = get_complex(client, complex_id.strip())
        emit(result, pretty)
