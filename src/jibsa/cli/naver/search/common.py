"""네이버 CLI 의 `jibsa naver search` 그룹과 지역 검색 명령이 함께 쓰는 값·헬퍼."""

import typer

from jibsa.cli.naver.common import districts_of_city, is_city_region, resolve_location
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.core.korean import (
    is_district_code,
    is_province_code,
)
from jibsa.core.notes import note
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.region.constants import (
    WIDE_REGION_NOTE_MARK,
)
from jibsa.providers.naver.service.region.models.search import NaverRegion
from jibsa.providers.naver.service.region.search import (
    only_district_of_province,
)

from typing import (
    Literal,
)


search_app = typer.Typer(help='지역에서 매물 또는 단지를 찾는다', no_args_is_help=True)


# 직방(zigbang search)의 동 경계 검색과 같은 안내. 동과 시·군·구 경계 검색이 함께 쓴다
WHOLE_BOUNDARY_NOTE: str = note('범위', '{name} 경계 안을 찾았습니다 (반경으로 찾으려면 --radius)')
# 시·군·구가 하나뿐인 시·도(세종)를 그 시·군·구 경계로 찾았다는 안내. 시·도 코드는 경계로 보낼 수 없어 그 아래 하나뿐인 시·군·구를 쓴다
SOLE_DISTRICT_NOTE: str = note(
    '범위', '시·군·구가 {district} 하나뿐이라 {name} 경계 안을 찾았습니다 (반경으로 찾으려면 --radius)',
)
# 반경 없이 시·군·구 경계 전체(GUN)로 찾는 지역 이름의 끝말. 구·군은 바로 경계로 찾는다. 시는 구가 없을 때만 경계로 찾는다.
# 구 있는 시(성남시 4113000000)는 시 코드 + GUN 이 오류 없이 0건이라 코드·이름만으로 구 없는 시(구리시 4131000000)와 가를 수
# 없다 (2026-11-18 실측). 그래서 시는 `city_district_names` 로 구가 있는지 본다 (요청 1회)
DISTRICT_NAME_SUFFIXES: tuple[str, ...] = ('구', '군')


def _boundary_unit(
    client: NaverClient, region: NaverRegion, kind: str, radius: float | None,
) -> tuple[str | None, list[str] | None]:
    """반경을 주지 않았을 때 반경 대신 경계 안 전체로 찾을 지역이면 그 경계의 단위('동' 또는 '시·군·구'), 아니면 None. 구 있는 시면 그 구 이름도 준다.

    동 이름(종류 '동')은 동 경계(EUP)다. 시·군·구(GUN)는 종류 '지역' 중 법정동 코드가 시·군·구 단위이고 이름이 구·군이거나
    구 없는 시인 곳이다 (시·도는 아니다, `DISTRICT_NAME_SUFFIXES`). 이름이 시면 구가 있는지 `city_district_names` 로 1회
    물어 구가 있으면 경계가 아니라 None 과 그 구 이름을 준다 (구 있는 시는 시 전체로 찾을 수 없다). 모두 법정동 코드가 있을
    때만이다.

    두 번째 값은 구 이름 목록이고 [] 는 알릴 구 이름이 없다는 뜻이다 (구 있는 시가 아니거나, 반경을 줘 구를 확인하지 않았다).
    구가 있는지 확인하지 못하면 (None, None) 이다 (구가 있는 시인지 모른다. 시 전체로 찾으면 오류 없이 0건일 수 있어 경계로
    찾지 않는다).
    """
    code = region.legal_division_code
    if radius is not None or code is None:
        return None, []
    if kind == '동':
        return '동', []
    if kind != '지역' or not is_district_code(code):
        return None, []
    if region.name.endswith(DISTRICT_NAME_SUFFIXES):
        return '시·군·구', []
    if not is_city_region(region, kind):
        return None, []
    districts = districts_of_city(client, region, kind)
    if districts is None:
        return None, None
    if districts:
        return None, districts
    # 구 없는 시는 경계로 찾는다
    return '시·군·구', []


def _search_scope(region: NaverRegion, whole: bool, radius: float | None) -> dict[str, object]:
    """어디를 찾았는지. 경계로 찾았으면 boundary(동·시·군·구 이름), 아니면 radius_km 다 (직방 search 와 같다)."""
    return {'boundary': region.name} if whole else {'radius_km': radius or DEFAULT_RADIUS_KM}


def _without_wide_note(notes: list[str]) -> list[str]:
    """지역 해석이 붙인 '넓은 지역이라 … 반경 안만 검색했습니다' 안내를 뺀다."""
    return [text for text in notes if WIDE_REGION_NOTE_MARK not in text]


