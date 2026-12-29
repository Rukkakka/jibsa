"""위치 찾기: 이름을 피터팬이 목록에 쓰는 위치(동 번호·역 번호·대학·좌표)로 바꾸고, 장소·단지 후보를 찾는다."""
from collections import Counter

from jibsa.core.address import (
    CITY_NAMES_NOT_SIDO,
    SIDO_OFFICIAL_NAMES,
    join_address,
    normalize_address,
)
from jibsa.core.errors import (
    JibsaError,
    RegionAmbiguousError,
    RegionNotFoundError,
)
from jibsa.core.korean import (
    is_district_word,
    legal_dong_hint,
    quoted,
)
from jibsa.providers.peterpanz.api.client import PeterpanzClient
from jibsa.providers.peterpanz.api.models.request.location import (
    PeterpanzAptSearchV5RequestParameterModel,
    PeterpanzHousesSearchRequestParameterModel,
)
from jibsa.providers.peterpanz.api.models.response.location import (
    PeterpanzAptSearchV5ResponseModel,
    PeterpanzHousesSearchResponseModel,
    PeterpanzLocationSearchResponseModel,
    PeterpanzSearchAddressModel,
    PeterpanzSearchLocationModel,
)
from jibsa.providers.peterpanz.service.location.constants import (
    AMBIGUOUS_CANDIDATES_SHOWN,
    AMBIGUOUS_HINT,
    APT_COMPLEX_HINT,
    DUPLICATE_NAME_HINT,
    ELSEWHERE_DONG_HINT,
    LINE_NOT_IN_NAME_HINT,
    LOCATIONS_QUERY_HINT,
    MORE_CANDIDATES_HINT,
    NAME_SAME_AS_QUERY_HINT,
    NATIONAL_NAME,
    NOT_FOUND_HINT,
    NOT_SUPPORTED_HINT,
    OTHER_CANDIDATES_HINT,
    QUALIFIED_PLACE_HINT,
    QUALIFIED_SAME_NAME_HINT,
    SAME_NAME_HINT,
    SAME_NAME_STATION_HINT,
    SAME_NAME_UNNUMBERED_HINT,
    UNCHECKED_QUALIFIER_HINT,
    UNNUMBERED_AMBIGUOUS_HINT,
    UNNUMBERED_ONLY_HINT,
)
from jibsa.providers.peterpanz.service.location.models import PeterpanzPlace

from typing import (
    Literal,
    NamedTuple,
)


class _Candidate(NamedTuple):
    """쓸 수 있는 위치 후보. 번호와 이름이 모두 있는 줄만 이 꼴이 된다 (`_candidates`)."""

    kind: Literal['dong', 'station', 'university']
    place_id: int
    title: str
    # 같은 이름 비교와 에러 후보에 쓰는 이름. 동은 시·도부터 이은 이름 ('서울특별시 관악구 신림동'), 역·대학은 title
    full_name: str
    # 동의 `PeterpanzPlace.address`. 역·대학은 None
    address: str | None
    sido: str | None
    gungu: str | None
    lat: float | None
    lng: float | None
    # 역의 노선 이름 ('2호선,신림선'). 동·대학은 None. 같은 이름 역을 가르는 데만 쓴다
    line: str | None = None


class _Unnumbered(NamedTuple):
    """이름은 있는데 번호가 없어 쓸 수 없는 후보. 이름이 같은 곳이 더 있다는 것을 알리는 데만 쓴다."""

    kind: Literal['dong', 'station', 'university']
    title: str
    # `_Candidate.full_name` 과 같은 뜻의 이름
    full_name: str
    sido: str | None
    gungu: str | None


class _Found(NamedTuple):
    """검색 응답에서 쓸 수 있는 후보 (동 → 역 → 대학 순, 종류 안은 피터팬 순서)와 빠진 후보가 있을 가능성."""

    items: list[_Candidate]
    # 목록에 빈 항목(null)이 왔거나 번호·이름이 빈 후보를 뺐다. 그 자리가 같은 이름일 수 있어 후보 수를 모른다
    unknown: bool
    # 뺀 후보 중 이름은 있고 번호만 없는 후보. 이름이 없는 후보는 웹 검색창도 그릴 수 없어 웹에서도 그 한 곳만 보이므로 여기에 두지 않는다
    unnumbered: list[_Unnumbered]


