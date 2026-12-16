"""위치 찾기의 조회·변환 함수. 모델은 같은 폴더의 models 에 있다."""
import re
from collections.abc import Callable

from jibsa.core.address import (
    CITY_NAMES_NOT_SIDO,
    SIDO_OFFICIAL_NAMES,
    normalize_address,
)
from jibsa.core.errors import (
    JibsaError,
    RegionAmbiguousError,
    RegionNotFoundError,
)
from jibsa.core.geo import MultiPolygon
from jibsa.core.korean import (
    full_legal_division_code,
    legal_dong_hint,
    particle,
)
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.common import DabangBboxModel
from jibsa.providers.dabang.api.models.request.region import (
    DabangGeojsonRegionRequestParameterModel,
    DabangLocColumn,
    DabangLocSearchV5RequestParameterModel,
    DabangRegionCitiesV5RequestParameterModel,
    DabangRegionStatesV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.response.common import DabangLocationModel
from jibsa.providers.dabang.api.models.response.region import (
    DabangLocSearchResultModel,
    DabangRegionModel,
)
from jibsa.providers.dabang.service.common.bbox import bbox_of
from jibsa.providers.dabang.service.common.constants import UPSTREAM_MISSING_HINT
from jibsa.providers.dabang.service.common.models import (
    DabangPlace,
    DabangPlaceResult,
)
from jibsa.providers.dabang.service.region.constants import (
    AMBIGUOUS_CANDIDATES,
    DISTRICT_PATTERN,
    DONG_ONLY_HINT,
    DONG_SCOPE_HINT,
    LOC_SEARCH_MAX,
    LOCATIONS_QUERY_HINT,
    NATIONAL_NAMES,
    PLACE_CANDIDATES,
    PLACE_CAPPED_TEXT,
    PLACE_CONTEXT_HINT,
    PLACE_NEAR_HINT,
    PLACE_PICK_HINT,
    PLACE_UNKNOWN_TEXT,
    REGION_HINT,
    REGION_LIST_UNKNOWN_TEXT,
    SCOPE_HINT,
    STATE_DONG_HINT,
    STATE_PLACE_HINT,
    STATE_STATION_HINT,
    STATION_ONLY_HINT,
)
from jibsa.providers.dabang.service.region.models import (
    DabangDong,
    DabangScope,
)

from typing import (
    Literal,
    NamedTuple,
    TypeVar,
)


_T = TypeVar('_T')


class _Dong(NamedTuple):
    """쓸 수 있는 동 후보. 번호·좌표가 모두 있는 줄만 이 꼴이 된다 (`_candidates`)."""

    name: str
    full_name: str | None
    code: str
    gid: int
    lat: float
    lng: float


class _Spot(NamedTuple):
    """쓸 수 있는 역·대학 후보. 번호·좌표가 모두 있는 줄만 이 꼴이 된다 (`_candidates`)."""

    name: str
    id: int
    lat: float
    lng: float
    # 그 역(대학)이 있는 동의 다방 동 번호 (장소 검색의 동 `gid` 와 같은 번호, 2026-12-15 실측)
    region_gid: int | None
    # 역의 노선 이름 (대학은 빈 목록)
    lines: list[str]
    # 역 검색 반경 (m, 대학은 None)
    radius: int | None


class _Candidates(NamedTuple):
    """장소 검색 결과에서 쓸 수 있는 후보와 후보 목록이 다 오지 않았을 가능성 (이 명령이 받는 종류만 센다. 종류 이름은 '동'·'역'·'대학')."""

    regions: list[_Dong]
    stations: list[_Spot]
    univs: list[_Spot]
    # 목록에 빈 항목이 왔거나 번호·좌표가 빈 후보를 뺀 종류
    unknown: frozenset[str]
    # 다방이 주는 상한(`LOC_SEARCH_MAX`)까지 찬 종류
    capped: frozenset[str]


class _Option(NamedTuple):
    """고르거나 물을 후보 하나. `shown` 은 후보 목록에 보일 글자, `example` 은 그 후보를 다시 줄 이름이다."""

    kind: Literal['dong', 'station', 'university']
    shown: str
    example: str
    place: DabangPlace


class _Match(NamedTuple):
    """검색어와 이름이 맞는 후보. 모두 다방 순서이고 `candidates` 는 종류 순(동 → 역 → 대학)이다."""

    # 이름이 똑같은 후보 (이 명령이 받는 종류)
    same: list[_Option]
    # '○가' 로 나뉜 동
    ga: list[_Option]
    # 이름이 똑같지는 않은 후보 (역 이름에 '역' 을 붙이면 같은 곳, 앞부분만 맞는 대학). 보이기만 하고 고르지 않는다
    near: list[_Option]
    candidates: list[_Option]
    # 이 명령이 받지 않는 종류의 후보 (`only` 가 있을 때만)
    others: list[_Option]
    # 이름이 같은 후보 없이 앞부분이 맞는 대학이 하나뿐이고 동·역 후보도 없을 때 그 대학
    lone_univ: _Option | None
    # 앞 낱말의 동에 있는지 모르는 후보가 이 명령이 받는 후보에 있다
    unsure: bool


def _with(hint: str, extra: str | None) -> str:
    """hint 뒤에 '. ' 로 문장 하나를 잇는다 (없으면 그대로)."""
    return f'{hint}. {extra}' if extra else hint


def search_locations(
    client: DabangClient, query: str, columns: list[DabangLocColumn] | None = None,
) -> DabangLocSearchResultModel:
    """다방 장소 검색 (동·역·대학·단지, `columns` 를 주면 그 종류만. 요청 1회).

    다방은 괄호가 든 검색어에 0건을 준다 ('연세대학교(원주캠퍼스)' 0건, '연세대학교 원주캠퍼스' 는 그 캠퍼스가 첫 후보,
    2026-10-25 실측). 결과에 나온 이름을 그대로 다시 넣어도 찾도록 괄호를 띄어 보낸다.

    Raises:
        JibsaError: 검색어가 비었거나 괄호·공백뿐일 때 (INVALID_ARGUMENT, 요청 전), 다방이 `result` 를 주지 않았을 때
            (UPSTREAM_ERROR. 0건이어도 `result` 는 오고 종류마다 빈 목록이다).
    """
    keyword = _without_parens(query)
    if not keyword:
        raise JibsaError(code='INVALID_ARGUMENT', message='검색어가 비었습니다', hint=LOCATIONS_QUERY_HINT)
    parameter = DabangLocSearchV5RequestParameterModel(search_keyword=keyword)
    if columns:
        parameter = parameter.model_copy(update={'column_list': columns})
    response = client.run_request_loc_search_v5(parameter)
    if response.result is None:
        raise JibsaError(code='UPSTREAM_ERROR', message='다방이 장소 검색 결과를 주지 않았습니다', hint=UPSTREAM_MISSING_HINT)
    return response.result


def _without_parens(text: str) -> str:
    """괄호를 띄어 쓴 꼴 ('연세대학교(원주캠퍼스)' → '연세대학교 원주캠퍼스'). 다방은 괄호가 든 검색어에 0건을 준다."""
    return ' '.join(re.sub(r'[()]', ' ', text).split())


def _coordinates(location: DabangLocationModel | None) -> tuple[float, float] | None:
    """후보 좌표 (위도, 경도). 좌표 칸이 하나라도 비면 None 이다. (0, 0) 으로 채우지 않고 그 후보를 쓰지 않는다 (거리·반경 사각형이 엉뚱해진다).

    장소 검색은 동·역·대학·단지마다 좌표를 준다 (2026-10-25 실측: 검색 17번, 1,383곳 모두). 응답 모델만 없을 때를 받는다.
    """
    if location is None or location.lat is None or location.lng is None:
        return None
    return location.lat, location.lng


def place_of_region(region: _Dong) -> DabangPlace:
    # 세종은 다방 전체 이름에 시를 한 번 더 넣는다 ('세종특별자치시 세종 다솜동', 2026-10-25 실측). 정규화하지 않으면 출력이
    # 다른 소스와 다르고, 분양을 주소 앞부분으로 거를 때 정규화한 분양 주소('세종특별자치시 다솜동 …')와 맞지 않아 모두 빠진다
    return DabangPlace(
        kind='dong',
        name=region.name,
        address=normalize_address(region.full_name),
        lat=region.lat,
        lng=region.lng,
        legal_division_code=full_legal_division_code(region.code),
        code=region.code,
        gid=region.gid,
    )


def _matches_context(full_name: str | None, words: list[str], *, widen_city: bool = False) -> bool:
    """'강남구 신사동' 의 앞 낱말(시·도·구·시)이 후보의 전체 이름에 모두 들었는지. 시·도는 줄여 써도 된다 ('서울 신사동').

    시·도 넓히기는 `state_name` 으로 한다. '광주시' 를 시·도 표대로 전남광주통합특별시로 넓히면 '광주시 송정동' 이 경기도
    광주시 송정동과 광산구 송정동 둘에 맞아 REGION_AMBIGUOUS 로 끝났다 (2026-10-28 실측). `widen_city` 면 '광주시' 도
    시·도 표대로 넓힌다 (`_in_context`).
    """
    parts = (full_name or '').split()
    return all(
        word in parts or (SIDO_OFFICIAL_NAMES.get(word) if widen_city else state_name(word)) in parts for word in words
    )


def _in_context(items: list[_T], words: list[str], full_name_of: Callable[[_T], str | None]) -> list[_T]:
    """앞 낱말(`words`)에 맞는 동. '광주시' 는 경기도 광주시로 먼저 맞춰 보고, 맞는 동이 없을 때만 옛 광주광역시로 본다.

    네이버 `regions` 와 같은 규칙이다 (한 단어 '광주시' 만 경기도 광주시, 경기도 광주시에 없는 구를 붙이면 전남광주통합특별시).
    경기도 광주시로만 맞추면 '광주시 광산구 송정동' 이 REGION_NOT_FOUND, search sales '광주시 광산구' 가 REGION_NOT_SUPPORTED
    로 끝났다 (2026-10-30 실측: 넓히면 광산구 송정동, 광산구 분양 8곳)

    Args:
        full_name_of: 동 후보에서 시·도부터 이은 이름을 꺼내는 함수.
    """
    return (
        [item for item in items if _matches_context(full_name_of(item), words)]
        or [item for item in items if _matches_context(full_name_of(item), words, widen_city=True)]
    )


def _words(query: str, hint: str) -> list[str]:
    """검색어의 낱말. 비었거나 괄호·공백뿐이면 INVALID_ARGUMENT (다방은 괄호를 띄어 보내므로 괄호만 주면 빈 검색어다)."""
    if not _without_parens(query).split():
        raise JibsaError(code='INVALID_ARGUMENT', message='검색어가 비었습니다', hint=hint)
    return query.split()


def _place_hint(only: Literal['dong', 'station'] | None, text: str) -> str:
    """`resolve_places` 의 찾지 못함·빈 검색어 hint. 그 명령이 받는 종류만 권한다 (2026-12-14 리뷰: 동만 받는 명령에 역·좌표를 권했다)."""
    if only == 'station':
        return STATION_ONLY_HINT
    return legal_dong_hint(text) or (DONG_ONLY_HINT if only == 'dong' else REGION_HINT)


def _wanted_labels(only: Literal['dong', 'station'] | None) -> tuple[str, ...]:
    """이 명령이 받는 종류 ('동'·'역'·'대학' 순)."""
    if only == 'dong':
        return ('동',)
    if only == 'station':
        return ('역',)
    return ('동', '역', '대학')


def _candidates(result: DabangLocSearchResultModel, only: Literal['dong', 'station'] | None) -> _Candidates:
    """장소 검색 결과에서 쓸 수 있는 후보를 가린다. 동은 이름·`code`·`gid`·좌표가, 역·대학은 이름·`id`·좌표가 있어야 하고 없는
    줄은 뺀다 (2026-12-14 결정: 그 줄을 가리키는 칸이 비면 그 줄을 뺀다. 이름은 고르는 기준이라 비면 고를 수 없다).

    Raises:
        JibsaError: 이 명령이 받는 종류의 목록을 다방이 주지 않았을 때 (UPSTREAM_ERROR). 받지 않는 종류의 목록은 빈 목록으로 본다.
    """
    wanted = _wanted_labels(only)
    lists = {'동': result.region_list, '역': result.subway_list, '대학': result.univ_list}
    missing = [label for label in wanted if lists[label] is None]
    if missing:
        raise JibsaError(
            code='UPSTREAM_ERROR', message=f"다방이 장소 검색의 {'·'.join(missing)} 목록을 주지 않았습니다", hint=UPSTREAM_MISSING_HINT,
        )
    dropped = {'동': 0, '역': 0, '대학': 0}
    regions: list[_Dong] = []
    for region in result.region_list or []:
        region_at = _coordinates(region.location)
        if not region.name or not region.code or region.gid is None or region_at is None:
            dropped['동'] += 1
            continue
        regions.append(_Dong(region.name, region.full_name, region.code, region.gid, region_at[0], region_at[1]))
    stations: list[_Spot] = []
    for station in result.subway_list or []:
        station_at = _coordinates(station.location)
        if not station.name or station.id is None or station_at is None:
            dropped['역'] += 1
            continue
        lines = [line.full_name for line in station.line_list if line.full_name]
        stations.append(_Spot(station.name, station.id, station_at[0], station_at[1], station.region_gid, lines, station.radius))
    univs: list[_Spot] = []
    for univ in result.univ_list or []:
        univ_at = _coordinates(univ.location)
        if not univ.name or univ.id is None or univ_at is None:
            dropped['대학'] += 1
            continue
        univs.append(_Spot(univ.name, univ.id, univ_at[0], univ_at[1], univ.region_gid, [], None))
    nulls = {
        '동': result.null_items('region_list'), '역': result.null_items('subway_list'), '대학': result.null_items('univ_list'),
    }
    sizes = {'동': len(result.region_list or []), '역': len(result.subway_list or []), '대학': len(result.univ_list or [])}
    return _Candidates(
        regions, stations, univs,
        unknown=frozenset(label for label in wanted if nulls[label] > 0 or dropped[label] > 0),
        capped=frozenset(label for label in wanted if sizes[label] + nulls[label] >= LOC_SEARCH_MAX),
    )


def _near_context(
    rows: list[_Spot], context: list[str], in_context_gids: set[int], listed_gids: set[int],
) -> tuple[list[_Spot], bool]:
    """앞 낱말을 준 역·대학 후보. 앞 낱말에 맞는 동(`in_context_gids`)에 있는 후보를 먼저 보고, 없으면 다른 곳의 동이라고 확인된
    후보(장소 검색 동 목록에 있지만 앞 낱말에 맞지 않는 동, `listed_gids`)만 뺀다. 동 번호를 모르면 남기되 확인되지 않은 것으로
    돌려줘, `_match` 가 고르지 않고 묻게 한다 (2026-12-14 리뷰: '양평군 양평역' 이 앞 낱말을 버려 5호선 양평역으로 골라졌다).

    Returns:
        (후보, 앞 낱말의 동에 있다고 확인됐는지). 앞 낱말이 없거나 그 동에 든 후보가 있으면 확인됨이다.
    """
    if not context:
        return rows, True
    inside = [row for row in rows if row.region_gid in in_context_gids]
    if inside:
        return inside, True
    return [row for row in rows if row.region_gid is None or row.region_gid not in listed_gids], False


def _dong_option(dong: _Dong) -> _Option:
    shown = normalize_address(dong.full_name) or dong.name
    return _Option('dong', shown, shown, place_of_region(dong))


def _spot_option(spot: _Spot, kind: Literal['station', 'university']) -> _Option:
    if kind == 'station':
        shown = f"{spot.name} ({', '.join(spot.lines) or '노선 모름'})"
        place = DabangPlace(kind='station', name=spot.name, lat=spot.lat, lng=spot.lng, place_id=spot.id, radius_m=spot.radius)
    else:
        shown = spot.name
        place = DabangPlace(kind='university', name=spot.name, lat=spot.lat, lng=spot.lng, place_id=spot.id)
    return _Option(kind, shown, spot.name, place)


def _match(found: _Candidates, text: str, words: list[str], only: Literal['dong', 'station'] | None) -> _Match:
    """검색어(`text`, 낱말 `words`)와 이름이 맞는 후보. 이름이 똑같은 후보와 '○가' 동·'역' 을 붙이면 같은 역·앞부분이 맞는 대학을 가른다.

    다방은 같은 이름의 역을 '양평역'·'양평역(중앙선)' 처럼 괄호로 가르고(2026-11-13 실측), 캠퍼스를 '연세대학교(원주캠퍼스)' 처럼
    이름으로 가른다 (2026-11-14 대학 28개 이름 검색에 이름이 똑같은 대학 없음). 띄어 쓴 캠퍼스 이름('연세대학교 원주캠퍼스')은 낱말
    하나로는 맞지 않아 검색어 전체를 괄호 뺀 이름과 견준다 (2026-10-28 실측: 마지막 낱말 '원주캠퍼스' 로만 견줘 REGION_NOT_FOUND 였다).
    """
    last, context = words[-1], words[:-1]
    spaced = _without_parens(text)
    regions = _in_context(found.regions, context, lambda dong: dong.full_name)
    inside = {dong.gid for dong in regions}
    # 전체 이름이 없는 동은 다른 곳의 동이라고 확인할 수 없어 뺀다 (그 동에 든 역은 확인되지 않은 후보가 된다)
    listed = {dong.gid for dong in found.regions if dong.full_name is not None}
    stations, stations_sure = _near_context(found.stations, context, inside, listed)
    univs, univs_sure = _near_context(found.univs, context, inside, listed)

    split = re.compile(re.escape(last) + r'\d+가')
    region_same = [dong for dong in regions if dong.name == last]
    region_ga = [dong for dong in regions if split.fullmatch(dong.name)]
    station_same = [
        station for station in found.stations
        if _without_parens(station.name) == spaced or (stations_sure and station in stations and station.name == last)
    ]
    if stations_sure and not station_same and context and last.endswith('역'):
        station_same = [station for station in stations if station.name.startswith(f'{last}(')]
    station_near = [station for station in stations if station.name == f'{last}역'] if not last.endswith('역') else []
    # 앞 낱말의 동에 있는지 모르는 같은 이름 역 (괄호로 갈린 이름 포함). 대신 고르지 않고 묻는다
    station_unsure = (
        [] if stations_sure
        else [station for station in stations if station.name == last or station.name.startswith(f'{last}(')]
    )
    univ_same = [
        univ for univ in found.univs
        if _without_parens(univ.name) == spaced or (univs_sure and univ in univs and univ.name == last)
    ]
    univ_near = [univ for univ in univs if univ.name.startswith(last) and univ not in univ_same]

    takes_dong, takes_station, takes_univ = only != 'station', only != 'dong', only is None
    same = (
        [_dong_option(dong) for dong in region_same if takes_dong]
        + [_spot_option(station, 'station') for station in station_same if takes_station]
        + [_spot_option(univ, 'university') for univ in univ_same if takes_univ]
    )
    ga = [_dong_option(dong) for dong in region_ga if takes_dong]
    near = (
        [_spot_option(station, 'station') for station in station_near + station_unsure if takes_station]
        + [_spot_option(univ, 'university') for univ in univ_near if takes_univ]
    )
    hits = (
        [_dong_option(dong) for dong in found.regions if takes_dong and (dong in region_same or dong in region_ga)]
        + [
            _spot_option(station, 'station') for station in found.stations
            if takes_station and (station in station_same or station in station_near or station in station_unsure)
        ]
        + [
            _spot_option(univ, 'university') for univ in found.univs
            if takes_univ and (univ in univ_same or univ in univ_near)
        ]
    )
    others: list[_Option] = []
    if only == 'dong':
        others = (
            [_spot_option(station, 'station') for station in station_same + station_near + station_unsure]
            + [_spot_option(univ, 'university') for univ in univ_same + univ_near]
        )
    elif only == 'station':
        others = (
            [_dong_option(dong) for dong in region_same + region_ga]
            + [_spot_option(univ, 'university') for univ in univ_same + univ_near]
        )
    # 빈 항목·50곳 한도로 빠진 후보가 있으면 동·역이 없다거나 대학이 하나뿐이라고 할 수 없다. 전체 이름을 다시 주면 이름이 똑같은
    # 후보로 골라지니 막아도 빠져나갈 길이 있다 (2026-12-16 리뷰)
    lone_univ = (
        _spot_option(univ_near[0], 'university')
        if only is None and not same and not ga and len(univ_near) == 1 and not regions and not stations and univs_sure
        and not found.unknown and not found.capped else None
    )
    unsure = (takes_station and bool(station_unsure)) or (
        takes_univ and not univs_sure and any(univ.name == last for univ in univs)
    )
    return _Match(same, ga, near, hits, others, lone_univ, unsure)


def _unpicked(place: DabangPlace, count: int, text: str) -> DabangPlace:
    """`only` 와 다른 종류의 후보가 여럿일 때 돌려주는 첫 후보에는 사용자가 준 이름(`text`)을 붙인다. 부른 쪽 에러 문구에 고르지도
    않은 첫 후보 이름('역 이름이 아닙니다: 성수동1가')이 아니라 준 이름('성수동')이 찍히게 한다."""
    # 리뷰 오탐 (2026-11-14, 근거 고침 2026-11-20): 이름을 바꾼 place 가 조회·출력에 쓰이는 일은 없다. only 를 주는 곳은
    # resolve_dong·_dong_scope·CLI station-prices 셋이고 모두 돌려받은 종류를 바로 INVALID_ARGUMENT 로 거절한다 (resolve_dong
    # 을 쓰는 명령은 region-info·region-popular-listings·region-hot-places·search schools 넷). 종류 에러를 여기서 내면 부른 쪽마다 다른
    # 문구·hint(동네정보는 역 둘레 안내, 범위는 범위 hint)를 잃는다. 종류 검사(동이면서 gid 있음)가 resolve_dong 과
    # _dong_scope 에 한 줄씩 있는 것도 같은 이유로 둔다: 거절 문구·hint 가 호출마다 달라 합치려면 문구를 인자로 받는 함수가
    # 되고 조건 한 줄만 아낀다
    return place.model_copy(update={'name': text}) if count > 1 else place


def resolve_places(
    client: DabangClient,
    query: str,
    *,
    searched: DabangLocSearchResultModel | None = None,
    only: Literal['dong', 'station'] | None = None,
) -> DabangPlace:
    """이름을 다방에서 찾을 위치 하나로 바꾼다 (동·역·대학).

    고르는 때는 이름이 정확히 같은 후보가 하나뿐이고(동·역·대학을 통틀어, 앞 낱말을 줬으면 그에 맞는 후보만 센다) 같은 이름의
    '○가' 동이 없을 때다. 역은 '역' 까지 준 이름이 후보 이름과 같을 때만 같은 이름이다. 대학 앞부분('이화여자대' → 이화여자대학교)은
    대학 후보가 하나뿐이고 장소 검색이 동·역을 하나도 주지 않았으며 빠진 후보(빈 항목·50곳 한도)가 없을 때만 고른다 ('서울대' 는 대학이 셋이고 역도 와서 묻는다). 앞 낱말을 줬는데 역·대학이 그 동에 있는지 모르면(동 번호가 없거나 장소 검색 동
    목록에 없음) 이름이 똑같아도 고르지 않고 묻는다. 그 밖에는 고르지 않고 후보를 보이며 REGION_AMBIGUOUS 로 묻는다. 시·도·전국
    이름은 REGION_NOT_SUPPORTED 로 막는다. 다방 웹은 어떤 검색어에서도 후보를 대신 고르지 않고 후보 목록만 보인다 (2026-12-14
    캡처: 번들 web.D7OV2Dzl.js `Bt()`·`tr`·`Qt`, debounce-chunk `ae()`). jibsa 는 이름이 똑같은 후보가 하나뿐일 때만 고른다.

    Args:
        searched: 같은 이름으로 이미 받은 장소 검색 결과. 주면 다시 묻지 않는다.
        only: 그 종류만 받는 명령이 준다 (동네정보·인기 매물은 'dong', 역 둘레 평균 매물가는 'station'). 받지 않는 종류의 후보뿐이면
            고르라고 알리지 않고 그 첫 후보를 돌려준다. 후보 하나를 골라 다시 줘도 그 명령이 받지 못하기 때문이다
            (2026-11-13 리뷰: `region-info 연세대` 가 대학을 고르라고 한 뒤 '동 이름만 받는다' 로 막았다). 부른 쪽이 종류를
            보고 INVALID_ARGUMENT 로 막으므로 이 첫 후보로 조회하는 일은 없다. Defaults to None (모든 종류를 받는다).

    Raises:
        RegionAmbiguousError: 이름이 같은 동이 여러 곳일 때, '○가' 로 나뉜 동·같은 이름의 역·'역' 을 붙이면 같은 역·앞부분이 맞는
            대학이 있어 하나로 정할 수 없을 때. 장소 검색 목록에 빈 항목이 있거나 종류가 50곳 차면 후보 수는 null 이다.
        JibsaError: 검색어가 비었을 때 (INVALID_ARGUMENT), 전국·시·도·시·군·구 이름일 때 (다방은 시·도·시·군·구 전체를 찾지
            못한다, REGION_NOT_SUPPORTED), 다방이 장소 검색 결과나 이 명령이 받는 종류의 목록을 주지 않았을 때 (UPSTREAM_ERROR).
        RegionNotFoundError: 찾지 못했을 때.
    """
    text = query.strip()
    words = _words(text, _place_hint(only, text))
    if is_national_or_state(text):
        whole = '전국을 한 번에' if text in NATIONAL_NAMES else '시·도 전체를'
        hint = {'dong': STATE_DONG_HINT, 'station': STATE_STATION_HINT}.get(only or '', STATE_PLACE_HINT)
        raise JibsaError(code='REGION_NOT_SUPPORTED', message=f"다방은 {whole} 찾지 못합니다: '{text}'", hint=hint)
    result = searched if searched is not None else search_locations(client, text)
    found = _candidates(result, only)
    matched = _match(found, text, words, only)
    # 빈 항목·50곳 한도는 이름이 똑같은 후보 고르기를 막지 않는다 (앞부분 대학만 막는다, _match 의 lone_univ). 막으면 후보 이름을 그대로 다시 줘도 또 물어 빠져나갈 길이 없다 (동만 받는 명령은
    # 좌표로도 못 비킨다, 2026-12-15 결정). 물을 때만 후보 수를 모름(null)으로 두고 hint 끝에 안내를 붙인다
    if len(matched.same) == 1 and not matched.ga and not matched.unsure:
        return matched.same[0].place
    if matched.lone_univ is not None:
        return matched.lone_univ.place
    # 앞 낱말을 줬는데 전체 이름이 없는 같은 이름의 동이 있으면 그 동이 앞 낱말의 곳인지 몰라 후보가 빠졌을 수 있다
    nameless = len(words) > 1 and only != 'station' and any(
        dong.full_name is None and (dong.name == words[-1] or dong.name.startswith(words[-1])) for dong in found.regions
    )
    unknown_text = PLACE_UNKNOWN_TEXT if found.unknown or nameless else PLACE_CAPPED_TEXT if found.capped else None
    if not matched.candidates and matched.others:
        return _unpicked(matched.others[0].place, len(matched.others), text)
    if matched.candidates:
        candidates = matched.candidates
        # 전체 이름이 없는 동은 후보 글·예시가 이름뿐이라 그대로 다시 줘도 같은 동이 또 둘이다. 후보 수를 모름으로 두고 안내를 붙이며,
        # 예시는 전체 이름이 있는 후보에서 고른다 (모두 없으면 첫 후보)
        bare = [option.kind == 'dong' and not option.place.address for option in candidates]
        if any(bare):
            unknown_text = unknown_text or PLACE_UNKNOWN_TEXT
        example = next((option.example for option, is_bare in zip(candidates, bare) if not is_bare), candidates[0].example)
        names = {option.place.name for option in candidates}
        kinds = {option.kind for option in candidates}
        if len(candidates) > 1 and kinds == {'station'} and len(names) == 1:
            # 같은 이름의 역이 여럿이면 첫 역을 고르지 않는다. 이름으로는 다시 가를 수 없어 노선을 붙여 보이고 좌표로 찾게 한다.
            # 역만 받는 명령(역 둘레 평균 매물가)은 좌표를 받지 않아 가를 길이 없다고 알린다
            located = f'jibsa dabang search locations {candidates[0].place.name} 결과에서 역마다 좌표를 볼 수 있습니다'
            hint = (
                f'이 명령은 역을 이름으로만 받아 이름이 같은 역을 가려 받지 못합니다. {located}'
                if only == 'station' else f'{located}. 그 좌표를 --lat/--lng (와 --radius) 로 주세요'
            )
        elif len(candidates) > 1 and kinds == {'university'} and len(names) == 1:
            # 이름이 똑같은 대학이 여럿 오면 이름으로는 다시 가를 수 없어, 같은 이름 역처럼 좌표로 찾게 한다
            hint = (
                f'이름이 같은 대학이 {len(candidates)}곳이라 이름으로는 가를 수 없습니다. jibsa dabang search locations '
                f'{candidates[0].place.name} 결과에서 대학마다 좌표를 볼 수 있습니다. 그 좌표를 --lat/--lng (와 --radius) 로 주세요'
            )
        elif len(candidates) == 1 and not matched.same:
            hint = (PLACE_CONTEXT_HINT if matched.unsure else PLACE_NEAR_HINT).format(
                context=' '.join(words[:-1]), example=example,
            )
        else:
            hint = PLACE_PICK_HINT.format(example=example)
        total = None if unknown_text else len(candidates)
        raise RegionAmbiguousError(
            text, [option.shown for option in candidates][:PLACE_CANDIDATES], total, hint=_with(hint, unknown_text),
        )
    last = words[-1]
    if is_district_word(last) and found.regions:
        example = ' '.join((found.regions[0].full_name or found.regions[0].name).split()[-2:])
        # 동만 받는 명령은 역 이름·좌표를, 역만 받는 명령(station-prices)은 동 이름·좌표를 받지 않아 따를 수 있는 것만 권한다
        # (2026-11-14 리뷰: station-prices 강남구 가 동 이름·반경을 권했다)
        if only == 'dong':
            hint = f"그 안의 동 이름(예: '{example}')으로 다시 주세요"
        elif only == 'station':
            hint = "역 이름(예: '강남역')으로 주세요"
        else:
            hint = f"그 안의 동 이름(예: '{example}')이나 역 이름으로 찾거나, --lat/--lng 와 --radius 로 반경을 주세요"
        raise JibsaError(
            code='REGION_NOT_SUPPORTED',
            message=f"다방은 시·군·구 전체를 찾지 못합니다: '{text}'",
            hint=hint,
        )
    raise RegionNotFoundError(text, hint=_with(_place_hint(only, text), unknown_text))


def resolve_places_result(
    client: DabangClient,
    query: str,
    *,
    searched: DabangLocSearchResultModel | None = None,
    only: Literal['dong', 'station'] | None = None,
) -> DabangPlaceResult:
    """CLI 는 `resolve_places` 를 쓰고, 파이썬 정문은 안내를 결과 `notes` 로 받게 이 함수를 감싼다.

    에러는 `resolve_places` 와 같다.
    """
    return DabangPlaceResult(place=resolve_places(client, query, searched=searched, only=only))


def resolve_dong(client: DabangClient, query: str, *, subject: str, elsewhere: str | None) -> DabangDong:
    """동 이름을 동 하나로 찾는다 (위치 찾기 1회). 동네정보·인기 매물·핫플레이스·동 안 학교는 동 하나를 받는다.
    '○가' 로 나뉜 동(성수동)은 위치 찾기(`resolve_places`)가 하나를 고르게 한다.

    Args:
        subject: 에러 문구에 쓸, 이 명령이 찾는 것 (예: '동네정보', '인기 매물', '동 안 학교', '핫플레이스').
        elsewhere: 역·대학 둘레를 볼 다른 명령 (예: 'search listings'). 그 명령이 같은 것을 주지 않으면 None 이라 권하지 않는다
            (학교·식당은 station-prices·search listings 가 주지 않는다).

    Raises:
        JibsaError: 동이 아닌 역·대학일 때 (INVALID_ARGUMENT), 다방이 장소 검색 결과를 주지 않았을 때 (UPSTREAM_ERROR).
    """
    place = resolve_places(client, query, only='dong')
    if place.kind != 'dong' or place.gid is None:
        around = f'역 둘레는 {elsewhere} 로 봅니다' if elsewhere else '이 명령은 역·대학 둘레를 찾지 않습니다'
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message=f"{subject}{particle(subject, '은/는')} 동 이름으로만 찾습니다: {place.name}",
            hint=f"법정동 이름(예: '역삼동')을 주세요. {around}",
        )
    return DabangDong(place, place.gid)


