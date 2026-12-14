"""당근 역 검색·해석."""

from jibsa.core.errors import RegionNotFoundError
from jibsa.core.korean import (
    LINE_NAME_PATTERN,
    quoted,
)
from jibsa.core.notes import note
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.api.models.request.region.common import (
    DaangnQueryInputModel,
)
from jibsa.providers.daangn.api.models.request.region.station import (
    DaangnSearchSubwayStationPoisRequestPayloadModel,
)
from jibsa.providers.daangn.api.models.response.region.station import (
    DaangnSubwayStationPoiModel,
)
from jibsa.providers.daangn.service.common.location import (
    coordinate_point,
    station_name,
)
from jibsa.providers.daangn.service.common.response import unwrap_graphql
from jibsa.providers.daangn.service.region.common import (
    LocationMissingError,
    has_location,
)
from jibsa.providers.daangn.service.region.constants import (
    NO_LOCATION,
    NO_STATION_ID,
    NUMBER_ONLY_LINE_PATTERN,
)
from jibsa.providers.daangn.service.region.models.station import (
    DaangnStation,
    DaangnStationResult,
)


def _station_label(lines: list[str], name: str) -> str:
    """노선을 붙인 역 이름 ('서울5호선 양평역'). 같은 이름의 역을 노선으로 구분하고, `find_station` 이 이 이름을 그대로 받는다."""
    return ' '.join(part for part in ('·'.join(lines), station_name(name)) if part)


def same_station_notes(station: DaangnStation) -> list[str]:
    """같은 이름의 역이 여러 곳이라 첫 역으로 찾았을 때의 안내. 다른 역은 노선을 붙인 이름으로 고른다.

    위치 정보가 없는 다른 역(`NO_LOCATION`)과 역 ID 가 없는 다른 역(`NO_STATION_ID`)은 이름만 알리고 고르는 예시로 들지 않는다.
    `--station` 으로 찾을 수 없다. 역 검색에 이름이 없는 역이 있었으면(`dropped`) 이름이 같은 다른 역이 빠졌을 수 있어, 다른 역이 없어도 알린다.
    """
    if not station.others:
        if not station.dropped:
            return []
        return [note(
            '모호',
            f"당근 역 검색에 빈 항목 {station.dropped}곳이 있어 {quoted(station.name, '과/와')} 이름이 같은 역이 더 있을 수 있습니다. "
            '다르면 노선을 붙여 주세요',
        )]
    located = next((other for other in station.others if not other.endswith((NO_LOCATION, NO_STATION_ID))), None)
    retry = (
        f"다른 역이면 노선을 붙여 주세요 (예: --station '{located}')" if located
        else '다른 곳은 위치 정보나 역 ID 가 없어 --station 으로 찾을 수 없습니다'
    )
    return [note(
        '모호',
        f"{quoted(station.name, '이/가')} 여러 곳이라 {_station_label(station.lines, station.name)} 기준으로 찾았습니다 "
        f"(다른 곳: {', '.join(station.others)}). {retry}"
        + (f'. 당근 역 검색에 빈 항목 {station.dropped}곳이 있어 다른 곳이 더 있을 수 있습니다' if station.dropped else ''),
    )]


def station_search_word(query: str) -> str:
    """역 검색(`searchSubwayStationPois`)에 보내는 검색어. '역' 을 뗀 글자고, 검색어가 '역' 하나면 떼지 않는다 (`search_stations_counted`)."""
    return query.removesuffix('역') or query


def _search_stations(client: DaangnClient, query: str) -> tuple[list[DaangnSubwayStationPoiModel], int]:
    """역 검색 응답의 역 목록(이름·ID 가 없는 역 포함)과 응답 모델이 뺀 null 원소 수 (`searchSubwayStationPois`, 요청 1회).

    Raises:
        ValueError: 역 목록이 null 이거나 없을 때 (`search_stations_counted`).
    """
    response = client.run_request_search_subway_station_pois(
        DaangnSearchSubwayStationPoisRequestPayloadModel(input=DaangnQueryInputModel(query=station_search_word(query)))
    )
    data = unwrap_graphql(response, response.data, '역 검색', conditions=False)
    found = data.search_subway_station_pois
    if found is None:
        raise ValueError('역 검색 결과에 목록이 없습니다 (null)')
    return found, data.null_items('search_subway_station_pois')


