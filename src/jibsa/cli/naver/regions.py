"""네이버 `jibsa naver regions` 명령: 바로 아래 지역 목록."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.naver.common import SOURCE, app
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.region.regions import list_regions

from typing import (
    Annotated,
)


@app.command('regions')
def regions_command(
    region: Annotated[
        str | None,
        typer.Argument(help='시·도 (서울, 경기도, 충북) 또는 시·군·구 (강남구, 성남시, 부산시 중구). 생략하면 시·도 전체')
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """지역의 바로 아래 지역 목록과 법정동 코드: 시·도 → 시·군·구, 시·군·구 → 읍·면·동 (요청 1~5회: 같은 이름이 첫 쪽을 채우면 다음 쪽 최대 2회 더).

    동네를 하나씩 찾아볼 때 동 이름 목록을 얻는 데 쓴다. 결과의 name 을 search listings·region-trend 등에 넣는다.

    예: jibsa naver regions 강남구
    """
    with handle_errors(SOURCE), NaverClient() as client:
        result = list_regions(client, region)
        emit(result, pretty)
