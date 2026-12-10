"""네이버 CLI 의 최상위 그룹 `jibsa naver` 와 여러 명령이 함께 쓰는 값·헬퍼."""

import re

import typer

from jibsa.cli.common.options import (
    csv_parts,
    require_korea,
)
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.core.korean import (
    is_district_code,
)
from jibsa.core.notes import note
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.common.constants import (
    TRADE_CODE_BY_NAME,
)
from jibsa.providers.naver.service.region.models.search import NaverRegion
from jibsa.providers.naver.service.region.resolve import (
    resolve_complex_number,
    resolve_redevelopment_number,
)
from jibsa.providers.naver.service.region.search import (
    city_district_names,
    resolve_search_region,
)


SOURCE: str = 'naver'
TRADE_TYPES: tuple[str, ...] = tuple(TRADE_CODE_BY_NAME)
# 지역 이름과 좌표를 함께 주면 좌표로 찾는다. 이름 주변을 찾았다고 오해하지 않게 알린다
COORDINATES_OVER_QUERY_NOTE: str = note(
    '범위', "--lat/--lng 좌표를 검색 중심으로 썼습니다. '{query}' 는 위치를 찾는 데 쓰지 않고 region.name 에만 붙였습니다",
)


# str.isdigit·isalnum 은 '²'·한글도 통과시켜 int() 가 PARSE_ERROR 를 내거나 요청 모델의 영어 오류가 나온다
NUMBER_PATTERN: re.Pattern[str] = re.compile(r'[0-9]+')


app = typer.Typer(
    help=(
        '네이버 부동산: 아파트·오피스텔·빌라 단지/매물/실거래가 (로그인 불필요). '
        '원본은 원 단위지만 출력은 만원으로 환산. 요청이 잦으면 수 분간 차단(429)되니 아껴 쓸 것'
    ),
    no_args_is_help=True,
)


# 구가 있는지 물어볼 시 이름의 끝말 (`is_city_region`). 구·군 끝말은 search/common.py 의 `DISTRICT_NAME_SUFFIXES`
CITY_NAME_SUFFIX: str = '시'


def lookup_complex_number(client: NaverClient, complex_: str, param_hint: str) -> tuple[int, bool | None, list[str]]:
    """단지 번호면 그대로, 이름이면 네이버 단지 검색으로 번호를 찾는다 (빌라 단지인지와 안내를 함께 준다). 후보가 여럿이면 REGION_AMBIGUOUS.

    Args:
        param_hint: 단지를 받은 인자·옵션 이름 (번호가 0 일 때의 사용법 오류에 쓴다).
    """
    # 붙여 넣은 번호의 앞뒤 공백(' 8928')을 먼저 떼야 번호를 이름으로 찾지 않는다
    complex_ = complex_.strip()
    if NUMBER_PATTERN.fullmatch(complex_) is None:
        return resolve_complex_number(client, complex_)
    if int(complex_) < 1:
        raise typer.BadParameter('단지 번호는 1 이상입니다', param_hint=param_hint)
    return int(complex_), None, []


def is_area_number(area: str) -> bool:
    """재개발 구역 인자가 번호인지(앞뒤 공백은 뗀다). 아니면 이름이라 네이버 재개발 구역 검색으로 번호를 찾는다."""
    return NUMBER_PATTERN.fullmatch(area.strip()) is not None


def redevelopment_number(client: NaverClient, area: str, param_hint: str) -> tuple[int, list[str]]:
    """구역 번호면 그대로, 이름이면 네이버 재개발 구역 검색으로 번호를 찾는다 (안내를 함께 준다). 후보가 여럿이면 REGION_AMBIGUOUS.

    Args:
        param_hint: 구역을 받은 인자·옵션 이름 (번호가 0 일 때의 사용법 오류에 쓴다).
    """
    # 붙여 넣은 번호의 앞뒤 공백(' 10017678')을 먼저 떼야 번호를 이름으로 찾지 않는다
    area = area.strip()
    if not is_area_number(area):
        return resolve_redevelopment_number(client, area)
    if int(area) < 1:
        raise typer.BadParameter('재개발 구역 번호는 1 이상입니다', param_hint=param_hint)
    return int(area), []


