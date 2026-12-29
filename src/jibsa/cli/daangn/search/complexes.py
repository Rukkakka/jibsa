"""당근 `jibsa daangn search complexes` 명령: 지도 범위 단지 목록."""

import typer
from pydantic import ValidationError

from jibsa.cli.common.options import (
    PrettyOption,
    require_finite,
    split_csv,
    validate_ranges,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
    request_validation_message,
)
from jibsa.cli.daangn.common import REGION_ARGUMENT_HELP, SOURCE, complex_name_hint
from jibsa.cli.daangn.search.common import (
    ApprovalOption,
    LatOption,
    LngOption,
    require_one_place,
    search_app,
)
from jibsa.core.errors import JibsaError
from jibsa.core.notes import note
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import (
    BUILDING_APPROVAL_FILTER_BY_LABEL,
    COMPLEX_LIST_MAX_LIMIT,
    COMPLEX_TYPE_FILTER_BY_LABEL,
    MAP_ZOOM_MAX,
    MAP_ZOOM_MIN,
    POINT_ZOOM,
    REAL_PRICE_TRADE_TYPES,
)
from jibsa.providers.daangn.service.common.response import FeedQueryRejectedError
from jibsa.providers.daangn.service.complex.constants import COMPLEX_SORT_BY_LABEL
from jibsa.providers.daangn.service.complex.models.search import (
    DaangnBoundsComplexesResult,
    DaangnComplexConditions,
    DaangnRegionComplexesResult,
)
from jibsa.providers.daangn.service.complex.search import (
    list_bounds_complexes,
    list_region_complexes,
)
from jibsa.providers.daangn.service.region.area import map_query_rejected_error

from typing import Annotated


# 가격 조건과 거래 유형의 어긋남을 고칠 옵션 안내
PRICE_TRADE_HINT = (
    '가격 조건에 맞는 --trade 를 주세요: --price-min/--price-max 는 --trade 매매, '
    '--deposit-min/--deposit-max 는 --trade 전세 또는 월세, --rent-min/--rent-max 는 --trade 월세 '
    '(--trade 를 빼면 매매)'
)

ComplexZoomOption = Annotated[
    int | None,
    typer.Option(
        min=MAP_ZOOM_MIN,
        max=MAP_ZOOM_MAX,
        help=(
            f'--lat/--lng 로 찾을 때 웹 지도 줌 ({MAP_ZOOM_MIN}~{MAP_ZOOM_MAX}). 범위는 웹 데스크톱 지도 화면이다. '
            f'기본은 웹과 같다 ({POINT_ZOOM}: 약 1.6×1.7km). 1 작으면 가로·세로가 2배'
        ),
    ),
]


