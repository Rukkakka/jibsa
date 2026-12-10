"""검색할 지역 이름(동·역·단지·재개발 구역·주소)을 지역으로 해석 (`resolve_search_region`)하고 좌표·시·도로 지역 코드를 찾는다."""

import re

from jibsa.core.address import normalize_address
from jibsa.core.errors import (
    JibsaError,
    RegionAmbiguousError,
    RegionNotFoundError,
)
from jibsa.core.korean import (
    is_dong_code,
    is_province_code,
    is_ri_code,
    particle,
    quoted,
)
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    note,
    null_items_note,
)
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.api.models.request.region import (
    NaverLegalDivisionSearchByCoordinateV1RequestParameterModel,
    NaverMapsSearchAddressV1RequestParameterModel,
    NaverSearchAutocompleteLegalDivisionsV1RequestParameterModel,
    NaverSearchAutocompleteSubwayStationsV1RequestParameterModel,
)
from jibsa.providers.naver.api.models.response.common import NaverCoordinatesModel
from jibsa.providers.naver.api.models.response.region import (
    NaverAddressElementsModel,
    NaverAddressModel,
    NaverAutocompleteComplexModel,
    NaverAutocompleteLegalDivisionModel,
    NaverAutocompletePageModel,
    NaverAutocompleteSubwayStationModel,
)
from jibsa.providers.naver.service.common.response import (
    result_with_null_items,
    unwrap,
)
from jibsa.providers.naver.service.region.common import (
    ambiguity_reason,
    autocomplete_items,
    candidate_count,
    city_districts,
    collect_matching,
    complex_label,
    has_more,
    is_district_level,
    more_candidates,
    null_only_error,
    only_district,
    pick_complex,
    search_complexes,
    stop_unless_only,
    sub_regions,
    sub_regions_response,
)
from jibsa.providers.naver.service.region.constants import (
    ADDRESS_LOT_ITEM_LEVEL,
    DIVISION_NAME_SUFFIXES,
    MAX_CANDIDATE_NOTES,
    WIDE_REGION_NOTE_MARK,
)
from jibsa.providers.naver.service.region.models.search import NaverRegion

from typing import (
    Literal,
)


def _lat_lng(coordinates: NaverCoordinatesModel | None) -> tuple[float, float]:
    """자동완성 후보의 (위도, 경도). 좌표가 없는 후보는 부르는 쪽이 먼저 멈춘다."""
    assert coordinates is not None
    return coordinates.y_coordinate, coordinates.x_coordinate


def _optional_lat_lng(coordinates: NaverCoordinatesModel | None) -> tuple[float | None, float | None]:
    """자동완성 후보의 (위도, 경도). 좌표 없이도 쓸 수 있는 후보(법정동 코드가 있는 동·단지)는 (None, None) 이다."""
    return (None, None) if coordinates is None else (coordinates.y_coordinate, coordinates.x_coordinate)


def _coordinates_needed(coordinates_required: bool, code: str | None) -> bool:
    """좌표 없는 후보를 위치로 쓸 수 없는지. 좌표가 꼭 필요한 호출이거나, 법정동 코드가 없거나, 리 코드(코드로 찾지 못하고 좌표로 법정동을 찾는다)면 참이다."""
    return coordinates_required or code is None or is_ri_code(code)


def _last_word(name: str) -> str:
    """전체 이름의 마지막 단어 ('서울시 강남구 역삼동' → 역삼동)."""
    return name.split()[-1] if name.split() else name


def _station_label(station: NaverAutocompleteSubwayStationModel) -> str:
    lines = ', '.join(line.name for line in station.line_infos)
    return f'{station.station_name}({lines})' if lines else station.station_name


def _wide_region_note(query: str, code: str | None, center: str, radius_km: float) -> str:
    """시·도·시·군·구 이름이라 넓어서 중심 반경 안만 찾았다는 안내. `WIDE_REGION_NOTE_MARK` 를 품는다."""
    # 주소 검색은 시·도 이름(서울, 전라남도)도 지역 하나로 준다 (서울 bcode 1100000000, 시·군·구 칸 빈 값, 2026-10-10)
    unit = '시·도' if is_province_code(code) else '시·군·구'
    return note(
        '범위',
        f"'{query}': {unit} {WIDE_REGION_NOTE_MARK} 중심({center})에서 "
        f'반경 {radius_km:g}km 안만 검색했습니다. 동·역 이름으로 좁혀 검색하세요',
    )


