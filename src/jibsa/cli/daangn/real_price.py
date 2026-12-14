"""당근 `jibsa daangn real-price` 명령: 단지 실거래가."""

import re

import typer

from jibsa.cli.common.options import PrettyOption, check_choice, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app, complex_id_value
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import REAL_PRICE_TRADE_TYPES
from jibsa.providers.daangn.service.real_price.complex import (
    get_listing_real_prices,
    get_real_prices,
)
from jibsa.providers.daangn.service.real_price.constants import (
    REAL_PRICE_MAX_LIMIT,
    REAL_PRICE_PERIOD_YEARS,
)
from jibsa.providers.daangn.service.real_price.models.complex import (
    DaangnRealPriceBaseResult,
)

from typing import Annotated


# real-price --month 의 계약 연월 (YYYY-MM). 서버에는 YYYYMM 으로 보낸다
MONTH_PATTERN: re.Pattern[str] = re.compile(r'\d{4}-(0[1-9]|1[0-2])')


@app.command('real-price')
def real_price_command(
    complex_id: Annotated[
        int | None,
        typer.Argument(
            parser=complex_id_value,
            help='단지 ID (search locations <단지 이름> 의 complexes, 아파트·오피스텔 listing 의 complex_id). --listing 을 주면 생략',
        )
    ] = None,
    item: Annotated[
        int | None,
        typer.Option('--listing', min=1, help='매물 ID. 단지 대신 그 매물이 있는 건물의 비슷한 면적 실거래를 본다')
    ] = None,
    trade: Annotated[str, typer.Option('--trade', help='매매, 전세, 월세 중 하나')] = '매매',
    area: Annotated[
        int | None,
        typer.Option('--area-group', min=1, help='공급 평 묶음이 없는 단지(아파트형이 아닌 단지 등)의 전용면적 묶음 (complex 결과의 pyeongs[].area_group, 예: 84). 단지로 볼 때만. 공급 평 묶음이 있는 아파트형은 당근 웹처럼 --pyeong 으로만 고른다. 기본 전체 평형')
    ] = None,
    pyeong: Annotated[
        int | None,
        typer.Option(
            '--pyeong', min=1,
            help='공급 평형 묶음 (complex 결과의 pyeongs[].pyeong, 예: 32). 공급 평 묶음이 있는 아파트형 단지만, 당근 웹 평형 탭과 같다. 기본 전체 평형',
        )
    ] = None,
    # 기본 120건(약 4~5천 토큰)이지만 낮추지 않는다. 에이전트는 대개 가이드의 '처음에는 작게' 를 따라 --limit 을 직접 준다
    # (2026-10-23 에이전트 검증: 이 명령을 부른 sonnet 2명 모두 --limit 8 을 줬다. 기본값으로 부른 건 검증에서 뺀 haiku 뿐이다)
    limit: Annotated[int, typer.Option(min=1, max=REAL_PRICE_MAX_LIMIT, help='최대 거래 수')] = 120,
    period: Annotated[
        str | None,
        typer.Option(
            '--period',
            help=f"기간: {', '.join(REAL_PRICE_PERIOD_YEARS)} (오늘 기준 그 안 계약만, 당근 웹 시세 그래프 탭과 같은 이름). "
            '당근은 기간을 받지 않아 최근 계약부터 넘기다 그 앞 거래가 나오면 멈춘다. 기본 전체',
        ),
    ] = None,
    month: Annotated[
        str | None,
        typer.Option(
            '--month',
            help='한 달의 계약만 (YYYY-MM, 예: 2026-08. 당근 웹 시세 그래프에서 달을 누른 목록). 단지로 볼 때만, --period 와 함께 쓰지 않는다',
        ),
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """단지 또는 매물 건물의 실거래가 (국토부 신고 기준, 최근 계약 순). cancelled: true 는 해제된 거래.

    예: jibsa daangn real-price 10667600 --pyeong 32 --period 3년 --limit 1200
    예: jibsa daangn real-price 10667600 --pyeong 32 --month 2026-08
    """
    if (complex_id is None) == (item is None):
        raise typer.BadParameter('단지 ID 와 --listing 중 하나만 주세요', param_hint='complex_id / --listing')
    if item is not None and (area is not None or pyeong is not None):
        raise typer.BadParameter('--area-group·--pyeong 은 단지 ID 로 볼 때만 씁니다 (매물은 비슷한 면적 거래가 온다)', param_hint='--area-group / --pyeong')
    if month is not None:
        if item is not None:
            # 웹 매물 실거래 쿼리(useTransactionArticlePagination_Query)에는 계약 연월 변수가 없다 (2026-11-12 번들 대조)
            raise typer.BadParameter('--month 는 단지 ID 로 볼 때만 씁니다 (당근 매물 건물 실거래는 달을 받지 않는다)', param_hint='--month')
        if period is not None:
            raise typer.BadParameter('--month(한 달)와 --period(기간)는 함께 쓸 수 없습니다. 하나만 주세요', param_hint='--month / --period')
        if not MONTH_PATTERN.fullmatch(month):
            raise typer.BadParameter(f"계약 연월은 YYYY-MM 으로 주세요 (예: 2026-08): '{month}'", param_hint='--month')
    if area is not None and pyeong is not None:
        raise typer.BadParameter('--area-group(전용면적 묶음)과 --pyeong(공급 평형) 중 하나만 주세요', param_hint='--area-group / --pyeong')
    years = REAL_PRICE_PERIOD_YEARS[check_choice(period, REAL_PRICE_PERIOD_YEARS, '--period')] if period is not None else None
    trade_types = split_csv([trade], REAL_PRICE_TRADE_TYPES, '--trade')
    if len(trade_types) != 1:
        raise typer.BadParameter('실거래가는 거래 유형을 하나만 받습니다 (매매, 전세, 월세 중 하나)', param_hint='--trade')
    with handle_errors(SOURCE), DaangnClient() as client:
        result: DaangnRealPriceBaseResult
        if item is not None:
            result = get_listing_real_prices(client, item, trade_type=trade_types[0], limit=limit, years=years)
        else:
            # 위에서 단지 ID 와 --listing 중 정확히 하나만 받았다
            assert complex_id is not None
            result = get_real_prices(
                client, complex_id, trade_type=trade_types[0], area_group=area, pyeong=pyeong, limit=limit, years=years,
                month=month,
            )
        emit(result, pretty)
