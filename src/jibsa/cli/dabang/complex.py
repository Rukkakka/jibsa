"""다방 `jibsa dabang complex` 명령: 단지 정보."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app, require_complex_id
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.complex.detail import get_complex

from typing import Annotated


@app.command('complex')
def complex_command(
    complex_id: Annotated[str, typer.Argument(help='단지 ID (search locations·search complexes 결과의 complex_id)')],
    pretty: PrettyOption = None,
) -> None:
    """단지 정보: 세대수·동 수·주차·층·용적률·건폐율·시공사·사용승인일·최근 거래 수·꼬리표, 평형(pyeongs[].pyeong_id), 평당가 비교,
    최근 실거래, 대출 비율 50% 제한 지역 여부, 학교·어린이집·유치원 (요청 3회).

    예: jibsa dabang complex 58291f830ff9bd73a07ca123c632
    """
    value = require_complex_id(complex_id)
    with handle_errors(SOURCE), DabangClient() as client:
        result = get_complex(client, value)
        emit(result, pretty)
