"""다방 `jibsa dabang search sales` 명령: 분양 검색."""

from functools import partial

import typer

from jibsa.cli.common.options import PrettyOption, require_finite, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE
from jibsa.cli.dabang.search.common import (
    LatOption,
    LngOption,
    radius_option,
    require_center,
    search_app,
)
from jibsa.core.errors import JibsaError
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import (
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
)
from jibsa.providers.dabang.service.common.models import DabangPlace
from jibsa.providers.dabang.service.region.region import (
    find_scope,
    is_national_or_state,
    resolve_places,
)
from jibsa.providers.dabang.service.sale.constants import (
    SALE_BUILDING_TYPE_BY_LABEL,
    SALE_STATE_BY_LABEL,
    SALE_SUPPLY_BY_LABEL,
)
from jibsa.providers.dabang.service.sale.search import search_sales

from typing import Annotated


def _scope_radius_error(query: str | None) -> JibsaError:
    """분양 범위(전국·시·도·시·군·구) 이름에 --radius 를 준 에러. 범위를 찾기 전·후 두 자리가 같은 에러를 쓴다."""
    return JibsaError(
        code='INVALID_ARGUMENT',
        message=f"전국·시·도·시·군·구 범위에는 --radius 를 주지 않습니다: '{query}'",
        hint='그 범위 안 분양 전체는 --radius 를 빼고, 반경으로 찾으려면 동·역 이름이나 --lat/--lng 에 --radius 를 주세요',
    )

@search_app.command('sales')
def sales_command(
    query: Annotated[
        str | None,
        typer.Argument(
            help="동·시군구·시도·역·대학 이름이나 '전국' (예: 역삼동, 강남구, '성남시 분당구', 서울, 강남역). --lat/--lng 를 주면 생략",
        ),
    ] = None,
    lat: LatOption = None,
    lng: LngOption = None,
    radius: Annotated[
        float | None,
        radius_option(f'역·대학·좌표 둘레 반경 (km, 기본 {DEFAULT_RADIUS_KM:g}). 반경을 덮는 사각형으로 찾는다'),
    ] = None,
    building_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"건물 유형: {', '.join(SALE_BUILDING_TYPE_BY_LABEL)}. 반복하거나 쉼표로 구분. 기본 전체"),
    ] = None,
    state: Annotated[
        list[str] | None,
        typer.Option('--status', help=f"분양 상태: {', '.join(SALE_STATE_BY_LABEL)}. 반복하거나 쉼표로 구분. 기본 전체"),
    ] = None,
    supply: Annotated[
        list[str] | None,
        typer.Option('--supply', help=f"공급 유형: {', '.join(SALE_SUPPLY_BY_LABEL)}. 반복하거나 쉼표로 구분. 기본 전체"),
    ] = None,
    limit: Annotated[
        int, typer.Option(min=1, max=MAX_LIST_LIMIT, help='받을 분양 단지 수 (동 이름이면 주소로 거르기 전, 다방은 24곳씩 준다)'),
    ] = DEFAULT_LIST_LIMIT,
    pretty: PrettyOption = None,
) -> None:
    """분양 단지 (새 아파트·오피스텔 청약). 상태·공급 유형·다음 일정·대표 분양가를 다방 목록 순으로 준다.

    전국·시·도·시·군·구는 다방 분양 지역 목록(웹 '분양정보' 목록)과 같은 목록·순서·총 수다. 동·역·대학·좌표는 지도 목록이다.
    상세(일정·평형별 분양가)는 결과의 presale_id 로 jibsa dabang sale <presale_id>.

    예: jibsa dabang search sales 강남구 --status 분양예정,접수중
        jibsa dabang search sales 서울 -t 아파트
        jibsa dabang search sales 강남역 --radius 3 -t 아파트
    """
    require_center(query, lat, lng)
    require_finite('--radius', radius)
    building_types = split_csv(building_type, tuple(SALE_BUILDING_TYPE_BY_LABEL), '--type')
    states = split_csv(state, tuple(SALE_STATE_BY_LABEL), '--status')
    supplies = split_csv(supply, tuple(SALE_SUPPLY_BY_LABEL), '--supply')
    with handle_errors(SOURCE), DabangClient() as client:
        find = partial(search_sales, client, building_types=building_types, states=states, supply_types=supplies, limit=limit)
        point = lat is not None and lng is not None
        # 전국·시·도 이름은 시·도 목록 요청 1회를 쓰기 전에 막는다. 시·군·구 모양 이름은 범위로 못 찾으면 동·역으로 다시 찾으므로
        # find_scope 뒤에서 본다
        if not point and radius is not None and is_national_or_state((query or '').strip()):
            raise _scope_radius_error(query)
        # --radius 를 줘도 범위 이름인지 먼저 본다. 보지 않으면 시·군·구를 동·역으로 찾아 '시·군·구 전체를 찾지 못한다' 는
        # 매물 검색용 에러로 끝난다 (2026-10-26 실측: search sales 강남구 --radius 2)
        scope, searched = find_scope(client, query or '') if not point else (None, None)
        if scope is not None and radius is not None:
            raise _scope_radius_error(query)
        if point:
            result = find(place=DabangPlace(kind='point', name=query or f'{lat},{lng}', lat=lat, lng=lng), radius_km=radius)
        elif scope is not None:
            result = find(scope=scope)
        else:
            place = resolve_places(client, query or '', searched=searched)
            if radius is None and place.kind == 'dong':
                result = find(dong=place)
            else:
                result = find(place=place, radius_km=radius)
        emit(result, pretty)
