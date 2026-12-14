"""당근 대학 검색·해석."""

from jibsa.core.errors import (
    JibsaError,
    RegionAmbiguousError,
    RegionNotFoundError,
)
from jibsa.core.notes import (
    note,
    null_items_note,
)
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.api.models.request.region.university import (
    DaangnSchoolPoiSearchInputModel,
    DaangnSearchSchoolPoisRequestPayloadModel,
)
from jibsa.providers.daangn.api.models.response.region.university import (
    DaangnSchoolPoiModel,
)
from jibsa.providers.daangn.service.common.location import coordinate_point
from jibsa.providers.daangn.service.common.response import unwrap_graphql
from jibsa.providers.daangn.service.region.common import (
    LocationMissingError,
    has_location,
)
from jibsa.providers.daangn.service.region.constants import (
    AMBIGUOUS_CANDIDATES_SHOWN,
    NO_LOCATION,
    UNIVERSITY_CANDIDATES,
)
from jibsa.providers.daangn.service.region.models.university import (
    DaangnUniversity,
    DaangnUniversityResult,
)


def same_university_notes(university: DaangnUniversity) -> list[str]:
    """대학 검색이 잘리거나 빈 항목이 섞였는데 맞는 캠퍼스가 하나라 그것을 골랐을 때의 안내 (`same_station_notes` 와 같은 길로 notes 에 붙인다).

    잘린 목록 뒤나 빼고 읽은 빈 항목에 이름이 같은 캠퍼스가 더 있을 수 있어, 알리지 않으면 그 하나가 유일한 캠퍼스로 읽힌다 (2026-11-19 리뷰).
    """
    if not university.cut:
        return []
    return [note(
        '모호',
        f'당근 대학 검색 후보가 다 오지 않아(최대 {UNIVERSITY_CANDIDATES}곳까지만 주거나 빈 항목이 섞임) 이름이 같은 캠퍼스가 더 있을 수 있습니다. '
        '다르면 --university 에 캠퍼스 이름까지 주세요',
    )]


def search_universities(
    client: DaangnClient, name: str, notes: list[str] | None = None,
) -> tuple[list[DaangnSchoolPoiModel], bool, int]:
    """대학 이름으로 캠퍼스 후보와 뒤에 더 있을 수 있는지, 빼고 읽은 빈 항목 수 (`searchSchoolPois`, 요청 1회). 웹 검색창의 대학 칸이다.
    좌표가 없는 곳도 돌려준다 (`has_location`).

    웹의 이 쿼리는 다음 쪽을 받을 수 없어 당근이 주는 최대(`UNIVERSITY_CANDIDATES`, 100곳)를 한 번에 받는다 (웹 검색창은 4곳). 그만큼
    다 오면 뒤에 더 있을 수 있다. 예전에는 20곳만 받아 고려대학교(23곳)의 치의학대학원 안암캠퍼스 등 3곳이 알림 없이 빠졌다
    (2026-11-13 리뷰·실측). 서버는 빈 항목(null)도 한 곳으로 세어 그만큼까지 주므로, 빼고 읽은 수를 받은 자리에 더해 다 왔는지
    본다. 이름이나 ID 가 없는 캠퍼스도 쓸 수 없어 빈 항목처럼 빼고 센다 (돌려주는 캠퍼스는 이름·ID 가 모두 있다). `notes` 를 주면 빈 항목을 뺐을 때 그 안내를 덧붙인다. 좌표 없는 곳을 먼저 빼면 이름이 같은 캠퍼스 수가 줄어 하나뿐인 줄
    알고 다른 캠퍼스를 말없이 고르므로 (2026-11-19 리뷰) 빼지 않고, 이름이 같은 캠퍼스 수는 좌표 없는 곳까지 센다 (`find_university`).

    Raises:
        ValueError: 대학 목록이 null 이거나 없을 때. 없다는 뜻이 아니라 응답이 바뀐 것이다 (PARSE_ERROR).
    """
    response = client.run_request_search_school_pois(
        DaangnSearchSchoolPoisRequestPayloadModel(
            input=DaangnSchoolPoiSearchInputModel(name=name), first=UNIVERSITY_CANDIDATES,
        )
    )
    connection = unwrap_graphql(response, response.data.search_school_pois if response.data else None, '대학 검색', conditions=False)
    if connection.edges is None:
        raise ValueError('대학 검색 결과에 목록이 없습니다 (null)')
    # 리뷰 오탐 (2026-12-14): 이름이 같은 캠퍼스를 고르기 전에 빼도 뺀 수(dropped)가 cut 으로 NOT_FOUND·AMBIGUOUS hint 와 [모호] 안내에 실린다 (find_university)
    pois = [edge.node for edge in connection.edges if edge.node and edge.node.id and edge.node.name]
    # 서버가 준 자리 수는 응답 모델이 뺀 빈 edge 를 더해 센다. 뺀 빈 항목은 빈 edge, node 가 null 인 edge, 이름·ID 가 없는 캠퍼스다
    served = len(connection.edges) + connection.null_items('edges')
    dropped = served - len(pois)
    if dropped and notes is not None:
        # `notes` 를 넘기는 곳은 search locations 의 대학 칸(`_university_candidates`) 하나라 total 은 `universities.total` 이다
        notes.append(null_items_note('당근 대학', dropped, ('universities.total',)))
    return pois, served >= UNIVERSITY_CANDIDATES, dropped


