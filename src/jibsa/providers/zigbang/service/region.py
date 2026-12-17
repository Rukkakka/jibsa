"""지역·역·좌표 해석과 동 경계, 아파트 동·구 지역 해석 (search locations, 모든 검색의 지역 해석)."""

import re
from collections.abc import Sequence

from jibsa.core.address import normalize_address
from jibsa.core.errors import (
    JibsaError,
    RegionAmbiguousError,
    RegionNotFoundError,
)
from jibsa.core.geo import (
    encode_geohash,
    geohashes_covering,
    geohashes_touching,
    in_multipolygon,
)
from jibsa.core.korean import (
    is_district_code,
    is_dong_code,
    is_province_code,
    is_ri_code,
    legal_dong_hint,
    quoted,
)
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    note,
)
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.api.models.request.region import (
    ZigbangLocalPolygonV2RequestParameterModel,
    ZigbangSearchServiceType,
    ZigbangSearchV2RequestParameterModel,
)
from jibsa.providers.zigbang.api.models.response.common import ZigbangSearchItemModel
from jibsa.providers.zigbang.service.common.constants import (
    UNEXPECTED_FORMAT_TEXT,
    UPSTREAM_RETRY_HINT,
)
from jibsa.providers.zigbang.service.common.models import (
    ZigbangAptRegion,
    ZigbangBoundary,
    ZigbangRegion,
    ZigbangRegionSearchResult,
)
from jibsa.providers.zigbang.service.common.text import text_or_none

from typing import Literal


# room·store·stay 의 --radius 최대. room·stay 의 동 경계 검색도 이 원보다 지도 칸이 많으면 반경으로 바꾼다 (wide_boundary_note)
MAX_RADIUS_KM: float = 5.0

# 경계를 물을 geohash 정밀도. 7 에서 옆 동이 잡히면 8 로 한 번 더 묻는다
BOUNDARY_GEOHASH_PRECISIONS: tuple[int, ...] = (7, 8)

# `search_items` 의 결과: (지역 검색 결과, 응답에서 빈 항목(null)이라 뺀 수). 이미 받은 검색 결과를 넘길 때 뺀 수와 떨어지지 않게 한 묶음으로 넘긴다
FoundItems = tuple[list[ZigbangSearchItemModel], int]


def search_items(
    client: ZigbangClient,
    query: str,
    *,
    service_type: ZigbangSearchServiceType = '원룸',
) -> tuple[list[ZigbangSearchItemModel], int]:
    """`/v2/search` 결과와 응답에서 빈 항목(null)이라 뺀 수를 함께 돌려준다 (뺀 수는 `search locations` 가 total 을 모름으로 두고,
    지역 해석이 찾는 곳이 빠졌을 수 있어 멈출 때 쓴다).

    기본(원룸)으로 찾으면 지역·역·학교·대학교가 나오고, 아파트 단지는 `service_type='아파트'`, 오피스텔 건물은
    `service_type='오피스텔'` 로 따로 찾아야 나온다 (2026-10-10 실측: 원룸으로는 헬리오시티·래미안대치팰리스 0건).
    지역 해석은 같은 이름 후보를 빠짐없이 세려고 좌표 없는 결과도 거르지 않는다. 먼저 버리면 `settled_item` 이 남은 한 곳을
    묻지 않고 고른다. 같은 곳(종류·이름·주소가 같은 결과)이 둘 이상이면 좌표 있는 쪽을 고르고(`_located_first`), 고른 곳에
    좌표가 없으면 좌표를 쓰는 경로의 `region_from_search_item` 이 알린다 (아파트 동·구와 search complexes 의 역·학교·동·구는
    좌표를 쓰지 않아 멈추지 않는다). 좌표를 그대로 내보내는 후보 목록(`search locations`)은 좌표 없는 후보를 직접 센다.
    """
    response = client.run_request_search_v2(
        ZigbangSearchV2RequestParameterModel(q=query, service_type=service_type)
    )
    return response.items, response.null_items('items')


def empty_search_error(query: str, dropped: int, hint: str | None = None) -> JibsaError:
    """지역 검색 결과가 하나도 없을 때 던질 에러. 뺀 빈 항목이 있으면 찾는 곳이 거기 있었을 수 있어 `UPSTREAM_ERROR`, 없으면 `RegionNotFoundError`.

    `hint` 는 `RegionNotFoundError` 일 때만 쓴다 (None 이면 그 에러의 기본 hint).
    """
    if dropped:
        return JibsaError(
            code='UPSTREAM_ERROR',
            message=f"직방 지역 검색 결과가 모두 빈 항목(null)이라 {quoted(query, '을/를')} 찾지 못했습니다",
            hint=UPSTREAM_RETRY_HINT,
        )
    return RegionNotFoundError(query, hint=hint)


def search_regions(
    client: ZigbangClient,
    query: str,
    *,
    service_type: ZigbangSearchServiceType = '원룸',
) -> list[ZigbangSearchItemModel]:
    """`search_items` 의 `/v2/search` 결과만 돌려준다 (뺀 빈 항목 수는 버린다). CLI 는 `search_items` 를 쓰고, 이 함수는 파이썬
    정문(`search_regions_result`)이 쓴다.
    """
    return search_items(client, query, service_type=service_type)[0]


def search_regions_result(
    client: ZigbangClient,
    query: str,
    *,
    service_type: ZigbangSearchServiceType = '원룸',
) -> ZigbangRegionSearchResult:
    """파이썬 정문이 안내를 결과 `notes` 로 받게 `search_regions` 를 감싼다.

    Returns:
        `search_regions` 의 후보를 `items` 에 담은 결과.
    """
    return ZigbangRegionSearchResult(items=search_regions(client, query, service_type=service_type))


def has_coordinates(item: ZigbangSearchItemModel) -> bool:
    return item.lat is not None and item.lng is not None


def has_legal_code(item: ZigbangSearchItemModel) -> bool:
    return bool(item.source and item.source.legal_division_code)


def _same_place(first: ZigbangSearchItemModel, second: ZigbangSearchItemModel) -> bool:
    """종류·이름·주소(설명)가 같은 결과는 직방이 같은 곳을 중복으로 준 것이다. 후보를 셀 때도 하나로 본다 (`settled_item`).

    이름이나 주소를 모르는(null·빈 글자) 결과끼리는 같다고 확정하지 않는다. 같은 결과 자신은 같은 곳이다.
    """
    if first is second:
        return True
    if text_or_none(first.name) is None or not first.description:
        return False
    return (first.type, first.name, first.description) == (second.type, second.name, second.description)


def _located_first(
    candidates: list[ZigbangSearchItemModel],
    chosen: ZigbangSearchItemModel,
) -> ZigbangSearchItemModel:
    """`chosen` 과 같은 곳(`_same_place`)의 결과 가운데 좌표가 있는 첫 결과. 없으면 `chosen` 이다.

    같은 곳이 중복으로 오면 첫 결과에만 좌표가 없을 수 있다. 첫 결과를 그대로 고르면 좌표가 있는 같은 곳이 뒤에 있는데도
    `region_from_search_item` 이 좌표 없음으로 멈춘다. 주소가 다른 후보는 다른 곳이라 넘어가지 않는다.
    """
    return next((item for item in candidates if _same_place(item, chosen) and has_coordinates(item)), chosen)


