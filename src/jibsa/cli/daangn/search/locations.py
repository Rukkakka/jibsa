"""당근 `jibsa daangn search locations` 명령: 지역·역·대학·학교 후보 찾기."""

import logging
from collections.abc import Callable

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE
from jibsa.cli.daangn.search.common import (
    LatOption,
    LngOption,
    require_one_place,
    search_app,
)
from jibsa.core.errors import RegionNotFoundError
from jibsa.core.korean import quoted
from jibsa.core.notes import note, null_items_note
from jibsa.core.ratelimit import RateLimitedError
from jibsa.core.result import Page
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.common.constants import (
    COMPLEX_LIST_MAX_LIMIT,
    OPTIONAL_LOOKUP_ERRORS,
)
from jibsa.providers.daangn.service.common.models import region_name_parts
from jibsa.providers.daangn.service.common.response import (
    FeedQueryRejectedError,
    partial_failure_note,
    unpaged_note,
)
from jibsa.providers.daangn.service.complex.common import search_complex_candidates
from jibsa.providers.daangn.service.complex.constants import COMPLEX_CANDIDATE_LIMIT
from jibsa.providers.daangn.service.region.area import (
    map_query_rejected_error,
    region_by_coordinate,
    search_areas,
)
from jibsa.providers.daangn.service.region.common import has_location
from jibsa.providers.daangn.service.region.constants import (
    STATION_CANDIDATES,
    UNIVERSITY_CANDIDATES,
)
from jibsa.providers.daangn.service.region.station import (
    search_stations_counted,
    station_label,
    station_search_word,
)
from jibsa.providers.daangn.service.region.university import (
    search_universities,
    university_label,
)
from jibsa.providers.daangn.service.school.constants import SCHOOL_CANDIDATE_LIMIT
from jibsa.providers.daangn.service.school.school import search_school_candidates

from typing import Annotated, Any


logger = logging.getLogger(__name__)