def _find_legal_division(
    client: NaverClient,
    query: str,
    radius_km: float | None,
    coordinates_required: bool = True,
) -> tuple[NaverRegion, list[str]] | None:
    """동 자동완성으로 법정동을 찾는다. 같은 이름이 여러 곳이면 고르지 않고 후보를 알린다.

    예전에는 첫 번째로 찾고 다른 곳을 `notes` 로 알리는 길도 있었는데, 그 길을 쓰던 `resolve_region_with_notes` 를 뺀 뒤 부르는
    곳이 모두 멈추는 쪽이라 지웠다 (2026-11-12 리뷰).
    이름은 검색어의 끝 단어로 맞춘다 ('수정구 신흥' 은 '신흥'). 이름이 끝 단어(끝말을 붙인 이름 포함)와 같은 곳이 없으면 웹
    검색창처럼 후보를 보여 주고 고르게 한다. 후보가 하나뿐이면 그곳으로 찾고 `[참고]` 로 알린다. 후보가 모두 검색어의
    '○가' 동('부민' → 부민동1가·2가·3가)이면 `_check_ga_dongs` 로 다른 시·구까지 '○가' 동을 모아, 둘 이상이거나 다음 쪽이
    남아 하나뿐인지 모르면 고르지 않고 멈추고, 한 곳뿐이면 그 동을 쓴다 (이미 받은 자동완성을 다시 쓸 수 있으면 다시
    부르지 않는다).
    이름이 맞는 동이 첫 쪽에 하나뿐이어도 다음 쪽이 남았으면 뒤쪽에 같은 이름의 동이 더 있을 수 있다. 이름 전체로 주소 검색
    1회를 더 해 하나뿐인지 확인하고, 확인할 수 없으면 고르지 않고 후보를 알린다 (2026-11-16 결정).
    좌표 없는 후보도 후보로 센다 (웹 검색창에는 후보로 보인다). 고른 동에 좌표가 없으면 다른 후보로 바꾸지 않고 멈춘다.
    다만 좌표가 꼭 필요하지 않은 호출(`coordinates_required` 가 거짓)은 법정동 코드가 있는 동·시·군·구면 좌표 없이도 돌려준다.
    후보가 빈 항목(null)을 빼고 읽었거나 다음 쪽이 있는지 알 수 없으면 하나뿐이라고 고르지 않는다 (`more_candidates`).

    Args:
        coordinates_required: 고른 곳의 좌표로 찾는 호출인지. 법정동 코드만 쓰는 호출(region-trend)은 거짓이다.

    Raises:
        RegionAmbiguousError: 같은 이름이 여러 곳일 때 ('신사' → 강남구·은평구·관악구 신사동), 이름이 같은 곳이 첫 쪽에
            하나뿐인데 다음 쪽이 남았고 하나뿐인지 확인할 수 없을 때, 이름이 같은 곳 없이 후보가 여럿일 때, '○가' 로
            나뉜 동의 앞 이름일 때.
        JibsaError: 고른 동에 좌표가 없고 좌표가 필요하면 REGION_NOT_FOUND. 후보가 모두 빈 항목(null)이거나 목록 칸이 null 이면 UPSTREAM_ERROR.
    """
    page = unwrap(
        client.run_request_search_autocomplete_legal_divisions_v1(
            NaverSearchAutocompleteLegalDivisionsV1RequestParameterModel(keyword=query)
        ),
        '지역 검색',
        hint='이름이 맞는지 확인하세요',
    )
    # 좌표 없는 후보도 센다. 먼저 빼면 웹에는 후보가 둘인데 하나가 좌표 없을 때 남은 하나를 '하나뿐' 으로 골라 버린다
    items = autocomplete_items(page, '법정동 자동완성')
    dropped = page.null_items('items')
    if not items:
        if dropped:
            # 빠진 자리가 이 이름일 수 있어 역·단지로 넘어가지 않는다
            raise null_only_error(query, '법정동 자동완성', dropped)
        return None
    # 자동완성은 한 쪽에 다섯 곳만 줘서 다음 쪽이 있으면 전체 수(totalCount)로 센다 ('송정' 은 첫 쪽 다섯 곳이 모두
    # 송정동이고 totalCount 14, 2026-10-11). totalCount 는 '중앙동1가' 같은 비슷한 이름도 세어 조금 많을 수 있다.
    # 빈 항목(null)이라 뺀 자리도 서버가 센 자리라 받은 수에 더한다. 다음 쪽이 있는지 알려 주지 않았거나 빈 항목을 뺐으면
    # 하나뿐이라고 단정하지 않는다
    received = len(items) + dropped
    more = more_candidates(page.total_count, page.has_next_page, received, dropped)
    # 하나뿐이라고 고르지 않고 멈출 때 message 끝에 붙일 까닭 (빈 항목을 뺐거나 다음 쪽이 있는지 모를 때)
    reason = ambiguity_reason('법정동 자동완성', dropped, has_more(page.total_count, page.has_next_page, received) is None)
    notes: list[str] = [null_items_note('네이버 법정동 자동완성', dropped)] if dropped else []
    # 이름은 끝 단어로 맞춘다. 검색어 전체('수정구 신흥')로 만들면 비교하는 끝 단어('신흥동')와 늘 달라 이름이 안 맞는다
    words = query.split()
    query_word = words[-1]
    # 동·구 이름을 끝말 없이 줘도('신흥', '해운대') 그 이름의 곳을 고른다. 첫 결과로 고르면 '신흥' 이 인천 신흥동1가가
    # 되고 같은 이름 신흥동 여러 곳(대전 동구·성남 수정구 …)을 알리지 않는다 (2026-10-11)
    names = {query_word, *(query_word + suffix for suffix in DIVISION_NAME_SUFFIXES)}
    named = next((item for item in items if _last_word(item.legal_division_name) in names), None)
    ga_bases = [_ga_dong_base(query_word, _last_word(item.legal_division_name)) for item in items]
    ga_base: str | None = None
    if named is not None:
        best = named
    elif all(base is not None for base in ga_bases):
        best = items[0]
        ga_base = ga_bases[0]
    else:
        # 이름이 다른 후보 중 첫 곳을 고르면 웹에서 사람이 고르는 것을 임의로 고르는 것이다
        stop_unless_only(
            query,
            [normalize_address(item.legal_division_name) for item in items],
            more,
            page.total_count,
            reason=reason,
        )
        best = items[0]
        address = normalize_address(best.legal_division_name)
        notes.append(note('참고', f"'{query}': 동 이름으로 {address}{particle(address, '을/를')} 찾았습니다"))
    if named is not None:
        # 이름이 맞는 곳은 끝말과 상관없이 모두 센다 ('신평' → 부산 신평동·당진 신평면. 웹 검색창은 둘 다 보여 준다).
        # 첫 이름의 끝말('신평동')만 세면 다른 끝말의 곳을 후보로도 알리지 않고 하나뿐이라 고른다
        same = [item for item in items if _last_word(item.legal_division_name) in names]
        if len({_last_word(item.legal_division_name) for item in same}) >= 2:
            # 아래 주소 검색은 이름 전체('신평동') 하나만 물어 다른 끝말의 곳이 후보에서 빠지므로 받은 후보로 멈춘다
            raise RegionAmbiguousError(
                query,
                [normalize_address(item.legal_division_name) for item in same[:MAX_CANDIDATE_NOTES]],
                candidate_count(len(same), page.total_count, more),
            )
    else:
        same = [item for item in items if _last_word(item.legal_division_name) == _last_word(best.legal_division_name)]
    # 이름이 맞는 동이 첫 쪽에 하나뿐이어도 다음 쪽이 남았으면 뒤쪽에 같은 이름 동이 더 있을 수 있다 (실제 '신흥' 응답에서
    # 성남 신흥동만 빼면 대전 신흥동 하나만 남아 안내 없이 동 경계로 썼다). 하나뿐인지 확인하지 못하면 고르지 않는다 (2026-11-16 결정)
    if len(same) >= 2 or (named is not None and more):
        full_name = _last_word(best.legal_division_name)
        confirmed = False
        if query_word != full_name:
            # 끝말 없는 이름('신흥')은 주소 검색이 못 찾지만 이름 전체('신흥동')로는 같은 이름 동을 모두 준다 (신흥동 14곳.
            # 자동완성은 대전·성남 2곳에 totalCount 12, 신사 2곳 ↔ 신사동 3곳, 2026-10-11). 그래서 이름 전체로 1회 더 물어
            # `search listings 신흥동` 과 같은 후보로 멈춘다
            others, others_total = _search_address(client, ' '.join([*words[:-1], full_name]))
            if others_total > 1:
                raise RegionAmbiguousError(
                    query, [item.full_address for item in others[:MAX_CANDIDATE_NOTES] if item.full_address], others_total,
                )
            # 주소 검색 1곳이 고른 동과 같은 곳일 때만 하나뿐이다. 주소 검색은 자동완성(법정동)에 없는 곳도 bcode 를 비워
            # 섞어 준다 ('신흥동' 14곳 중 부천 오정구·인천 제물포구 등 4곳, 2026-11-16 실측). 그 1곳이 다른 곳이면 고른 동과
            # 합쳐 두 곳인데 하나뿐이라 고르게 된다 (2026-11-16 리뷰). bcode 가 비었으면 같은 곳인지 몰라 확인하지 못한 것이다.
            # 고른 동의 코드도 비었으면 '' == '' 가 참이라 같은 곳으로 보게 되어, 코드가 있을 때만 확인한 것으로 본다 (2026-12-10 리뷰)
            elements = others[0].address_elements if others_total == 1 and others else None
            confirmed = elements is not None and bool(best.legal_division_number) and elements.bcode == best.legal_division_number
        if len(same) >= 2:
            raise RegionAmbiguousError(
                query,
                [normalize_address(item.legal_division_name) for item in same[:MAX_CANDIDATE_NOTES]],
                candidate_count(len(same), page.total_count, more),
            )
        if not confirmed:
            # 검색어가 이미 이름 전체라 위 주소 검색을 건너뛰었거나 주소 검색이 결과를 주지 않아 하나뿐인지 알 수 없다
            error = RegionAmbiguousError(
                query,
                [normalize_address(item.legal_division_name) for item in items[:MAX_CANDIDATE_NOTES]],
                candidate_count(len(items), page.total_count, more),
            )
            error.message += reason
            raise error
    if ga_base is not None and is_dong_code(best.legal_division_number):
        # 주소 검색이 못 찾은 '○가' 동의 앞 이름('부민')은 자동완성이 1가·2가·3가를 모두 주는데 첫 동을 고르면 다른 동이
        # 빠진다 (2026-10-30 실측: 부민 → 부산 서구 부민동1가·2가·3가). `_find_address` 처럼 '○가' 동이 여럿이면 멈춘다.
        # `_check_ga_dongs` 가 앞 이름으로 부르는 자동완성이 방금 받은 쪽과 같으면 다시 부르지 않는다: 검색어가 한 단어이고
        # 앞 이름 그대로면('충정로') 같은 keyword 를 두 번 부르는 것이고, 앞 이름보다 짧아도('부민') 다음 쪽이 없으면 방금 받은
        # 결과가 '부민동' 의 결과를 모두 담는다 (2026-11-16 실측: 둘의 후보가 같았다). 시·구를 붙인 검색어('서구 부민')는
        # keyword 가 달라 다시 부른다
        reuse = page if len(words) == 1 and (query_word == ga_base or not more) else None
        _check_ga_dongs(
            client, query, ga_base, best.legal_division_number, normalize_address(best.legal_division_name), page=reuse,
            notes=notes,
        )
    # 단위는 GUN·EUP 만 온다. 서울·경기도 같은 시·도는 그 안의 구(GUN)로 오고, 리는 자동완성에 나오지 않는다
    # (검색어 16개, 2026-10-09 확인). 그래서 EUP 가 아니면 시·군·구로 본다.
    if radius_km is not None and (is_district_level(best) or is_province_code(best.legal_division_number)):
        notes.append(_wide_region_note(
            query, best.legal_division_number, normalize_address(best.legal_division_name), radius_km,
        ))
    # 빈 글자 코드는 모름이다 (`_find_address` 의 bcode 와 같다)
    code = best.legal_division_number or None
    if best.coordinates is None and _coordinates_needed(coordinates_required, code):
        # 후보를 다른 곳으로 바꾸지 않는다 (웹에서 사람이 고르는 것을 임의로 고르는 것이라). `_find_complex` 와 같다
        address = normalize_address(best.legal_division_name)
        raise JibsaError(
            code='REGION_NOT_FOUND',
            message=f"{quoted(query, '은/는')} {address}{particle(address, '을/를')} 찾았지만 네이버가 좌표를 주지 않아 위치로 쓸 수 없습니다",
            hint='번지·도로명 주소로 다시 검색하거나 --lat/--lng 로 찾으세요',
        )
    lat, lng = _optional_lat_lng(best.coordinates)
    region = NaverRegion(
        name=_last_word(best.legal_division_name),
        # 자동완성은 '서울시 강남구 역삼동'·'세종시 세종시 반곡동' 처럼 줘 매물 주소처럼 정식 이름으로 바꾼다 (2026-10-11)
        address=normalize_address(best.legal_division_name),
        lat=lat,
        lng=lng,
        legal_division_code=code,
    )
    return region, notes


