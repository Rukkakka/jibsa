"""다방 `jibsa dabang trending-complexes` 명령: 관심 급상승 단지."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app, one
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import COMPLEX_KINDS
from jibsa.providers.dabang.service.ranking.constants import (
    WATCH_PERIOD_BY_LABEL,
    WATCH_RANKING_MAX_LIMIT,
)
from jibsa.providers.dabang.service.ranking.trending import get_watch_rankings

from typing import Annotated


WATCH_UNITS: tuple[str, ...] = ('단지', '동')

@app.command('trending-complexes')
def trending_complexes_command(
    complex_type: Annotated[list[str] | None, typer.Option('--type', '-t', help='단지 유형: 아파트, 오피스텔. 기본 아파트')] = None,
    period: Annotated[
        list[str] | None, typer.Option('--period', help=f"기간: {', '.join(WATCH_PERIOD_BY_LABEL)}. 기본 방금전"),
    ] = None,
    unit: Annotated[list[str] | None, typer.Option('--unit', help='단지 또는 동. 기본 단지')] = None,
    limit: Annotated[int, typer.Option(min=1, max=WATCH_RANKING_MAX_LIMIT, help='최대 순위 수 (다방은 50곳까지 준다)')] = 20,
    pretty: PrettyOption = None,
) -> None:
    """전국에서 지금 다방 조회가 많은 단지·동 순위 (요청 1회). 지역으로 좁히지 못한다.

    예: jibsa dabang trending-complexes
        jibsa dabang trending-complexes -t 오피스텔 --period 지난주 --unit 동
    """
    chosen_type = one(complex_type, COMPLEX_KINDS, '--type', '아파트')
    chosen_period = one(period, tuple(WATCH_PERIOD_BY_LABEL), '--period', '방금전')
    chosen_unit = one(unit, WATCH_UNITS, '--unit', '단지')
    with handle_errors(SOURCE), DabangClient() as client:
        emit(
            get_watch_rankings(
                client, unit='동' if chosen_unit == '동' else '단지', complex_type=chosen_type, period=chosen_period, limit=limit,
            ),
            pretty,
        )