def search_item_name(item: ZigbangSearchItemModel) -> str:
    """검색 결과의 이름. 이름을 주지 않은 결과는 주소로 대신한다 (둘 다 없으면 빈 이름)."""
    return item.name or normalize_address(item.description) or ''


def search_item_has_dong_code(item: ZigbangSearchItemModel) -> bool:
    """검색 결과에 직방이 동(읍·면·동) 법정동 코드를 주었는지. 코드가 없는 '○가' 동은 경계(상가는 코드로 찾는 동 안)를 묻지 못한다."""
    return item.source is not None and is_dong_code(item.source.legal_division_code)


def region_from_search_item(item: ZigbangSearchItemModel) -> ZigbangRegion:
    """검색 결과 하나를 검색 중심 지역으로 바꾼다. 좌표를 쓰는 검색(room·store·stay, 아파트의 역·학교 위치)이 부른다.

    좌표를 쓰지 않는 아파트·단지 경로는 `resolve_apt_region`·검색 결과 그대로를 쓴다.

    Raises:
        JibsaError: 좌표가 없을 때 (`UPSTREAM_ERROR`). 좌표 없이 (0, 0) 으로 채우면 반경·경계가 엉뚱해지고, 다른 후보로
            조용히 넘어가면 같은 이름 후보 중 하나를 임의로 고르게 된다.
    """
    if item.lat is None or item.lng is None:
        name = search_item_name(item)
        raise JibsaError(
            code='UPSTREAM_ERROR',
            message=f"직방이 '{name}' 의 좌표를 주지 않아 검색 중심으로 쓸 수 없습니다",
            hint='같은 곳의 다른 이름(동·역 이름)으로 찾으세요',
        )
    return ZigbangRegion(
        name=search_item_name(item),
        # 설명은 정식 시·도 이름으로 오지만 세종 학교는 '세종특별자치시  반곡동' 처럼 공백이 두 칸이라 정규화한다 (2026-10-11)
        address=normalize_address(item.description),
        search_type=item.type,
        local1=normalize_address(item.source.local1) if item.source and item.source.local1 else None,
        local2=item.source.local2 if item.source else None,
        local3=item.source.local3 if item.source else None,
        subway_id=item.id if item.type == 'subway' and item.id > 0 else None,
        lat=item.lat,
        lng=item.lng,
        # 빈 글자는 코드를 주지 않은 것이다 (`has_legal_code`·`lacks_dong_code` 와 같게 모름)
        legal_division_code=text_or_none(item.source.legal_division_code) if item.source else None,
    )


def _qualified_item(query: str, same: list[ZigbangSearchItemModel]) -> ZigbangSearchItemModel | None:
    """같은 이름 후보 가운데 검색어의 앞 낱말(구·동 이름)이 주소에 모두 든 곳이 하나뿐이면 그 후보. 아니면 None.

    직방은 '신촌동 신촌역' 에도 서대문구 창천동·신촌동의 두 신촌역을 함께 준다 (2026-11-15 실측). 사용자가 붙인 낱말로
    가릴 수 있으면 임의로 고르는 것이 아니라 그 후보로 찾는다. 주소까지 같은 결과는 같은 곳으로 보고(`settled_item` 도
    주소로 후보를 센다) 첫 결과를 고르되 좌표가 없으면 좌표 있는 같은 곳을 고른다 (`_located_first`).
    주소를 주지 않은 후보가 섞여 있으면 그 후보가 다른 곳일 수 있어 None 이다 (주소 낱말로 가린 결과를 믿을 수 없다).
    """
    qualifiers = query.split()[:-1]
    if not qualifiers or any(not item.description for item in same):
        return None
    matched = [item for item in same if all(word in (item.description or '').split() for word in qualifiers)]
    if not matched or len({item.description for item in matched}) != 1:
        return None
    return _located_first(matched, matched[0])


def unknown_candidate_count(items: list[ZigbangSearchItemModel], item_type: str, dropped: int) -> int:
    """모르는 후보 수. 직방이 빈 항목(null)으로 준 자리(`dropped`)와 이름을 주지 않은 같은 종류 후보(빈 글자 포함)를 센다."""
    return dropped + sum(1 for item in items if item.type == item_type and text_or_none(item.name) is None)


def unknown_candidates_error(query: str, candidates: list[str], unknown: int, *, matched: bool) -> RegionAmbiguousError:
    """모르는 후보가 있어 한 곳으로 정하지 않을 때의 에러.

    Args:
        matched: 이름이 맞는 후보를 찾았으면 True (같은 이름의 다른 곳이 빠졌을 수 있다). 못 찾았으면 False (찾는 곳이 빈 항목이었을 수 있다).
    """
    missing = '같은 이름의 다른 곳이' if matched else '찾는 곳이 그 안에'
    return RegionAmbiguousError(
        query,
        candidates,
        None,
        # 리뷰 오탐 (2026-12-17): '좌표 옵션이 있는 명령은' 으로 조건을 달아 좌표 옵션이 없는 명령(search complexes·region-*)에서도 틀린 지시가 아니다
        hint=(
            f'직방 검색 결과에 빈 항목이나 이름 없는 후보가 {unknown}개 와서 {missing} 빠졌을 수 있어 고르지 않았습니다. '
            f'잠시 뒤 다시 시도하세요. 좌표 옵션(--lat/--lng)이 있는 명령은 좌표로 찾을 수 있습니다. {UPDATE_MAYBE_NEEDED}'
        ),
    )


