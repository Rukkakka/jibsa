"""직방 `jibsa zigbang region-info` 명령: 동·구 지역 정보."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE, RegionArgument, app
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.local.constants import PRICE_RANGES
from jibsa.providers.zigbang.service.local.info import get_region_info

from typing import Annotated


@app.command('region-info')
def region_info_command(
    region: RegionArgument,
    price_range: Annotated[
        str,
        typer.Option('--pyeong-range', help=f"평당가 추이 그래프의 평형대: {', '.join(PRICE_RANGES)}. 평형대별 시세(by_pyeong_range)는 늘 모든 평형대다")
    ] = '전체',
    pretty: PrettyOption = None,
) -> None:
    """동·구의 지역 정보 (직방 웹 지역정보 화면): 단지·세대 수, 평형대별 직방시세, 월별 거래량, 평당가 추이, 구는 인구·세대도.

    직방시세(estimated_ranges·by_pyeong_range)는 직방이 실거래를 분석한 추정값이고 실거래가가 아니다. 평당가 추이(price_trend)는 웹 그래프처럼 평당가 높은
    단지 최대 3개와 그 지역 줄이고 --pyeong-range 로 평형대를 고른다. 요청은 지역 검색과 지역 정보에 거래량·평당가 추이를 더해 동 4회, 구는
    인구·세대까지 6회다. 거래량·평당가 추이·인구·세대는 덤 조회라 하나가 실패하면 그 값만 null 이고 [실패] 로 알린다.

    예: jibsa zigbang region-info 송파구
        jibsa zigbang region-info 가락동 --pyeong-range 30평대
    """
    chosen_range = check_choice(price_range, PRICE_RANGES, '--pyeong-range')
    with handle_errors(SOURCE), ZigbangClient() as client:
        result = get_region_info(client, region, price_range=chosen_range)
        emit(result, pretty)
