"""직방 `jibsa zigbang search complexes` 명령: 역·학교·동·구 주변 단지."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE
from jibsa.cli.zigbang.search.common import search_app
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.common.constants import MAX_LIST_LIMIT
from jibsa.providers.zigbang.service.complex.constants import COMPLEX_ORDERS
from jibsa.providers.zigbang.service.complex.search import search_place_complexes

from typing import Annotated


@search_app.command('complexes')
def complexes_command(
    query: Annotated[str, typer.Argument(help='역·학교·동·구 이름 (예: 강남역, 해누리중학교, 가락동)')],
    order: Annotated[
        str | None,
        typer.Option(
            '--tab',
            help=(
                f"직방 웹 탭: {', '.join(COMPLEX_ORDERS)}. 최근입주·시세급변동은 그 조건에 든 단지만 담는다 (total 도 그 수). "
                '기본 역·학교는 인기, 동·구는 최근입주 (동·구는 최근입주만 받는다)'
            )
        )
    ] = None,
    limit: Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help=f'받을 단지 수 (최대 {MAX_LIST_LIMIT}곳)')] = 20,
    pretty: PrettyOption = None,
) -> None:
    """역·학교·동·구 주변 아파트 단지를 직방 웹 아파트 지도의 단지 목록(--tab 탭) 그대로 준다.

    이름 끝이 '역' 이면 역(1.5km 안 '<역> 주변단지'), '학교' 면 학교('<학교> 배정단지'), 그 밖은 동·구다. 목록은 --tab
    탭(인기·최근입주·시세급변동·평당가)으로 고르고 가까운 순이 아니다. 최근입주·시세급변동은 순서가 아니라 그 조건에 든 단지만
    담은 목록이라 total 도 그 수이고 그 곳의 전체 단지 수가 아니다. 역·학교는 단지마다 거리(distance_km)가 있으니 가까운
    단지는 그 값으로 고른다. 동·구는 웹 지역 화면에 최근입주 목록뿐이라 --tab 은 최근입주만 받고 거리가 없다. highlight 는
    웹 단지 카드 둘째 줄이고 --tab 마다 뜻이 다르다 (인기는 지역 순위, 최근입주는 입주 시기, 시세급변동은 1주 변동률,
    평당가는 평당가). 학교는 items 앞의 school 에 학교 정보(학생 수·입학생·학급·학비·급식비와 같은 구 평균, 진학 현황)가 붙고 배정단지가
    없어도 나온다. 단지 매물은 결과의 complex_id 로 jibsa zigbang search listings --complex <complex_id>, 단지 정보는
    jibsa zigbang complex <complex_id>.

    예: jibsa zigbang search complexes 강남역 --limit 10
        jibsa zigbang search complexes 해누리중학교 --tab 평당가
        jibsa zigbang search complexes 가락동
    """
    chosen_order = check_choice(order, COMPLEX_ORDERS, '--tab') if order is not None else None
    with handle_errors(SOURCE), ZigbangClient() as client:
        result = search_place_complexes(client, query, order=chosen_order, limit=limit)
        emit(result, pretty)