def _find_subway_station(
    client: NaverClient,
    query: str,
) -> tuple[NaverRegion, list[str]] | None:
    """역 자동완성으로 역을 찾는다. 이름이 검색어나 검색어+'역' 과 같은 역을 쓴다.

    이름이 같은 역이 없으면 웹 검색창처럼 후보를 보여 주고 고르게 한다 (2026-11-16 실측: '서울대' → 서울대입구역·
    서울대벤처타운역, '인천공항' → 인천공항1터미널역·2터미널역). 후보가 하나뿐이면 그 역으로 찾고 `[참고]` 로 알린다.
    이름이 같은 역이 여러 곳이어도 고르지 않고 후보를 알린다 (2026-11-17 실측: '시청역' 은 서울·대전·부산 시청역이 따로
    온다. 첫 역을 고르면 웹에서 사람이 고르는 것을 임의로 고르는 것이다). 역 이름·노선이 같은 역이 있어 후보에 좌표를
    붙여 좌표로 다시 찾게 한다. 같은 이름 역이 첫 쪽 끝까지 이어지면 다음 쪽도 받아 센다 (`collect_matching`).
    좌표 없는 후보도 후보로 센다 (웹 검색창에는 후보로 보인다). 고른 역에 좌표가 없으면 다른 후보로 바꾸지 않고 멈춘다.

    Raises:
        RegionAmbiguousError: 이름이 같은 역이 여럿이거나 남은 쪽에 더 있을 수 있을 때, 이름이 같은 역 없이 후보가 여럿일 때.
        JibsaError: 고른 역에 좌표가 없으면 REGION_NOT_FOUND. 후보가 모두 빈 항목(null)이거나 목록 칸이 null 이면 UPSTREAM_ERROR.
    """
    def fetch(number: int) -> NaverAutocompletePageModel[NaverAutocompleteSubwayStationModel]:
        return unwrap(
            client.run_request_search_autocomplete_subway_stations_v1(
                NaverSearchAutocompleteSubwayStationsV1RequestParameterModel(keyword=query, page=number)
            ),
            '역 검색',
            hint='이름이 맞는지 확인하세요',
        )

    page = fetch(0)
    items = autocomplete_items(page, '역 자동완성')
    # 빈 항목(null)이라 뺀 자리도 서버가 센 자리라 다음 쪽이 남았는지 셀 때 받은 수에 더한다
    dropped = page.null_items('items')
    if not items:
        if dropped:
            # 빠진 자리가 이 이름일 수 있어 단지로 넘어가지 않는다
            raise null_only_error(query, '역 자동완성', dropped)
        return None
    names = (query, f'{query}역')
    named = next((item for item in items if item.station_name in names), None)
    if named is None:
        received = len(items) + dropped
        stop_unless_only(
            query,
            [_station_label(item) for item in items],
            more_candidates(page.total_count, page.has_next_page, received, dropped),
            page.total_count,
            hint=f"후보의 역 이름 그대로 다시 검색하세요 (예: '{items[0].station_name}')",
            reason=ambiguity_reason('역 자동완성', dropped, has_more(page.total_count, page.has_next_page, received) is None),
        )
        best = items[0]
        notes = [note('참고', f"'{query}': 역 이름으로 {_station_label(best)}{particle(best.station_name, '을/를')} 찾았습니다")]
    else:
        best = named
        notes = []
        name = named.station_name
        collected, more, dropped = collect_matching(fetch, page, lambda item: item.station_name == name, '역 자동완성')
        same = [item for item in collected if item.station_name == name]
        if len(same) >= 2 or more is not False or dropped:
            # 같은 이름 역 후보 글
            candidates: list[str] = []
            for candidate_station in same[:MAX_CANDIDATE_NOTES]:
                if candidate_station.coordinates is None:
                    candidates.append(f'{_station_label(candidate_station)} (좌표 없음)')
                else:
                    # 받은 좌표를 그대로 쓴다. ':g' 는 유효숫자 6자리라 경도가 소수 셋째 자리(최대 약 44m 오차)로 잘린다
                    station_lat, station_lng = _lat_lng(candidate_station.coordinates)
                    candidates.append(f'{_station_label(candidate_station)} --lat {station_lat} --lng {station_lng}')
            error = RegionAmbiguousError(
                query,
                candidates,
                None if more is not False or dropped else len(same),
                hint='역 이름만으로는 고를 수 없어 후보에 붙은 --lat/--lng 로 다시 검색하세요',
            )
            error.message += ambiguity_reason('역 자동완성', dropped, more is None)
            raise error
    if best.coordinates is None:
        # 후보를 다른 곳으로 바꾸지 않는다 (웹에서 사람이 고르는 것을 임의로 고르는 것이라). `_find_complex` 와 같다
        raise JibsaError(
            code='REGION_NOT_FOUND',
            message=f"{quoted(query, '은/는')} {_station_label(best)}{particle(best.station_name, '을/를')} 찾았지만 네이버가 좌표를 주지 않아 위치로 쓸 수 없습니다",
            hint='역 둘레의 동 이름·주소로 다시 검색하거나 --lat/--lng 로 찾으세요',
        )
    lat, lng = _lat_lng(best.coordinates)
    region = NaverRegion(
        name=best.station_name,
        lat=lat,
        lng=lng,
    )
    return region, notes