def settled_item(
    query: str,
    items: list[ZigbangSearchItemModel],
    best: ZigbangSearchItemModel,
    *,
    dropped: int,
) -> ZigbangSearchItemModel:
    """고른 곳과 이름·종류가 같은 후보 가운데 검색할 곳 하나를 정한다. 여러 곳이면 고르지 않고 멈춘다.

    검색어 앞 낱말로 후보 하나가 가려지면(`_qualified_item`) 그 후보, 같은 이름·같은 종류 후보가 한 곳이면 `best` 다. 그
    한 곳이 같은 주소로 중복해 오면 좌표 있는 쪽을 돌려준다 (`_located_first`).
    이름이 비슷하기만 한 결과(세종 → 세종동·세종로)나 종류가 다른 결과(신사동 → 신사역)는 세지 않는다.

    첫 곳으로 찾으면 엉뚱한 곳의 결과가 조용히 나온다 (2026-10-15 실측: 신사동은 직방 첫 곳이 은평구. 2026-11-15 실측:
    양평역은 첫 곳이 서울 영등포구이고 경기 양평군 양평역은 안내로만 알렸다). 지역·역·학교 모두 같은 이름의 후보 중 하나를
    임의로 고르지 않는다 (docs/development/provider-conventions.md '웹 화면과의 대응'. 웹 검색창도 후보를 보여 주고
    사용자가 고른다). 전체 주소('서울특별시 강남구 신사동')는 직방이 학교만 찾아 주므로 낱말 하나를 붙인 검색어를 권한다
    (맨 아래 hint). 모든 검색이 이 함수로 정해, 검색어 앞 낱말로 가리는 규칙이 명령마다 다르지 않다.

    모르는 후보가 있으면 한 곳으로 정하지 않는다. 직방이 빈 항목(null)으로 준 자리(`dropped`)와 이름을 주지 않은 같은 종류 후보(빈 글자 포함)는
    같은 이름의 다른 곳일 수 있다 (고른 후보 자신이 이름을 주지 않았을 때도 같다). 같은 이름 후보가 둘 이상인데 주소를 주지 않은 곳이 있으면 그 후보가 다른 곳일 수 있다.

    Args:
        dropped: 지역 검색 응답에서 빈 항목(null)이라 뺀 수 (`search_items`).

    Raises:
        RegionAmbiguousError: 같은 이름·같은 종류의 후보가 여러 곳일 때, 또는 모르는 후보가 있어 한 곳으로 정할 수 없을 때.
    """
    same = [item for item in items if item is best or (item.type == best.type and text_or_none(item.name) is not None and item.name == best.name)]
    addresses = list(dict.fromkeys(item.description for item in same if item.description))
    unknown = unknown_candidate_count(items, best.type, dropped)
    if unknown:
        # 빠진 자리가 같은 이름일 수 있어 앞 낱말로 가려지든 주소가 하나뿐이든 고르지 않는다. 앞 낱말을 붙여 다시 검색해도 같은
        # 응답이면 또 멈추므로 다시 검색하라고 하지 않는다
        raise unknown_candidates_error(query, addresses or [best.name or query], unknown, matched=True)
    # 리뷰 오탐 (2026-12-17): 법정동 코드 없는 후보가 앞 낱말로 골라져 REGION_NOT_FOUND 로 끝나도, 모르는 후보는 위에서 먼저
    # REGION_AMBIGUOUS 로 멈췄으므로 그 갈래를 건너뛰지 않는다
    qualified = _qualified_item(query, same)
    if qualified is not None:
        return qualified
    if len(same) >= 2 and any(not item.description for item in same):
        # 주소를 주지 않은 후보가 다른 곳일 수 있어 주소가 하나뿐이어도 한 곳으로 정하지 않는다. 후보가 하나뿐이면 주소가 없어도 그 후보다
        raise RegionAmbiguousError(
            query,
            addresses or [best.name or query],
            None,
            # 리뷰 오탐 (2026-12-17): '좌표 옵션이 있는 명령은' 으로 조건을 달아 좌표 옵션이 없는 명령(search complexes·region-*)에서도 틀린 지시가 아니다
            hint='직방이 같은 이름 후보 중 주소를 주지 않은 곳이 있어 어느 곳인지 가리지 못했습니다. 잠시 뒤 다시 시도하세요. 좌표 옵션(--lat/--lng)이 있는 명령은 좌표로 찾을 수 있습니다',
        )
    if len(addresses) < 2:
        return _located_first(same, best)
    # 다른 후보로 다시 검색하는 법. 예로 드는 검색어는 후보 하나로 가려지는 것(`_qualified_item`)만 쓴다.
    # 구 이름을 뒤에 붙이면('신사동 강남구') 직방이 동 대신 학교 같은 다른 결과를 먼저 주므로, 후보 주소의 낱말을 앞에 붙인
    # 검색어를 예로 든다. 시·군·구 → 동 → 시·도 순으로 붙여 본다: 다른 구의 같은 이름 동은 '강남구 신사동', 후보가 모두 같은
    # 시·군·구면(신촌역: 서대문구 창천동·신촌동) '창천동 신촌역', 같은 이름 구(중구)는 '서울특별시 중구' 다 (2026-11-16 실측:
    # 직방은 '서울특별시 중구'·'서울 중구' 에 서울 중구 하나만 준다). 후보 하나로 가려지지 않는 검색어를 들면 따라도 같은 에러가
    # 되풀이됐다 (2026-11-16 리뷰: 중구에 '구 이름을 앞에 붙이라' 고 했다).
    name = best.name or query
    for candidate in same:
        # 후보 주소에서 검색어 앞에 붙여 볼 낱말과 그 단위. 주소 첫 낱말은 시·도라('서울특별시 중구', '세종특별자치시 반곡동') 시·군·구로 보지 않는다
        words = (candidate.description or '').split()
        district = next((word for word in reversed(words[1:]) if word[-1] in '시군구' and word != name), None)
        prefixes: list[tuple[str, str]] = []
        if district is not None:
            prefixes.append((district, district[-1]))
        if words and words[-1] not in (name, district) and words[-1][-1] not in '시군구':
            prefixes.append((words[-1], '동' if words[-1][-1] in '동가' else words[-1][-1]))
        if len(words) > 1:
            prefixes.append((words[0], '시·도'))
        for word, unit in prefixes:
            example = f'{word} {name}'
            matched = _qualified_item(example, same)
            if matched is not None and _same_place(matched, candidate):
                raise RegionAmbiguousError(
                    query, addresses, len(addresses), hint=f"'{example}' 처럼 {unit} 이름을 앞에 붙여 다시 검색하세요"
                )
    raise RegionAmbiguousError(
        query, addresses, len(addresses), hint='후보(candidates) 주소의 시·도·구·동 이름을 앞에 붙여 다시 검색하세요'
    )


def wide_area_note(query: str, region: ZigbangRegion, radius_km: float) -> str | None:
    """지역 결과의 주소가 시·도·군·구로 끝나면 (서울, 강남구, 세종시) 중심 반경만 검색했다는 안내. 아니면 None.

    반경으로 찾을 때만 붙인다 (동 경계·지역 전체·동·구 목록 검색에는 붙이지 않는다). 단어 수가 아니라 끝 글자로
    본다 (세종 반곡동은 두 단어지만 동).
    """
    words = (region.address or '').split()
    if region.search_type != 'address' or not words or words[-1][-1] not in '시도군구':
        return None
    unit = '시·도' if len(words) == 1 else '시·군·구'
    return note(
        '범위',
        f"{quoted(query, '은/는')} {unit} 단위의 넓은 지역이라 중심({region.address})에서 "
        f'반경 {radius_km:g}km 안만 검색했습니다. 동·역 이름으로 좁혀 검색하세요',
    )


def resolve_region_with_notes(
    client: ZigbangClient,
    query: str,
    *,
    radius_km: float = 1.0,
    found: FoundItems | None = None,
) -> tuple[ZigbangRegion, list[str]]:
    """지역명·역명을 반경 검색 중심점으로 바꾸고(지역(address) 결과 우선), 넓은 지역이거나 '○가' 로 나뉜 동이면 안내
    (`wide_area_note`·`ga_dong_note`)를 함께 준다. 같은 이름 후보가 여러 곳이면 멈춘다 (`settled_item`).

    `found` 는 같은 검색어로 이미 받은 `search_items` 결과다. 주면 지역 검색을 다시 하지 않는다.

    Raises:
        RegionNotFoundError: 결과가 하나도 없을 때.
        RegionAmbiguousError: 같은 이름·같은 종류의 후보(동·구·역·학교)가 여러 곳일 때, 모르는 후보가 있을 때 (`settled_item`).
        JibsaError: 결과가 모두 빈 항목일 때 (`UPSTREAM_ERROR`), 고른 곳에 좌표가 없을 때 (`region_from_search_item`).
    """
    region, split_note, _ = resolve_region_scope(client, query, found=found)
    wide_note = wide_area_note(query, region, radius_km)
    return region, [note for note in (wide_note, split_note) if note]


