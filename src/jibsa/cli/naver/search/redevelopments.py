"""네이버 `jibsa naver search redevelopments` 명령: 지역 안 재개발 구역 목록."""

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
from jibsa.cli.naver.common import SOURCE, TRADE_TYPES, require_location
from jibsa.cli.naver.search.common import area_location, search_app
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.common.constants import (
    MAX_LIST_LIMIT,
)
from jibsa.providers.naver.service.redevelopment.constants import (
    REDEVELOPMENT_SORT_TYPE_BY_NAME,
)
from jibsa.providers.naver.service.redevelopment.search import (
    list_redevelopment_areas,
)

from typing import (
    Annotated,
)


@search_app.command('redevelopments')
def redevelopment_command(
    query: Annotated[
        str | None,
        typer.Argument(help='주소·동·구·역·단지 이름 (예: 한남동, 성동구, 한강진역). 동·구·군·구 없는 시·세종 이름이면 그 경계 안 구역 전체. --lat/--lng 를 주면 생략')
    ] = None,
    lat: Annotated[float | None, typer.Option(help='중심 위도')] = None,
    lng: Annotated[float | None, typer.Option(help='중심 경도')] = None,
    radius: Annotated[
        float | None,
        typer.Option(min=0.1, max=3.0, help=f'검색 반경 (km, 기본 {DEFAULT_RADIUS_KM:g}). 동·구·군·구 없는 시·세종 이름으로 찾았을 때 주면 경계 전체 대신 그 중심 반경으로 찾는다')
    ] = None,
    trade: Annotated[
        list[str] | None,
        typer.Option('--trade', help='거래 유형: 매매, 전세, 월세, 단기임대. 주면 그 거래 매물이 1건 이상인 구역만 남긴다. 반복하거나 쉼표로 구분. 기본은 거르지 않음')
    ] = None,
    sort: Annotated[
        str,
        typer.Option('--sort', help=f"정렬: {', '.join(REDEVELOPMENT_SORT_TYPE_BY_NAME)}. 네이버가 정렬해 준다")
    ] = '매물수순',
    limit: Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help='최대 결과 수')] = 30,
    pretty: PrettyOption = None,
) -> None:
    """지역 안 재개발 구역 (사업 단계·세대수·거래 유형별 매물 수·매매 호가). 결과의 redevelopment_id 를 search listings --redevelopment 에 넘긴다.

    위치는 naver search listings 와 같이 찾는다. 동·구·군·구 없는 시·세종 이름이면 그 경계 안 구역 전체(boundary), 그 밖은 반경 안(radius_km)이다.
    네이버는 한 구역을 법정동마다 따로 등록하기도 해 같은 이름이 여러 번 나올 수 있다 (구역 번호 redevelopment_id 로
    구분한다. 반경 결과는 legal_division 도 다르지만 동·구·군·구 없는 시·세종 경계 결과의 legal_division 은 모두 그 경계다).

    예: jibsa naver search redevelopments 한남동
    """
    require_location(query, lat, lng)
    require_finite('--radius', radius)
    trade_types = split_csv(trade, TRADE_TYPES, '--trade')
    sort = check_choice(sort, REDEVELOPMENT_SORT_TYPE_BY_NAME, '--sort')

    with handle_errors(SOURCE), NaverClient() as client:
        region, notes, code, scope = area_location(client, query, lat, lng, radius)
        # 좌표를 요구해 찾아(`resolve_location` 의 `radius_search`) 좌표 없는 후보는 위치 해석에서 REGION_NOT_FOUND 로 멈췄다
        assert region.lat is not None and region.lng is not None
        result = list_redevelopment_areas(
            client,
            region.lat,
            region.lng,
            radius_km=radius or DEFAULT_RADIUS_KM,
            legal_division_code=code,
            legal_division_name=(region.address or region.name) if code is not None else None,
            trade_types=trade_types,
            sort=sort,
            limit=limit,
        )
        emit(result, pretty, notes=notes, head={'region': region.model_dump(mode='json'), **scope})