def dong_boundary(client: DabangClient, code: str) -> MultiPolygon:
    """동 경계 (법정동코드 앞 8자리). 지도 집계가 동마다 주는 CDN 파일을 받는다 (요청 1회).

    장소 검색이 주는 동은 모두 경계 파일이 있다 (2026-10-25 실측: 읍·면·세종·전남광주·신도시 동 27곳 모두, 빈 좌표 없음).
    그래서 없을 때를 대신하지 않고, 403 은 UPSTREAM_ERROR 로 두어 스펙 변경으로 알린다. 빈 좌표는 부르는 쪽(`dong_bbox`)이 막는다.
    """
    return client.run_request_geojson_region(DabangGeojsonRegionRequestParameterModel(code=code)).coordinates


def dong_bbox(client: DabangClient, place: DabangPlace) -> DabangBboxModel:
    """동 경계를 덮는 지도 범위 (경계 요청 1회). 동 검색이 없는 아파트 목록과 지도 범위만 받는 단지·분양 목록에 쓴다.

    Raises:
        JibsaError: 경계 좌표가 비어 있을 때 (UPSTREAM_ERROR).
    """
    # 동 코드는 장소 검색 응답 값이다. 늘 8자리라 요청 모델의 꼴(8자리)을 벗어나지 않아 따로 막지 않는다 (core/schema.py,
    # 2026-10-26 실측: 중구·신사동·효자동·성수동 장소 검색의 동 61곳 모두 8자리)
    boundary = dong_boundary(client, place.code or '')
    points = [point for polygon in boundary for ring in polygon for point in ring]
    if not points:
        # 장소 검색이 주는 동은 모두 경계가 있었다 (2026-10-25 실측). 빈 경계는 못 받은 것이다
        raise JibsaError(code='UPSTREAM_ERROR', message=f'다방이 {place.name} 의 동 경계 좌표를 주지 않았습니다', hint=UPSTREAM_MISSING_HINT)
    lats = [point[1] for point in points]
    lngs = [point[0] for point in points]
    return bbox_of(min(lats), max(lats), min(lngs), max(lngs))