def area_location(
    client: NaverClient,
    query: str | None,
    lat: float | None,
    lng: float | None,
    radius: float | None,
    *,
    listing_search: bool = False,
) -> tuple[NaverRegion, list[str], str | None, dict[str, object]]:
    """지역 안을 찾는 명령(search listings·complexes·redevelopments)의 검색 위치, 안내, 경계 법정동 코드, 찾은 범위.

    동·구·군과 구 없는 시 이름이고 반경을 주지 않았으면 그 경계 안 전체를 찾아 법정동 코드를 주고(단위는 코드로 정해진다,
    `boundary_filter`), 아니면 코드가 None 이라 반경 안을 찾는다. 구 있는 시(성남시)는 시 전체로 찾을 수 없어 반경으로 찾고
    구 이름을 알린다. 구가 있는 시인지 확인하지 못해도 반경으로 찾고 그 사실을 알린다 (이름이 시일 때만 요청 1회 늘어난다).
    시·도 이름은 시·군·구가 하나뿐인 시·도(세종)면 그 시·군·구 경계 전체로 찾는다 (이름이 시·도일 때만 요청 1회 늘어난다).
    서울·경기도처럼 시·군·구가 여럿이면 중심 반경이고, 하나뿐인지 확인하지 못해도 반경으로 찾고 그 사실을 알린다.
    범위는 결과에 붙이는 boundary 또는 radius_km 다 (`_search_scope`).
    """
    region, kind, notes = resolve_location(client, query, lat, lng, radius, listing_search=listing_search)
    code = region.legal_division_code
    # 반경을 주지 않은 시·도 이름일 때만 묻는다. `sole` 은 시·군·구가 하나뿐인 시·도(세종)면 그 (시·군·구 코드, 이름), 여럿이면
    # (서울·경기도) None, 조회가 실패하면 'unknown' 이다. 시·도 이름은 종류가 '지역'이고 법정동 코드가 시·도 코드다 (3600000000)
    sole: tuple[str, str] | None | Literal['unknown'] = None
    if radius is None and code is not None and kind == '지역' and is_province_code(code):
        sole = only_district_of_province(client, code)
    if isinstance(sole, tuple):
        # 시·군·구가 하나뿐인 시·도(세종)는 그 시·군·구 경계가 시·도 전체다. 지역 해석의 '시·도 단위의 넓은 지역이라 … 반경 안만
        # 검색했습니다' 안내는 경계로 찾으면 맞지 않아 뺀다. 결과 범위의 이름은 사용자가 준 이름이다
        district_code, district_name = sole
        notes = _without_wide_note(notes)
        notes.append(SOLE_DISTRICT_NOTE.format(name=region.name, district=district_name))
        return region, notes, district_code, _search_scope(region, True, radius)
    if sole == 'unknown':
        notes = _without_wide_note(notes)
        notes.append(note(
            '실패',
            f"'{query}': 시·도 아래 시·군·구를 확인하지 못해 시·도 전체 대신 중심({region.address or region.name})에서 "
            f"반경 {DEFAULT_RADIUS_KM:g}km 안만 찾았습니다. 동·역 이름으로 좁혀 검색하세요",
        ))
        return region, notes, None, _search_scope(region, False, radius)
    unit, city_districts = _boundary_unit(client, region, kind, radius)
    if unit is None:
        if city_districts is None:
            # 지역 해석이 붙인 '넓은 지역이라 … 반경 안만 검색했습니다' 안내 대신 구를 확인하지 못해 반경으로 찾았다는 이유를 알린다
            # (이유가 다른 두 안내를 함께 내지 않는다)
            notes = _without_wide_note(notes)
            notes.append(note(
                '실패',
                f"'{query}': 구가 있는 시인지 확인하지 못해 시 전체 대신 중심({region.address or region.name})에서 "
                f"반경 {DEFAULT_RADIUS_KM:g}km 안만 찾았습니다. "
                f"jibsa naver regions '{region.name}' 로 구 이름이 나오면 구 이름으로 찾으세요",
            ))
        elif city_districts:
            # 지역 해석이 붙인 '시·군·구 단위의 넓은 지역이라 …' 안내 대신 구 있는 시라서라는 이유와 구 이름을 알린다
            notes = _without_wide_note(notes)
            notes.append(note(
                '범위',
                f"'{query}': 구가 있는 시라 시 전체로 찾을 수 없어 중심({region.address or region.name})에서 "
                f"반경 {DEFAULT_RADIUS_KM:g}km 안만 검색했습니다. 구 이름({', '.join(city_districts)})으로 찾으면 그 구 전체를 찾습니다",
            ))
        elif radius is not None and kind == '지역' and (is_district_code(code) or is_province_code(code)):
            # 지역 해석의 '시·군·구(시·도) 단위의 넓은 지역이라 …' 안내는 --radius 를 줬기 때문에 반경으로 찾았다는 사실과 어긋난다.
            # 그 안내가 있었을 때만 바꾼다 (구 있는 시인지, 시·군·구가 하나뿐인 시·도인지는 묻지 않아 한 문장에 담는다)
            if any(WIDE_REGION_NOTE_MARK in text for text in notes):
                notes = _without_wide_note(notes)
                if is_province_code(code):
                    notes.append(note(
                        '범위',
                        f"'{query}': --radius 를 줘 중심({region.address or region.name})에서 반경 {radius:g}km 안만 검색했습니다. "
                        f"--radius 를 빼면 시·군·구가 하나뿐인 시·도(세종)는 그 전체를, 그 밖의 시·도는 중심 반경 {DEFAULT_RADIUS_KM:g}km 를 찾습니다",
                    ))
                else:
                    notes.append(note(
                        '범위',
                        f"'{query}': --radius 를 줘 중심({region.address or region.name})에서 반경 {radius:g}km 안만 검색했습니다. "
                        '--radius 를 빼면 그 구·군·시 경계 전체를 찾습니다 (구가 있는 시는 구 이름으로 찾으세요)',
                    ))
        return region, notes, None, _search_scope(region, False, radius)
    if unit == '시·군·구':
        # 지역 해석은 시·군·구 이름이면 늘 '반경 안만 검색했습니다' 를 붙인다. 경계로 찾으면 맞지 않는 안내라 뺀다
        notes = _without_wide_note(notes)
    notes.append(WHOLE_BOUNDARY_NOTE.format(name=region.name))
    return region, notes, region.legal_division_code, _search_scope(region, True, radius)