@search_app.command('locations')
def region_command(
    query: Annotated[
        str | None,
        typer.Argument(help='지역·역·대학·학교·단지 이름 (예: 역삼동, 강남구, 역삼역, 연세대학교, 은마). --lat/--lng 를 주면 생략')
    ] = None,
    lat: LatOption = None,
    lng: LngOption = None,
    limit: Annotated[int, typer.Option(min=1, max=COMPLEX_LIST_MAX_LIMIT, help='최대 단지 후보 수 (다른 후보에는 적용하지 않음). 이름이 맞는 단지가 앞에 온다')] = COMPLEX_CANDIDATE_LIMIT,
    pretty: PrettyOption = None,
) -> None:
    """당근 웹 지도 검색창처럼 이름에 맞는 지역·지하철역·대학·초중고·단지 후보를 칸별로 준다 (기본 --limit 이면 요청 5회, 단지 후보 50곳마다 1회 더). 좌표면 그 동.

    결과의 이름을 그대로 다른 명령에 넘긴다: 지역은 search listings <지역>, 역은 --station, 대학은 --university,
    학교는 school, 단지는 complex_id 를 --complex·complex 에.
    """
    require_one_place(query, lat, lng, 'query', '지역·역·대학·학교·단지 이름')
    with handle_errors(SOURCE), DaangnClient() as client:
        if lat is not None and lng is not None:
            try:
                region = region_by_coordinate(client, lat, lng)
            except FeedQueryRejectedError:
                raise map_query_rejected_error('search locations', by='좌표') from None
            # 이름 경로의 지역 항목과 같은 칸·순서다. 당근이 시·도를 주지 않으면(`region_by_coordinate` 가 빈 글자로 채운 것) 모름이라 null 이다
            item: dict[str, Any] = {
                'level': '동', **region_name_parts(region.sido, region.sigungu, region.dong), 'region_id': region.region_id,
            }
            if not region.sido:
                item['sido'] = None
            emit({'lat': lat, 'lng': lng, 'regions': _page([item], total=1, has_more=False)}, pretty)
            return
        # 좌표가 없으면 require_one_place 가 이름을 요구했다
        assert query is not None
        keyword = query
        query = ' '.join(keyword.split())
        if not query:
            # 공백만 준 검색어는 요청 모델이 영어 메시지(INVALID_ARGUMENT)로 막는다. 다른 지역 이름 입력처럼 못 찾음과 사용법을 알린다
            # (`resolve_area` 의 빈 이름과 같다, 2026-11-19 리뷰)
            raise RegionNotFoundError(
                keyword,
                hint="지역·역·대학·학교·단지 이름(예: '역삼동', '강남구', '역삼역', '연세대학교', '은마')으로 다시 주세요",
            )
        # 웹 검색창처럼 검색어를 통째로 보낸다. 지역 검색은 띄어 쓴 이름도 받아 resolve_area(마지막 낱말로 찾고 앞 낱말로 좁힘)와
        # 같은 곳을 준다 (2026-11-12 실측: '강남구 신사동' → 서울특별시 강남구 신사동 1곳. 2026-11-12 리뷰 오탐)
        areas, more_areas, unusable_areas, empty_areas = search_areas(client, query)
        # 지역 후보 하나. 비어 있는 시·군·구(시·도·세종 동)·동(시·도·구)은 해당 없음이라 키를 뺀다 (`region_name_parts`)
        regions = _page(
            [
                {'level': area.level, **region_name_parts(area.name1, area.name2, area.name3), 'region_id': area.region_id}
                for area in areas
            ],
            # 서버가 다음 쪽이 있다고 하거나(True) 첫 쪽 페이지 정보가 없거나(None) 빈 항목을 뺐으면 전체 수를 모른다. 아니면 위치·ID 가 없어 뺀
            # 지역까지 받은 수가 전체다
            total=None if more_areas is not False or empty_areas else len(areas) + unusable_areas,
            has_more=more_areas,
        )
        notes: list[str] = []
        if more_areas:
            # 지역 검색은 100곳씩 받고 이 명령은 첫 쪽만 준다. 알리지 않으면 잘린 목록이 전부로 읽혀 찾는 지역이 당근에 없다고 볼 수
            # 있다 ('중구' 는 222곳, 2026-11-19 리뷰·실측). 대학·학교 칸의 안내와 같은 [일부] 다
            notes.append(note('일부', f'지역 후보는 앞 {len(areas) + unusable_areas}곳만 받았습니다. 시·도나 구 이름을 붙여 좁히세요'))
        elif more_areas is None:
            notes.append(unpaged_note('지역 후보', f'{len(areas) + unusable_areas}곳'))
        if unusable_areas:
            notes.append(note('제외', f'위치·ID·이름이 없거나 단계를 몰라 이름으로 찾을 수 없는 지역 후보 {unusable_areas}곳은 뺐습니다'))
        if empty_areas:
            notes.append(null_items_note('당근 지역 검색', empty_areas, ('regions.total',)))
        # 지역 칸 말고는 덤 후보라, 한 칸이 실패해도 다른 칸과 받은 후보는 돌려주고 notes 로 알린다 (search_complexes 와 같다).
        # 실패한 칸은 '후보 없음'([]) 이 아니라 모름(null) 이다. 요청 제한도 실패로 보고 그 칸을 null 로 두며, 다음 칸도 같은 제한에
        # 걸리므로 요청하지 않고 같은 이유로 알린다 (`_optional_section`). 요청 제한을 올리면 받은 지역 칸까지 잃었다 (2026-11-19 리뷰)
        limited: list[RateLimitedError] = []
        stations = _optional_section(notes, limited, '역 검색', '역 후보를', lambda: _station_candidates(client, query, notes))
        # 대학 칸도 검색어를 통째로 보낸다 (웹 검색창과 같다). --university(find_university)는 첫 낱말로 찾아 맞추지만, 통째로
        # 보내도 캠퍼스까지 붙인 이름을 찾아 두 길이 같은 캠퍼스를 준다 (2026-11-12 실측: '연세대학교 신촌캠퍼스'·'서울대학교
        # 관악캠퍼스' → 그 캠퍼스 1곳씩. 2026-11-12 리뷰 오탐)
        universities = _optional_section(
            notes, limited, '대학 검색', '대학 후보를', lambda: _university_candidates(client, query, notes),
        )
        schools = _optional_section(notes, limited, '학교 검색', '학교 후보를', lambda: _school_candidates(client, query, notes))
        if limited:
            notes.append(note('실패', partial_failure_note(limited[0], '단지 검색', '단지 후보를')))
            complexes = None
        else:
            found_complexes, complexes_more, complexes_total = search_complex_candidates(
                client, query, limit=limit, notes=notes, total_field='complexes.total',
            )
            complexes = None if found_complexes is None else _page(
                [candidate.model_dump() for candidate in found_complexes],
                total=complexes_total, has_more=complexes_more, limit=limit,
            )
        emit({
            'query': query,
            'regions': regions,
            'stations': stations,
            'universities': universities,
            'schools': schools,
            'complexes': complexes,
        }, pretty, notes=notes)