def state_name(text: str) -> str | None:
    """시·도 줄임말·정식 이름이면 정식 이름 ('충북'·'충청북도' → '충청북도'), 아니면 None. '광주시' 는 경기도 광주시라 None.

    '광주시'(`CITY_NAMES_NOT_SIDO`)를 시·도로 보면 2026-10-26 실측에서 region-ranking 광주시 가 안내 없이
    전남광주통합특별시 순위를 주고, search sales 광주시 는 시·도 범위라며 막혔다.
    """
    if text in CITY_NAMES_NOT_SIDO:
        return None
    return SIDO_OFFICIAL_NAMES.get(text) or (text if text in SIDO_OFFICIAL_NAMES.values() else None)


class _Area(NamedTuple):
    """쓸 수 있는 시·도·시·군·구. 번호·코드·이름이 모두 있는 줄만 이 꼴이 된다 (`_areas`)."""

    gid: int
    code: str
    name: str
    short_name: str | None


def _areas(rows: list[DabangRegionModel], null_count: int) -> tuple[list[_Area], int]:
    """시·도·시·군·구 목록에서 쓸 수 있는 줄만 가린다. 번호·코드·이름 중 하나라도 비면 그 줄을 쓸 수 없어 빼고, 빈 항목 수에 더해 센다.

    범위 찾기는 결과에 notes 를 싣지 않는 단계라 따로 `[제외]` 를 내지 않는다. 찾은 곳이 정상이면 뺀 줄은 결과에 영향이 없고, 못 찾거나
    고를 수 없을 때만 에러 hint 가 알린다 (`REGION_LIST_UNKNOWN_TEXT`).

    Returns:
        (쓸 수 있는 줄, 다방이 준 빈 항목과 뺀 줄의 수).
    """
    areas = [
        _Area(row.gid, row.code, row.name, row.short_name)
        for row in rows if row.gid is not None and row.code and row.name
    ]
    return areas, null_count + len(rows) - len(areas)