def coordinate_of(location: PeterpanzSearchLocationModel | None) -> tuple[float | None, float | None]:
    """후보의 (위도, 경도). 좌표가 없거나 한쪽이 비면 그 칸은 None (모름)이다."""
    coordinate = location.coordinate if location else None
    return (coordinate.latitude, coordinate.longitude) if coordinate else (None, None)


def address_text(address: PeterpanzSearchAddressModel | None) -> str | None:
    """후보의 시·도부터 이은 이름 (시·도는 정식 이름). 피터팬이 이어 붙인 글자(`total`)가 없으면 시·도·시군구·동을 잇는다."""
    if address is None:
        return None
    return normalize_address(address.total or join_address(address.sido, address.gungu, address.dong))


def _search_word(query: str) -> str:
    """검색어의 공백을 한 칸으로 줄이고 띄어 쓴 '역' 을 앞말에 붙인다 ('신림 역' → '신림역').

    피터팬은 띄어 쓴 역 이름에 역 후보를 주지 않는다. 그대로 두면 `resolve_place` 가 마지막 낱말 '역' 으로 찾은 역삼동·역촌역을 후보로
    보이고, `search_locations` 는 역이 0건이다 (2026-12-28 실측).
    """
    q = ' '.join(query.split())
    return f"{q.removesuffix(' 역')}역" if q.endswith(' 역') else q


def _search(client: PeterpanzClient, keyword: str, *, apartment: bool) -> PeterpanzLocationSearchResponseModel:
    """매물 종류에 맞는 지도 검색창으로 찾는다 (요청 1회).

    아파트가 아닌 검색은 검색어가 주소 경로에 들어가 '/' 가 있으면 서버가 404 를 준다 (2026-12-28 실측 '신림동/봉천동').
    '.'·'..' 은 경로 조각으로 읽혀 다른 주소(`/houses/search`·`/houses`)로 간다. 이때는 요청하지 않고 후보 없음으로 본다.
    """
    if apartment:
        return client.run_request_apt_search_v5(PeterpanzAptSearchV5RequestParameterModel(keyword=keyword))
    if '/' in keyword or keyword in ('.', '..'):
        return PeterpanzHousesSearchResponseModel()
    return client.run_request_houses_search(PeterpanzHousesSearchRequestParameterModel(keyword=keyword))


def _candidates(result: PeterpanzLocationSearchResponseModel) -> _Found:
    """검색 응답에서 쓸 수 있는 후보를 가린다. 번호나 이름이 빈 후보는 없는 것으로 본다 (apt 단지 후보는 쓰지 않는다).

    `search locations` 가 같은 후보를 `[제외]` 로 알리는 것과 맞춘다 (`cli/peterpanz/search/locations.py`). 이름은 있고 번호만 없는 후보는
    `unnumbered` 에 따로 모은다 (이름이 같은 곳이 더 있다는 것을 알리는 데 쓴다).
    """
    items: list[_Candidate] = []
    unnumbered: list[_Unnumbered] = []
    skipped = result.null_items('subway', 'university', 'region')
    for region in result.region:
        address = region.location.address if region.location else None
        full = address_text(address)
        if region.id is None or not region.title:
            skipped += 1
            if region.title:
                unnumbered.append(_Unnumbered(
                    'dong', region.title, full or region.title, address.sido if address else None, address.gungu if address else None,
                ))
            continue
        lat, lng = coordinate_of(region.location)
        items.append(_Candidate(
            'dong', region.id, region.title, full or region.title, full,
            address.sido if address else None, address.gungu if address else None, lat, lng,
        ))
    for station in result.subway:
        if station.id is None or not station.title:
            skipped += 1
            if station.title:
                unnumbered.append(_Unnumbered('station', station.title, station.title, None, None))
            continue
        lat, lng = coordinate_of(station.location)
        items.append(_Candidate('station', station.id, station.title, station.title, None, None, None, lat, lng, station.line))
    for university in result.university:
        if university.id is None or not university.title:
            skipped += 1
            if university.title:
                unnumbered.append(_Unnumbered('university', university.title, university.title, None, None))
            continue
        lat, lng = coordinate_of(university.location)
        items.append(_Candidate('university', university.id, university.title, university.title, None, None, None, lat, lng))
    return _Found(items, skipped > 0, unnumbered)


