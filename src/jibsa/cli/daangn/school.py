"""당근 `jibsa daangn school` 명령: 학교 상세."""

import typer

from jibsa.cli.common.options import PrettyOption, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import (
    COMPLEX_LIST_MAX_LIMIT,
    COMPLEX_TYPE_FILTER_BY_LABEL,
)
from jibsa.providers.daangn.service.school.school import get_school

from typing import Annotated


@app.command('school')
def school_command(
    school: Annotated[
        str,
        typer.Argument(help="학교 이름 (예: '역삼초등학교'. 일부만 줘도 된다) 또는 학교 코드 (예: B100000749). 여러 곳이면 후보의 school_code 로 다시 부른다")
    ],
    complex_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"{', '.join(COMPLEX_TYPE_FILTER_BY_LABEL)}. 반복하거나 쉼표로 구분. 아파트는 주상복합 포함. 기본 전체")
    ] = None,
    household_min: Annotated[int | None, typer.Option(min=0, help='세대수 하한 (소규모 빌라형 단지를 뺄 때)')] = None,
    limit: Annotated[int, typer.Option(min=1, max=COMPLEX_LIST_MAX_LIMIT, help='최대 단지 수')] = 120,
    pretty: PrettyOption = None,
) -> None:
    """학교 정보와 그 학교에 배정되는 단지 (초등학교만, 당근 웹과 같은 순서). 요청 보통 2~3회 (학교 찾기 1~2회 + 학교 1회. 이름이 같은 학교
    하나에 다음 쪽이 있으면 검색어마다 최대 2회 더), 학교 코드면 1회.

    예: jibsa daangn school 역삼초등학교 -t 아파트 --household-min 100
    """
    with handle_errors(SOURCE), DaangnClient() as client:
        result = get_school(
            client,
            school,
            complex_types=split_csv(complex_type, tuple(COMPLEX_TYPE_FILTER_BY_LABEL), '--type'),
            household_min=household_min,
            limit=limit,
        )
        emit(result, pretty)
