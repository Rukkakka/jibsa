"""직방 `jibsa zigbang listing` 명령: 매물 상세."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE, app
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.listing import get_any_listing

from typing import Annotated


@app.command('listing')
def listing_command(
    listing_id: Annotated[
        str,
        typer.Argument(help="직방 매물 ID. 검색 결과의 id 그대로 (search 는 숫자, store 는 'store-123', stay 는 'stay-123', 아파트 제휴 매물은 'coalition-123')")
    ],
    check_in: Annotated[
        str | None,
        typer.Option(help='단기임대(stay-…)만: 입주일 (YYYY-MM-DD). --check-out 과 함께 주면 그 기간에 예약할 수 있는지(available)를 붙인다')
    ] = None,
    check_out: Annotated[str | None, typer.Option(help='단기임대(stay-…)만: 마지막으로 머무는 날 (YYYY-MM-DD). 직방은 이 날까지 이용일로 센다 (1주 = 11-02~11-08). --check-in 과 함께')] = None,
    pretty: PrettyOption = None,
) -> None:
    """매물 상세 (옵션·관리비·입주일·주차). 사진·상세 설명·문의는 url 의 원 사이트에서.

    단기임대는 --check-in/--check-out 을 주면 그 기간에 예약할 수 있는지(available)도 준다 (직방 웹 달력이 막는 날짜 기준).

    예: jibsa zigbang listing stay-3783 --check-in 2026-11-02 --check-out 2026-11-29
    """
    # ID 형식과 단기임대 날짜는 서비스(`get_any_listing`)가 요청 전에 검사해 INVALID_ARGUMENT 로 낸다 (클라이언트는 첫 요청 때
    # 브라우저를 띄우므로 with 안에서 검사해도 비용이 없다)
    if (check_in is None) != (check_out is None):
        raise typer.BadParameter('--check-in 과 --check-out 은 함께 주세요', param_hint='--check-in')
    with handle_errors(SOURCE), ZigbangClient() as client:
        result = get_any_listing(client, listing_id, check_in=check_in, check_out=check_out)
        emit(result, pretty)