def dong_name(query: str) -> str:
    """검색어의 마지막 낱말. '○가' 동은 이 이름으로 비교한다.

    `settled_item` 이 권하는 대로 구 이름을 앞에 붙여도('성동구 성수동') 직방은 같은 동 후보를 주는데, 검색어 전체로
    비교하면 '○가' 동을 합치지 못했다 (2026-10-11 실측: '성동구 성수동' 은 2가 누락, '서구 부민동' 은 남부민동을 고름).
    """
    words = query.split()
    return words[-1] if words else ''


def best_region_item(
    query: str,
    items: list[ZigbangSearchItemModel],
    *,
    require_code: bool = False,
) -> ZigbangSearchItemModel | None:
    """검색 중심으로 쓸 지역(address) 결과. 지역 결과가 없으면 None.

    첫 지역 결과를 고르되, 그 이름이 검색어(마지막 낱말)와 다르고 '<검색어>N가' 동이 있으면 첫 '○가' 동을 고른다.
    직방은 '부민동' 을 [남부민동, 부민동1가, 부민동2가, 부민동3가] 순서로 줘서 첫 결과를 고르면 다른 동을
    찾는다 (2026-10-10 실측). 같은 이름의 지역이 뒤에 있어도 첫 결과를 둔다 (남동 → 남동구, 하동 → 하동군).
    `require_code` 면 법정동코드가 있는 지역만 본다 (아파트 지역 목록은 코드로 부른다).
    """
    name = dong_name(query)
    # 리뷰 오탐 (2026-11-22): 지역 화면 명령(region-info·region-real-price·region-ranking)이 역·학교·단지 이름을 첫 지역 결과의 다른 동으로
    # 바꾼다는 지적. 직방 지역 검색은 이름이 검색어로 시작하는 결과만 줘서 '잠실역'·'서울역'·'잠실중학교' 는 address 없이 역·학교만 오고
    # '잠실' 은 잠실동과 역·학교가 온다 (2026-11-22 실측). 그래서 완전한 역·학교 이름에 다른 동이 섞이지 않는다
    regions = [item for item in items if item.type == 'address' and (not require_code or has_legal_code(item))]
    if not regions:
        return None
    if regions[0].name != name and name.endswith('동'):
        pattern = re.compile(rf'{re.escape(name)}\d+가')
        return next((item for item in regions if item.name and pattern.fullmatch(item.name)), regions[0])
    return regions[0]


def region_scope_items(
    query: str,
    items: list[ZigbangSearchItemModel],
    *,
    dropped: int,
) -> tuple[ZigbangSearchItemModel, list[ZigbangSearchItemModel]]:
    """검색 결과만으로 검색 중심으로 쓸 곳과 함께 찾을 '○가' 동을 정한다. 요청도 좌표도 쓰지 않는다.

    어느 곳인지만 묻고 끝나는 쪽(단기임대의 '어느 동인지' 묻기)이 좌표 없는 후보에 막히지 않고 `divided_region_error` 를 낼 수
    있게, 지역(`ZigbangRegion`)으로 바꾸기 전의 검색 결과를 준다. `resolve_region_scope` 가 이 결과를 지역으로 바꾼다.

    Args:
        dropped: 지역 검색 응답에서 빈 항목(null)이라 뺀 수 (`search_items`).

    Returns:
        (고른 결과, 함께 찾을 '○가' 동 결과 (없으면 [])).

    Raises:
        RegionNotFoundError: 결과가 하나도 없을 때.
        RegionAmbiguousError: 같은 이름·같은 종류의 후보(동·구·역·학교)가 여러 곳일 때, 모르는 후보가 있을 때 (`settled_item`).
        JibsaError: 결과가 모두 빈 항목일 때 (`UPSTREAM_ERROR`).
    """
    if not items:
        raise empty_search_error(query, dropped, legal_dong_hint(query))
    # 같은 이름 후보가 여럿이어도 검색어 앞 낱말로 하나가 가려지면 그 후보가 검색 중심이다 ('신촌동 신촌역')
    best = settled_item(query, items, best_region_item(query, items) or items[0], dropped=dropped)
    return best, ga_dong_split(query, ga_dong_siblings(query, items, best), best)


def resolve_region_scope(
    client: ZigbangClient,
    query: str,
    *,
    found: FoundItems | None = None,
) -> tuple[ZigbangRegion, str | None, list[ZigbangSearchItemModel]]:
    """`resolve_region_with_notes` 와 같되 넓은 지역 안내 없이, '○가' 로 나뉜 동의 안내와 동들을 따로 준다.

    같은 이름의 동 없이 '<검색어>N가' 로만 나뉜 동(성수동 → 성수동1가·2가)이면 그 동들을 준다 (첫 동이 검색 중심).
    동 안을 찾는 쪽은 그 동들을 함께 찾고 안내를 빼며, 그 밖에는 안내만 붙인다. 넓은 지역 안내(`wide_area_note`)는
    넣지 않아, 반경으로 찾는 쪽이 붙인다.

    어느 동이 함께 걸리는지는 `region_scope_items`·`ga_dong_siblings`·`ga_dong_note` 만 판단한다
    (`resolve_apt_region` 도 같은 헬퍼를 쓴다). 그 동들을 어떻게 다룰지는 명령마다 다르다: room 은 지도 칸의 핀을 합친
    경계로 좁히고, store 는 서버에 동 코드를 함께 보내며, 지역 하나의 목록만 있는 apt·stay 는 합치지 않고 어느 동인지
    묻는다 (`divided_region_error`).

    Returns:
        (검색 중심, ○가 안내 또는 None, 합칠 ○가 동의 검색 결과 (없으면 [])). ○가 동은 좌표가 필요한 쪽(반경 없이 동 안을
        찾는 room·store)만 `region_from_search_item` 으로 바꾼다. 반경으로 찾을 때는 쓰지 않는데, 미리 바꾸면 쓰지 않을 동의
        좌표가 없다는 에러가 났다 (2026-11-20 리뷰).

    Raises:
        RegionNotFoundError: 결과가 하나도 없을 때.
        RegionAmbiguousError: 같은 이름·같은 종류의 후보(동·구·역·학교)가 여러 곳일 때, 모르는 후보가 있을 때 (`settled_item`).
        JibsaError: 결과가 모두 빈 항목일 때 (`UPSTREAM_ERROR`), 고른 곳에 좌표가 없을 때 (`region_from_search_item`).
    """
    items, dropped = search_items(client, query) if found is None else found
    best, split = region_scope_items(query, items, dropped=dropped)
    return (
        region_from_search_item(best),
        ga_dong_note(query, ga_dong_siblings(query, items, best), best),
        split,
    )