def _page(
    items: list[dict[str, Any]], *, total: int | None, has_more: bool | None, limit: int | None = None,
) -> dict[str, Any]:
    """`search locations` 의 칸 하나를 다른 목록 결과와 같은 작은 틀(페이지 칸 여섯 + `items`)로 만든다 (`emit` 이 칸 순서를 맞춘다)."""
    return Page[dict[str, Any]].of(items, total=total, has_more=has_more, limit=limit).model_dump(mode='json')


def _university_candidates(client: DaangnClient, query: str, notes: list[str]) -> dict[str, Any]:
    """`search locations` 의 대학 칸. 대학 검색이 받는 수(`UNIVERSITY_CANDIDATES`)만큼 다 와 잘렸을 수 있으면 `notes` 로 알린다. 위치 정보가
    없어 뺀 캠퍼스가 있으면 그것도 알린다.

    당근 대학 검색은 다음 쪽을 주지 않는다. 알리지 않으면 잘린 목록이 전부로 읽혀 뒤의 캠퍼스·대학원이 당근에 없다고 볼 수 있다
    (2026-11-13 리뷰: 20곳만 받던 때 고려대학교 23곳 중 치의학대학원 안암캠퍼스 등 3곳이 알림 없이 빠졌다). 다음 쪽을 달라는 인자가
    없고 100곳은 당근이 주는 최대라(2026-11-28 실측) 더 받을 길이 없으므로, 다 와도 `has_more` 는 false 이고 안내는 [일부] 가 아니라
    [참고] 다. `total` 은 위치 없는 캠퍼스를 빼기 전 받은 수다 (빈 항목을 뺐으면 셀 수 없어 null). 꽉 찬 목록의 total 을 정확한 수로
    낸다는 지적은 오탐이다 (리뷰 오탐 2026-11-28: 당근이 이보다 더 주지 않아 사이트가 보여 줄 수 있는 전부다).
    """
    found, cut, dropped = search_universities(client, query, notes)
    if cut:
        notes.append(note(
            '참고',
            f'당근 대학 검색은 {UNIVERSITY_CANDIDATES}곳까지만 줘서 {quoted(query, "이/가")} 들어간 대학을 당근 순서로 앞 {UNIVERSITY_CANDIDATES}곳만 '
            '봤습니다. 찾는 캠퍼스·대학원이 없으면 그 이름까지 붙여 다시 찾으세요',
        ))
    # 위치 정보가 없는 캠퍼스는 --university(`find_university`)가 그 주변을 찾을 수 없어 역 칸과 같이 뺀다 (`_station_candidates`)
    pois = [poi for poi in found if has_location(poi)]
    if len(pois) < len(found):
        notes.append(note('제외', f'위치 정보가 없는 캠퍼스 {len(found) - len(pois)}곳은 --university 로 찾을 수 없어 뺐습니다'))
    return _page(
        [
            {'name': university_label(poi), **({'address': poi.jibun_address} if poi.jibun_address else {})}
            for poi in pois
        ],
        total=None if dropped else len(found),
        has_more=False,
    )


def _school_candidates(client: DaangnClient, query: str, notes: list[str]) -> dict[str, Any]:
    """`search locations` 의 학교 칸. 첫 `SCHOOL_CANDIDATE_LIMIT` 곳에서 잘렸으면 `notes` 로 알린다.

    알리지 않으면 잘린 목록이 전부로 읽혀 찾는 학교가 당근에 없다고 볼 수 있다 ('중앙초등학교' 는 86곳, 2026-11-12 리뷰).
    """
    found, has_more, received, dropped = search_school_candidates(client, query)
    if has_more:
        notes.append(note(
            '일부',
            f'{quoted(query, "이/가")} 들어간 학교가 {SCHOOL_CANDIDATE_LIMIT}곳보다 많아 당근 순서로 앞 {SCHOOL_CANDIDATE_LIMIT}곳만 '
            '봤습니다. 이름이 그대로 같은 학교가 먼저 옵니다. 찾는 학교가 없으면 이름 앞에 지역을 붙여 다시 찾으세요',
        ))
    elif has_more is None:
        notes.append(unpaged_note('학교 후보', f'{received}곳'))
    if received > len(found):
        # 좌표 없는 학교는 웹 검색창처럼 뺀다(`_searchable`). 알리지 않으면 total 과 returned 가 왜 다른지 모른다 (2026-11-28 리뷰)
        notes.append(note('제외', f'위치 정보가 없는 학교 {received - len(found)}곳은 당근 웹 검색창처럼 뺐습니다'))
    if dropped:
        notes.append(null_items_note('당근 학교 검색', dropped, ('schools.total',)))
    return _page(
        [
            {'name': school.sch_nm, **({'address': school.sch_addr} if school.sch_addr else {}), 'school_code': school.sch_cd}
            for school in found
        ],
        # 서버가 다음 쪽이 있다고 하거나(True) 첫 쪽 페이지 정보가 없거나(None) 빈 항목을 뺐으면 전체 수를 모른다. 아니면 위치 없는 학교를 빼기 전 받은 수가 전체다
        total=None if has_more is not False or dropped else received,
        has_more=has_more,
    )