def _find_complex(
    client: NaverClient,
    query: str,
    listing_search: bool,
    coordinates_required: bool = True,
) -> tuple[NaverRegion, list[str]] | None:
    """단지 이름 자동완성으로 단지를 찾아 그 좌표를 위치로 쓴다 (`pick_complex`).

    Args:
        listing_search: `search listings` 에서 부르는지. 그때만 단지 안 매물을 단지 번호(`--complex`)로 찾으라고 알린다.
        coordinates_required: 단지 좌표로 찾는 호출인지. 법정동 코드만 쓰는 호출(region-trend)은 거짓이라, 단지에 좌표가
            없어도 법정동 코드가 있으면 돌려준다.

    Raises:
        RegionAmbiguousError: 단지를 하나로 정할 수 없을 때.
        JibsaError: 정한 단지에 좌표가 없고 좌표가 필요하면 REGION_NOT_FOUND (단지는 찾았지만 위치로 쓸 수 없다).
            후보가 모두 빈 항목(null)이거나 목록 칸이 null 이면 UPSTREAM_ERROR.
    """
    found, total, has_next_page, dropped = search_complexes(client, query)
    if not found:
        if dropped:
            raise null_only_error(query, '단지 자동완성', dropped)
        return None

    def ambiguous_hint(item: NaverAutocompleteComplexModel) -> str:
        listings = (
            '단지 안 매물은 후보의 단지 번호로 찾으세요 '
            f'(예: jibsa naver search listings --complex {item.complex_number}). '
        ) if listing_search else ''
        # 후보 글에는 동까지의 주소만 있어(번지·도로명 없음) 그 동 이름으로 찾으면 단지 둘레가 아니라 동 전체가 된다.
        # `complex` 가 주는 번지 주소로 찾으면 그 지점 둘레를 반경으로 찾는다
        return (
            f'{listings}단지 둘레는 jibsa naver complex <후보의 단지 번호> 의 address(번지 주소)로 다시 검색하세요 '
            f'(예: jibsa naver complex {item.complex_number})'
        )

    best, notes = pick_complex(query, found, total, has_next_page, hint=ambiguous_hint, dropped=dropped)
    # 빈 글자 코드는 모름이다 (`_find_address` 의 bcode 와 같다)
    code = best.legal_division_number or None
    if best.coordinates is None and _coordinates_needed(coordinates_required, code):
        # 단지는 찾았으니 '지역을 찾지 못했습니다' 와 단지 이름으로 다시 검색하라는 힌트(같은 에러가 되풀이된다)를 주지 않는다
        listings = (
            f'단지 안 매물은 단지 번호로 찾고 (jibsa naver search listings --complex {best.complex_number}), '
        ) if listing_search else ''
        raise JibsaError(
            code='REGION_NOT_FOUND',
            message=f"{quoted(query, '은/는')} {complex_label(best)} 단지로 찾았지만 네이버가 좌표를 주지 않아 위치로 쓸 수 없습니다",
            hint=f'{listings}둘레는 jibsa naver complex {best.complex_number} 의 address(번지 주소)로 다시 검색하거나 --lat/--lng 로 찾으세요',
        )
    lat, lng = _optional_lat_lng(best.coordinates)
    region = NaverRegion(
        name=best.complex_name,
        address=normalize_address(best.legal_division_name),
        lat=lat,
        lng=lng,
        legal_division_code=code,
    )
    return region, notes


def _search_address(client: NaverClient, query: str) -> tuple[list[NaverAddressModel], int]:
    """사이트 검색창의 주소 검색 결과(좌표 있는 것)와 전체 수.

    Raises:
        JibsaError: 묶음은 왔는데 목록이나 전체 수가 비어 있으면 UPSTREAM_ERROR (못 찾은 것이 아니라 받지 못한 것).
    """
    result = unwrap(
        client.run_request_maps_search_address_v1(NaverMapsSearchAddressV1RequestParameterModel(query=query)),
        '주소 검색',
        hint='이름이 맞는지 확인하세요',
    )
    block = result.road_address if result.type == 'road-address' else result.jibun_address
    if block is None:
        return [], 0
    if block.items is None or block.total_count is None:
        # 찾으면 묶음에 전체 수와 목록이 함께 오고 못 찾으면 묶음 자체가 null 이다. 묶음만 있고 비었으면 받지 못한 것이다
        raise JibsaError(
            code='UPSTREAM_ERROR',
            message='네이버 주소 검색 응답에 목록이 없습니다',
            hint=f'잠시 뒤 다시 시도하세요. 계속되면 응답 형식이 바뀐 것이라 {UPDATE_MAYBE_NEEDED}',
        )
    items = [item for item in block.items if item.x is not None and item.y is not None]
    # 목록은 앞 10곳만 와서(중앙동 37곳) 개수는 totalCount 로 센다. 좌표 없는 항목은 실제로 오지 않아
    # (검색어 24개, 2026-10-09 확인) 걸러진 항목 때문에 totalCount 가 부풀 일은 없다.
    return items, max(block.total_count, len(items)) if items else 0