def ga_dong_siblings(
    query: str,
    items: list[ZigbangSearchItemModel],
    best: ZigbangSearchItemModel,
) -> list[ZigbangSearchItemModel]:
    """'<검색어>N가' 이름의 법정동 후보 (성수동 → 성수동1가·성수동2가). 고른 지역과 같은 시·구만 센다.

    '○가' 동은 이름이 검색어와 달라 `settled_item` 의 같은 이름 검사에 걸리지 않는데, 첫 후보만 찾으면
    나머지 '○가' 가 조용히 빠진다 (2026-10-10 실측: 성수동은 1가만 찾아 2가 상가 217건이 빠짐).
    이름·주소가 같은 중복 결과는 한 동으로 줄이고 좌표 있는 쪽을 남긴다 (`_located_first`, 순서는 처음 나온 자리). 줄이지
    않으면 room·store 가 같은 동을 두 번 합치거나 좌표 없는 쪽에 멈춘다.
    """
    name = dong_name(query)
    if best.type != 'address' or not name.endswith('동') or not best.description:
        return []
    parent = best.description.rsplit(' ', 1)[0]
    pattern = re.compile(rf'{re.escape(name)}\d+가')
    matched = [
        item for item in items
        if item.type == 'address' and item.name and pattern.fullmatch(item.name)
        and item.description and item.description.rsplit(' ', 1)[0] == parent
    ]
    unique: dict[tuple[str | None, str | None], ZigbangSearchItemModel] = {}
    for item in matched:
        unique.setdefault((item.name, item.description), _located_first(matched, item))
    return list(unique.values())


def ga_dong_split(
    query: str,
    siblings: list[ZigbangSearchItemModel],
    best: ZigbangSearchItemModel,
) -> list[ZigbangSearchItemModel]:
    """함께 찾을 '○가' 동 (검색 중심 포함). 검색어와 같은 이름의 동이 따로 있거나(당산동) 고른 지역이 '○가' 동이
    아니면 [] 라 그 동만 찾는다."""
    return [] if best.name == dong_name(query) or best not in siblings else siblings


def ga_dong_note(
    query: str,
    siblings: list[ZigbangSearchItemModel],
    best: ZigbangSearchItemModel,
    *,
    radius_hint: bool = True,
) -> str | None:
    """'○가' 동이 검색에서 빠졌다는 안내. 나뉜 동이 없으면 None.

    `radius_hint` 는 '--radius' 를 권할지다. 그 옵션이 없는 명령(search listings apt·search complexes)은 False 로 부른다.
    """
    names = [item.name for item in siblings if item.name]
    others = [name for name in names if name != best.name]
    if not others:
        return None

    def span(values: list[str]) -> str:
        return '·'.join(values) if len(values) <= 3 else f'{values[0]}~{values[-1]}'

    # '○가' 로 끝나 조사는 받침 없는 꼴(는·를·로)로 고정한다
    if best.name == dong_name(query):
        return note(
            '범위',
            f'이번 검색은 {best.name}만 찾았습니다. {span(others)}는 따로 있는 동이라 빠졌습니다. '
            + ('함께 보려면 각각 검색하거나 --radius 로 위치 기준으로 찾으세요' if radius_hint else '함께 보려면 각각 검색하세요'),
        )
    return note(
        '범위', f"{quoted(query, '은/는')} {span(names)}로 나뉘어 있어 {best.name}를 기준으로 찾았습니다. 다른 곳도 보려면 각각 검색하세요",
    )


def city_gu_items(
    query: str,
    items: list[ZigbangSearchItemModel],
    best: ZigbangSearchItemModel,
) -> list[ZigbangSearchItemModel]:
    """구가 있는 시(성남시)를 찾았으면 그 시의 구 결과 (검색 중심 포함). 아니면 [].

    직방 지역 검색은 구가 있는 시를 시 대신 그 구들로 준다 (2026-10-11 실측: 성남시 → 분당구·수정구·중원구, 수원시 4곳,
    창원시 5곳, 고양·용인·부천시 3곳, 포항시 2곳). 시 코드(성남시 41130)의 아파트 목록은 0건이라 첫 구만 찾으면 나머지
    구 매물이 조용히 빠진다 (분당구 255건만 찾고 수정구 558건·중원구 116건이 빠짐). 그래서 아파트·단기임대는 첫 구로 찾지 않고
    어느 구인지 묻는다 (`divided_region_error`).

    '시' 를 떼고 쓴 이름('성남')도 같은 시로 본다. 직방은 '성남' 에도 그 시의 구들을 맨 앞에 주는데, '시' 가 붙은 이름만
    보면 첫 구만 찾고 다른 구가 빠졌다는 안내도 없었다 (2026-10-28 실측: 성남·안양·고양 모두 구들이 맨 앞이고 같은 이름의
    동은 그 뒤, '성남' 아파트는 분당구 283건만 찾았다). 검색 중심이 '<이름>시 ○구' 가 아니면
    (동 이름 등 다른 뜻) 그대로 [] 다.
    """
    city = dong_name(query)
    if not city.endswith('시'):
        city += '시'
    if not (best.name or '').startswith(f'{city} ') or not best.description:
        return []
    parent = best.description.rsplit(' ', 1)[0]
    return [
        item for item in items
        if item.type == 'address' and (item.name or '').startswith(f'{city} ')
        and item.source and (item.source.legal_division_code or '').endswith('00000')
        and (item.description or '').rsplit(' ', 1)[0] == parent
    ]


def city_gu_search_items(query: str, items: list[ZigbangSearchItemModel]) -> list[ZigbangSearchItemModel]:
    """구가 있는 시(성남시)면 그 시의 구 검색 결과들 (검색 중심 구가 먼저). 아니면 []. 검색 중심은 `resolve_region_scope` 와 같이 고른다.

    지역(`ZigbangRegion`)으로 바꾸지 않는다. 좌표 없는 구가 섞여도 어느 구인지 묻는 에러(`divided_region_error`)가 좌표 에러로
    바뀌지 않고, 에러가 필요 없는 검색에서는 좌표를 보지 않는다.
    """
    best = best_region_item(query, items)
    return city_gu_items(query, items, best) if best else []


def merged_dong_region(
    region: ZigbangRegion,
    parts: list[ZigbangRegion],
    center: tuple[float, float] | None = None,
) -> ZigbangRegion:
    """'○가' 동들(성수동1가·2가)을 함께 찾은 결과의 검색 중심. room·store 가 같은 모양으로 낸다.

    이름·주소의 동을 '성수동1가·성수동2가' 로 바꾸고, 중심은 `center`(없으면 동 중심들의 가운데)로 옮기며,
    한 동의 법정동코드는 뗀다. 아파트·단기임대는 동들을 합치지 않아(`divided_region_error`) 쓰지 않는다.
    """
    names = '·'.join(part.name for part in parts)
    lat, lng = center or (sum(part.lat for part in parts) / len(parts), sum(part.lng for part in parts) / len(parts))
    parent = (region.address or '').rsplit(' ', 1)[0]
    return region.model_copy(update={
        'name': names, 'address': f'{parent} {names}'.strip(), 'lat': lat, 'lng': lng, 'legal_division_code': None,
    })


