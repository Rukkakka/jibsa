"""다방 `jibsa dabang school` 명령: 학교 상세."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.school.constants import (
    EDUCATION_LEVELS,
    SCHOOL_CODE_PATTERN,
)
from jibsa.providers.dabang.service.school.detail import get_school

from typing import Annotated


@app.command('school')
def school_command(
    school_code: Annotated[
        str,
        typer.Argument(help=(
            '학교·유치원·어린이집 코드 (complex 결과 schools[].school_code·nurseries[].school_code·kindergartens[].school_code, search schools '
            '결과의 school_code. 예: S010000704)'
        )),
    ],
    level: Annotated[
        str,
        typer.Option('--level', help=(
            f"{', '.join(EDUCATION_LEVELS)} (complex 결과 schools[].level, nurseries 는 어린이집, kindergartens 는 유치원, "
            'search schools 결과의 level). 코드와 맞아야 한다'
        )),
    ],
    pretty: PrettyOption = None,
) -> None:
    """학교·유치원·어린이집 하나의 공시 (요청 1회).

    학교(학교알리미): 학급당·교원당 학생 수(시·도·시·군·구 평균과 비교), 중학교 고교 유형별 진학률, 고등학교 대학 진학률.
    유치원(유치원알리미)·어린이집(어린이집정보공개포털): 설립 유형·운영 시간·통학버스·원아 구성·교사 급수별 수·교사 1명당 아동 수·
    제공 서비스, 유치원은 홈페이지와 통학 차량 수도. 유치원 원비는 주지 않는다 (결과 url 의 공시 페이지에서 본다).
    전화·좌표는 주지 않는다 (학교는 홈페이지도).

    예: jibsa dabang school S010000704 --level 중학교
        jibsa dabang school 11650000153 --level 어린이집
    """
    value = school_code.strip()
    if SCHOOL_CODE_PATTERN.fullmatch(value) is None:
        raise typer.BadParameter(f"코드는 영문·숫자·'-' 입니다: '{school_code}'", param_hint='school_code')
    chosen_level = check_choice(level, EDUCATION_LEVELS, '--level')
    with handle_errors(SOURCE), DabangClient() as client:
        emit(get_school(client, value, chosen_level), pretty)
