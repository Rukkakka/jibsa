"""다방 CLI 의 최상위 그룹 `jibsa dabang` 과 여러 명령이 함께 쓰는 옵션·헬퍼."""

import typer

from jibsa.cli.common.options import split_csv
from jibsa.providers.dabang.api.models.request.common import REGION_INFO_PAGE_LIMIT
from jibsa.providers.dabang.service.common.constants import (
    COMPLEX_ID_PATTERN,
    REGION_INFO_MAX_LIMIT,
)

from typing import Annotated


SOURCE: str = 'dabang'

app = typer.Typer(
    help=(
        '다방: 매물 찾기(search listings room·villa·officetel·apt), 장소·단지(search locations, search complexes, complex, '
        'search listings --complex), 상세(listing), 실거래·시세(real-price, price-trend, nearby-complexes), 동네·주변(region-info, '
        'region-popular-listings, region-hot-places, nearby, station-prices), 학교·유치원·어린이집(search schools, school), 분양(search sales, sale, '
        'sale-schedule), 순위(trending-complexes, trade-ranking, region-ranking) '
        '(로그인 불필요, 금액은 만원 단위)'
    ),
    no_args_is_help=True,
)

RegionInfoLimitOption = Annotated[
    int, typer.Option(min=1, max=REGION_INFO_MAX_LIMIT, help=f'받을 수 (다방은 {REGION_INFO_PAGE_LIMIT}곳씩 준다. 그만큼마다 요청 1회)'),
]
PrimaryPyeongOption = Annotated[
    int | None, typer.Option('--pyeong-id', min=1, help='평형 번호 (complex 결과의 pyeongs[].pyeong_id). 기본 다방 대표 평형 (다방이 대표 평형을 주지 않거나 0 이면 평형 목록의 첫 평형)'),
]

SALE_ID_HELP: str = '분양 ID (search sales·search locations 결과의 presale_id, 28자리)'

def require_complex_id(complex_id: str, param_hint: str = 'complex_id') -> str:
    value = complex_id.strip()
    if COMPLEX_ID_PATTERN.fullmatch(value) is None:
        raise typer.BadParameter(
            f"다방 단지 ID 형식이 아닙니다: '{complex_id}'. jibsa dabang search locations <단지 이름> 결과의 complex_id "
            '(28자리, 예: 58291f830ff9bd73a07ca123c632)를 그대로 주세요',
            param_hint=param_hint,
        )
    return value

def require_sale_id(sale_id: str, param_hint: str = 'presale_id') -> str:
    value = sale_id.strip()
    # 분양 ID 는 단지 ID 와 같은 28자리다
    if COMPLEX_ID_PATTERN.fullmatch(value) is None:
        raise typer.BadParameter(f"다방 분양 ID(28자리)가 아닙니다: '{sale_id}'", param_hint=param_hint)
    return value

def one(values: list[str] | None, allowed: tuple[str, ...], option: str, default: str) -> str:
    """여러 번 줄 수 있게 열어 둔 옵션에서 하나만 받는다 (`split_csv` 로 검사하고 여럿이면 막는다).

    값이 하나뿐인 `str` 옵션은 `check_choice` 로 검사한다.
    """
    chosen = split_csv(values, allowed, option)
    if len(chosen) > 1:
        raise typer.BadParameter(f"하나만 주세요: {', '.join(chosen)}", param_hint=option)
    return chosen[0] if chosen else default
