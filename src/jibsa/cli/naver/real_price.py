"""네이버 `jibsa naver real-price` 명령: 평형별 실거래가."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
    check_choice,
    require_finite,
    split_csv,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.naver.common import SOURCE, app
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.common.constants import (
    PERIOD_MONTHS_BY_NAME,
)
from jibsa.providers.naver.service.real_price.constants import (
    DEFAULT_REAL_PRICE_LIMIT,
    MAX_REAL_PRICE_LIMIT,
)
from jibsa.providers.naver.service.real_price.real_price import get_real_prices

from typing import (
    Annotated,
)


@app.command('real-price')
def real_price_command(
    complex_id: Annotated[int, typer.Argument(min=1, help='단지 번호')],
    pyeong: Annotated[int, typer.Option('--pyeong-id', min=1, help='평형 번호 (평형 ID, 평수 아님; complex 결과의 pyeongs[].pyeong_id)')],
    trade: Annotated[str, typer.Option('--trade', help='매매, 전세, 월세')] = '매매',
    limit: Annotated[
        int | None,
        typer.Option(
            '--limit', min=1, max=MAX_REAL_PRICE_LIMIT,
            help=f'최대 거래 수 (기본 {DEFAULT_REAL_PRICE_LIMIT}, 최대 {MAX_REAL_PRICE_LIMIT}. 요청 1회: 네이버 웹 전체 목록처럼 100건을 받아 앞에서 자른다). --period 와 함께 쓸 수 없다',
        )
    ] = None,
    period: Annotated[
        str | None,
        typer.Option('--period', help=f"기간: {', '.join(PERIOD_MONTHS_BY_NAME)}. 주면 거래 수 대신 그 기간 안 거래를 모두 준다. --limit·--group 과 함께 쓸 수 없다")
    ] = None,
    group: Annotated[
        bool,
        typer.Option('--group', help='같은 평형 묶음(complex 결과의 pyeong_groups)의 실거래를 함께 준다. 거래마다 평형은 알 수 없다. --period·--radius 와 함께 쓸 수 없다')
    ] = False,
    around_km: Annotated[
        float | None,
        typer.Option(
            '--radius', min=0.1, max=1.0,
            help='빌라 단지의 주변 실거래 범위 (km, 단지 중심에서 사방으로). 빼면 네이버 웹 작은 지도 크기(서울에서 남북 약 188m·동서 약 365m, 남쪽일수록 조금 넓다). 아파트 단지에는 쓸 수 없다. --group 과 함께 쓸 수 없다',
        )
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """평형별 실거래가 (국토부 신고 기준, 최근 순). 빌라 단지는 웹 빌라 실거래 탭의 두 칸도 준다: 최근 5년 평당 실거래가(매매·전세)와 주변 실거래(범위 안 10건까지).

    요청은 1회(--group 이면 평형 묶음 조회 1회 더, 거래가 없으면 단지 종류 확인 1~2회 더)이고, 빌라 단지는 평당 실거래가 1회(월세는 없음)·단지 좌표 1회·주변 실거래 1회가 더 든다.

    예: jibsa naver real-price 12345 --pyeong-id 2 --trade 전세 --period 3년
    예: jibsa naver real-price 12345 --pyeong-id 2 --group --limit 20
    예: jibsa naver real-price 572549 --pyeong-id 4 --trade 전세 --radius 0.5
    """
    require_finite('--radius', around_km)
    trade_types = split_csv([trade], ('매매', '전세', '월세'), '--trade')
    if len(trade_types) != 1:
        raise typer.BadParameter('실거래가는 거래 유형을 하나만 받습니다 (매매, 전세, 월세 중 하나)', param_hint='--trade')
    if period is not None:
        period = check_choice(period, PERIOD_MONTHS_BY_NAME, '--period')
        if limit is not None:
            raise typer.BadParameter('--period 와 --limit 은 함께 쓸 수 없습니다. 기간이면 --period 만 주세요', param_hint='--limit')
        if group:
            raise typer.BadParameter('--group 과 --period 는 함께 쓸 수 없습니다. 묶음 실거래는 --limit 으로 거래 수를 정하세요', param_hint='--group')
    if group and around_km is not None:
        # 평형 묶음은 아파트 단지에만 있고 주변 실거래는 빌라 단지에만 있어, 어느 단지에도 함께 쓸 수 없다
        raise typer.BadParameter('--group 은 아파트 단지에만, --radius 는 빌라 단지에만 쓸 수 있어 함께 쓸 수 없습니다. 하나만 주세요', param_hint='--radius')
    with handle_errors(SOURCE), NaverClient() as client:
        result = get_real_prices(
            client, complex_id, pyeong, trade_type=trade_types[0], limit=limit or DEFAULT_REAL_PRICE_LIMIT, period=period, group=group,
            around_km=around_km,
        )
        emit(result, pretty)
