"""당근 `jibsa daangn good-neighborhoods` 명령: 좋은 동네 정보."""

import typer

from jibsa.cli.common.options import PrettyOption, csv_parts, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.neighborhood.constants import LIFESTYLE_INDICATORS
from jibsa.providers.daangn.service.neighborhood.neighborhood import (
    recommend_neighborhoods,
)

from typing import Annotated


@app.command('good-neighborhoods')
def good_neighborhoods_command(
    lifestyle: Annotated[
        str,
        typer.Option('--lifestyle', help=f"{', '.join(LIFESTYLE_INDICATORS)} 중 하나 (당근 웹 좋은 동네 추천의 카드)")
    ],
    region: Annotated[
        list[str] | None,
        typer.Option('--region', help="시·도(예: 서울) 또는 시·군·구(예: 강남구, '서울 중구'). 시·도는 '서울시'·'충북' 같은 줄임말도 되고, 전남광주통합특별시(전남)는 광주·전남을 함께 찾고, 옛 이름(광주·광주광역시·전라남도)은 그 한 곳만 찾는다. 구가 있는 시는 '분당구'·'성남시 분당구' 로 한 구를, '수원시' 로 그 시의 구 모두를 찾는다. 반복하거나 쉼표로 구분. 기본 서울 (당근 웹 첫 화면, 전국은 없다)")
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """라이프스타일에 맞는 살기 좋은 동 5곳 (당근 웹 좋은 동네 추천, 통계 지표 기준). 요청 2회.

    후기 요약 글은 주지 않는다. 동은 행정동이라, 매물은 법정동 이름으로 search listings 에서 찾는다.

    예: jibsa daangn good-neighborhoods --lifestyle 직장인자취 --region 서울
    """
    # 반복은 공통 층 `repeated_option` 이 막고, 여기서는 쉼표로 둘 이상 준 것만 막는다
    lifestyles = split_csv([lifestyle] if lifestyle is not None else None, tuple(LIFESTYLE_INDICATORS), '--lifestyle')
    if len(lifestyles) != 1:
        raise typer.BadParameter(f"라이프스타일은 하나만 받습니다 ({', '.join(LIFESTYLE_INDICATORS)} 중 하나)", param_hint='--lifestyle')
    regions: list[str] = []
    for item in region or []:
        parts = csv_parts(item)
        if not parts:
            raise typer.BadParameter(f"지역 이름이 비었습니다: '{item.strip()}'", param_hint='--region')
        regions += parts
    with handle_errors(SOURCE), DaangnClient() as client:
        result = recommend_neighborhoods(client, lifestyles[0], regions=regions)
        emit(result, pretty)