def divided_region_error(
    query: str,
    parts: Sequence[ZigbangRegion | ZigbangSearchItemModel],
) -> RegionAmbiguousError:
    """검색어가 직방이 따로 보여 주는 지역 여럿에 걸릴 때의 에러: '○가' 로 나뉜 동(성수동 → 성수동1가·2가), 구가 있는 시
    (성남시 → 분당구·수정구·중원구).

    지역 하나의 목록만 있는 조회(아파트 지역 목록, 단기임대 지역 검색)가 쓴다. 웹은 그 동·구를 하나씩 따로 보여 주고
    (2026-11-15 실측: 아파트 성남시 코드 41130 은 0건, 단기임대 검색창은 성수동1가·2가를 따로 준다), 목록 여럿을 합친
    순서·수는 웹에 없어 합치지 않고 어느 곳인지 묻는다. 지도 칸의 핀을 좁히는 room, 동 코드 여럿을 서버가 한 번에 받는
    store 는 합친 범위로 찾는다.

    `parts` 는 이름·주소만 쓴다. 좌표 없는 후보가 섞여도 묻는 에러가 좌표 에러(`region_from_search_item`)로 바뀌지 않게
    지역으로 바꾸기 전의 검색 결과(`ZigbangSearchItemModel`)도 받는다.
    """
    # 후보의 이름과 주소. 검색 결과는 `region_from_search_item` 과 같은 주소(정규화한 설명)를 쓴다. 이름을 주지 않은 검색 결과는 검색어로 대신한다
    labels = [
        (part.name, part.address) if isinstance(part, ZigbangRegion) else (part.name or query, normalize_address(part.description))
        for part in parts
    ]
    first = labels[0][0] if labels else query
    unit = '구 이름까지' if first.split()[-1].endswith('구') else '동 이름을 정확히'
    return RegionAmbiguousError(
        query,
        [address or name for name, address in labels],
        len(parts),
        hint=f"'{first}' 처럼 {unit} 주세요",
    )


def local_code_of(legal_division_code: str) -> str:
    """법정동코드 10자리를 직방 아파트 지역 코드로 줄인다.

    직방은 시·군·구 5자리, 읍·면·동 8자리로 찾는다. 10자리를 그대로 보내면 에러 없이 0건이다. 리(10자리 끝 두
    자리가 00 이 아님)는 읍·면 8자리로 올린다 (2026-10-11 실측: 양근리 4183025021 은 0건, 양평읍 41830250 은 88건).
    시·도 2자리도 에러 없이 늘 0건이라 (2026-10-11 실측: 11·41·26·36 모두 0건, 강남구 11680 은 1683건)
    `resolve_apt_region` 이 시·도를 `RegionNotFoundError` 로 거절해 여기에는 오지 않는다. 구가 있는 시의 시 코드(성남시
    41130)도 0건이라 (2026-11-15 실측) `resolve_apt_region` 이 어느 구인지 묻는다 (`city_gu_items`).
    """
    if is_province_code(legal_division_code):
        return legal_division_code[:2]
    if is_district_code(legal_division_code):
        return legal_division_code[:5]
    return legal_division_code[:8]


def resolve_apt_region(
    client: ZigbangClient,
    query: str,
    *,
    found: FoundItems | None = None,
    ri_check: str = 'address 로 위치를 확인하세요',
) -> tuple[ZigbangAptRegion, list[str]]:
    """아파트 검색 지역(동·구 하나)과 결과에 붙일 안내를 찾는다. 아파트는 반경이 아니라 동·구 단위로 조회한다.

    웹 지역 매물 화면(`/home/apt/items/{지역 코드}`)은 지역 코드 하나의 목록만 보여 준다 (2026-11-15 캡처). 그래서
    '○가' 로만 나뉜 동(성수동 → 성수동1가·2가)이나 구가 있는 시(성남시 → 분당구·수정구·중원구)는 목록을 합치지 않고
    어느 동·구인지 묻는다. `found` 는 같은 검색어로 이미 받은 `search_items` 결과다. 주면 지역 검색을 다시 하지 않는다.
    `ri_check` 는 리로 찾았을 때 [범위] 안내 끝에 붙이는, 어디서 위치를 확인하는지 알리는 문장이다 (위치를 확인할 칸이 명령마다
    달라 부르는 쪽이 바꿔 넘긴다).

    법정동 코드만 쓰고 좌표는 쓰지 않아, 직방이 좌표를 주지 않은 동·구도 찾는다 (좌표는 모름).

    Returns:
        (검색할 동·구, 안내).

    Raises:
        RegionNotFoundError: 법정동코드가 있는 지역 결과가 없거나(역 이름만 준 경우 등) 시·도일 때. 직방 지역 목록은
            시·도 코드에 늘 0건이다 (`local_code_of`). 행정동 이름이면 법정동으로 찾으라는 힌트가 붙는다 (`legal_dong_hint`).
        RegionAmbiguousError: 같은 이름의 동·구가 여러 곳일 때, 모르는 후보가 있을 때 (`settled_item`), 법정동 코드가 있는 지역 결과도
            이름이 같은 역·학교 결과도 없는데 모르는 후보가 있을 때, '○가' 로만 나뉜 동이거나 구가 있는
            시일 때 (`divided_region_error`).
        JibsaError: 지역 검색 결과가 모두 빈 항목일 때 (`UPSTREAM_ERROR`).
    """
    items, dropped = search_items(client, query) if found is None else found
    if not items and dropped:
        raise empty_search_error(query, dropped)
    best = best_region_item(query, items, require_code=True)
    # 같은 이름 동·구는 room·store·stay 와 같이 검색어 앞 낱말로 가리고, 가려지지 않으면 묻는다. 법정동코드가 없는 같은 이름 결과도
    # 후보로 센다: 아파트에 쓸 수 없어도 사용자가 찾는 곳이 그쪽일 수 있어 코드 있는 곳을 말없이 고르지 않는다 (2026-12-17 리뷰)
    if best is not None:
        settled = settled_item(query, items, best, dropped=dropped)
        # 같은 곳이 중복으로 와 좌표 있는 쪽을 골랐는데 그쪽이 코드를 주지 않았으면 코드 있는 쪽으로 찾는다 (같은 곳이다)
        best = best if not has_legal_code(settled) and _same_place(settled, best) else settled
    code = text_or_none(best.source.legal_division_code) if best and best.source else None
    if best is None and not any(item.type != 'address' and item.name == dong_name(query) for item in items):
        # 이름이 같은 역·학교 등 지역이 아닌 결과가 없는데 모르는 후보가 있으면 찾던 곳이 그 후보였을 수 있어 '없음' 으로 단정하지 않는다.
        # 이름이 같은 지역 결과라도 법정동 코드가 없으면(`has_legal_code`) 아파트에 쓸 수 없어 여기서 멈춘다 (빠진 빈 항목이 코드 있는 그
        # 동이었을 수 있다). 이름이 같은 역·학교가 있으면 여기서 멈추지 않는다: CLI(search listings apt)가 RegionNotFoundError 를 잡아
        # 그 위치가 속한 동으로 찾고, 역 종류의 빈 항목은 거기서 따로 센다
        unknown = unknown_candidate_count(items, 'address', dropped)
        if unknown:
            raise unknown_candidates_error(query, [query], unknown, matched=False)
    if best is None or code is None or is_province_code(code):
        # 행정동(역삼1동)은 직방 지역 검색이 0건이라(2026-10-11 실측: 역삼1동·화곡제1동·상계3.4동·월곡1동) 법정동으로 찾으라는
        # 힌트를 낸다. search listings apt 와 search complexes 가 같은 힌트를 내도록 여기서 정한다. 역 이름이면 CLI 가 이 에러를
        # 잡아 그 위치가 속한 동(`apt_dong_at`)으로 찾는다
        raise RegionNotFoundError(
            query,
            hint=legal_dong_hint(query)
            or "아파트는 동·구 단위로 조회합니다. 동 이름(예: '역삼동')이나 구 이름(예: '강남구'), 역 이름(예: '강남역')으로 다시 검색하세요",
        )
    # 구 단위로 조회해 넓은 지역 안내(wide_area_note)는 붙이지 않는다
    notes: list[str] = []
    gus = city_gu_items(query, items, best)
    if gus:
        raise divided_region_error(query, gus)
    # 지역 결과는 모두 법정동코드가 있어 (2026-10-11 실측: '○가' 동 145건·그 밖의 지역 25건) 형제 동은 코드로 다시 거르지 않는다
    siblings = ga_dong_siblings(query, items, best)
    split = ga_dong_split(query, siblings, best)
    if split:
        raise divided_region_error(query, split)
    if is_ri_code(code):
        # 리는 읍·면 지역 목록으로 찾는다 (local_code_of). 지역 결과의 local3 이 그 읍·면이다 (2026-10-11 실측: 양근리 → 양평읍)
        town = best.source.local3 if best.source and best.source.local3 else '읍·면'
        notes.append(note(
            '범위',
            f"{quoted(query, '은/는')} 리 단위라 직방이 리로는 찾지 않아 상위 {town} 전체에서 찾았습니다. {ri_check}",
        ))
    split_note = ga_dong_note(query, siblings, best, radius_hint=False)
    located = has_coordinates(best)
    apt_region = ZigbangAptRegion(
        name=best.name,
        address=normalize_address(best.description),
        lat=best.lat if located else None,
        lng=best.lng if located else None,
        local3=best.source.local3 if best.source else None,
        legal_division_code=text_or_none(best.source.legal_division_code) if best.source else None,
    )
    return apt_region, notes + ([split_note] if split_note else [])