def _states(client: DabangClient) -> tuple[list[_Area], int]:
    """시·도 목록 (요청 1회).

    Returns:
        (시·도 목록, 다방이 준 빈 항목과 쓸 수 없어 뺀 줄의 수).

    Raises:
        JibsaError: 다방이 목록을 주지 않았을 때 (UPSTREAM_ERROR).
    """
    response = client.run_request_region_states_v5(DabangRegionStatesV5RequestParameterModel())
    if response.result is None:
        raise JibsaError(code='UPSTREAM_ERROR', message='다방이 시·도 목록을 주지 않았습니다', hint=UPSTREAM_MISSING_HINT)
    return _areas(response.result, response.null_items('result'))


def _state_of(states: list[_Area], official: str, text: str) -> _Area | None:
    """시·도 목록에서 정식 이름(`official`, `state_name(text)`)이나 사용자가 준 줄임말(`text`, '서울')에 맞는 시·도.

    부르는 쪽이 `state_name` 으로 시·도 이름인지 먼저 보고('광주시' 는 경기도 광주시라 시·도가 아니다) 시·도 목록을 받는다.
    """
    return next((state for state in states if state.name == official or state.short_name == text), None)


def _cities(client: DabangClient, state_code: str) -> tuple[list[_Area], int]:
    """시·도 하나의 시·군·구 목록 (요청 1회). 웹 랭킹·분양 지역 고르기와 같은 목록이다.

    Returns:
        (시·군·구 목록, 다방이 준 빈 항목과 쓸 수 없어 뺀 줄의 수).

    Raises:
        JibsaError: 다방이 목록을 주지 않았을 때 (UPSTREAM_ERROR).
    """
    response = client.run_request_region_cities_v5(DabangRegionCitiesV5RequestParameterModel(state_code=state_code))
    if response.result is None:
        raise JibsaError(code='UPSTREAM_ERROR', message='다방이 시·군·구 목록을 주지 않았습니다', hint=UPSTREAM_MISSING_HINT)
    return _areas(response.result, response.null_items('result'))


