"""다방 `jibsa dabang search schools` 명령: 동 안 학교 목록."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, RegionInfoLimitOption
from jibsa.cli.dabang.search.common import search_app
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import REGION_INFO_DEFAULT_LIMIT
from jibsa.providers.dabang.service.region.region import resolve_dong
from jibsa.providers.dabang.service.school.constants import EDUCATION_LEVELS
from jibsa.providers.dabang.service.school.search import (
    establishment_labels,
    search_schools,
)

from typing import Annotated


@search_app.command('schools')
def schools_command(
    region: Annotated[str, typer.Argument(help="법정동 이름 (예: 역삼동, '강남구 신사동')")],
    level: Annotated[
        str,
        typer.Option('--level', help=f"{', '.join(EDUCATION_LEVELS)} 중 하나 (다방 동네정보 학군 목록의 탭)"),
    ],
    establishment: Annotated[
        str | None,
        typer.Option('--establishment', help=(
            '설립 구분 (다방 탭 이름 그대로). 초·중·고등학교·유치원: 국공립·사립, 어린이집: 공공·민간·가정·직장·협동. 기본 전체'
        )),
    ] = None,
    limit: RegionInfoLimitOption = REGION_INFO_DEFAULT_LIMIT,
    pretty: PrettyOption = None,
) -> None:
    """동 안 학교·유치원·어린이집 목록 (다방 동네정보 '학군' 상세 목록과 같은 목록·순서·전체 수).

    줄마다 코드·이름·설립 구분·주소, 중·고등학교는 특목고·자사고 진학률도. 결과의 school_code 와 level 을
    jibsa dabang school <school_code> --level <level> 에 그대로 넘긴다.

    예: jibsa dabang search schools 역삼동 --level 초등학교
        jibsa dabang search schools 역삼동 --level 어린이집 --establishment 공공
    """
    chosen_level = check_choice(level, EDUCATION_LEVELS, '--level')
    # 빈 값은 주지 않은 것과 같이 전체다
    given_establishment = (establishment or '').strip()
    chosen_establishment = check_choice(
        given_establishment, establishment_labels(chosen_level), '--establishment',
        context=f'--level {chosen_level} 의 설립 구분',
    ) if given_establishment else None
    with handle_errors(SOURCE), DabangClient() as client:
        result = search_schools(
            client, resolve_dong(client, region, subject='동 안 학교', elsewhere=None), chosen_level,
            establishment=chosen_establishment, limit=limit,
        )
        emit(result, pretty)
