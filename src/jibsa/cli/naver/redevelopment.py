"""네이버 `jibsa naver redevelopment` 명령: 재개발 구역 상세."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
    split_csv,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.naver.common import SOURCE, TRADE_TYPES, app, redevelopment_number
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.redevelopment.detail import get_redevelopment

from typing import (
    Annotated,
)


@app.command('redevelopment')
def redevelopment_detail_command(
    area: Annotated[
        str,
        typer.Argument(metavar='redevelopment', help='재개발 구역 번호(search redevelopments 결과의 redevelopment_id) 또는 이름 (예: 성수전략정비구역제3지구). 같은 이름이 여러 구역이면 후보의 구역 번호를 준다')
    ],
    trade: Annotated[
        list[str] | None,
        typer.Option('--trade', help='거래 유형: 매매, 전세, 월세, 단기임대. 주면 매물 수·호가 범위를 그 거래만으로 센다. 반복하거나 쉼표로 구분')
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """재개발 구역 하나: 계획 세대수·시공사·용적률·건폐율·사업 단계와 거래 유형별 매물 수·호가 범위 (요청 2회).

    매물 목록은 search listings --redevelopment 로 본다. 이름으로 찾으면 구역 검색 요청 1회가 는다.

    예: jibsa naver redevelopment 10017678 --trade 매매
    예: jibsa naver redevelopment 성수전략정비구역제3지구
    """
    trade_types = split_csv(trade, TRADE_TYPES, '--trade')
    with handle_errors(SOURCE), NaverClient() as client:
        area_number, notes = redevelopment_number(client, area, 'redevelopment')
        detail = get_redevelopment(client, area_number, trade_types=trade_types)
        if trade_types:
            notes.append(f"listing_counts·호가 범위는 {', '.join(trade_types)} 매물만 센 값입니다")
        emit(detail, pretty, notes=notes)
