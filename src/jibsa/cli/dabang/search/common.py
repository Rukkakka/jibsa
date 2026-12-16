"""다방 `jibsa dabang search` 그룹 객체와 검색 명령이 함께 쓰는 옵션·헬퍼."""

import typer

from jibsa.cli.common.options import require_korea
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.models import DabangPlace
from jibsa.providers.dabang.service.region.region import resolve_places

from typing import Annotated


MIN_RADIUS_KM: float = 0.1
MAX_RADIUS_KM: float = 5.0

search_app = typer.Typer(
    help='다방 장소 후보(locations), 매물 찾기(listings room·villa·officetel·apt), 단지 목록(complexes), 분양(sales), 동 안 학교 목록(schools)',
    no_args_is_help=True,
)

QueryArgument = Annotated[
    str | None,
    typer.Argument(help="동·역·대학 이름 (예: 역삼동, '강남구 신사동', 강남역, 홍익대학교). 좌표로 찾으려면 이름 없이 --lat/--lng 를 준다")
]
LatOption = Annotated[float | None, typer.Option(help='중심 위도 (이름 대신)')]
LngOption = Annotated[float | None, typer.Option(help='중심 경도 (이름 대신)')]

def radius_option(help: str) -> object:
    """반경 옵션 (km). 범위는 명령마다 같고 도움말만 다르다 (매물·단지·분양 검색)."""
    return typer.Option('--radius', min=MIN_RADIUS_KM, max=MAX_RADIUS_KM, help=help)

def require_center(query: str | None, lat: float | None, lng: float | None) -> None:
    """이름과 좌표 중 정확히 하나를 받는다. 둘 다 주면 어느 쪽으로 찾았는지 헷갈린다 (당근 `require_one_place` 와 같은 문구)."""
    require_korea(lat, lng)
    has_coordinate = lat is not None and lng is not None
    if query is None and not has_coordinate:
        raise typer.BadParameter('동·역·대학 이름 또는 --lat/--lng 를 주세요', param_hint='query')
    if query is not None and has_coordinate:
        raise typer.BadParameter('동·역·대학 이름과 --lat/--lng 는 함께 줄 수 없습니다. 하나만 주세요', param_hint='query')

def search_place(client: DabangClient, query: str | None, lat: float | None, lng: float | None) -> DabangPlace:
    if lat is not None and lng is not None:
        return DabangPlace(kind='point', name=f'{lat},{lng}', lat=lat, lng=lng)
    return resolve_places(client, query or '')