def resolve_apt_area(
    client: ZigbangClient,
    query: str,
    *,
    ri_check: str,
    sido_message: str,
    sido_hint: str,
    not_found_hint: str | None = None,
) -> tuple[ZigbangAptRegion, Literal['동', '구'], str, list[str]]:
    """동·구 하나를 찾고 그 단위와 직방 지역 코드를 함께 준다 (`search complexes` 의 동·구, 지역 화면 명령 `region-info`·`region-real-price`·`region-ranking`).

    아파트 지역 해석(`resolve_apt_region`)과 같다: 같은 이름 동·구, '○가' 동, 구가 있는 시는 묻고, 리는 상위 읍·면으로 찾는다. 시·도 이름은
    에러(INVALID_ARGUMENT)로 알린다 (직방 지역 목록은 시·도 코드에 늘 0건이다 (`local_code_of`)). 서버가 시·도 코드를 받는 화면(지역 정보·
    랭킹)이 있어도 웹 지역 화면이 시·도를 보여 주는지 확인하지 못해 이 함수는 시·도를 받지 않는다.

    Args:
        ri_check: 리로 찾았을 때 [범위] 안내 끝에 붙는 문장 (`resolve_apt_region` 의 `ri_check`).
        sido_message: 시·도 이름일 때 에러 message 에서 `quoted(query, '은/는')` 뒤에 붙는 말.
        sido_hint: 시·도 이름일 때 에러 hint.
        not_found_hint: 주면 지역을 찾지 못했을 때(`RegionNotFoundError`) hint 를 이 말로 바꾼다. `resolve_apt_region` 의 일반 hint 는 역 이름으로
            다시 찾으라고 해, 역·학교 이름을 받지 않는 명령에는 맞지 않다. 행정동 이름이라 법정동으로 찾으라는 hint(`legal_dong_hint`)는
            그 명령에도 맞아 바꾸지 않는다.

    Returns:
        (찾은 동·구, 단위('구' 는 시·군·구, 리는 읍·면이라 '동'), 직방 지역 코드 (`local_code_of`), 안내).

    Raises:
        JibsaError: 시·도 이름일 때 (INVALID_ARGUMENT).
        RegionNotFoundError: 법정동코드가 있는 지역을 찾지 못했을 때.
        RegionAmbiguousError: 같은 이름의 동·구가 여럿이거나, '○가' 로만 나뉜 동·구가 있는 시일 때, 모르는 후보가 있을 때 (`resolve_apt_region`).
    """
    found = search_items(client, query)
    try:
        region, notes = resolve_apt_region(client, query, found=found, ri_check=ri_check)
    except RegionNotFoundError:
        best = best_region_item(query, found[0], require_code=True)
        sido_code = best.source.legal_division_code if best and best.source else None
        if sido_code is not None and not (is_district_code(sido_code) or is_dong_code(sido_code) or is_ri_code(sido_code)):
            raise JibsaError(
                code='INVALID_ARGUMENT',
                message=f"{quoted(query, '은/는')} {sido_message}",
                hint=sido_hint,
            ) from None
        if not_found_hint is not None and legal_dong_hint(query) is None:
            raise RegionNotFoundError(query, hint=not_found_hint) from None
        raise
    # 리뷰 오탐 (2026-12-16): resolve_apt_region 이 코드 없는 곳에서 먼저 던져 실행 중에는 닿지 않지만, legal_division_code 가 str | None 이라 아래 local_code_of 에 넘기려면 타입을 좁혀야 한다
    if region.legal_division_code is None:
        raise RegionNotFoundError(region.name)
    code = region.legal_division_code
    return region, '구' if is_district_code(code) else '동', local_code_of(code), notes


def merge_dong_boundaries(
    client: ZigbangClient,
    regions: list[ZigbangRegion],
) -> tuple[ZigbangBoundary | None, list[ZigbangRegion], list[ZigbangRegion]]:
    """'○가' 동들의 경계를 하나로 합친다 (동마다 경계 요청 1회).

    Returns:
        (합친 경계 (받은 경계가 없으면 None), 경계를 받은 동, 경계를 받지 못한 동). 경계 이름은 직방이 준 이름이라 동 이름과
        다를 수 있어, 어느 동의 경계를 받았는지는 이름이 아니라 이 목록으로 안다.
    """
    received: list[ZigbangRegion] = []
    missing: list[ZigbangRegion] = []
    boundaries: list[ZigbangBoundary] = []
    for region in regions:
        boundary = dong_boundary(client, region)
        if boundary is None:
            missing.append(region)
        else:
            received.append(region)
            boundaries.append(boundary)
    if not boundaries:
        return None, received, missing
    merged = ZigbangBoundary(
        name='·'.join(boundary.name for boundary in boundaries),
        code=boundaries[0].code,
        polygons=[polygon for boundary in boundaries for polygon in boundary.polygons],
    )
    return merged, received, missing


def boundary_expected(region: ZigbangRegion) -> bool:
    """이름으로 찾은 지역이 동 경계를 받을 수 있어야 하는 곳인지. 경계를 못 받았을 때 안내를 붙일지 가른다 (`boundary_missing_note`).

    동 코드(읍·면·동)인 지역이거나, 지역 결과인데 주소 끝 낱말이 동·가·읍·면 이고 법정동 코드를 주지 않은 곳이다. 리·구·시·시·도와
    역·학교는 원래 반경으로 찾아 해당하지 않는다.
    """
    return is_dong_code(region.legal_division_code) or lacks_dong_code(region)