def _district_scope(state_name_: str, state_code: str, city: _Area) -> DabangScope:
    return DabangScope(
        kind='district', name=normalize_address(f'{state_name_} {city.name}') or city.name, code=city.code, state_code=state_code,
        gid=city.gid,
    )


def _city_with_gu_error(text: str, example: str) -> JibsaError:
    """구가 있는 시 전체('성남시')를 범위로 받지 않는다는 에러. `example` 은 구를 붙인 이름 ('성남시 분당구')."""
    return JibsaError(
        code='REGION_NOT_SUPPORTED',
        message=f"다방은 구가 있는 시 전체를 범위로 받지 않습니다: '{text}'",
        hint=f"구 이름을 붙여 주세요 (예: '{example}')",
    )


def _pick_city(cities: list[_Area], words: list[str], text: str, *, unknown: bool = False) -> _Area | None:
    """시·군·구 목록에서 이름('강남구', '성남시 분당구', '분당구')에 맞는 곳. 없으면 None.

    다방 시·군·구 목록은 구가 있는 시를 구마다 '성남시 분당구' 로 두고 시 하나('성남시')는 두지 않는다 (2026-11-13 캡처: 경기도
    47곳). 시 이름만 주면 그 시의 구를 붙이게 한다. 웹 지역 고르기도 시 전체를 고르지 못한다.

    Args:
        unknown: 다방이 시·군·구 목록에 빈 항목을 줬거나 쓸 수 없는 줄을 뺐는지. 마지막 낱말만 맞는 곳이 여럿일 때 후보 수를 모름(null)으로
            두고 안내를 붙인다. 이름이 맞는 곳이 하나뿐이면 unknown 이어도 그것을 돌려준다 (이름 고르기와 같은 규칙, 2026-12-15 결정).
            Defaults to False.

    Raises:
        RegionAmbiguousError: 마지막 낱말만 맞는 시·군·구가 그 시·도에 여럿일 때.
        JibsaError: 구가 있는 시일 때 ('성남시', REGION_NOT_SUPPORTED).
    """
    name = ' '.join(words)
    exact = [city for city in cities if city.name == name]
    if exact:
        return exact[0]
    # '분당구' 처럼 시를 빼고 준 구. 앞 낱말이 있으면 그 낱말도 이름에 들어야 한다
    tail = [
        city for city in cities
        if city.name.split()[-1] == words[-1] and all(word in city.name.split() for word in words[:-1])
    ]
    if len(tail) > 1:
        names = [city.name for city in tail]
        raise RegionAmbiguousError(
            text, names[:AMBIGUOUS_CANDIDATES], None if unknown else len(names),
            hint=_with(f"시를 붙여 다시 주세요 (예: '{names[0]}')", REGION_LIST_UNKNOWN_TEXT if unknown else None),
        )
    if tail:
        return tail[0]
    under = [city.name for city in cities if city.name.startswith(f'{name} ')]
    if under:
        # 구가 있는 시(경기도 성남시 수정구 …)는 다방 지역이 아니다. 웹 지역 고르기에도 시 전체가 없다
        raise _city_with_gu_error(text, under[0])
    return None