def split_dongs(values: list[str] | None) -> list[str]:
    """`--building-dong 101 --building-dong 102동` 과 `--building-dong 101,102동` 을 모두 받는다 (이름 확인은 동 목록 조회 뒤).

    값 하나가 통째로 비면(`--building-dong ''`) 막는다. 끝에 쉼표가 붙은 값(`101동,`)은 빈 조각만 건너뛴다.
    """
    dongs: list[str] = []
    for value in values or []:
        parts = csv_parts(value)
        if not parts:
            raise typer.BadParameter(f"동 이름이 비었습니다: '{value.strip()}'", param_hint='--building-dong')
        dongs += parts
    return list(dict.fromkeys(dongs))


def require_location(query: str | None, lat: float | None, lng: float | None) -> None:
    """지역 이름이나 좌표가 있어야 한다. 좌표를 하나만 줬으면 '둘 다 주세요' 가 맞는 안내라 먼저 본다."""
    require_korea(lat, lng)
    if query is None and (lat is None or lng is None):
        raise typer.BadParameter('지역 이름 또는 --lat/--lng 를 주세요', param_hint='query')


def resolve_location(
    client: NaverClient,
    query: str | None,
    lat: float | None,
    lng: float | None,
    radius: float | None,
    *,
    radius_search: bool = True,
    listing_search: bool = False,
) -> tuple[NaverRegion, str, list[str]]:
    """검색 위치, 그 종류, 안내. 좌표를 주면 좌표(종류 '좌표')가 이름보다 앞선다.

    반경으로 찾지 않는 명령(region-trend)은 `radius_search=False` 로 '반경 안만 검색했습니다' 안내를 받지 않는다.
    `listing_search` 는 `search listings` 에서만 켠다 (단지 이름 후보에 `--complex` 힌트를 붙인다, `resolve_search_region`).
    좌표로 찾지 않는 명령(`radius_search=False`)은 법정동 코드가 있는 동·단지 후보가 좌표 없이 와도 받는다 (그때 lat·lng 가 None).

    이름은 네이버 주소 검색 → 자동완성(동 → 역 → 단지)으로 찾는다. 못 찾으면 REGION_NOT_FOUND, 여러 곳이면
    REGION_AMBIGUOUS, 막히면 RATE_LIMITED 로 끝낸다 (다른 소스로 대신 찾지 않는다).
    """
    if lat is not None and lng is not None:
        notes = [COORDINATES_OVER_QUERY_NOTE.format(query=query)] if query is not None else []
        return NaverRegion(name=query or f'{lat},{lng}', lat=lat, lng=lng), '좌표', notes
    # 좌표가 없으면 require_location 이 이름을 요구했다
    assert query is not None
    return resolve_search_region(
        client, query, (radius or DEFAULT_RADIUS_KM) if radius_search else None, listing_search=listing_search,
        coordinates_required=radius_search,
    )


def is_city_region(region: NaverRegion, kind: str) -> bool:
    """구가 있는지 물어볼 시 이름인가. 종류가 '지역'이고 법정동 코드가 시·군·구 단위이며 이름이 시(`CITY_NAME_SUFFIX`)로 끝난다."""
    code = region.legal_division_code
    return kind == '지역' and code is not None and is_district_code(code) and region.name.endswith(CITY_NAME_SUFFIX)


def districts_of_city(client: NaverClient, region: NaverRegion, kind: str) -> list[str] | None:
    """구가 있는 시(성남시)면 그 구 이름 목록. 시 이름이 아니거나 구 없는 시면 [] (요청 없음·1회).

    시 이름(`is_city_region`)만 `city_district_names` 로 구를 묻는다 (요청 1회). 조회가 실패하거나 구 이름을 모르면 None 이다.
    """
    code = region.legal_division_code
    if code is None or not is_city_region(region, kind):
        return []
    return city_district_names(client, code)
