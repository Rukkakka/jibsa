"""당근 `jibsa daangn compare` 명령: 단지 둘 비교."""

import typer

from jibsa.cli.common.options import PrettyOption, require_finite
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app, complex_id_value
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.compare.complexes import compare_complexes
from jibsa.providers.daangn.service.compare.constants import COMPARE_MAX_COMPLEXES

from typing import Annotated


@app.command('compare')
def compare_command(
    complex_ids: Annotated[
        list[int],
        typer.Argument(
            parser=complex_id_value,
            help=f'단지 ID 여러 개 (최대 {COMPARE_MAX_COMPLEXES}개, search locations·search complexes·complex 결과)',
        )
    ],
    area: Annotated[
        float | None,
        typer.Option(min=1, help='비교할 전용면적 (㎡, 예: 84). 모든 단지를 이 면적과 가장 비슷한 평형으로 본다. 기본은 당근 웹처럼 첫 단지 대표 평형')
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """단지 여러 곳을 당근 웹 비교처럼 평형 하나씩 나란히: 세대수·준공·주차, 배정 학교, 역, 그 평형의 KB 시세·최근 실거래(매매·전세·월세),
    평균 호가, 월 관리비. 단지마다 요청 1회.

    예: jibsa daangn compare 10697092 10699673 10697091 --area 84
    """
    if len(set(complex_ids)) > COMPARE_MAX_COMPLEXES:
        raise typer.BadParameter(f'단지는 최대 {COMPARE_MAX_COMPLEXES}개까지 비교합니다', param_hint='complex_ids')
    require_finite('--area', area)
    with handle_errors(SOURCE), DaangnClient() as client:
        result = compare_complexes(client, complex_ids, area_m2=area)
        emit(result, pretty)