def is_national_or_state(text: str) -> bool:
    """'전국'·시·도 이름인지 ('서울시' 도 '시' 로 끝나지만 시·도다). 범위로 찾을 때 장소 검색을 쓰지 않는다."""
    return text in NATIONAL_NAMES or state_name(text) is not None


def _prefixed_state(words: list[str]) -> str | None:
    """시·도를 붙인 이름('서울 중구', '경기 성남시 분당구')이면 그 시·도의 정식 이름, 아니면 None. 범위로 찾을 때 장소 검색을
    쓰지 않는다."""
    return state_name(words[0]) if len(words) > 1 else None


def is_district_word(word: str) -> bool:
    """시·군·구 이름 모양의 낱말인지 ('강남구', '성남시', '양평군').

    '입구' 로 끝나면 시·군·구로 보지 않는다. '홍대입구'·'을지로입구'·'서울대입구' 같은 역 이름도 '구' 로 끝나지만 '입구' 로 끝나는
    시·군·구는 없다. 시·군·구로 보면 '서울 홍대입구' 가 시·도 목록·시·군·구 목록을 받고서야 못 찾는다 (요청 2회를 버린다).
    """
    return bool(DISTRICT_PATTERN.fullmatch(word)) and not word.endswith('입구')


def find_scope(
    client: DabangClient, query: str,
) -> tuple[DabangScope | None, DabangLocSearchResultModel | None, RegionNotFoundError | None]:
    """범위(전국·시·도·시·군·구) 이름이면 그 범위, 동·역·대학 이름이면 None (분양 지역 목록으로 찾을지 고른다).

    이름 모양(○구·○군·○시)만으로는 시·군·구인지 알 수 없다. 범위로 찾지 못한 이름은 None 으로 돌려 동·역으로 다시 찾게 한다
    (2026-10-25 실측: '홍대입구' 가 REGION_NOT_FOUND 로 끝났다. '입구' 로 끝나는 역 이름은 이제 `is_district_word` 가 시·군·구로 보지 않아 먼저 거른다).

    Returns:
        (범위, 장소 검색 결과, 범위로 못 찾은 에러). 시·도 없는 시·군·구 모양 이름은 여기서 장소 검색을 한 번 받아 `resolve_scope` 에 주고, 범위로
        찾지 못하면 그 결과를 돌려 `resolve_places` 가 같은 요청을 또 보내지 않게 한다. 전국·시·도와 시·도를 붙인 시·군·구
        ('서울 중구')는 장소 검색 없이 시·도·시·군·구 목록으로 찾아 장소 검색 결과는 None 이다. 범위로 찾지 못해 None 을
        돌려줄 때만 셋째 값에 그 `RegionNotFoundError` 를 담아, 동·역으로도 못 찾았을 때 범위로 못 찾은 이유를 부른 쪽이 낼 수 있게 한다.

    Raises:
        RegionAmbiguousError: 시·군·구 이름이 여러 시·도에 있을 때 ('중구').
        JibsaError: 구가 있는 시일 때 ('성남시', REGION_NOT_SUPPORTED), 다방이 장소 검색 결과나 시·도·시·군·구 목록을 주지
            않았을 때 (UPSTREAM_ERROR).
    """
    text = query.strip()
    words = text.split()
    # 전국·시·도·시·군·구 이름처럼 보이는지 ('전국', '서울', '경기도', '강남구', '성남시 분당구'). 마지막 낱말로 본다
    if not (is_national_or_state(text) or bool(words and is_district_word(words[-1]))):
        return None, None, None
    # 전국은 요청 없이, 시·도는 시·도 목록 1회. 찾지 못한 시·도 이름은 동·역으로 넘기지 않고 에러로 둔다
    if is_national_or_state(text):
        return resolve_scope(client, text), None, None
    searched = None if _prefixed_state(text.split()) is not None else search_locations(client, text)
    try:
        return resolve_scope(client, text, searched=searched), searched, None
    except RegionNotFoundError as exc:
        return None, searched, exc