@search_app.command('complexes')
def complexes_command(
    region: Annotated[
        str | None,
        typer.Argument(help=f'{REGION_ARGUMENT_HELP}. --lat/--lng 를 주면 생략 (그 좌표의 웹 지도 화면 범위 단지)'),
    ] = None,
    lat: LatOption = None,
    lng: LngOption = None,
    zoom: ComplexZoomOption = None,
    complex_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"{', '.join(COMPLEX_TYPE_FILTER_BY_LABEL)}. 반복하거나 쉼표로 구분. 아파트는 주상복합 포함. 기본 전체")
    ] = None,
    trade: Annotated[
        str | None,
        typer.Option('--trade', help='매매, 전세, 월세 중 하나. 가격 조건과 단지마다 붙는 대표 평형 가격의 거래 유형. 기본 매매. 주지 않아도 매매가 조건(--price-min·--price-max)이 있으면 기본 매매를 단지 조건으로 보내고, 매매가 조건도 없으면 거래 유형을 단지 조건으로 보내지 않는다. 보증금·월세 조건은 --trade 전세·월세 와 함께 준다')
    ] = None,
    deposit_min: Annotated[int | None, typer.Option(min=0, help='보증금/전세금 하한 (만원, 전세·월세. 과거 실거래 기준)')] = None,
    deposit_max: Annotated[int | None, typer.Option(min=0, help='보증금/전세금 상한 (만원, 전세·월세. 과거 실거래 기준)')] = None,
    rent_min: Annotated[int | None, typer.Option(min=0, help='월세 하한 (만원, 월세. 과거 실거래 기준)')] = None,
    rent_max: Annotated[int | None, typer.Option(min=0, help='월세 상한 (만원, 월세. 과거 실거래 기준)')] = None,
    price_min: Annotated[int | None, typer.Option(min=0, help='매매가 하한 (만원, 매매. 과거 실거래 기준)')] = None,
    price_max: Annotated[int | None, typer.Option(min=0, help='매매가 상한 (만원, 매매. 과거 실거래 기준)')] = None,
    area_min: Annotated[float | None, typer.Option(min=0, help='전용면적 하한 (㎡, 1평=3.3㎡). 단지마다 붙는 대표 평형 가격(representative_price)도 이 면적의 평형으로 바뀐다')] = None,
    area_max: Annotated[float | None, typer.Option(min=0, help='전용면적 상한 (㎡). 단지마다 붙는 대표 평형 가격(representative_price)도 이 면적의 평형으로 바뀐다')] = None,
    approval: ApprovalOption = None,
    household_min: Annotated[int | None, typer.Option(min=0, help='세대수 하한')] = None,
    household_max: Annotated[int | None, typer.Option(min=0, help='세대수 상한')] = None,
    parking_min: Annotated[float | None, typer.Option(min=0, help='세대당 주차대수 하한')] = None,
    sort: Annotated[
        str,
        typer.Option('--sort', help=f"{', '.join(COMPLEX_SORT_BY_LABEL)} 중 하나. 입주일 순은 사용승인일 순과 어긋날 수 있다")
    ] = '세대수',
    limit: Annotated[int, typer.Option(min=1, max=COMPLEX_LIST_MAX_LIMIT, help='최대 단지 수')] = 120,
    pretty: PrettyOption = None,
) -> None:
    """동·구 또는 좌표(--lat/--lng)의 웹 지도 화면 범위의 단지 목록 (당근 지도 단지 탭). 세대수·가격·입주일 순으로 정렬하고, 조건은 당근 서버에서 건다.

    가격 조건은 지금 매물이 아니라 단지의 과거 실거래 가격 기준이다. 지금 매물은 search listings --complex <complex_id> 로 본다.

    예: jibsa daangn search complexes '강남구 역삼동' -t 아파트 --sort 가격높은순 --household-min 500
    예: jibsa daangn search complexes --lat 37.5006 --lng 127.0366 --zoom 14 -t 오피스텔
    """
    require_one_place(region, lat, lng, 'region', '동·구 이름')
    if zoom is not None and region is not None:
        raise typer.BadParameter('--zoom 은 --lat/--lng 로 지도 화면 범위를 찾을 때만 씁니다. 동·구는 그 지역 단지 목록이라 범위가 없습니다', param_hint='--zoom')
    require_finite('--parking-min', parking_min)
    validate_ranges(
        ('deposit', deposit_min, deposit_max), ('rent', rent_min, rent_max),
        ('price', price_min, price_max), ('area', area_min, area_max),
        ('household', household_min, household_max),
    )
    trade_types = split_csv([trade] if trade is not None else None, REAL_PRICE_TRADE_TYPES, '--trade')
    if len(trade_types) > 1:
        raise typer.BadParameter('거래 유형은 하나만 받습니다 (매매, 전세, 월세 중 하나)', param_hint='--trade')
    sorts = split_csv([sort], tuple(COMPLEX_SORT_BY_LABEL), '--sort')
    if len(sorts) != 1:
        raise typer.BadParameter(f"정렬은 하나만 받습니다 ({', '.join(COMPLEX_SORT_BY_LABEL)} 중 하나)", param_hint='--sort')
    approvals = split_csv([approval] if approval is not None else None, tuple(BUILDING_APPROVAL_FILTER_BY_LABEL), '--building-age')
    if len(approvals) > 1:
        raise typer.BadParameter('사용승인일은 하나만 받습니다', param_hint='--building-age')
    with handle_errors(SOURCE), DaangnClient() as client:
        try:
            conditions = DaangnComplexConditions(
                complex_types=split_csv(complex_type, tuple(COMPLEX_TYPE_FILTER_BY_LABEL), '--type'),
                trade_type=trade_types[0] if trade_types else None,
                deposit_min=deposit_min,
                deposit_max=deposit_max,
                rent_min=rent_min,
                rent_max=rent_max,
                price_min=price_min,
                price_max=price_max,
                area_min=area_min,
                area_max=area_max,
                building_approval=approvals[0] if approvals else None,
                household_min=household_min,
                household_max=household_max,
                parking_min=parking_min,
            )
        except ValidationError as exc:
            # 가격 조건과 거래 유형의 어긋남은 서비스 모델이 막는다(파이썬에서 불러도). 모델 문구에는 CLI 옵션 이름이 없어 고칠 옵션을 hint 로 알린다
            model_errors = [error for error in exc.errors() if not error['loc']]
            if not model_errors:
                raise
            raise JibsaError(
                code='INVALID_ARGUMENT',
                message=request_validation_message(model_errors),
                hint=PRICE_TRADE_HINT,
            ) from None
        result: DaangnRegionComplexesResult | DaangnBoundsComplexesResult
        if lat is not None and lng is not None:
            try:
                result = list_bounds_complexes(
                    client, lat, lng, zoom=zoom or POINT_ZOOM, conditions=conditions, sort=sorts[0], limit=limit,
                )
            except FeedQueryRejectedError:
                raise map_query_rejected_error('search complexes', by='좌표') from None
            emit(result, pretty, notes=[note(
                '범위',
                f'당근 웹 지도 화면(데스크톱, 줌 {result.zoom}, 가로 {result.width_km:g}km × 세로 {result.height_km:g}km) 안 단지를 '
                '웹 단지 탭처럼 줍니다. 범위를 바꾸려면 --zoom 을 주세요 (1 작으면 가로·세로 2배)',
            )])
            return
        # require_one_place 가 좌표가 없으면 지역 이름을 요구했다
        assert region is not None
        with complex_name_hint(
            client, region,
            station_alternative='역 근처 단지는 jibsa dabang search complexes <역 이름> 이나 jibsa naver search complexes <역 이름> 으로 찾으세요',
        ):
            result = list_region_complexes(client, region, conditions=conditions, sort=sorts[0], limit=limit)
        emit(result, pretty)
