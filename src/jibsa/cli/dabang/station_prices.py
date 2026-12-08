"""다방 `jibsa dabang station-prices` 명령: 역 주변 시세."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.nearby.station import get_station_prices
from jibsa.providers.dabang.service.region.region import resolve_places

from typing import Annotated


@app.command('station-prices')
def station_prices_command(
    station: Annotated[str, typer.Argument(help='지하철역 이름 (예: 강남역)')],
    pretty: PrettyOption = None,
) -> None:
    """역 둘레 평균 매물가: 빌라·오피스텔·아파트 × 원룸·투룸별 평균 전세금과 월세 보증금·월세 (요청 2회).

    다방 화면의 '평균 매물가' 로, 실거래가가 아니라 지금 다방 역 반경 안에 올라온 매물 가격의 평균이다. 쓰리룸 이상은 없다.

    예: jibsa dabang station-prices 강남역
    """
    with handle_errors(SOURCE), DabangClient() as client:
        emit(get_station_prices(client, resolve_places(client, station, only='station')), pretty)
