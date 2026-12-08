"""다방 `jibsa dabang region-hot-places` 명령: 동네 핫플레이스."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, RegionInfoLimitOption, app
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import REGION_INFO_DEFAULT_LIMIT
from jibsa.providers.dabang.service.neighborhood.constants import (
    HOT_PLACE_TYPE_BY_LABEL,
)
from jibsa.providers.dabang.service.neighborhood.hot_places import get_hot_places
from jibsa.providers.dabang.service.region.region import resolve_dong

from typing import Annotated


@app.command('region-hot-places')
def hot_places_command(
    region: Annotated[str, typer.Argument(help="법정동 이름 (예: 역삼동, '강남구 신사동')")],
    type_: Annotated[
        str,
        typer.Option('--guide', help=f"가이드: {', '.join(HOT_PLACE_TYPE_BY_LABEL)} (다방 웹 고르기 이름 그대로). 기본 전체"),
    ] = '전체',
    limit: RegionInfoLimitOption = REGION_INFO_DEFAULT_LIMIT,
    pretty: PrettyOption = None,
) -> None:
    """동 안 핫플레이스: 미쉐린·블루리본 가이드에 오른 식당의 이름·가이드·주소·꼬리표 (다방 동네정보 '핫플레이스', 다방 목록 순).

    base_month 는 다방이 모은 기준 달이다. 사진은 주지 않는다.

    예: jibsa dabang region-hot-places 역삼동
        jibsa dabang region-hot-places 역삼동 --guide 미쉐린
    """
    chosen_type = check_choice(type_, HOT_PLACE_TYPE_BY_LABEL, '--guide')
    with handle_errors(SOURCE), DabangClient() as client:
        dong = resolve_dong(client, region, subject='핫플레이스', elsewhere=None)
        result = get_hot_places(client, dong, type_label=chosen_type, limit=limit)
        emit(result, pretty)