def university_label(poi: DaangnSchoolPoiModel) -> str:
    """캠퍼스를 보여 주는 이름 (캠퍼스까지 붙인 `fullName`, 없으면 대학 이름). 웹 검색창의 대학 칸도 이 이름이다 (MapShell `uu`).

    `search_universities` 가 돌려준 캠퍼스(이름이 있는 캠퍼스)를 받는다.
    """
    label = poi.full_name or poi.name
    assert label is not None
    return label


def _matching_universities(query: str, pois: list[DaangnSchoolPoiModel]) -> list[DaangnSchoolPoiModel]:
    """`find_university` 가 쓸 캠퍼스. 보여 주는 이름(`university_label`)이 같은 곳이 하나면 그곳, 아니면 대학 이름이나 캠퍼스까지
    붙인 이름이 같은 곳 모두다. 위치 정보가 없는 캠퍼스도 센다 (`search_universities`)."""
    labelled = [poi for poi in pois if university_label(poi) == query]
    if len(labelled) == 1:
        return labelled
    return [poi for poi in pois if query in (poi.name, poi.full_name)]


def find_university(client: DaangnClient, name: str) -> DaangnUniversity:
    """대학 이름을 웹 대학 검색(`searchSchoolPois`)으로 캠퍼스 하나로 바꾼다 (요청 1회. 후보가 잘렸는데 못 찾으면 1회 더).

    먼저 보여 주는 이름(`university_label`, `search locations` 의 `universities.items[].name`)이 같은 캠퍼스를 찾아 하나면 그곳을 쓴다.
    본교는 캠퍼스 이름(`fullName`)이 없기도 해서다 (2026-11-13 실측: 고려대학교는 세종캠퍼스가 `name` '고려대학교'·`fullName`
    '고려대학교 세종캠퍼스', 본교가 `name` '고려대학교'·`fullName` null). 예전에는 대학 이름으로만 맞춰 '고려대학교' 가 늘
    REGION_AMBIGUOUS 였고 후보 '고려대학교' 를 다시 넣어도 같았다. 없거나 여럿이면 대학 이름(`name`)이나 캠퍼스까지 붙인
    이름(`fullName`)이 같은 곳을 보고, 여럿이면 웹처럼 고르게 한다 (2026-11-11 실측: 연세대학교 → 국제·미래·신촌캠퍼스, 서울대학교 →
    관악·연건·시흥·평창캠퍼스). 대학원은 `name` 이 따로라 ('경영대학원') 대학 이름에 섞이지 않는다.

    캠퍼스 이름('연세대학교 신촌캠퍼스')은 대학 이름(첫 낱말)으로 찾아 맞춘다. 그 검색이 후보 상한(`UNIVERSITY_CANDIDATES`)에서 잘렸거나 빈 항목을 빼고 읽었는데 못 찾으면 이름 전체로 한
    번 더 찾는다 (웹 검색창에 이름 전체를 넣은 것과 같고, `search locations` 도 통째로 보낸다).

    이름이 같은 캠퍼스 수는 위치(좌표)가 없는 캠퍼스까지 센다. 여럿이면 위치가 없는 후보에 `NO_LOCATION` 을 붙여 모호하다고 알리고,
    하나인데 위치가 없으면 고르지 않고 에러로 알린다. 후보가 잘렸거나 빈 항목을 빼고 읽었는데 맞는 곳이 하나면 그것을 고르되 `cut` 으로 알려 부르는 쪽이
    안내를 붙이게 한다 (`same_university_notes`).

    Raises:
        RegionAmbiguousError: 이름이 같은 캠퍼스가 여러 곳일 때.
        JibsaError: 이름이 같은 캠퍼스가 여러 곳이고 후보가 잘려 전체 수를 모를 때 (REGION_AMBIGUOUS).
        LocationMissingError: 이름이 같은 캠퍼스 모두에 위치 정보가 없을 때 (하나뿐이어도).
        RegionNotFoundError: 이름이 같은 대학이 없을 때. 비슷한 대학을 힌트로 주고, 후보가 잘렸으면 그것도 알린다.
    """
    query = ' '.join(name.split())
    if not query:
        raise RegionNotFoundError(name, hint="대학 이름(예: '연세대학교')으로 다시 주세요")
    word = query.split()[0]
    pois, cut, dropped = search_universities(client, word)
    # 빼고 읽은 빈 항목에 이름이 같은 캠퍼스가 있을 수 있어 잘린 목록처럼 본다
    cut = cut or bool(dropped)
    matched = _matching_universities(query, pois)
    if not matched and cut and query != word:
        pois, cut, dropped = search_universities(client, query)
        cut = cut or bool(dropped)
        matched = _matching_universities(query, pois)
    located = [poi for poi in matched if has_location(poi)]
    if matched and not located:
        # 웹이 보여 주는 캠퍼스를 모두 쓸 수 없다. 다른 대학을 고를 수 없어 에러로 알린다
        raise LocationMissingError(
            query,
            f"당근이 '{university_label(matched[0]) if len(matched) == 1 else query}' 의 위치를 주지 않아 주변 매물을 찾을 수 없습니다",
            hint='그 대학이 있는 동 이름이나 --address, --lat/--lng 로 찾으세요',
        )
    if len(matched) > 1:
        # 위치 정보가 없는 후보는 이름 뒤에 표시하고 고르는 예시로 들지 않는다 (예시를 그대로 넣으면 찾혀야 한다)
        shown = [
            university_label(poi) + ('' if has_location(poi) else NO_LOCATION) for poi in matched[:AMBIGUOUS_CANDIDATES_SHOWN]
        ]
        hint = f"캠퍼스까지 붙인 이름으로 다시 주세요 (예: --university '{university_label(located[0])}')"
        if not cut:
            raise RegionAmbiguousError(query, shown, len(matched), hint=hint)
        # 받은 후보가 잘렸으면 이름이 같은 캠퍼스가 뒤에도 있을 수 있어 전체 수를 모른다 (`_choose_children` 과 같다)
        raise JibsaError(
            code='REGION_AMBIGUOUS',
            message=f"'{query}' 에 해당하는 곳이 {len(matched)}곳보다 많을 수 있습니다",
            hint=hint,
            details={'candidates': shown, 'candidate_count': None},
        )
    if not matched:
        # 위치 정보가 없는 대학은 그 이름을 그대로 넣어도 찾을 수 없어 비슷한 대학으로 권하지 않는다
        similar = [university_label(poi) for poi in pois if has_location(poi)][:AMBIGUOUS_CANDIDATES_SHOWN]
        hint = (
            f"이름이 같은 대학이 없습니다. 비슷한 대학: {', '.join(similar)}. 그 이름 그대로 다시 주세요"
            if similar else "대학 이름(예: '연세대학교')으로 다시 주세요"
        )
        if cut:
            hint += (
                f'. 당근 대학 검색 후보가 다 오지 않아({UNIVERSITY_CANDIDATES}곳까지만 주거나 빈 항목이 섞임) 찾는 캠퍼스·대학원이 빠졌을 수 있습니다. '
                "'jibsa daangn search locations <캠퍼스·대학원까지 붙인 이름>' 으로 이름을 확인해 그대로 주면 그 이름으로 다시 찾습니다"
            )
        raise RegionNotFoundError(query, hint=hint)
    poi = matched[0]
    point = coordinate_point(poi.coordinate)
    # `search_universities` 가 이름·ID 가 없는 캠퍼스를 뺐다
    assert point is not None and poi.id is not None
    # 후보가 잘렸거나 빈 항목을 빼고 읽었는데 맞는 곳이 하나면 이름이 같은 캠퍼스가 더 있을 수 있다. 고르되 알린다 (`same_university_notes`)
    return DaangnUniversity(
        name=university_label(poi), address=poi.jibun_address, lat=point[0], lng=point[1], university_id=poi.id, cut=cut,
    )


def find_university_result(client: DaangnClient, name: str) -> DaangnUniversityResult:
    """CLI 는 `find_university` 를 쓰고, 파이썬 정문은 안내를 결과 `notes` 로 받게 이 함수를 감싼다.

    에러는 `find_university` 와 같다.
    """
    return DaangnUniversityResult(university=find_university(client, name))
