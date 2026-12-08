"""당근 `jibsa daangn trending-complexes` 명령: 인기 단지."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.complex.trending import (
    list_trending_complexes,
    trending_region_of,
)
from jibsa.providers.daangn.service.region.area import resolve_area

from typing import Annotated


@app.command('trending-complexes')
def trending_complexes_command(
    region: Annotated[
        str | None,
        typer.Argument(help="시·도 또는 구 이름 (예: 서울, 강남구, '성남시 분당구'). 빼거나 '전국' 이면 전국. 동은 받지 않는다")
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """당근 웹의 인기 급상승 단지: 어제 대비 오늘 조회가 급상승한 단지 (50곳까지). 전국은 요청 1회, 지역은 2회.

    예: jibsa daangn trending-complexes 서울
    """
    with handle_errors(SOURCE), DaangnClient() as client:
        name = ' '.join((region or '').split())
        # 웹은 전국·시·도 탭과 시·군·구 페이지로만 부른다. 동을 주면 trending_region_of 가 그 구를 권한다 (#215)
        area = None if name in ('', '전국') else resolve_area(client, name, levels=frozenset({'구', '시도'}))
        result = list_trending_complexes(client, trending_region_of(area))
        emit(result, pretty)
