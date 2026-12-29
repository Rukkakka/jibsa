"""피터팬 `jibsa peterpanz search locations` 명령: 장소·단지 후보."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
    csv_parts,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.peterpanz.common import SOURCE
from jibsa.cli.peterpanz.search.common import search_app
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    note,
    null_items_note,
)
from jibsa.core.result import OptionalPage
from jibsa.providers.peterpanz.api.client import PeterpanzClient
from jibsa.providers.peterpanz.service.location.location import (
    address_text,
    coordinate_of,
    search_locations,
)

from typing import (
    Annotated,
    Any,
)


# search locations 의 --limit 최대값. 단지는 피터팬이 주는 한도(`SEARCH_CANDIDATE_CAP`)와 같고, 동·역·대학은 피터팬이 다 주지만
# 짧은 검색어('역' 은 역 940곳)를 다 내면 맥락만 차지해 100곳에서 자른다 (자르면 `[일부]` 가 알린다)
LOCATIONS_MAX_LIMIT: int = 100
# 피터팬 검색창이 단지 후보만 100곳까지 준다 (2026-12-23 실측: 아파트·신림·자이 단지 후보 모두 100곳). 동·역·대학은 다 준다
# ('역' 역 940·대학 407곳, '동' 동 3,676곳). 다음 쪽을 받을 인자가 없다
SEARCH_CANDIDATE_CAP: int = 100

def _locations_page(items: list[dict[str, Any]], limit: int, unknown: bool) -> dict[str, Any]:
    """종류 하나의 후보를 작은 틀(페이지 칸 여섯 + items)로 만든다. 받은 수를 total 로 둔다.

    피터팬은 그 종류가 없으면 목록을 null 로 주고 응답 모델이 그것을 빈 목록으로 읽어, '종류 목록 없음' 과 '0건' 을 가릴 수 없다
    (그래서 `items` 가 null 인 갈래가 없다). 응답이 빈 항목(null)을 줬거나 이름·번호가 없는 후보를 뺐으면(`unknown`) 전체 수를 알 수
    없어 total 은 null 이다.
    """
    return OptionalPage[dict[str, Any]](
        total=None if unknown else len(items), total_approximate=False, limit=limit, has_more=len(items) > limit, items=items[:limit],
    ).model_dump(mode='json')

@search_app.command('locations')
def locations_command(
    query: Annotated[str, typer.Argument(help='동·역·대학·단지 이름 (예: 신림동, 신림역, 홍익대학교, 관악드림타운)')],
    limit: Annotated[
        int, typer.Option(min=1, max=LOCATIONS_MAX_LIMIT, help=f'종류마다 최대 후보 수 (최대 {LOCATIONS_MAX_LIMIT})'),
    ] = 10,
    pretty: PrettyOption = None,
) -> None:
    """이름으로 피터팬의 동(법정동)·역·대학·단지 후보를 찾는다 (요청 1회). 후보는 피터팬 순서 그대로다.

    complexes.items[].complex_id 를 jibsa peterpanz search listings apt --complex 에 넘긴다 (단지는 이름으로 못 찾는다).
    동·역·대학 이름은 search listings 에 넣는다. 같은 이름이 여럿이면(REGION_AMBIGUOUS) 동은 시·구를 붙이고
    ('강남구 신사동') 역은 결과의 좌표를 --lat/--lng 로 준다.

    예: jibsa peterpanz search locations 신림
        jibsa peterpanz search locations 관악드림타운
    """
    with handle_errors(SOURCE), PeterpanzClient() as client:
        result = search_locations(client, query)
        # 번호나 이름이 없는 후보는 내지 않고 센다 (위치 해석 `resolve_place` 가 그런 후보를 없는 것으로 보는 것과 맞춘다). 센 수는 `missing` 이다
        missing = {'동': 0, '역': 0, '대학': 0, '단지': 0}
        regions: list[dict[str, Any]] = []
        for region in result.region:
            if region.id is None or not region.title:
                missing['동'] += 1
                continue
            lat, lng = coordinate_of(region.location)
            regions.append({
                'name': region.title,
                'address': address_text(region.location.address if region.location else None),
                'lat': lat,
                'lng': lng,
            })
        stations: list[dict[str, Any]] = []
        for station in result.subway:
            if station.id is None or not station.title:
                missing['역'] += 1
                continue
            lat, lng = coordinate_of(station.location)
            stations.append({'name': station.title, 'lines': csv_parts(station.line or '') or None, 'lat': lat, 'lng': lng})
        universities: list[dict[str, Any]] = []
        for university in result.university:
            if university.id is None or not university.title:
                missing['대학'] += 1
                continue
            lat, lng = coordinate_of(university.location)
            universities.append({'name': university.title, 'lat': lat, 'lng': lng})
        complexes: list[dict[str, Any]] = []
        for complex_ in result.apt:
            if complex_.id is None or not complex_.title:
                missing['단지'] += 1
                continue
            complexes.append({
                'complex_id': complex_.id,
                'name': complex_.title,
                'address': address_text(complex_.location.address if complex_.location else None),
            })
        kinds = {'동': regions, '역': stations, '대학': universities, '단지': complexes}
        # 종류마다 응답이 빈 항목(null)을 줘서 뺀 수
        dropped = {
            '동': result.null_items('region'),
            '역': result.null_items('subway'),
            '대학': result.null_items('university'),
            '단지': result.null_items('apt'),
        }
        unknown = {label: dropped[label] > 0 or missing[label] > 0 for label in kinds}
        notes: list[str] = []
        # 단지 후보가 피터팬 한도에 찼는지. 빈 항목·뺀 후보도 한 자리로 센다 (동·역·대학은 피터팬이 자르지 않는다)
        complex_capped = len(complexes) + dropped['단지'] + missing['단지'] >= SEARCH_CANDIDATE_CAP
        # 피터팬 웹은 받은 후보를 모두 보여 준다. 종류마다 앞 --limit 곳만 주므로 자른 종류가 있으면 알린다
        cut = [
            f'{label} 앞 {limit}곳' if unknown[label] or (label == '단지' and complex_capped) else f'{label} {len(items)}곳 중 {limit}곳'
            for label, items in kinds.items() if len(items) > limit
        ]
        if cut:
            more = '이름을 더 자세히 주어 다시 찾으세요' if limit >= LOCATIONS_MAX_LIMIT else f'더 보려면 --limit 을 늘리세요 (최대 {LOCATIONS_MAX_LIMIT})'
            notes.append(note('일부', f"종류마다 피터팬 순서로 앞 {limit}곳만 보여 줍니다 ({', '.join(cut)}). {more}"))
        if complex_capped:
            notes.append(note(
                '참고',
                f'피터팬은 단지 후보를 {SEARCH_CANDIDATE_CAP}곳까지만 줘서 단지는 뒤에 더 있을 수 있습니다. '
                '찾는 곳이 없으면 이름을 더 자세히 주어 다시 찾으세요',
            ))
        keys = {'동': 'regions', '역': 'stations', '대학': 'universities', '단지': 'complexes'}
        if sum(dropped.values()):
            # 빈 항목을 뺀 종류의 total 만 null 이라 그 칸을 짚는다 (`_locations_page`)
            unknown_keys = tuple(f'{keys[label]}.total' for label, count in dropped.items() if count)
            notes.append(null_items_note('피터팬 장소 검색', sum(dropped.values()), unknown_keys))
        if sum(missing.values()):
            lost = [label for label, count in missing.items() if count]
            detail = ', '.join(f'{label} {missing[label]}곳' for label in lost)
            lost_keys = ', '.join(f'{keys[label]}.total' for label in lost)
            notes.append(note(
                '제외',
                f'피터팬 장소 검색이 이름이나 번호를 주지 않은 후보 {sum(missing.values())}곳({detail})을 뺐습니다. '
                f'{lost_keys} 값은 알 수 없어 null 입니다. {UPDATE_MAYBE_NEEDED}',
            ))
        emit(
            {
                'query': query,
                'regions': _locations_page(regions, limit, unknown['동']),
                'stations': _locations_page(stations, limit, unknown['역']),
                'universities': _locations_page(universities, limit, unknown['대학']),
                'complexes': _locations_page(complexes, limit, unknown['단지']),
            },
            pretty,
            notes=notes,
        )
