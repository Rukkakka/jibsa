"""네이버 `jibsa naver market-price` 명령: 평형의 기관별 시세 추이."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
    check_choice,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.naver.common import SOURCE, app, lookup_complex_number
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.common.constants import (
    PERIOD_MONTHS_BY_NAME,
)
from jibsa.providers.naver.service.market_price.market_price import (
    get_market_price_history,
)

from typing import (
    Annotated,
)


@app.command('market-price')
def market_price_command(
    complex_: Annotated[
        str,
        typer.Argument(metavar='complex', help='단지 번호 또는 단지 이름 (예: 개포자이)')
    ],
    pyeong: Annotated[int, typer.Option('--pyeong-id', min=1, help='평형 번호 (평형 ID, 평수 아님; complex 결과의 pyeongs[].pyeong_id)')],
    period: Annotated[
        str,
        typer.Option('--period', help=f"기간: {', '.join(PERIOD_MONTHS_BY_NAME)}")
    ] = '1년',
    pretty: PrettyOption = None,
) -> None:
    """평형의 기관별 시세 추이 (한국부동산원·KB부동산·부동산뱅크, 주별 매매·전세 시세와 전세가율, 만원). 요청 1회.

    시세는 기관 추정값이다. 실제 거래는 real-price 로 본다.

    예: jibsa naver market-price 개포자이 --pyeong-id 1 --period 3년
    """
    period = check_choice(period, PERIOD_MONTHS_BY_NAME, '--period')
    with handle_errors(SOURCE), NaverClient() as client:
        complex_number, villa, notes = lookup_complex_number(client, complex_, 'complex')
        emit(get_market_price_history(client, complex_number, pyeong, period=period, villa=villa), pretty, notes=notes)
