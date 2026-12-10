"""네이버 `jibsa naver search complexes` 명령: 지역 안 단지 목록."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
    check_choice,
    require_finite,
    split_csv,
    validate_ranges,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.naver.common import SOURCE, require_location
from jibsa.cli.naver.search.common import area_location, search_app
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.common.constants import (
    MAX_LIST_LIMIT,
)
from jibsa.providers.naver.service.search.complexes import (
    list_area_complexes,
)
from jibsa.providers.naver.service.search.constants import (
    AREA_COMPLEX_CODES_BY_TYPE,
    COMPLEX_LIST_SORT_TYPE_BY_NAME,
)

from typing import (
    Annotated,
)


@search_app.command('complexes')
def complexes_command(
    query: Annotated[
        str | None,
        typer.Argument(help="주소·동·구·역·단지 이름 (예: 역삼동, 성동구, 강남역, '역삼동 719-28'). 동·구·군·구 없는 시·세종 이름이면 그 경계 안 단지 전체. --lat/--lng 를 주면 생략")
    ] = None,
    lat: Annotated[float | None, typer.Option(help='중심 위도')] = None,
    lng: Annotated[float | None, typer.Option(help='중심 경도')] = None,
    property_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"단지 유형: {', '.join(AREA_COMPLEX_CODES_BY_TYPE)} (빌라는 단지로 등록된 연립·다세대). 반복하거나 쉼표로 구분. 기본 아파트")
    ] = None,
    radius: Annotated[
        float | None,
        typer.Option(min=0.1, max=3.0, help=f'검색 반경 (km, 기본 {DEFAULT_RADIUS_KM:g}). 동·구·군·구 없는 시·세종 이름으로 찾았을 때 주면 경계 전체 대신 그 중심 반경으로 찾는다')
    ] = None,
    sort: Annotated[
        str,
        typer.Option('--sort', help=f"정렬: {', '.join(COMPLEX_LIST_SORT_TYPE_BY_NAME)}. 네이버가 정렬해 준다")
    ] = '인기순',
    include_empty: Annotated[bool, typer.Option('--include-empty', help='매물이 없는 단지도 (기본은 매물 있는 단지만)')] = False,
    household_min: Annotated[int | None, typer.Option(min=0, help='세대수 하한')] = None,
    household_max: Annotated[int | None, typer.Option(min=0, help='세대수 상한')] = None,
    building_age_min: Annotated[int | None, typer.Option(min=0, help='사용승인 후 지난 햇수 하한 (년). 5면 5년 이상')] = None,
    building_age_max: Annotated[int | None, typer.Option(min=0, help='사용승인 후 지난 햇수 상한 (년). 5 면 5년 이내 단지')] = None,
    limit: Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help='최대 결과 수')] = 30,
    pretty: PrettyOption = None,
) -> None:
    """지역 안 단지 목록 (세대수·준공일·매물 수·호가 범위). 결과의 complex_id 를 complex·search listings --complex 에 넘긴다.

    위치는 naver search listings 와 같이 찾는다. 동·구·군·구 없는 시·세종 이름이면 그 경계 안 단지 전체(boundary), 그 밖은 반경 안(radius_km)이다.

    예: jibsa naver search complexes 역삼동 --sort 세대수순
    """
    require_location(query, lat, lng)
    require_finite('--radius', radius)
    property_types = split_csv(property_type, tuple(AREA_COMPLEX_CODES_BY_TYPE), '--type')
    sort = check_choice(sort, COMPLEX_LIST_SORT_TYPE_BY_NAME, '--sort')
    validate_ranges(('household', household_min, household_max), ('building-age', building_age_min, building_age_max))

    with handle_errors(SOURCE), NaverClient() as client:
        region, notes, code, scope = area_location(client, query, lat, lng, radius)
        # 좌표를 요구해 찾아(`resolve_location` 의 `radius_search`) 좌표 없는 후보는 위치 해석에서 REGION_NOT_FOUND 로 멈췄다
        assert region.lat is not None and region.lng is not None
        result = list_area_complexes(
            client,
            region.lat,
            region.lng,
            radius_km=radius or DEFAULT_RADIUS_KM,
            legal_division_code=code,
            property_types=property_types,
            sort=sort,
            listed_only=not include_empty,
            household_min=household_min,
            household_max=household_max,
            building_age_min=building_age_min,
            building_age_max=building_age_max,
            limit=limit,
        )
        emit(result, pretty, notes=notes, head={'region': region.model_dump(mode='json'), **scope})
