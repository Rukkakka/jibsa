"""다방 `jibsa dabang search locations` 명령: 장소 후보."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE
from jibsa.cli.dabang.search.common import search_app
from jibsa.core.address import normalize_address
from jibsa.core.korean import full_legal_division_code
from jibsa.core.notes import note, null_items_note
from jibsa.core.result import Page
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.region.region import search_locations

from typing import Annotated, Any


# search locations 의 --limit 최대값. 다방 장소 검색이 종류마다 50곳까지 준다
LOCATIONS_MAX_LIMIT: int = 50

def _locations_page(items: list[dict[str, Any]], limit: int, dropped: int) -> dict[str, Any]:
    """종류 하나의 후보를 작은 틀(페이지 칸 여섯 + items)로 만든다. 다방이 종류마다 50곳까지만 줘 받은 수를 total 로 두고, 한도에 찬 종류는 `locations_command` 가 [참고] 로 알린다.

    응답이 빈 항목(null)을 줘 `dropped` 개를 뺐으면 전체 수를 알 수 없어 total 은 null 이다.
    """
    return Page[dict[str, Any]].of(
        items[:limit], total=None if dropped else len(items), has_more=len(items) > limit, limit=limit,
    ).model_dump(mode='json')

@search_app.command('locations')
def locations_command(
    query: Annotated[str, typer.Argument(help='동·역·대학·단지 이름 (예: 역삼동, 강남역, 홍익대학교, 은마)')],
    limit: Annotated[
        int, typer.Option(min=1, max=LOCATIONS_MAX_LIMIT, help=f'종류마다 최대 후보 수 (다방은 종류마다 {LOCATIONS_MAX_LIMIT}곳까지 준다)'),
    ] = 10,
    pretty: PrettyOption = None,
) -> None:
    """이름으로 다방의 동·역·대학·단지·분양 후보를 찾는다 (요청 1회). 후보는 다방 순서 그대로다.

    complexes.items[].complex_id 를 jibsa dabang complex·search listings --complex·real-price 에, presales.items[].presale_id 를 sale 에 넘긴다.

    예: jibsa dabang search locations 강남역
        jibsa dabang search locations 은마
    """
    with handle_errors(SOURCE), DabangClient() as client:
        result = search_locations(client, query, ['REGION', 'SUBWAY', 'UNIV', 'COMPLEX', 'SALE_IN_LOTS'])
        # 다방 웹은 받은 후보를 모두 보여 준다. 종류마다 앞 --limit 곳만 주므로 자른 종류가 있으면 알린다
        counts = {
            '동': len(result.region_list),
            '역': len(result.subway_list),
            '대학': len(result.univ_list),
            '단지': len(result.complex_list),
            '분양': len(result.sale_in_lots_list),
        }
        # 종류마다 응답이 빈 항목(null)을 줘서 뺀 수
        dropped = {
            '동': result.null_items('region_list'),
            '역': result.null_items('subway_list'),
            '대학': result.null_items('univ_list'),
            '단지': result.null_items('complex_list'),
            '분양': result.null_items('sale_in_lots_list'),
        }
        cut = [
            f'{label} 앞 {limit}곳' if dropped[label] else f'{label} {count}곳 중 {limit}곳'
            for label, count in counts.items() if count > limit
        ]
        notes = [note(
            '일부', f"종류마다 다방 순서로 앞 {limit}곳만 보여 줍니다 ({', '.join(cut)}). 더 보려면 --limit 을 늘리세요 (최대 {LOCATIONS_MAX_LIMIT})",
        )] if cut else []
        # 다방은 종류마다 50곳까지만 주고 다음 쪽을 받을 인자가 없다. 받은 수가 total 이라 한도에 찬 종류는 따로 알린다
        # (2026-11-29 리뷰·재현: '신'·'자이'·'강남' 검색에서 종류가 정확히 50곳인데 안내가 없었다). 빈 항목도 한 자리로 센다
        capped = [label for label, count in counts.items() if count + dropped[label] >= LOCATIONS_MAX_LIMIT]
        if capped:
            notes.append(note(
                '참고',
                f"다방은 종류마다 후보를 {LOCATIONS_MAX_LIMIT}곳까지만 줘서 {LOCATIONS_MAX_LIMIT}곳이 찬 종류({', '.join(capped)})는 뒤에 더 있을 수 있습니다. "
                '찾는 곳이 없으면 이름을 더 자세히 주어 다시 찾으세요',
            ))
        if sum(dropped.values()):
            # 빈 항목을 뺀 종류의 total 만 null 이라 그 칸을 짚는다 (`_locations_page`). 'total' 만 쓰면 모든 칸이 null 인 것처럼
            # 읽혔다 (2026-11-28 리뷰)
            keys = {'동': 'regions', '역': 'stations', '대학': 'universities', '단지': 'complexes', '분양': 'presales'}
            unknown = tuple(f'{keys[label]}.total' for label, count in dropped.items() if count)
            notes.append(null_items_note('다방 장소 검색', sum(dropped.values()), unknown))
        emit(
            {
                'query': query,
                'regions': _locations_page([
                    {
                        'name': region.name,
                        'address': normalize_address(region.full_name),
                        'legal_division_code': full_legal_division_code(region.code),
                        'lat': region.location.lat if region.location else None,
                        'lng': region.location.lng if region.location else None,
                    }
                    for region in result.region_list
                ], limit, dropped['동']),
                'stations': _locations_page([
                    {
                        'name': station.name,
                        'lines': [line.full_name for line in station.line_list if line.full_name],
                        'radius_m': station.radius,
                        'lat': station.location.lat if station.location else None,
                        'lng': station.location.lng if station.location else None,
                    }
                    for station in result.subway_list
                ], limit, dropped['역']),
                'universities': _locations_page([
                    {
                        'name': univ.name,
                        'lat': univ.location.lat if univ.location else None,
                        'lng': univ.location.lng if univ.location else None,
                    }
                    for univ in result.univ_list
                ], limit, dropped['대학']),
                'complexes': _locations_page([
                    {
                        'complex_id': complex_.id,
                        'name': complex_.name,
                        'complex_type': complex_.format_type,
                        'address': normalize_address(complex_.address),
                    }
                    for complex_ in result.complex_list
                ], limit, dropped['단지']),
                'presales': _locations_page([
                    {'presale_id': sale.id, 'name': sale.name, 'status': sale.format_state, 'address': normalize_address(sale.address)}
                    for sale in result.sale_in_lots_list
                ], limit, dropped['분양']),
            },
            pretty,
            notes=notes,
        )