def resolve_scope(
    client: DabangClient, query: str, *, searched: DabangLocSearchResultModel | None = None, dong: bool = False,
) -> DabangScope:
    """'전국'·시·도·시·군·구 이름을 범위로 바꾼다. 웹 랭킹·분양 지역 고르기처럼 시·도 목록(`region/states`)과 시·군·구 목록
    (`region/cities?stateCode=`)에서 이름으로 찾는다 (useSiGuDong 청크 2026-11-13).

    시·도는 시·도 목록 1회다. 시·군·구는 시·도를 붙인 이름('서울 중구')이면 시·도 목록과 그 시·도의 시·군·구 목록(요청 2회),
    시·도 없는 이름('강남구', '성남시 분당구')이면 장소 검색으로 그 이름의 시·군·구가 든 시·도를 찾고 그 시·도의 시·군·구 목록을
    받는다 (요청 2회). 시·군·구 목록은 시·도마다 따로라, 시·도 없는 이름을 목록만으로 찾으려면 시·도 17곳을 모두 받아야 한다.
    장소 검색은 동을 50곳까지만 줘 이름이 같은 시·군·구가 여러 시·도에 있을 때 후보에 빠진 시·도가 있을 수 있다. 그때나 목록에 빈 항목이
    있을 때 이름이 같은 시·군·구가 여럿이면 후보 수는 null 이다 (하나뿐이면 그대로 고른다).

    Args:
        searched: 같은 이름으로 이미 받은 장소 검색 결과. 주면 다시 묻지 않는다.
        dong: 동 이름도 범위로 받을지 (단지 순위). 동은 위치 찾기(`resolve_places`)로 찾아 장소 검색의 동 번호를 범위로 쓴다
            (요청 1회, 웹 단지 순위가 고른 동의 `gid` 를 보낸다). 시·군·구 모양(○구·○군·○시)의 이름은 동으로 보지 않는다.
            Defaults to False (분양 범위는 전국·시·도·시·군·구).

    Raises:
        RegionAmbiguousError: 시·군·구 이름이 여러 시·도에 있을 때 ('중구'), 동 이름이 여러 곳일 때.
        JibsaError: 구가 있는 시일 때 ('성남시', REGION_NOT_SUPPORTED).
        RegionNotFoundError: 범위로 알아볼 수 없는 이름일 때.
        JibsaError: `dong` 인데 동이 아니라 역·대학 이름일 때 (INVALID_ARGUMENT), 다방이 장소 검색 결과나 시·도·시·군·구
            목록을 주지 않았을 때 (UPSTREAM_ERROR).
    """
    text = query.strip()
    if text in NATIONAL_NAMES:
        return DabangScope(kind='national', name='전국')
    hint = DONG_SCOPE_HINT if dong else SCOPE_HINT
    official = state_name(text)
    if official is not None:
        states, dropped = _states(client)
        state = _state_of(states, official, text)
        if state is not None:
            return DabangScope(kind='state', name=state.name, code=state.code, state_code=state.code, gid=state.gid)
        if dropped:
            raise RegionNotFoundError(text, hint=_with(hint, REGION_LIST_UNKNOWN_TEXT))
    words = _words(text, hint)
    last = words[-1]
    if dong and not is_district_word(last):
        return _dong_scope(client, text, searched)
    if not is_district_word(last):
        raise RegionNotFoundError(text, hint=hint)
    official = _prefixed_state(words)
    if official is not None:
        # 시·도를 붙인 이름('서울 중구', '경기 성남시 분당구')은 장소 검색 없이 그 시·도의 시·군·구 목록에서 찾는다. 장소 검색으로
        # 먼저 찾지 않는 까닭: 장소 검색은 이름이 같은 동을 50곳까지만 줘 붙인 시·도의 동이 빠질 수 있다 (2026-11-14 실측: '인천
        # 중구' 장소 검색의 동 50곳 중 인천 중구는 0곳, 대전 중구 12곳). 시·도의 시·군·구 목록은 그 시·도를 모두 준다
        states, dropped = _states(client)
        state = _state_of(states, official, words[0])
        if state is None:
            raise RegionNotFoundError(text, hint=_with(hint, REGION_LIST_UNKNOWN_TEXT if dropped else None))
        cities, city_dropped = _cities(client, state.code)
        city = _pick_city(cities, words[1:], text, unknown=city_dropped > 0)
        if city is None:
            raise RegionNotFoundError(text, hint=_with(hint, REGION_LIST_UNKNOWN_TEXT if city_dropped else None))
        return _district_scope(state.name, state.code, city)
    # 시·도 없는 이름은 장소 검색이 주는 그 시·군·구의 동으로 시·도를 찾는다. 시·군·구 이름마다 처음 나온 동 하나 ('중구' 는
    # 서울·부산·대구·대전·울산, 2026-10-25 실측)
    searched = searched if searched is not None else search_locations(client, text)
    if searched.region_list is None:
        raise JibsaError(code='UPSTREAM_ERROR', message='다방이 장소 검색의 동 목록을 주지 않았습니다', hint=UPSTREAM_MISSING_HINT)
    listed = searched.region_list
    nulls = searched.null_items('region_list')
    unknown = nulls > 0 or any(not region.code or region.full_name is None for region in listed)
    capped = len(listed) + nulls >= LOC_SEARCH_MAX
    # 시·군·구 이름마다 처음 나온 동의 (동 코드, 전체 이름 낱말, 시·군·구 이름이 끝나는 낱말 번호)
    districts: dict[str, tuple[str, list[str], int]] = {}
    named = [region for region in listed if last in (region.full_name or '').split()[1:3]]
    for region in _in_context(named, words[:-1], lambda region: region.full_name):
        if not region.code:
            continue
        parts = (region.full_name or '').split()
        index = parts.index(last)
        districts.setdefault(' '.join(parts[:index + 1]), (region.code, parts, index))
    if len(districts) > 1:
        names = sorted(normalize_address(name) for name in districts)
        raise RegionAmbiguousError(
            text, names[:AMBIGUOUS_CANDIDATES], None if (unknown or capped) else len(names),
            hint=_with(f"시·도를 붙여 다시 주세요 (예: '{names[0]}')", PLACE_UNKNOWN_TEXT if unknown else PLACE_CAPPED_TEXT if capped else None),
        )
    cities_dropped = False
    for code, parts, index in districts.values():
        if index == 1 and len(parts) > 3 and parts[2].endswith('구'):
            # 구가 있는 시('경기도 성남시 수정구 …' 의 '성남시')는 시·군·구 목록에 시 하나로 없다. 목록을 받지 않고 막는다
            raise _city_with_gu_error(text, f'{last} {parts[2]}')
        # 동 코드(늘 8자리, `dong_bbox` 참고)의 앞 2자리가 시·도 코드다. 시·군·구 이름은 시·도 뒤부터 그 시·군·구까지의 낱말이다
        # ('경기도 성남시 분당구 …' → '성남시 분당구')
        state_code = code[:2]
        cities, city_dropped = _cities(client, state_code)
        cities_dropped = cities_dropped or city_dropped > 0
        city = _pick_city(cities, parts[1:index + 1], text, unknown=city_dropped > 0)
        if city is not None:
            return _district_scope(parts[0], state_code, city)
    if not districts:
        # 장소 검색에서 시·군·구를 못 찾은 것이라 그 목록의 사정을 알린다
        raise RegionNotFoundError(text, hint=_with(hint, PLACE_UNKNOWN_TEXT if unknown else PLACE_CAPPED_TEXT if capped else None))
    raise RegionNotFoundError(text, hint=_with(hint, REGION_LIST_UNKNOWN_TEXT if cities_dropped else None))