def _ga_dong_base(name: str, dong: str) -> str | None:
    """찾은 동이 검색어 끝 단어 `name` 의 '○가' 동이면 '○가' 를 뗀 앞 이름 ('성수동'·'성수' → 성수동1가 의 성수동). 아니면 None.

    주소 검색은 '동' 을 뺀 '성수' 에도 '성수동' 처럼 성수동1가 한 곳만 준다 (2026-10-28 실측). 검색어 바로 뒤에 숫자+'가' 가
    올 때만 '○가' 동으로 보면 '성수' 는 사이에 '동' 이 껴 1가만 찾고 안내도 없었다 (2026-10-28 리뷰).
    """
    match = re.fullmatch(r'(.+?)\d+가', dong)
    if match is None or match.group(1) not in (name, f'{name}동'):
        return None
    return match.group(1)


def _check_ga_dongs(
    client: NaverClient,
    query: str,
    base: str,
    code: str,
    address: str | None,
    *,
    page: NaverAutocompletePageModel[NaverAutocompleteLegalDivisionModel] | None = None,
    notes: list[str] | None = None,
) -> None:
    """'○가' 동의 앞 이름(성수동 → 성수동1가·성수동2가)으로 찾았을 때 '○가' 동이 둘 이상이면 고르지 않고 멈춘다.

    네이버 웹 검색창은 '성수동' 에 법정동 자동완성으로 성수동1가·성수동2가를 따로 보여 주고 고른 동 하나만 연다 (2026-11-16
    웹 대조). 첫 동을 고르거나 여러 동을 합치면 웹에서 볼 수 없는 결과라, 후보를 모두 알려 동 하나를 골라 다시 묻게 한다.
    같은 앞 이름의 '○가' 동은 다른 시·구에도 있다 (충정로1가는 중구, 충정로2가·3가는 서대문구). 그래서 웹 검색창처럼 앞
    이름으로 법정동 자동완성을 1회 불러 모은다. 다음 쪽이 없으면 그것만으로 다 본 것이고 (2026-11-16 실측: '성수동' 2곳·
    '충정로' 3곳·'부민동' 3곳, 다음 쪽 없음), 다음 쪽이 있으면('을지로' 7곳 중 첫 쪽 5곳, '종로' 는 첫 쪽이 종로구·청운동 등이라
    '○가' 동 0곳) 찾은 동의 시·구 하위 지역 목록을 1회 더 불러 합친다. 그래서 요청은 0~2회다 (이미 받은 자동완성 쪽을
    넘기면 다시 부르지 않는다). 검색어에 시·구를 붙였으면 ('서대문구 충정로') 그 시·구의 동만 센다. 같은 동의 '○가' 는
    몇 곳뿐이라(부민동 1가~3가) 자르지 않는다 (다방 `resolve_places` 와 같다). '○가' 동이 한 곳뿐이면 그 동을 그대로 쓴다. 다만 자동완성 다음 쪽이
    남았으면 하위 지역 목록이 덮지 않는 다른 시·구의 '○가' 동이 뒤쪽에 있을 수 있어, 한 곳뿐이어도 고르지 않고 멈춘다.

    Args:
        query: 사용자가 준 검색어 ('성수동', '성동구 성수').
        base: '○가' 를 뗀 앞 이름 (`_ga_dong_base`).
        code: 찾은 '○가' 동의 법정동 코드.
        address: 찾은 '○가' 동의 전체 주소. 하위 지역 목록은 동 이름만 줘('성수동2가') 후보 주소의 시·구를 여기서 붙인다.
        page: 앞 이름(`base`)으로 이미 받은 법정동 자동완성 쪽. 주면 다시 부르지 않고 이 쪽을 쓴다.
            Defaults to None (앞 이름으로 부른다).
        notes: 여기서 받은 자동완성 쪽에서 빈 항목(null)을 빼고 읽었을 때 안내를 붙일 목록 (받아 온 `page` 는 부른 쪽이 알린다).
            Defaults to None (안내하지 않는다).

    Raises:
        RegionAmbiguousError: '○가' 동이 둘 이상이거나, 한 곳뿐인데 자동완성 다음 쪽이 남았을 때 (candidate_count null).
            둘 이상이어도 다음 쪽이 남았으면 candidate_count 는 null 이다.
    """
    pattern = re.compile(rf'{re.escape(base)}(\d+)가')
    found_address = normalize_address(address) or ''
    parent = ' '.join(found_address.split()[:-1])
    # 법정동 코드 → (시·구, '○가' 번호, 동 이름, 전체 주소)
    found: dict[str, tuple[str, int, str, str]] = {}

    def add(number: str, full_address: str) -> None:
        words = full_address.split()
        match = pattern.fullmatch(words[-1]) if words else None
        if match is not None and number not in found:
            found[number] = (' '.join(words[:-1]), int(match.group(1)), words[-1], full_address)

    if page is None:
        page = unwrap(
            client.run_request_search_autocomplete_legal_divisions_v1(
                NaverSearchAutocompleteLegalDivisionsV1RequestParameterModel(keyword=base)
            ),
            '지역 검색',
            hint='이름이 맞는지 확인하세요',
        )
        if notes is not None and page.null_items('items'):
            notes.append(null_items_note('네이버 법정동 자동완성', page.null_items('items')))
    page_items = autocomplete_items(page, '법정동 자동완성')
    for item in page_items:
        add(item.legal_division_number, normalize_address(item.legal_division_name))
    if found_address:
        add(code, found_address)
    # 다음 쪽이 남았는지는 다른 자동완성 판정과 같게 본다 (hasNextPage 가 비어도 totalCount 가 받은 수보다 크면 남았다.
    # 둘 다 비어 모르거나 빈 항목을 뺐으면 남았다고 본다). 빈 항목(null)이라 뺀 자리도 서버가 센 자리라 받은 수에 더한다
    page_dropped = page.null_items('items')
    more = more_candidates(page.total_count, page.has_next_page, len(page_items) + page_dropped, page_dropped)
    if more:
        for sub in sub_regions(client, 'EUP', code[:5] + '00000'):
            add(sub.legal_division_number, f'{parent} {_last_word(sub.legal_division_name or "")}'.strip())
    # 시·구를 붙인 검색어('서대문구 충정로')는 그 시·구에서 찾았으니 붙인 이름이 주소에 없는 다른 시·구의 '○가' 동은 후보가
    # 아니다. 찾은 동과 같은 시·구(코드 앞 다섯 자리)의 동은 늘 센다
    prefix = set((normalize_address(' '.join(query.split()[:-1])) or '').split())
    entries = [
        entry for number, entry in found.items()
        if number[:5] == code[:5] or prefix <= set(entry[0].split())
    ]
    if len(entries) < 2 and not more:
        return
    if len(entries) < 2:
        # 하위 지역 목록은 찾은 동의 시·구만 덮어, 자동완성 다음 쪽에 다른 시·구의 '○가' 동이 있으면 빠진다. 하나뿐인지
        # 알 수 없어 고르지 않는다 (2026-11-17 리뷰. 이름이 맞는 동이 첫 쪽에 하나뿐인데 다음 쪽이 남았을 때와 같다)
        example = ' '.join([*query.split()[:-1], entries[0][2]]) if entries else None
        error = RegionAmbiguousError(
            query,
            [entry[3] for entry in entries],
            None,
            hint=(
                f"다른 시·구에도 '{base}○가' 동이 더 있을 수 있어 고르지 않았습니다. "
                + (f"'{example}' 처럼 " if example else '')
                + '동 이름 전체로 다시 검색하세요'
            ),
        )
        # 빈 항목·다음 쪽 모름 때문에 남았다고 본 것이면 다른 이름 해석처럼 message 끝에 까닭을 붙인다
        error.message += ambiguity_reason(
            '법정동 자동완성', page_dropped,
            has_more(page.total_count, page.has_next_page, len(page_items) + page_dropped) is None,
        )
        raise error
    # 시·구는 받은 순서를 지키고 그 안에서 '○가' 번호 순이다
    parents = list(dict.fromkeys(entry[0] for entry in entries))
    entries.sort(key=lambda entry: (parents.index(entry[0]), entry[1]))
    example = ' '.join([*query.split()[:-1], entries[0][2]])
    # 다음 쪽이 남았으면 하위 지역 목록이 덮지 않는 다른 시·구의 '○가' 동이 더 있을 수 있어 수는 모른다
    raise RegionAmbiguousError(
        query,
        [entry[3] for entry in entries],
        None if more else len(entries),
        hint=f"'{example}' 처럼 동 하나를 골라 다시 검색하세요",
    )