def search_stations_counted(client: DaangnClient, query: str) -> tuple[list[DaangnSubwayStationPoiModel], int]:
    """역 이름이 들어간 역과 빼고 읽은 빈 항목 수 (`searchSubwayStationPois`, 요청 1회). 웹 검색창의 지하철 칸이다. '역' 을 떼고 묻는다 (`station_search_word`).

    검색어가 '역' 하나면 떼지 않고 그대로 묻는다. 떼면 빈 검색어가 요청 모델의 최소 길이에 걸려 `ValueError` 가 되고,
    `search locations` 가 이것을 응답 형식이 바뀐 실패로 알렸다 (2026-11-12 리뷰). 당근은 '역' 에 역을 주지 않아 빈 칸이다
    (같은 날 실측).

    응답 모델이 역 목록의 null 원소를 빼고 그 수를 센다. 이름이나 ID 가 없는 역도 쓸 수 없어 빈 항목처럼 빼고 센다. 돌려주는 역은 이름·ID 가 모두
    있다. 역 수를 세는 `search locations` 가 그 수로 전체 수를 모른다고 알린다.

    Raises:
        ValueError: 역 목록이 null 이거나 없을 때. 없다는 뜻이 아니라 응답이 바뀐 것이다 (PARSE_ERROR).
    """
    found, null_count = _search_stations(client, query)
    stations = [station for station in found if station.id and station.station_name]
    return stations, null_count + len(found) - len(stations)


def _line_names(station: DaangnSubwayStationPoiModel) -> list[str]:
    """역의 노선 이름. 이름이 null 인 원소는 뺀다."""
    return [line for line in station.line_names if line]


def station_label(station: DaangnSubwayStationPoiModel) -> str:
    """노선을 붙인 역 이름 ('서울2호선 역삼역'). `--station` 이 그대로 받는다. `search_stations_counted` 가 돌려준 역(이름이 있는 역)을 받는다."""
    assert station.station_name is not None
    return _station_label(_line_names(station), station.station_name)


def station_argument(name: str) -> str:
    """지역 자리에 준 역 이름을 `--station` 에 그대로 넣으면 찾히는 꼴로 바꾼다 (역 이름을 권하는 안내의 예시).

    `find_station` 은 마지막 낱말 앞의 낱말을 모두 노선으로 읽는다. 앞 낱말이 모두 노선 이름이면('서울5호선 양평역',
    '경의중앙선·서울5호선 양평') 그대로 두고, 아니면(시·도·구 이름: '서울 강남역') 마지막 낱말(역 이름)만 남긴다. 입력 전체를 넣으면
    '서울' 을 노선으로 읽어 못 찾는다 (2026-11-19 리뷰).

    숫자만 쓴 노선('2호선 강남역', '2호선·신분당선 강남역')도 마지막 낱말만 남긴다. 당근은 숫자 노선에 늘 지역을 붙여('서울2호선')
    `2호선` 은 당근 노선 이름이 아니라 그대로 넣으면 못 찾는다 (2026-11-20 리뷰). 노선 번호를 버리면 이름이 같은 역(예: '4호선 중앙역'
    → '중앙역', 서울4호선·부산1호선)은 `find_station` 이 웹처럼 첫 역을 고르고, 다른 역은 같은 이름 역 안내(`others`)로 알린다.
    jibsa 가 노선 번호로 짐작해 고르지 않는다.

    '강남 역' 처럼 '역' 을 띄어 쓰면 앞 낱말에 붙인다. 그대로 두면 마지막 낱말 '역' 만 남아 `find_station` 이 찾지 못한다 (2026-11-20 리뷰).
    """
    # 리뷰 오탐 (2026-11-22): 빈 이름·공백뿐인 이름도 IndexError 가 나지 않는다. words 가 [] 면 lines 도 [] 라 all([]) 이 참이어서
    # ' '.join([]) = '' 를 돌려주고 words[-1] 에 닿지 않는다 (그 뒤 resolve_area 가 빈 이름을 REGION_NOT_FOUND 로 끝낸다)
    words = name.split()
    if len(words) >= 2 and words[-1] == '역':
        words = [*words[:-2], words[-2] + '역']
    lines = [line for word in words[:-1] for line in word.split('·') if line]
    if any(NUMBER_ONLY_LINE_PATTERN.fullmatch(line) for line in lines):
        return words[-1]
    if all(LINE_NAME_PATTERN.fullmatch(line) for line in lines):
        return ' '.join(words)
    return words[-1]


