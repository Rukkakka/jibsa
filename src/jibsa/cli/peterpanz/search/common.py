"""피터팬 `jibsa peterpanz search` 그룹 객체와 검색 명령이 함께 쓰는 옵션·헬퍼."""

import typer

from jibsa.cli.common.options import require_korea

from typing import Annotated


MIN_RADIUS_KM: float = 0.1
MAX_RADIUS_KM: float = 5.0

search_app = typer.Typer(
    help='피터팬 장소·단지 후보(locations), 매물 찾기(listings room·villa·officetel·store·apt)',
    no_args_is_help=True,
)

QueryArgument = Annotated[
    str | None,
    typer.Argument(
        help="동(법정동)·역·대학 이름 (예: 신림동, '강남구 신사동', 신림역, '홍익대학교 서울캠퍼스'). 좌표로 찾으려면 이름 없이 --lat/--lng 를 준다"
    )
]
LatOption = Annotated[float | None, typer.Option(help='중심 위도 (이름 대신)')]
LngOption = Annotated[float | None, typer.Option(help='중심 경도 (이름 대신)')]

# 리뷰 오탐 (2026-12-28): search/listings/common.py 가 부르는 함수라 둔다 (code-style 9절)
def radius_option(help: str) -> object:
    """반경 옵션 (km). 도움말은 부르는 쪽이 준다."""
    return typer.Option('--radius', min=MIN_RADIUS_KM, max=MAX_RADIUS_KM, help=help)

def require_center(query: str | None, lat: float | None, lng: float | None) -> None:
    """이름과 좌표 중 정확히 하나를 받는다. 둘 다 주면 어느 쪽으로 찾았는지 헷갈린다 (다방·당근과 같은 문구)."""
    require_korea(lat, lng)
    has_coordinate = lat is not None and lng is not None
    if query is None and not has_coordinate:
        raise typer.BadParameter('동·역·대학 이름 또는 --lat/--lng 를 주세요', param_hint='query')
    if query is not None and has_coordinate:
        raise typer.BadParameter('동·역·대학 이름과 --lat/--lng 는 함께 줄 수 없습니다. 하나만 주세요', param_hint='query')