def _find_address(
    client: NaverClient,
    query: str,
    radius_km: float | None,
) -> tuple[NaverRegion, str, list[str]] | None:
    """사이트 검색창의 주소 검색. 번지·도로명이면 그 지점, 법정동이면 그 동, 시·군·구면 넓은 지역이다.

    동 이름 일부('송정')로 찾은 동은 동 이름 전체로 1회 더 물어 같은 이름 동이 여러 곳인지 본다 ('○가' 동은 '성수' →
    성수동처럼 앞 이름으로). '○가' 동의 앞 이름('성수'·'성수동')이면 다른 시·구까지 '○가' 동을 1~2회 더 물어
    (`_check_ga_dongs`) 둘 이상이면 멈춘다.

    Raises:
        RegionAmbiguousError: 같은 이름의 동·주소가 여러 곳일 때 (신사동 3곳, 중앙동 1 은 21곳, 송정 15곳), '○가' 로
            나뉜 동의 앞 이름일 때 (성수동 → 성수동1가·성수동2가, 충정로 → 중구 충정로1가·서대문구 충정로2가·3가).

    리뷰 오탐 (2026-11-24): 시·군·구 이름(서초·송파)은 주소 검색이 같은 이름 동까지 total 2곳 이상으로 줘 위에서
    REGION_AMBIGUOUS 로 멈추고, 대표 한 곳만 주는 것은 동 이름 일부('송정')라 이름 전체로 다시 묻는다. 분당은 같은 이름
    법정동이 없어 하나로 정해진다 (2026-11-24 리뷰 오탐 실측).
    """
    items, total = _search_address(client, query)
    if not items:
        return None
    if total > 1:
        raise RegionAmbiguousError(
            query, [item.full_address for item in items[:MAX_CANDIDATE_NOTES] if item.full_address], total,
        )
    notes: list[str] = []
    item = items[0]
    elements = item.address_elements or NaverAddressElementsModel()
    code = elements.bcode or None
    words = query.split()
    dong = elements.dongmyun or ''
    ga_base = _ga_dong_base(words[-1], dong) if is_dong_code(code) and not elements.ri else None
    # '○가' 동은 '○가' 를 뗀 앞 이름('성수' → 성수동)이 동 이름 전체다. 끝 단어가 그보다 짧을 때만 다시 묻는다. 번지('신사동
    # 535-1' → '신사동 신사동')나 앞 이름 그대로('성수동')까지 다시 물어 요청만 1회 늘었고 (2026-10-23 리뷰), '성수' 를
    # '성수동1가' 로 다시 물으면 그 한 곳만 와 앞 이름이 여러 곳인지 볼 수 없었다 (2026-10-28 리뷰)
    full_name = ga_base or dong
    if is_dong_code(code) and not elements.ri and dong.startswith(words[-1]) and full_name != words[-1]:
        # 동 이름 일부는 주소 검색이 대표 한 곳만 준다 ('송정' 은 부산 해운대구 송정동 1곳, '송정동' 은 15곳.
        # '역삼'·'역삼동' 은 둘 다 강남구 역삼동 1곳, 2026-10-11). 그래서 동 이름 전체로 다시 물어 여러 곳이면 멈춘다
        same, same_total = _search_address(client, ' '.join([*words[:-1], full_name]))
        if same_total > 1:
            raise RegionAmbiguousError(
                query, [other.full_address for other in same[:MAX_CANDIDATE_NOTES] if other.full_address], same_total,
            )
    if ga_base:
        # 주소 검색은 '성수동' 에 성수동1가 한 곳만 주고 2가가 있다는 것은 알리지 않는다 (2026-10-15 실측)
        # ga_base 는 is_dong_code(code) 일 때만 채운다
        assert code is not None
        _check_ga_dongs(client, query, ga_base, code, item.full_address, notes=notes)
    full_address = item.full_address or query
    if (item.item_level or 0) >= ADDRESS_LOT_ITEM_LEVEL or elements.jibun or elements.build_number:
        kind, name = '주소', full_address
    elif is_dong_code(code) and not elements.ri:
        kind, name = '동', elements.dongmyun or _last_word(full_address)
    elif elements.ri:
        # 리 코드(…21)를 legalDivisionArticleList 에 넣으면 리 자리를 무시하고 읍·면 전체를 준다 (문호리·수입리·
        # 서종면 모두 850건, 2026-10-09 확인). 그래서 동 경계 대신 반경이다. 리는 넓어(문호리 약 5×7km) 반경을 키우게 알린다
        kind, name = '지역', elements.ri
        if radius_km is not None:
            notes.append(note(
                '범위',
                f"'{query}': 리 단위는 경계 검색을 지원하지 않아 중심({full_address})에서 반경 {radius_km:g}km 안만 "
                '검색했습니다' + ('. 리 전체를 보려면 --radius 를 늘리세요 (최대 3km)' if radius_km < 3 else ''),
            ))
    elif elements.dongmyun:
        # 행정동(역삼1동, 관악구 신사동)은 법정동 코드가 비어 있어 동 경계로 찾을 수 없다
        kind, name = '지역', elements.dongmyun
        if radius_km is not None:
            notes.append(note(
                '범위',
                f"'{query}': 행정동이라 동 경계로 찾을 수 없어 중심({full_address})에서 반경 {radius_km:g}km 안만 "
                '검색했습니다. 법정동 이름(예: 역삼1동 → 역삼동)으로 검색하면 동 전체를 찾습니다',
            ))
    else:
        kind, name = '지역', _last_word(full_address)
        if radius_km is not None:
            notes.append(_wide_region_note(query, code, full_address, radius_km))
    region = NaverRegion(name=name, address=full_address, lat=item.y, lng=item.x, legal_division_code=code)
    return region, kind, notes