def find_station(client: DaangnClient, name: str) -> DaangnStation | None:
    """이름이 지하철역이면 그 역을 돌려준다 (`searchSubwayStationPois`). 이름이 정확히 같은 역만 본다.

    역 검색은 이름이 들어간 역까지 주므로 ('강남' → 강남구청, 강남대), '역' 을 뗀 이름이 같은 역만 고른다. 50곳까지만 주지만
    이름이 똑같은 역을 맨 앞에 줘 한도에 걸려 놓치지 않는다 (2026-11-29 실측: '서울'·'부산' 은 50곳이 차도 첫째가 그 역).
    같은 이름의 역이 여러 곳이면 (2026-10-11 실측: 양평 → 경의중앙선·서울5호선, 중앙 → 서울4호선·부산1호선) 처음 것을
    쓰고 (당근 웹 역 화면도 이름이 같은 첫 역으로 연다) 다른 역을 `others` 에 담는다. 노선을 붙여 주면
    ('서울5호선 양평역', 같은 이름 역 안내의 이름 그대로) 그 노선이 다 있는 역만 본다.

    같은 이름 역 목록은 위치 정보가 없는 역과 ID 가 없는 역까지 센다. 웹이 고르는 첫 역에 위치나 ID 가 없는데 그 역을 빼고 둘째 역을 고르면
    같은 이름 역이 여럿인 것을 알리지 않고 다른 역을 찾게 된다 (2026-11-19 리뷰, ID 는 2026-12-14 리뷰). 그래서 첫 역에 위치나 ID 가
    없으면 고르지 않고 에러로 알린다.

    Raises:
        LocationMissingError: 고른 첫 역에 위치 정보나 ID 가 없을 때. 위치와 ID 가 있는 같은 이름 역이 있으면 노선을 붙인 이름을 알린다.
        RegionNotFoundError: 이름이 같은 역을 찾지 못했는데 역 검색에 빈 항목이나 이름이 없는 역이 있었을 때. 빠진 항목이 그 역이었을 수 있다.
    """
    *line_words, last = name.split() or ['']
    query = last.removesuffix('역')
    if not query:
        return None
    wanted = [line for word in line_words for line in word.split('·') if line]
    found, null_count = _search_stations(client, query)
    # 빠졌을 수 있는 자리는 이름을 몰라 그 역일 수 있는 항목만이다. 이름이 다른 역은 ID 가 없어도 그 역이 아니고 ('강남' 검색의 ID 없는
    # '강남구청'), 이름이 같은 역은 ID 가 없어도 아래 `same` 에 들어 `others` 로 알린다 (2026-12-14 리뷰: 이름과 상관없이 ID 없는 역까지 세어
    # 거짓 [모호]·'빠졌을 수 있습니다' 힌트가 나갔다)
    dropped = null_count + sum(1 for station in found if not station.station_name)
    same = [
        station for station in found
        if station.station_name == query and all(line in station.line_names for line in wanted)
    ]
    if not same:
        if not dropped:
            return None
        raise RegionNotFoundError(
            name,
            hint=(
                f"이름이 같은 지하철역을 찾지 못했지만 당근 역 검색에 빈 항목 {dropped}곳이 있어 빠졌을 수 있습니다. "
                "역 후보는 'jibsa daangn search locations <이름>' 의 stations 에 있습니다"
            ),
        )
    chosen = same[0]
    point = coordinate_point(chosen.coordinate)
    if not chosen.id or point is None:
        located = next((station for station in same[1:] if station.id and has_location(station)), None)
        raise LocationMissingError(
            name,
            (
                f"당근이 '{station_label(chosen)}' 의 역 ID 를 주지 않아 주변 매물을 찾을 수 없습니다" if not chosen.id
                else f"당근이 '{station_label(chosen)}' 의 위치를 주지 않아 주변 매물을 찾을 수 없습니다"
            ),
            hint=(
                f"위치가 있는 같은 이름 역은 노선을 붙여 찾으세요 (예: --station '{station_label(located)}')" if located
                else '그 역이 있는 동 이름이나 --lat/--lng 로 찾으세요'
            ),
        )
    # 위 검사로 ID 가 있는 역이고, 이름은 `query` 와 같아 늘 있다
    assert chosen.id is not None and chosen.station_name is not None
    return DaangnStation(
        name=station_name(chosen.station_name),
        lines=_line_names(chosen),
        lat=point[0],
        lng=point[1],
        station_id=chosen.id,
        others=[
            station_label(station) + (NO_STATION_ID if not station.id else '' if has_location(station) else NO_LOCATION)
            for station in same[1:]
        ],
        dropped=dropped,
    )


def find_station_result(client: DaangnClient, name: str) -> DaangnStationResult:
    """CLI 는 `find_station` 을 쓰고, 파이썬 정문은 안내를 결과 `notes` 로 받게 이 함수를 감싼다.

    에러는 `find_station` 과 같다.
    """
    return DaangnStationResult(station=find_station(client, name))