def _has_qualifiers(sido: str | None, gungu: str | None, qualifiers: list[str]) -> bool:
    """한정어(앞 낱말 '강남구'·'서울시')가 모두 그 동의 시·군·구에 있거나 시·도와 맞는지.

    시·도는 정식 이름으로 맞춰 견준다 ('서울시'·'서울' → '서울특별시', '경북' → '경상북도'). 정식 이름의 앞글자만 준 반쪽 이름('경상')은
    맞지 않는다. 경기도 광주시 같은 시 이름(`CITY_NAMES_NOT_SIDO`)은 시·도로 넓히지 않고 시·군·구로만 맞춘다. 시·도를 모르는 동은
    시·도로는 맞지 않는다.
    """
    gungu_words = (gungu or '').split()
    official = SIDO_OFFICIAL_NAMES.get(sido, sido) if sido else None
    return all(
        word in gungu_words or (
            official is not None and word not in CITY_NAMES_NOT_SIDO and SIDO_OFFICIAL_NAMES.get(word, word) == official
        )
        for word in qualifiers
    )


def _candidate_name(candidate: _Candidate) -> str:
    """같은 이름 후보를 가르려고 보이는 이름. 역은 노선을 붙인다 ('양평역 (5호선)'). 노선을 모르면 '노선 모름'."""
    if candidate.kind != 'station':
        return candidate.full_name
    lines = [part.strip() for part in (candidate.line or '').split(',') if part.strip()]
    return f"{candidate.title} ({', '.join(lines) or '노선 모름'})"


def _ambiguous(query: str, names: list[str], total: int | None, hint: str, searched: str | None) -> RegionAmbiguousError:
    """후보를 앞의 몇 곳만 실은 REGION_AMBIGUOUS. `searched` 는 그 후보를 준 검색어로, 잘랐을 때 search locations 안내에 넣는다.

    그 후보가 search locations 에 없으면 `searched` 에 None 을 넘겨 안내를 붙이지 않는다.
    """
    shown = names[:AMBIGUOUS_CANDIDATES_SHOWN]
    if searched is not None and len(shown) < len(names):
        hint += MORE_CANDIDATES_HINT.format(shown=len(shown), query=searched)
    return RegionAmbiguousError(query, shown, total=total, hint=hint)


