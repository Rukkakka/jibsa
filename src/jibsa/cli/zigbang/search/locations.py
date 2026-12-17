"""직방 `jibsa zigbang search locations` 명령: 장소 후보."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE
from jibsa.cli.zigbang.search.common import search_app
from jibsa.core.address import normalize_address
from jibsa.core.notes import more_hint, note, null_items_note
from jibsa.core.result import Page
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.api.models.response.common import ZigbangSearchItemModel
from jibsa.providers.zigbang.service.common.text import text_or_none
from jibsa.providers.zigbang.service.complex.constants import LOCATIONS_MAX_LIMIT
from jibsa.providers.zigbang.service.complex.info import search_regions_and_complexes
from jibsa.providers.zigbang.service.complex.models.info import ZigbangComplexCandidate

from typing import Annotated, Any


def _region_row(item: ZigbangSearchItemModel) -> dict[str, Any]:
    """지역·역·학교 후보 한 줄. 법정동코드는 지역(address) 결과만 가진다 (역·학교·대학교는 해당 없음이라 키가 없다).

    지역인데 직방이 코드를 주지 않았으면(빈 글자 포함) 모름이라 null 이다.
    """
    row: dict[str, Any] = {
        'type': item.type,
        'name': item.name,
        'address': normalize_address(item.description),
        'lat': item.lat,
        'lng': item.lng,
    }
    if item.type == 'address':
        row['legal_division_code'] = text_or_none(item.source.legal_division_code) if item.source else None
    return row


@search_app.command('locations')
def locations_command(
    query: Annotated[str, typer.Argument(help='지역·역·학교·단지 이름 (예: 역삼동, 강남역, 디에이치퍼스티어아이파크)')],
    limit: Annotated[int, typer.Option(min=1, max=LOCATIONS_MAX_LIMIT, help='지역·단지 후보 각각의 최대 결과 수')] = 120,
    pretty: PrettyOption = None,
) -> None:
    """지역/역 이름을 좌표와 법정동코드로 바꾸고, 이름이 맞는 아파트 단지·오피스텔 건물 후보도 찾는다.

    complexes.items[].complex_id 를 jibsa zigbang complex·search listings --complex 에 넘긴다. 직방 검색은 예전 이름·별칭으로도
    맞추므로 주소·세대수를 보고 원하는 단지인지 확인한다.

    예: jibsa zigbang search locations 디에이치퍼스티어아이파크
    """
    with handle_errors(SOURCE), ZigbangClient() as client:
        found = search_regions_and_complexes(client, query, limit=limit)
        regions, complexes = found.regions, found.complexes
        items = regions[:limit]
        shown = complexes[:limit]
        region_page = Page[dict[str, Any]].of(
            [
                _region_row(item) for item in items
            ],
            total=found.region_total,
            has_more=len(regions) > limit,
            limit=limit,
        )
        complex_page = Page[ZigbangComplexCandidate].of(
            shown, total=found.complex_total, has_more=len(complexes) > limit, limit=limit,
        )
        # 자른 종류가 있으면 [일부] 로 알린다
        cut = [
            f'{name} {page.total}곳 중 {limit}곳' if page.total is not None else f'{name} 앞 {limit}곳'
            for name, page in (('지역', region_page), ('단지', complex_page))
            if page.has_more
        ]
        notes = [note(
            '일부',
            f"종류마다 직방 순서로 앞 {limit}곳만 보여 줍니다 ({', '.join(cut)}). {more_hint(limit, LOCATIONS_MAX_LIMIT, None)}",
        )] if cut else []
        # 좌표를 주지 않아 뺀 지역 후보는 total 에는 세고 목록에서만 뺀다 (단지 후보는 좌표를 내지 않아 빼지 않는다)
        if found.no_coordinate_regions:
            notes.append(note(
                '제외', f'직방이 좌표를 주지 않은 지역 후보 {found.no_coordinate_regions}곳은 위치를 줄 수 없어 뺐습니다',
            ))
        # 오피스텔 응답에서 빈 항목을 뺐으면 지역·단지 total 이, 아파트 응답에서 뺐으면 단지 total 만 모른다
        if found.officetel_null_items:
            notes.append(null_items_note('직방 오피스텔 검색', found.officetel_null_items, ('results.total', 'complexes.total')))
        if found.apt_null_items:
            notes.append(null_items_note('직방 아파트 검색', found.apt_null_items, ('complexes.total',)))
        emit(
            {
                'query': query,
                # 리뷰 오탐 (2026-11-25): 직방 results 는 주소·역·학교 후보가 섞여(type) 용어집이 regions 로 바꾸는 '지역만 담은 results' 가 아니다 (다방은 지역 regions·역 stations 를 나눠 준다)
                'results': region_page.model_dump(mode='json'),
                'complexes': complex_page.model_dump(mode='json'),
            },
            pretty,
            notes=notes,
        )