def resolve_search_region(
    client: NaverClient,
    query: str,
    radius_km: float | None = 1.0,
    *,
    # 리뷰 오탐 (2026-11-17): 호출부마다 달라야 할 인자(체크리스트 design-2)가 아니라 꺼진 상태가 정상인 기능 스위치다.
    # `--complex` 는 `search listings` 옵션이라 거기서만 켜고, search complexes·search redevelopments·region-trend 는 False 가 맞다
    listing_search: bool = False,
    coordinates_required: bool = True,
) -> tuple[NaverRegion, str, list[str]]:
    """`naver search listings` 등의 검색어를 검색 위치와 그 종류로 바꾼다.

    주소 검색 → 동 → 역 → 단지 순으로 찾고 처음 나온 결과를 쓴다. '역' 으로 끝나면 역을 먼저 찾는다
    (주소 검색이 역 이름을 찾지 못해 요청 1회가 헛돈다). 대개 요청 1회다 (동 이름 일부('송정')면 1회 더. 주소 검색으로 찾은
    '○가' 동('성수동')은 법정동 자동완성 1회에 그 다음 쪽이 있으면 하위 지역 목록 1회 더, 주소 검색이 못 찾아 자동완성으로
    찾은 앞 이름은 '충정로' 면 받은 자동완성을 다시 써 더 들지 않고, '부민' 이면 다음 쪽이 없을 때만 다시 쓰고 남았으면
    '부민동' 자동완성 1회 더, 둘 다 다음 쪽이 있으면 하위 지역 목록 1회 더. 이름이 맞는
    동이 자동완성 첫 쪽에 하나뿐이고 다음 쪽이 있으면 주소 검색 1회 더, 이름이 같은 역이 역 자동완성 첫 쪽 끝까지 이어지면
    다음 쪽 최대 2회 더). 검색어는 앞뒤 공백을 뗀다. 각 종류 안에서 이름이 맞는 곳이
    없거나 같은 이름이 여럿이면 고르지 않고 후보를 알린다 (후보가 하나뿐이면 그곳으로 찾고 `[참고]`).
    `radius_km` 는 안내에만 쓰고, 반경으로 찾지 않는 호출부(region-trend)는 None 을 넘겨 '반경 안만 검색했습니다' 안내를
    받지 않는다. 반경 검색이어도 '○가' 동의 앞 이름이면 멈춘다 (중심으로 쓸 동을 임의로 고르는 것이라).

    Args:
        listing_search: `search listings` 에서 부르는지. 단지 이름 후보가 여럿이거나 좌표가 없을 때 단지 안 매물을 단지
            번호(`--complex`)로 찾으라는 힌트를 이때만 붙인다 (다른 명령에는 다음 할 일이 아니다).
        coordinates_required: 찾은 곳의 좌표로 찾는 호출인지. 법정동 코드만 쓰는 호출(region-trend)은 거짓이라, 법정동 코드가
            있는 동·단지 후보는 좌표가 없어도 돌려준다 (그때 `NaverRegion` 의 lat·lng 가 None). 법정동 코드가 없거나 리 코드면
            좌표로 법정동을 찾으니 그때는 좌표가 없는 후보를 REGION_NOT_FOUND 로 멈춘다.

    Returns:
        tuple[NaverRegion, str, list[str]]: 위치, 종류('주소', '동', '역', '단지', '지역'), 안내.
            '동' 이면 법정동 코드가 있어 동 전체를 검색할 수 있다. `coordinates_required` 가 거짓일 때만 위치의 lat·lng 가 None 일 수 있다.

    Raises:
        RegionAmbiguousError: 같은 이름의 동·주소·역·단지가 여러 곳이거나, 이름이 맞는 동·역 없이 후보가 여럿이거나,
            이름이 맞는 동이 자동완성 첫 쪽에 하나뿐인데 다음 쪽이 남았고 하나뿐인지 확인할 수 없거나,
            '○가' 로 나뉜 동(성수동1가·성수동2가)의 앞 이름일 때.
        RegionNotFoundError: 넷 다 결과가 없을 때.
        JibsaError: 동·역·단지 이름으로 정한 곳에 좌표가 없으면 REGION_NOT_FOUND (그곳을 찾았다고 알린다). 검색어가
            공백뿐이면 요청 없이 INVALID_ARGUMENT. 자동완성 목록 칸이 null 이면 UPSTREAM_ERROR (`autocomplete_items`).
    """
    def legal_division(client: NaverClient, query: str, radius_km: float | None) -> tuple[NaverRegion, str, list[str]] | None:
        found = _find_legal_division(client, query, radius_km, coordinates_required)
        if found is None:
            return None
        region, notes = found
        code = region.legal_division_code
        # 리뷰 오탐 (2026-12-10): 법정동 코드가 빈 글자로 온 동(코드 None)은 여기서 '동' 이 아니라 '지역' 이라 (주소 검색 `_find_address` 도
        # `is_dong_code` 일 때만 '동'), docstring 의 "'동' 이면 법정동 코드가 있다" 는 맞다. 그런 후보는 검색 명령에서 반경 검색이 된다
        if code is None or not is_dong_code(code):
            return region, '지역', notes
        return region, '동', notes

    def station(client: NaverClient, query: str, radius_km: float | None) -> tuple[NaverRegion, str, list[str]] | None:
        found = _find_subway_station(client, query)
        return None if found is None else (found[0], '역', found[1])

    def complex_(client: NaverClient, query: str, radius_km: float | None) -> tuple[NaverRegion, str, list[str]] | None:
        found = _find_complex(client, query, listing_search, coordinates_required)
        return None if found is None else (found[0], '단지', found[1])

    # 웹 검색창은 앞뒤 공백을 떼고 보낸다 (번들 검색창 `e.trim()`). 떼지 않으면 '파크리오 ' 가 이름이 정확히 같은 단지를
    # 못 맞춰 후보 3곳으로 멈추고, 역 이름('강남역 ')도 이름 비교와 '역' 끝 검사에서 어긋난다 (2026-11-17 리뷰)
    query = query.strip()
    if not query:
        # 공백뿐인 검색어는 네 검색을 헛돌고(요청 4회) 끝 단어도 없다 (`_find_legal_division` 의 `words[-1]`)
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message='검색어가 비었습니다',
            hint='동·역·주소·단지 이름을 주거나 --lat/--lng 로 좌표를 주세요',
        )
    # 부르는 곳이 같게 (client, query, radius_km) 를 넘기므로 역·단지도 radius_km 를 받되 쓰지 않는다
    lookups = [_find_address, legal_division, station, complex_]
    if query.endswith('역'):
        lookups = [station, _find_address, legal_division, complex_]
    for lookup in lookups:
        found = lookup(client, query, radius_km)
        if found is not None:
            return found
    raise RegionNotFoundError(
        query,
        hint="주소(예: '역삼동 719-28', '테헤란로 152'), 동 이름(예: '역삼동'), 역 이름(예: '강남역'), "
        '단지 이름으로 다시 검색하거나 --lat/--lng 로 좌표를 직접 주세요',
    )


