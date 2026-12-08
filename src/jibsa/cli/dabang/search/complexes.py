"""다방 `jibsa dabang search complexes` 명령: 단지 목록."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice, require_finite
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE
from jibsa.cli.dabang.search.common import (
    LatOption,
    LngOption,
    QueryArgument,
    radius_option,
    require_center,
    search_app,
    search_place,
)
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import (
    COMPLEX_KINDS,
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
)
from jibsa.providers.dabang.service.complex.search import search_complexes

from typing import Annotated


ComplexRadiusOption = Annotated[
    float | None,
    radius_option(
        f'반경 (km). 주면 이름의 중심에서 반경을 덮는 사각형으로 받는다 (단지 목록은 사각형 모서리의 반경 밖 단지도 빼지 않는다). '
        f'없으면 동은 그 동 안, 역은 다방이 정한 역 반경, 대학은 대학 둘레(아파트는 {DEFAULT_RADIUS_KM:g}km 사각형), '
        f'좌표는 {DEFAULT_RADIUS_KM:g}km 사각형'
    ),
]

@search_app.command('complexes')
def complexes_command(
    query: QueryArgument = None,
    complex_type: Annotated[str, typer.Option('--type', '-t', help='단지 유형: 아파트, 오피스텔')] = '아파트',
    lat: LatOption = None,
    lng: LngOption = None,
    radius: ComplexRadiusOption = None,
    limit: Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help='받을 단지 수 (제외 전, 다방은 24곳씩 준다)')] = DEFAULT_LIST_LIMIT,
    pretty: PrettyOption = None,
) -> None:
    """동·역·대학 둘레의 아파트·오피스텔 단지 목록 (다방 목록 순). 단지마다 연차·세대수·거래 유형별 매물 수·최근 실거래가.

    매물이 없는 단지도 나온다. 결과의 complex_id 를 complex·search listings --complex·real-price 에 넘긴다.

    예: jibsa dabang search complexes 대치동
        jibsa dabang search complexes 강남역 -t 오피스텔
    """
    require_center(query, lat, lng)
    require_finite('--radius', radius)
    chosen_type = check_choice(complex_type, COMPLEX_KINDS, '--type')
    with handle_errors(SOURCE), DabangClient() as client:
        place = search_place(client, query, lat, lng)
        result = search_complexes(client, chosen_type, place, limit=limit, radius_km=radius)
        emit(result, pretty)
