"""다방 `jibsa dabang nearby-complexes` 명령: 평형대 평당가와 주변 단지 비교."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, PrimaryPyeongOption, app, require_complex_id
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.real_price.nearby import get_nearby_complexes

from typing import Annotated


@app.command('nearby-complexes')
def nearby_complexes_command(
    complex_id: Annotated[str, typer.Argument(help='단지 ID')],
    pyeong: PrimaryPyeongOption = None,
    pretty: PrettyOption = None,
) -> None:
    """평형대 평당가 비교 (다방 단지 화면 평당가 칸의 기본 탭 'N평대 비교', 요청 1회. --pyeong-id 가 없으면 +1).

    그 평형이 든 평형대(예: 30평대)의 이 단지·동·구 매매·전세 평당가와, 반경 1km 주변 단지의 매매·전세 평당가·세대수·연차·거리를
    다방 순서 그대로 준다. 단지 전체 평형의 비교('전체 평형 비교' 탭)는 complex 결과의 area_prices 다.

    예: jibsa dabang nearby-complexes 58291f830ff9bd73a07ca123c632
        jibsa dabang nearby-complexes 58291f830ff9bd73a07ca123c632 --pyeong-id 818
    """
    value = require_complex_id(complex_id)
    with handle_errors(SOURCE), DabangClient() as client:
        result = get_nearby_complexes(client, value, space_seq=pyeong)
        emit(result, pretty)