def legal_division_code_at(client: NaverClient, lat: float, lng: float) -> tuple[str, str | None] | None:
    """좌표가 속한 법정동 코드와 이름. 그 자리에 법정동이 없으면 None.

    Raises:
        JibsaError: 실패 응답(isSuccess false)이면 UPSTREAM_ERROR. 법정동 없음으로 보지 않는다.
    """
    response = client.run_request_legal_division_search_by_coordinate_v1(
        NaverLegalDivisionSearchByCoordinateV1RequestParameterModel(latitude=lat, longitude=lng)
    )
    # 바다처럼 법정동이 없는 좌표는 isSuccess true·result null 이다 (34.0,125.0·37.55,124.5·90,180, 2026-10-11).
    # 잘못된 좌표(-90,-180·경도 빠짐·문자)는 실패 봉투가 아니라 HTTP 400 FST_ERR_VALIDATION 이라, 이 엔드포인트의
    # 실패 봉투(isSuccess false)는 실측으로 재현되지 않았다. 다른 엔드포인트처럼 실패 봉투가 오면 법정동 없음으로 보지 않는다
    if response.is_success and response.result is None:
        return None
    division = unwrap(response, '좌표의 법정동', hint=None)
    if not division.legal_division_number:
        return None
    return division.legal_division_number, division.legal_division_name


def city_district_names(client: NaverClient, code: str) -> list[str] | None:
    """시·군 법정동 코드 아래 구 이름 (성남시 4113000000 → 성남시 수정구·성남시 중원구·성남시 분당구). 구가 없으면 [] (요청 1회).

    네이버는 구가 있는 시를 시·군·구 목록에 따로 두지 않고 그 구를 시·도 아래 바로 둔다 (`list_regions`). 그래서 시·도 아래
    시·군·구 목록(시·도 코드 = 앞 두 자리 + '00000000')에서 코드 앞 네 자리가 같고 시 자신이 아닌 곳이 그 시의 구다.
    구 있는 시 코드를 `legalDivisionArticleList` 의 시·군·구(GUN)에 넣으면 오류 없이 0건이라(성남시, 2026-11-18 실측) 경계로
    찾기 전에 구가 있는지 본다.

    구 이름은 시 이름을 붙여 준다 ('경기도 성남시 분당구' → 성남시 분당구). '남구' 처럼 같은 이름의 구가 여럿인 이름(남구 6곳)은
    REGION_AMBIGUOUS 라 시 이름을 붙인다. 하위 지역 조회가 실패하거나 고른 구 중 이름이 빈 곳이 있으면 None 이다 (구가 있는지·
    이름을 모름). 빈 이름을 빼면 모두 빈 경우가 [] ('구 없는 시') 와 섞이므로 빼지 않는다. 시·군·구 목록에서 빈 항목(null)을 빼고
    읽었으면 빠진 곳이 구일 수 있어 구가 있는지·이름을 모른다 (None).

    구 없는 시(구리시 4131000000)는 그 목록에 자기 코드로 있고 구 있는 시는 자기 코드 없이 구로만 있다. 그래서 고른 구가 없고
    목록에 시 자신(`legal_division_number == code`)도 없으면(빈 목록 포함) 구가 있는지 모르는 것이라 None 이다.
    """
    # 리뷰 오탐 (2026-11-18): 시 코드 앞 두 자리는 네이버 시·도 코드와 같다 (강원 51·전북 52·전남광주 12 모두 시·도 목록과 같은 새 코드, 전주·목포·춘천 실측)
    sido_code = code[:2] + '00000000'
    # 실패하면 CLI(`cli/naver/search/common.py` `area_location`)가 반경으로 찾았다는 [실패] 안내를 이미 낸다
    sub_regions, dropped = result_with_null_items(
        lambda: sub_regions_response(client, 'GUN', sido_code), notes=None, what='시·군·구 목록', unknown='',
    )
    # 빈 항목(null)을 뺐으면 빠진 곳이 구일 수 있어 구가 있는지·이름을 모른다 (CLI 가 모를 때의 안내를 낸다)
    if sub_regions is None or dropped:
        return None
    districts = city_districts(sub_regions, code)
    if not districts and not any(item.legal_division_number == code for item in sub_regions):
        return None
    names = [' '.join((item.legal_division_name or '').split()[-2:]) for item in districts]
    return None if '' in names else names


def only_district_of_province(client: NaverClient, sido_code: str) -> tuple[str, str] | None | Literal['unknown']:
    """시·도 법정동 코드(3600000000) 아래 시·군·구가 하나뿐이면 그 (법정동 코드, 이름), 여럿이면 None, 조회가 실패하면 'unknown' (요청 1회).

    세종은 시·군·구가 '세종시' 3611000000 하나뿐이라 그 시·군·구 경계가 곧 세종 전체다 (`list_regions` 와 같은 판정이다). 시·군·구
    목록에서 빈 항목(null)을 빼고 읽었으면 하나뿐인지 모르므로 조회가 실패한 것과 같게 'unknown' 이다.
    그 코드를 `legalDivisionArticleList` 의 시·군·구(GUN)에 넣으면 세종 전체 매물이 온다 (2026-11-19 실측).
    """
    # 실패하면 CLI(`cli/naver/search/common.py` `area_location`)가 반경으로 찾았다는 [실패] 안내를 이미 낸다
    children, dropped = result_with_null_items(
        lambda: sub_regions_response(client, 'GUN', sido_code), notes=None, what='시·군·구 목록', unknown='',
    )
    # 빈 항목(null)을 뺐으면 빠진 곳이 시·군·구일 수 있어 하나뿐인지 모른다 (조회 실패와 같게 CLI 가 모를 때의 안내를 낸다)
    if children is None or dropped:
        return 'unknown'
    only = only_district(children)
    return None if only is None else (only.legal_division_number, only.legal_division_name or only.legal_division_number)