def resolve_place(client: PeterpanzClient, query: str, *, apartment: bool) -> PeterpanzPlace:
    """이름을 피터팬 위치 하나(동·역·대학)로 바꾼다. 요청 1~2회.

    아파트는 아파트 지도 검색창(`/v5/apt/search`), 그 밖은 원룸·빌라·오피스텔·상가 지도 검색창(`/houses/search/…`)으로 찾는다. 같은 이름이
    둘 이상이면 웹처럼 사람이 고르게 하고(REGION_AMBIGUOUS) 대신 고르지 않는다. 이름이 정확히 같은 후보만 고른다:
    후보 `title`(동은 시·도부터 이은 이름도) 이 검색어와 같은 곳이다. 같은 이름이 없고 검색어에 공백이 있으면 마지막 낱말로 한 번 더
    찾아 앞 낱말(시·도·구)이 맞는 동을 고른다 ('강남구 신사동'). 역·대학은 이때 고르지 않는다 (시·구를 붙여 역을 찾는 쓰임이 없다).
    고를 동이 없고 1회째 후보도 없으면 2회째 후보로 에러를 안내한다: 이름이 마지막 낱말과 같은 동이 있으면 그 동들, 없으면 같은 이름의
    역·대학(또는 '역' 을 붙인 이름의 역)을 이름만(그 이름의 곳이 둘 이상이면 좌표를) 넣으라고 알리고, 그것도 없으면 이름이 마지막 낱말로 시작하는 곳들
    (앞 낱말까지 맞는 동이 있으면 그 동만)을 알린다.
    피터팬 검색은 법정동만 동으로 주고 구·행정동·도로명·지번은 후보가 없다 (2026-12-23 실측: '역삼1동'·'강남구'·'테헤란로 152' region null).

    Args:
        apartment: 아파트 명령이면 True (아파트 지도 검색창).

    Raises:
        JibsaError: 검색어가 비었을 때 (INVALID_ARGUMENT), 전국·시·도·시·군·구 이름일 때 (REGION_NOT_SUPPORTED,
            시·군·구 꼴이어도 1·2회째 응답에 그 이름에 '역' 을 붙인 역 후보나 그 글자로 시작하는 동 후보가 있으면 막지 않는다).
        RegionAmbiguousError: 이름이 같은 곳이 여럿이거나, 같은 이름이 없는데 이름이 다른 후보가 여럿일 때,
            같은 이름의 곳이 번호 없이만 왔을 때. 후보(`candidates`)는 앞의 10곳만 싣는다.
        RegionNotFoundError: 찾지 못했을 때. 시·구를 붙인 역·대학 이름이면 hint 로 이름만(그 이름의 곳이 둘 이상이면 좌표를) 넣으라고 알린다.
    """
    q = _search_word(query)
    if not q:
        raise JibsaError(code='INVALID_ARGUMENT', message='검색어가 비었습니다', hint=NOT_FOUND_HINT)
    # 응답에 우연히 걸린 역을 후보로 묻지 않도록 요청 전에 막는다
    if q == NATIONAL_NAME or q in SIDO_OFFICIAL_NAMES or q in SIDO_OFFICIAL_NAMES.values():
        # '광주시' 는 경기도 광주시라 시·도가 아니다
        unit = '시·군·구' if q in CITY_NAMES_NOT_SIDO else '시·도·전국'
        raise JibsaError(
            code='REGION_NOT_SUPPORTED', message=f"피터팬은 {unit} 전체를 찾지 못합니다: '{q}'", hint=NOT_SUPPORTED_HINT,
        )
    found = _candidates(_search(client, q, apartment=apartment))
    # 리뷰 오탐 (2026-12-23): 위치 찾기는 동·역·대학 후보만 쓰고, 피터팬은 이 셋을 100곳에서 자르지 않는다 ('역' 검색에서
    # /houses/search·/v5/apt/search 모두 역 940·대학 407곳이 한 응답에 왔다). 100곳 상한은 단지 후보뿐이라 같은 이름 후보가
    # 잘려 하나만 남는 일이 없다
    exact = [candidate for candidate in found.items if q in (candidate.title, candidate.full_name)]
    unknown = found.unknown
    # 번호가 없어 고를 수 없지만 이름이 같은 후보. 하나 있으면 `exact` 가 하나여도 정확히 하나로 고를 수 없다
    # (번호도 이름도 없는 후보는 웹 검색창도 그릴 수 없어 웹에서도 그 한 곳만 보이므로 고르는 데 영향이 없다)
    unnumbered = [candidate for candidate in found.unnumbered if q in (candidate.title, candidate.full_name)]
    second: _Found | None = None
    if not exact and ' ' in q:
        *qualifiers, keyword = q.split()
        second = _candidates(_search(client, keyword, apartment=apartment))
        # 리뷰 오탐 (2026-12-23): 모호 에러가 보여 준 후보 이름(full_name, 예 '서울특별시 강남구 신사동')은 1회째 검색이 그 이름 그대로
        # 후보 하나를 주고 sido 도 정식 이름이라 여기(2회째)까지 오지 않는다 (강남구 신사동·수원시 팔달구 중동·전주시 덕진구 중동 실측)
        exact = [
            candidate for candidate in second.items
            if candidate.kind == 'dong' and candidate.title == keyword and _has_qualifiers(candidate.sido, candidate.gungu, qualifiers)
        ]
        unknown = second.unknown
        # 2회째가 같은 이름을 하나도 주지 않으면 1회째에 찾은 번호 없는 같은 이름 후보를 남긴다. 2회째 검색어(동 이름)가 1회째
        # 후보를 다 담는지는 서버 동작이라 jibsa 가 막지 못한다 (버리면 같은 이름의 곳이 있는데 REGION_NOT_FOUND 로 알린다)
        unnumbered = [
            candidate for candidate in second.unnumbered
            if candidate.kind == 'dong' and candidate.title == keyword and _has_qualifiers(candidate.sido, candidate.gungu, qualifiers)
        ] or ([] if exact else unnumbered)
    if len(exact) == 1 and not unnumbered:
        place = exact[0]
        return PeterpanzPlace(
            kind=place.kind, name=place.title, address=place.address, lat=place.lat, lng=place.lng, place_id=place.place_id,
        )
    if not exact and unnumbered:
        raise _ambiguous(q, [candidate.full_name for candidate in unnumbered], None, UNNUMBERED_ONLY_HINT, None)
    if exact:
        # 안내의 search locations 는 이 후보를 준 검색어로 부른다. 2회째 후보는 q 로 다시 찾으면 나오지 않는다
        searched = q if second is None else q.split()[-1]
        names = [candidate.full_name for candidate in exact] + [candidate.full_name for candidate in unnumbered]
        total = None if unknown or unnumbered else len(exact)
        if len(set(names)) < len(names):
            # 이름이 같은 후보는 이름으로 되물어도 가를 수 없어, 노선을 붙여 보이고 좌표로 찾게 한다
            hint = SAME_NAME_HINT.format(query=searched)
            if any(candidate.kind == 'station' for candidate in exact) or any(candidate.kind == 'station' for candidate in unnumbered):
                hint += SAME_NAME_STATION_HINT
            if unnumbered:
                hint += SAME_NAME_UNNUMBERED_HINT
            names = [_candidate_name(candidate) for candidate in exact] + [candidate.full_name for candidate in unnumbered]
            raise _ambiguous(q, names, total, hint, searched)
        if any(candidate.full_name == q for candidate in exact):
            # 주소를 모르는 동처럼 후보 이름이 검색어 그대로면 그 이름을 넣어도 같은 에러다
            hint = NAME_SAME_AS_QUERY_HINT.format(query=searched, name=quoted(q, '은/는'))
            if len(exact) > 1:
                hint += OTHER_CANDIDATES_HINT
            if unnumbered:
                hint += SAME_NAME_UNNUMBERED_HINT
        else:
            hint = UNNUMBERED_AMBIGUOUS_HINT if unnumbered else AMBIGUOUS_HINT
        raise _ambiguous(q, names, total, hint, searched)
    # 이름이 같은 곳이 없다: 1회째 응답의 후보로 어떻게 알릴지 정한다. 1회째 후보가 없으면 2회째(마지막 낱말) 후보로 알린다
    last_word = q.split()[-1]
    station_title = f'{last_word}역'
    seen: list[_Candidate | _Unnumbered] = [*found.items, *found.unnumbered]
    if second is not None:
        seen += [*second.items, *second.unnumbered]
    station_named = any(candidate.kind == 'station' and candidate.title == station_title for candidate in seen)
    dong_named = any(candidate.kind == 'dong' and candidate.title.startswith(last_word) for candidate in seen)
    # 아파트 검색은 이름을 못 찾으면 단지 번호 길을 알린다
    complex_hint = f'. {APT_COMPLEX_HINT}' if apartment else ''
    # 1회째 후보는 검색어 전체로 찾은 것이라 있으면 그것을 쓴다. 번호 없는 후보는 이름만 넣어도 못 찾아 권하지 않는다
    searched = q
    # 시·구를 견줄 수 없는 역·대학을 후보로 보이는지
    unchecked = False
    # 앞 낱말(시·도·구)에 맞지 않는 동을 후보로 보일 때 붙이는 안내
    elsewhere = ''
    if second is not None and not found.items:
        dongs = [candidate for candidate in second.items if candidate.kind == 'dong' and candidate.title == last_word]
        if dongs:
            # 앞 낱말까지 맞는 동은 위 `exact` 에서 이미 골랐거나 되물었다
            found = _Found(dongs, second.unknown, second.unnumbered)
            searched = last_word
            elsewhere = ELSEWHERE_DONG_HINT.format(qualifiers=' '.join(q.split()[:-1]))
        else:
            places = (
                [candidate for candidate in second.items if candidate.kind != 'dong' and candidate.title == last_word]
                or [candidate for candidate in second.items if candidate.kind == 'station' and candidate.title == station_title]
            )
            # 동 이름의 앞부분만 준 것이다 ('강원도 단구' → 단구동)
            prefixed = [candidate for candidate in second.items if candidate.kind == 'dong' and candidate.title.startswith(last_word)]
            # 앞 낱말(시·구)까지 맞는 동이 있으면 다른 지역의 동은 빼고('서울시 내곡' → 서초구 내곡동), 이름이 같은 역·대학은 함께 보인다
            # ('서울시 신림' → 관악구 신림동·신림역)
            qualified = [candidate for candidate in prefixed if _has_qualifiers(candidate.sido, candidate.gungu, q.split()[:-1])]
            # 시·군·구 검사보다 앞이다 ('서울 청구' 는 청구역을 찾는 것일 수 있다)
            if places and not qualified:
                # `places` 는 모두 이름이 같다. 번호 없는 후보까지 둘 이상이면 이름만 넣어도 REGION_AMBIGUOUS 라 좌표로 안내한다
                name = places[0].title
                unnumbered = [candidate for candidate in second.unnumbered if candidate.title == name]
                if len(places) + len(unnumbered) == 1:
                    raise RegionNotFoundError(q, hint=QUALIFIED_PLACE_HINT.format(name=name) + complex_hint)
                hint = QUALIFIED_SAME_NAME_HINT.format(name=name)
                if any(candidate.kind == 'station' for candidate in places) or any(candidate.kind == 'station' for candidate in unnumbered):
                    hint += SAME_NAME_STATION_HINT
                if unnumbered:
                    hint += SAME_NAME_UNNUMBERED_HINT
                raise RegionNotFoundError(q, hint=hint + complex_hint)
            # 앞 낱말까지 맞는 동이 없으면 역·대학 이름의 앞부분을 준 것일 수도 있다 ('서울시 홍익대' → 홍익대학교 서울캠퍼스·세종캠퍼스)
            others = [] if qualified else [
                candidate for candidate in second.items if candidate.kind != 'dong' and candidate.title.startswith(last_word)
            ]
            if prefixed or others:
                found = _Found([*qualified, *places] if qualified else [*prefixed, *others], second.unknown, second.unnumbered)
                searched = last_word
                unchecked = bool(places or others)
                if prefixed and not qualified:
                    elsewhere = ELSEWHERE_DONG_HINT.format(qualifiers=' '.join(q.split()[:-1]))
    # 피터팬 검색은 시·군·구를 지역(region)으로 주지 않는다 (2026-12-23 실측: '강남구' 는 region null, 역 1건만). '청구'·'동대구' 처럼 '역' 을
    # 붙이면 역 이름인 것은 1·2회째 응답에 그 역 후보가 있으면 막지 않는다 (2026-12-24 실측: '강남구' 후보는 '강남구청역' 이라 막는다).
    # 그 글자로 시작하는 동 후보가 있어도 동 이름의 앞부분이라 막지 않는다 (2026-12-28 실측: '단구' 는 동 후보 '단구동' 이 온다)
    if is_district_word(last_word) and not station_named and not dong_named:
        raise JibsaError(
            code='REGION_NOT_SUPPORTED', message=f"피터팬은 시·군·구 전체를 찾지 못합니다: '{q}'", hint=NOT_SUPPORTED_HINT,
        )
    # 행정동 이름이면 후보가 와도 법정동으로 찾으라는 안내를 앞에 붙인다
    legal = legal_dong_hint(q)
    # 검색어와 다른 이름이어도 이름이 같은 곳이 번호 없는 후보까지 둘 이상이면 그 이름을 넣어 다시 모호하다
    unnumbered_names = [candidate.full_name for candidate in found.unnumbered]
    counts = Counter([*(candidate.full_name for candidate in found.items), *unnumbered_names])
    if len(found.items) > 1:
        # 겹친 이름만 역에 노선을 붙여 보인다
        names = [_candidate_name(candidate) if counts[candidate.full_name] > 1 else candidate.full_name for candidate in found.items]
        hint = f'{legal}. {AMBIGUOUS_HINT}' if legal else AMBIGUOUS_HINT
        repeated = [candidate for candidate in found.items[:AMBIGUOUS_CANDIDATES_SHOWN] if counts[candidate.full_name] > 1]
        if repeated:
            station_repeated = any(candidate.kind == 'station' for candidate in repeated)
            hint += DUPLICATE_NAME_HINT.format(name=repeated[0].full_name)
            if station_repeated:
                hint += SAME_NAME_STATION_HINT
            if any(candidate.full_name in unnumbered_names for candidate in repeated):
                hint += SAME_NAME_UNNUMBERED_HINT
            if station_repeated:
                hint += LINE_NOT_IN_NAME_HINT
        hint += elsewhere
        if unchecked:
            hint += UNCHECKED_QUALIFIER_HINT
        raise _ambiguous(q, names, None if found.unknown else len(found.items), hint, searched)
    if found.items:
        name = found.items[0].full_name
        hint = (
            f"{legal}. 피터팬이 찾은 이름은 '{name}' 입니다" if legal
            else f"피터팬에는 {quoted(q, '과/와')} 이름이 같은 곳이 없습니다. 피터팬이 찾은 이름: '{name}'"
        )
        if name in unnumbered_names:
            hint += DUPLICATE_NAME_HINT.format(name=name)
            if found.items[0].kind == 'station':
                hint += SAME_NAME_STATION_HINT
            hint += SAME_NAME_UNNUMBERED_HINT + elsewhere
        elif elsewhere:
            hint += f'{elsewhere}. 맞으면 이 이름 그대로 넣으세요'
        elif not legal:
            hint += '. 이 이름 그대로 넣으세요'
        if unchecked:
            hint += UNCHECKED_QUALIFIER_HINT
        raise RegionNotFoundError(q, hint=hint + complex_hint)
    raise RegionNotFoundError(q, hint=(legal or NOT_FOUND_HINT) + complex_hint)


def point_place(lat: float, lng: float) -> PeterpanzPlace:
    """좌표를 위치로 (요청 없음)."""
    return PeterpanzPlace(kind='point', name=f'{lat}, {lng}', address=None, lat=lat, lng=lng, place_id=None)


def search_locations(client: PeterpanzClient, query: str) -> PeterpanzAptSearchV5ResponseModel:
    """장소·단지 후보를 찾는다 (요청 1회). 아파트 지도 검색창이라 역·대학·동에 단지(apt)까지 준다.

    Raises:
        JibsaError: 검색어가 비었을 때 (INVALID_ARGUMENT, 요청 전).
    """
    keyword = _search_word(query)
    if not keyword:
        raise JibsaError(code='INVALID_ARGUMENT', message='검색어가 비었습니다', hint=LOCATIONS_QUERY_HINT)
    return client.run_request_apt_search_v5(PeterpanzAptSearchV5RequestParameterModel(keyword=keyword))
