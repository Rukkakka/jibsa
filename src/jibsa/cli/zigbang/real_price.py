"""직방 `jibsa zigbang real-price` 명령: 아파트 단지 실거래가."""

import typer

from jibsa.cli.common.options import PrettyOption, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE, app, require_complex_id
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.real_price.constants import (
    REAL_PRICE_MAX_LIMIT,
    REAL_PRICE_TRADE_TYPES,
)
from jibsa.providers.zigbang.service.real_price.real_price import get_real_prices

from typing import Annotated


@app.command('real-price')
def real_price_command(
    complex_id: Annotated[
        str,
        typer.Argument(help='아파트 단지 ID (search locations 결과의 complexes.items[].complex_id, search listings apt·listing의 complex_id, 예: apt-68579)'),
    ],
    trade: Annotated[str, typer.Option('--trade', help='매매, 전세, 월세, 전체 중 하나. 전체는 매매와 전월세를 계약일 최신 순으로 한 목록에 주고, 거래마다 trade_type 이 붙는다')] = '매매',
    pyeong: Annotated[
        int | None,
        typer.Option('--pyeong-id', min=1, help='평형 ID (complex 결과의 pyeongs[].pyeong_id, 아파트 매물의 pyeong_id 와 같은 번호). 기본 전체 평형')
    ] = None,
    # 기본 120건(약 4~5천 토큰)이지만 낮추지 않는다. 에이전트는 대개 가이드의 '처음에는 작게' 를 따라 --limit 을 직접 준다
    # (2026-10-23 에이전트 검증: 당근 실거래를 부른 sonnet 2명 모두 --limit 8 을 줬다. 직방 실거래는 부르지 않았다)
    limit: Annotated[int, typer.Option(min=1, max=REAL_PRICE_MAX_LIMIT, help='최대 거래 수')] = 120,
    pretty: PrettyOption = None,
) -> None:
    """아파트 단지 실거래가 (국토부 신고 기준, 최근 계약 순, 매매·전세·월세 또는 전체). cancelled: true 는 해제된 거래.

    예: jibsa zigbang real-price apt-68579 --trade 매매
        jibsa zigbang real-price apt-68579 --trade 전세 --pyeong-id 400085 --limit 10
        jibsa zigbang real-price apt-68579 --trade 전체 --limit 10
    """
    require_complex_id(complex_id)
    trade_types = split_csv([trade], REAL_PRICE_TRADE_TYPES, '--trade')
    if len(trade_types) != 1:
        raise typer.BadParameter('실거래가는 거래 유형을 하나만 받습니다 (매매, 전세, 월세, 전체 중 하나)', param_hint='--trade')
    with handle_errors(SOURCE), ZigbangClient() as client:
        result = get_real_prices(client, complex_id.strip(), trade_type=trade_types[0], pyeong_id=pyeong, limit=limit)
        emit(result, pretty)