def _dong_scope(client: DabangClient, text: str, searched: DabangLocSearchResultModel | None) -> DabangScope:
    """동 이름을 범위로 (위치 찾기 1회). 같은 이름의 동이 여럿이면 `resolve_places` 가 REGION_AMBIGUOUS 로 후보를 준다."""
    try:
        place = resolve_places(client, text, searched=searched, only='dong')
    except RegionNotFoundError as exc:
        # 위치 찾기의 안내는 역·좌표 검색을 권해 범위 이름에 맞지 않는다. 다만 빈 항목·50곳 한도 때문에 못 찾았을 수 있다는 끝 문장은
        # 범위 이름에도 맞아 잇는다 (2026-12-15: 덮어쓰면 그 안내가 이 길에서만 사라졌다)
        # 리뷰 오탐 (2026-12-15): hint 끝 문구로 안내를 잇는다는 지적. 비교하는 문구와 붙이는 문구가 같은 상수라 함께 바뀌고,
        # 위치 찾기의 RegionNotFoundError 는 _with 가 이 문구를 늘 끝에 붙여 그 뒤에 다른 문장이 붙는 길이 없다
        tail = next((extra for extra in (PLACE_UNKNOWN_TEXT, PLACE_CAPPED_TEXT) if (exc.hint or '').endswith(extra)), None)
        raise RegionNotFoundError(text, hint=_with(legal_dong_hint(text) or DONG_SCOPE_HINT, tail)) from None
    if place.kind != 'dong' or place.gid is None:
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message=f'범위로 받지 않는 이름입니다 (동 이름이 아닙니다): {place.name}',
            hint=DONG_SCOPE_HINT,
        )
    return DabangScope(kind='dong', name=place.address or place.name, code=place.legal_division_code, gid=place.gid)