def lacks_dong_code(region: ZigbangRegion) -> bool:
    """지역 결과의 주소 끝 낱말이 동·가·읍·면 으로 끝나는데 법정동 코드가 없는지 (동인데 직방이 코드를 주지 않은 곳)."""
    words = (region.address or '').split()
    return region.search_type == 'address' and not region.legal_division_code and bool(words) and words[-1][-1] in '동가읍면'


def boundary_missing_note(
    region: ZigbangRegion,
    radius_km: float,
    *,
    missing: str = '경계를',
    dongs: Sequence[ZigbangRegion | ZigbangSearchItemModel] | None = None,
    uncoded: Sequence[ZigbangSearchItemModel] = (),
) -> str:
    """동 경계(상가는 법정동 코드)를 받지 못해 동 안 대신 중심 반경으로 찾았다는 안내. 직방이 줄 것을 주지 않은 것이라 끝말이 업데이트 안내다.

    Args:
        missing: 직방이 주지 않은 것 (조사 포함). 상가는 경계가 아니라 법정동 코드로 동 안을 찾아 '법정동 코드를' 로 부른다.
        dongs: 그것을 주지 않은 동들. '○가' 동을 하나도 받지 못했으면 모두를 대고, 없으면 `region` 하나다. 중심은 늘 `region` 이다.
            이름만 쓰므로 좌표로 바꾸기 전의 검색 결과도 받는다 (상가는 코드 없는 동의 좌표를 쓰지 않아 좌표가 없어도 막지 않는다).
        uncoded: 법정동 코드를 주지 않아 경계를 묻지도 못한 '○가' 동들 (room·stay). `dongs` 와 이유를 나눠 알린다 (`missing_dongs_text`).
    """
    what = missing_dongs_text(dongs or (), uncoded, missing) if dongs or uncoded else f'{region.name} {missing}'
    center = f'중심({region.address})' if region.address else '중심'
    return note(
        '범위',
        f'직방이 {what} 주지 않아 동 안 대신 {center}에서 반경 {radius_km:g}km 안을 찾았습니다. {UNEXPECTED_FORMAT_TEXT}',
    )


def missing_dongs_text(
    dongs: Sequence[ZigbangRegion | ZigbangSearchItemModel],
    uncoded: Sequence[ZigbangSearchItemModel] = (),
    missing: str = '경계를',
) -> str:
    """직방이 주지 않은 것을 동마다 이유별로 적는다 ('성수동1가 법정동 코드를, 성수동2가 경계를'). 뒤에 '주지 않아' 가 온다.

    법정동 코드가 없는 동(`uncoded`)은 경계를 묻지도 못해 '법정동 코드를' 로, 나머지(`dongs`)는 `missing` 으로 부른다.
    """
    parts = []
    if uncoded:
        parts.append(f"{'·'.join(search_item_name(item) for item in uncoded)} 법정동 코드를")
    if dongs:
        names = '·'.join(dong.name if isinstance(dong, ZigbangRegion) else search_item_name(dong) for dong in dongs)
        parts.append(f'{names} {missing}')
    return ', '.join(parts)


def dong_boundary(client: ZigbangClient, region: ZigbangRegion) -> ZigbangBoundary | None:
    """지역이 읍·면·동이면 그 경계를 받는다 (1~2회 호출). 동이 아니거나 다른 동이 잡히면 None.

    경계 API 는 geohash 칸 중심이 속한 동을 주는데, 칸이 크면(정밀도 6 이하) 작은 동은 옆 동이 잡혀
    정밀도 7 로 묻고 법정동코드가 같은지 확인한다. 7 에서도 옆 동이 잡히면 8 로 한 번 더 묻는다 (2026-10-10
    실측: '○가' 동 64곳 중 6곳(부민동2가 등)이 7 에서 옆 동, 8 에서 모두 맞음).

    동 코드인데 None 이 되는 경우는 실측으로 없었다. 직방 지역 검색의 동 중심은 늘 그 동 경계 안이라 8 까지 물으면
    맞는다 (2026-10-11 실측: 강변·해안·섬처럼 모양이 복잡한 읍·면·동 28곳 모두 중심이 경계 안이고 경계를 받음).
    그래서 실측으로는 닿지 않지만, 직방이 경계를 주지 않아 반경으로 찾게 되면 호출하는 쪽이 안내를 붙인다
    (`boundary_expected`·`boundary_missing_note`. 직방이 응답 형식을 바꿨을 때 매일 API 감시가 잡는다).

    검색 결과의 종류(type)는 따로 보지 않는다. 법정동코드는 지역·아파트 결과에만 있고(역·학교·대학교 결과에는 키가
    없다), room·store·stay 가 쓰는 기본(원룸) 검색에는 아파트 결과가 나오지 않아 동 경계는 지역 결과로만 찾는다
    (2026-10-10 실측 15곳).
    """
    if not is_dong_code(region.legal_division_code):
        return None
    code = (region.legal_division_code or '')[:8]
    for precision in BOUNDARY_GEOHASH_PRECISIONS:
        response = client.run_request_local_polygon_v2(
            ZigbangLocalPolygonV2RequestParameterModel(geohash=encode_geohash(region.lat, region.lng, precision))
        )
        if response.code == code:
            break
    else:
        return None
    if response.geojson is None or not response.geojson.coordinates:
        return None
    return ZigbangBoundary(name=response.name or region.name, code=code, polygons=response.geojson.coordinates)


def scope_geohashes(
    region: ZigbangRegion,
    radius_km: float,
    boundary: ZigbangBoundary | None,
    precision: int,
) -> list[str]:
    """반경(또는 동 경계)을 덮는 geohash 칸."""
    if boundary is None:
        return geohashes_covering(region.lat, region.lng, radius_km, precision)
    return geohashes_touching(boundary.polygons, precision)


def wide_boundary_note(
    region: ZigbangRegion,
    boundary: ZigbangBoundary,
    precision: int,
    radius_km: float,
) -> str | None:
    """동 경계에 닿는 지도 칸이 반경 `MAX_RADIUS_KM` 원보다 많으면, 경계 대신 중심 반경으로 찾는다는 안내. 아니면 None.

    지도 칸마다 요청 1회라 큰 읍·면은 경계 검색이 요청을 많이 보낸다 (2026-10-10 실측: 홍천 내면은 원룸 41칸 × 유형 수).
    반경 5km 원은 원룸(정밀도 5) 11칸이다. 상가는 지도 칸 대신 서버의 동 코드 조회를 써서 이 검사를 거치지 않는다.

    경계 검색이 이어지면 검색 함수가 같은 칸을 다시 계산하지만, 이 검사를 통과한 경계는 칸이 적어 칸 목록을 넘기지
    않는다.
    """
    cells = len(geohashes_touching(boundary.polygons, precision))
    if cells <= len(geohashes_covering(region.lat, region.lng, MAX_RADIUS_KM, precision)):
        return None
    return note(
        '범위',
        f'{boundary.name} 경계가 넓어(지도 칸 {cells}개) 경계 대신 중심에서 반경 {radius_km:g}km 안만 찾았습니다. '
        '범위를 바꾸려면 --radius 를 주거나 역 이름으로 찾으세요',
    )


def outside_boundary(boundary: ZigbangBoundary | None, lat: float, lng: float) -> bool:
    """동 경계로 찾을 때 경계 밖이면 True. 반경 검색이면 늘 False."""
    return boundary is not None and not in_multipolygon(lat, lng, boundary.polygons)
