"""다방 `jibsa dabang search locations` 명령: 장소 후보."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE
from jibsa.cli.dabang.search.common import search_app
from jibsa.core.address import normalize_address
from jibsa.core.korean import full_legal_division_code
from jibsa.core.notes import UPDATE_MAYBE_NEEDED, note, null_items_note
from jibsa.core.result import OptionalPage
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.region.constants import LOC_SEARCH_MAX
from jibsa.providers.dabang.service.region.region import search_locations

from typing import Annotated, Any


# search locations 의 --limit 최대값. 다방 장소 검색이 종류마다 50곳까지 준다
LOCATIONS_MAX_LIMIT: int = LOC_SEARCH_MAX

def _locations_page(items: list[dict[str, Any]] | None, limit: int, unknown: bool) -> dict[str, Any]:
    """종류 하나의 후보를 작은 틀(페이지 칸 여섯 + items)로 만든다. 다방이 종류마다 50곳까지만 줘 받은 수를 total 로 두고, 한도에 찬 종류는 `locations_command` 가 [참고] 로 알린다.

    다방이 그 종류 목록을 주지 않으면(`items` 가 None) items·total·has_more 가 null 이다. 응답이 빈 항목(null)을 줬거나 이름·번호가 없는 후보를 뺐으면
    (`unknown`) 전체 수를 알 수 없어 total 은 null 이다.
    """
    if items is None:
        return OptionalPage[dict[str, Any]](
            total=None, total_approximate=False, limit=limit, has_more=None, items=None,
        ).model_dump(mode='json')
    return OptionalPage[dict[str, Any]](
        total=None if unknown else len(items), total_approximate=False, limit=limit, has_more=len(items) > limit, items=items[:limit],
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
        # 이름이 없는 후보와, 번호를 내보내는 종류(동 코드·단지 ID·분양 ID)에서 그 번호가 없는 후보를 뺀다 (2026-12-14 결정). 센 수는 `missing` 이다
        missing = {'동': 0, '역': 0, '대학': 0, '단지': 0, '분양': 0}
        regions: list[dict[str, Any]] | None = None
        if result.region_list is not None:
            regions = []
            for region in result.region_list:
                if not region.name or not region.code:
                    missing['동'] += 1
                    continue
                regions.append({
                    'name': region.name,
                    'address': normalize_address(region.full_name),
                    'legal_division_code': full_legal_division_code(region.code),
                    'lat': region.location.lat if region.location else None,
                    'lng': region.location.lng if region.location else None,
                })
        stations = None if result.subway_list is None else [
            {
                'name': station.name,
                'lines': [line.full_name for line in station.line_list if line.full_name],
                'radius_m': station.radius,
                'lat': station.location.lat if station.location else None,
                'lng': station.location.lng if station.location else None,
            }
            for station in result.subway_list if station.name
        ]
        universities = None if result.univ_list is None else [
            {
                'name': univ.name,
                'lat': univ.location.lat if univ.location else None,
                'lng': univ.location.lng if univ.location else None,
            }
            for univ in result.univ_list if univ.name
        ]
        missing['역'] = sum(1 for station in result.subway_list or [] if not station.name)
        missing['대학'] = sum(1 for univ in result.univ_list or [] if not univ.name)
        complexes: list[dict[str, Any]] | None = None
        if result.complex_list is not None:
            complexes = []
            for complex_ in result.complex_list:
                if not complex_.name or not complex_.id:
                    missing['단지'] += 1
                    continue
                complexes.append({
                    'complex_id': complex_.id,
                    'name': complex_.name,
                    'complex_type': complex_.format_type,
                    'address': normalize_address(complex_.address),
                })
        presales: list[dict[str, Any]] | None = None
        if result.sale_in_lots_list is not None:
            presales = []
            for sale in result.sale_in_lots_list:
                if not sale.name or not sale.id:
                    missing['분양'] += 1
                    continue
                presales.append({'presale_id': sale.id, 'name': sale.name, 'status': sale.format_state, 'address': normalize_address(sale.address)})
        kinds: dict[str, list[dict[str, Any]] | None] = {
            '동': regions, '역': stations, '대학': universities, '단지': complexes, '분양': presales,
        }
        # 다방이 목록 칸을 null 로 준 종류는 0건과 달리 못 받은 것이다
        failed = [label for label, items in kinds.items() if items is None]
        notes = [note(
            '실패',
            f"다방이 장소 검색의 {'·'.join(failed)} 목록을 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}",
        )] if failed else []
        # 받은 종류마다 후보 수. 이름·번호가 없어 뺀 후보는 센 수에 들지 않는다
        counts = {label: len(items) for label, items in kinds.items() if items is not None}
        # 종류마다 응답이 빈 항목(null)을 줘서 뺀 수
        dropped = {
            '동': result.null_items('region_list'),
            '역': result.null_items('subway_list'),
            '대학': result.null_items('univ_list'),
            '단지': result.null_items('complex_list'),
            '분양': result.null_items('sale_in_lots_list'),
        }
        unknown = {label: dropped[label] > 0 or missing[label] > 0 for label in kinds}
        # 다방 웹은 받은 후보를 모두 보여 준다. 종류마다 앞 --limit 곳만 주므로 자른 종류가 있으면 알린다
        cut = [
            f'{label} 앞 {limit}곳' if unknown[label] else f'{label} {count}곳 중 {limit}곳'
            for label, count in counts.items() if count > limit
        ]
        if cut:
            notes.append(note(
                '일부', f"종류마다 다방 순서로 앞 {limit}곳만 보여 줍니다 ({', '.join(cut)}). 더 보려면 --limit 을 늘리세요 (최대 {LOCATIONS_MAX_LIMIT})",
            ))
        # 다방은 종류마다 50곳까지만 주고 다음 쪽을 받을 인자가 없다. 받은 수가 total 이라 한도에 찬 종류는 따로 알린다
        # (2026-11-29 리뷰·재현: '신'·'자이'·'강남' 검색에서 종류가 정확히 50곳인데 안내가 없었다). 빈 항목·뺀 후보도 한 자리로 센다
        capped = [label for label, count in counts.items() if count + dropped[label] + missing[label] >= LOCATIONS_MAX_LIMIT]
        if capped:
            notes.append(note(
                '참고',
                f"다방은 종류마다 후보를 {LOCATIONS_MAX_LIMIT}곳까지만 줘서 {LOCATIONS_MAX_LIMIT}곳이 찬 종류({', '.join(capped)})는 뒤에 더 있을 수 있습니다. "
                '찾는 곳이 없으면 이름을 더 자세히 주어 다시 찾으세요',
            ))
        keys = {'동': 'regions', '역': 'stations', '대학': 'universities', '단지': 'complexes', '분양': 'presales'}
        if sum(dropped.values()):
            # 빈 항목을 뺀 종류의 total 만 null 이라 그 칸을 짚는다 (`_locations_page`). 'total' 만 쓰면 모든 칸이 null 인 것처럼
            # 읽혔다 (2026-11-28 리뷰)
            unknown_keys = tuple(f'{keys[label]}.total' for label, count in dropped.items() if count)
            notes.append(null_items_note('다방 장소 검색', sum(dropped.values()), unknown_keys))
        if sum(missing.values()):
            lost = [label for label, count in missing.items() if count]
            detail = ', '.join(f'{label} {missing[label]}곳' for label in lost)
            lost_keys = ', '.join(f'{keys[label]}.total' for label in lost)
            notes.append(note(
                '제외',
                f'다방 장소 검색이 이름이나 번호(동 코드·단지 ID·분양 ID)를 주지 않은 후보 {sum(missing.values())}곳({detail})을 뺐습니다. '
                f'{lost_keys} 값은 알 수 없어 null 입니다. {UPDATE_MAYBE_NEEDED}',
            ))
        emit(
            {
                'query': query,
                'regions': _locations_page(regions, limit, unknown['동']),
                'stations': _locations_page(stations, limit, unknown['역']),
                'universities': _locations_page(universities, limit, unknown['대학']),
                'complexes': _locations_page(complexes, limit, unknown['단지']),
                'presales': _locations_page(presales, limit, unknown['분양']),
            },
            pretty,
            notes=notes,
        )
