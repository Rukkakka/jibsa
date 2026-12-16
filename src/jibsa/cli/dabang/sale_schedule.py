"""다방 `jibsa dabang sale-schedule` 명령: 분양 일정."""

from datetime import date, datetime

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app
from jibsa.core.dates import KST
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.sale.constants import SALE_SCHEDULE_MAX_LIMIT
from jibsa.providers.dabang.service.sale.schedule import get_sale_schedule

from typing import Annotated


@app.command('sale-schedule')
def sale_schedule_command(
    from_date: Annotated[
        str | None, typer.Option('--start-date', help='시작 날 (YYYY-MM-DD). 기본 오늘 (한국 날짜)'),
    ] = None,
    days: Annotated[int, typer.Option(min=1, max=7, help='며칠 (1~7, 다방은 7일까지)')] = 7,
    region: Annotated[
        str | None,
        typer.Option(
            '--region',
            help='시·도 (예: 서울, 경기, 충청북도). 상세를 받아(--details 와 같다) 주소의 시·도로 jibsa 가 거른다. 일정이 있는 날마다 요청 1회 더',
        ),
    ] = None,
    details: Annotated[
        bool,
        typer.Option(
            '--details',
            help='줄마다 분양 단지의 주소·건물 유형·공급 유형·세대수·가격을 붙인다 (다방 청약 일정에서 날짜를 누르면 나오는 표). 내보낼 줄이 든 날마다 요청 1회 더',
        ),
    ] = False,
    limit: Annotated[int, typer.Option(min=1, max=SALE_SCHEDULE_MAX_LIMIT, help='최대 일정 수')] = 50,
    pretty: PrettyOption = None,
) -> None:
    """날짜별 전국 청약 일정 (청약 접수·특별공급·당첨자발표 등, 요청 1회. --details·--region 이면 날마다 1회 더).

    예: jibsa dabang sale-schedule --region 서울
        jibsa dabang sale-schedule --start-date 2026-11-02 --days 3 --details
    """
    try:
        start = date.fromisoformat(from_date) if from_date is not None else datetime.now(KST).date()
    except ValueError:
        raise typer.BadParameter(f"YYYY-MM-DD 꼴로 주세요: '{from_date}'", param_hint='--start-date') from None
    with handle_errors(SOURCE), DabangClient() as client:
        result = get_sale_schedule(client, start=start, days=days, region=region, details=details, limit=limit)
        emit(result, pretty)