def _station_candidates(client: DaangnClient, query: str, notes: list[str]) -> dict[str, Any]:
    """`search locations` 의 역 칸. 위치 정보가 없는 역은 뺀다. `--station`(`find_station`)이 그 역의 주변을 찾을 수 없어서다.

    뺀 역이 있으면 `notes` 로 알린다. 알리지 않으면 이 목록의 역이 `--station` 에서 찾히지 않는 까닭을 모른다 (2026-11-19 리뷰).
    대학 칸(`_university_candidates`)도 같다. 당근이 주는 최대(`STATION_CANDIDATES`)만큼 다 오면 잘렸을 수 있어 [참고] 로 알린다.
    """
    found, dropped = search_stations_counted(client, query)
    if len(found) + dropped >= STATION_CANDIDATES:
        # 당근 역 검색은 받을 수·다음 쪽 인자가 없고 50곳이 최대라 더 받을 길이 없다. 알리지 않으면 잘린 목록이 전부로 읽힌다 (2026-11-29 리뷰·재현:
        # '서'·'대' 모두 50곳). 빈 항목도 당근이 준 한 자리로 센다. 대학 칸처럼 has_more 는 false 고 [일부] 가 아니라 [참고] 다
        # 당근에 보내는 검색어는 '역' 을 뗀 글자라(`station_search_word`) 입력이 아니라 그 글자가 들어간 역을 센다
        notes.append(note(
            '참고',
            f"당근 역 검색은 {STATION_CANDIDATES}곳까지만 줘서 {quoted(station_search_word(query), '이/가')} 들어간 역을 당근 순서로 앞 {STATION_CANDIDATES}곳만 "
            '봤습니다. 찾는 역이 없으면 역 이름을 더 길게 주어 다시 찾으세요',
        ))
    located = [station for station in found if has_location(station)]
    if len(located) < len(found):
        notes.append(note('제외', f'위치 정보가 없는 역 {len(found) - len(located)}곳은 --station 으로 찾을 수 없어 뺐습니다'))
    if dropped:
        notes.append(null_items_note('당근 역 검색', dropped, ('stations.total',)))
    # 당근 역 검색은 다음 쪽을 주지 않고 50곳(`STATION_CANDIDATES`)까지만 줘, 한도에 차면 위 [참고] 로 알린다. total 은 위치 없는 역을 빼기 전
    # 받은 수다. 빈 항목을 뺐으면 셀 수 없다
    return _page(
        [{'name': station_label(station)} for station in located], total=None if dropped else len(found), has_more=False,
    )


def _optional_section(
    notes: list[str],
    limited: list[RateLimitedError],
    what: str,
    subject: str,
    fetch: Callable[[], dict[str, Any]],
) -> dict[str, Any] | None:
    """`search locations` 의 덤 칸 하나. 실패하면 None(모름)과 그 이유를 `notes` 에 남긴다.

    빈 목록으로 두면 그 이름의 역·대학·학교가 없다는 뜻으로 읽혀 None 이다 (값이 없을 때의 규칙, 2026-11-12 리뷰). 요청 제한도 다른
    실패와 같다 (단지 칸 `search_complexes` 와 같은 결과 모양). 앞 칸이 요청 제한에 걸렸으면(`limited`) 이 칸도 같은 제한에 걸리므로
    요청하지 않고 같은 이유로 알린다. 요청 제한에 걸리면 그 예외를 `limited` 에 남겨 다음 칸에 알린다.
    """
    if limited:
        notes.append(note('실패', partial_failure_note(limited[0], what, subject)))
        return None
    try:
        return fetch()
    except OPTIONAL_LOOKUP_ERRORS as exc:
        logger.warning('daangn %s failed (%s); continuing without it', what, exc)
        if isinstance(exc, RateLimitedError):
            limited.append(exc)
        notes.append(note('실패', partial_failure_note(exc, what, subject)))
        return None
