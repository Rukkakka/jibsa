"""직방 service 지역 화면 공통: 동·구 해석, 결과 머리(`region`), 거래 유형·정렬 이름 찾기 (region-info·region-real-price·region-ranking). 해당 없는 키를 빼는 결과·줄 기반 모델은 local.models 에 있다."""

from jibsa.core.address import normalize_address
from jibsa.core.errors import JibsaError
from jibsa.core.korean import full_legal_division_code
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.common.models import ZigbangAptRegion
from jibsa.providers.zigbang.service.common.text import text_or_none
from jibsa.providers.zigbang.service.local.constants import (
    LOCAL_NOT_FOUND_HINT,
    LOCAL_RI_CHECK,
    LOCAL_SIDO_HINT,
    LOCAL_SIDO_MESSAGE,
    LocalTrade,
)
from jibsa.providers.zigbang.service.local.models.common import (
    LocalLevel,
    ZigbangLocalRegion,
)
from jibsa.providers.zigbang.service.region import resolve_apt_area

from typing import (
    NamedTuple,
    TypeVar,
)


SortValueT = TypeVar('SortValueT')


class ZigbangLocalArea(NamedTuple):
    """찾은 동·구 하나."""

    region: ZigbangAptRegion
    level: LocalLevel
    # 직방 지역 코드 (`local_code_of`)
    code: str
    # 지역을 찾으며 생긴 안내 (○가 동·리 범위 안내)
    notes: list[str]


def resolve_local_area(client: ZigbangClient, query: str) -> ZigbangLocalArea:
    """동·구 하나를 찾는다 (지역 검색 1회). 같은 이름 동·구, '○가' 동, 구가 있는 시는 묻고, 시·도는 받지 않는다 (`resolve_apt_area`).

    Raises:
        JibsaError: 시·도 이름일 때 (INVALID_ARGUMENT).
        RegionNotFoundError: 동·구를 찾지 못했을 때 (역·학교·단지 이름은 받지 않는다).
        RegionAmbiguousError: 같은 이름의 동·구가 여럿이거나 구가 있는 시·'○가' 로만 나뉜 동일 때.
    """
    region, level, code, notes = resolve_apt_area(
        client,
        query,
        ri_check=LOCAL_RI_CHECK,
        sido_message=LOCAL_SIDO_MESSAGE,
        sido_hint=LOCAL_SIDO_HINT,
        not_found_hint=LOCAL_NOT_FOUND_HINT,
    )
    return ZigbangLocalArea(region=region, level=level, code=code, notes=notes)


def local_region_of(area: ZigbangLocalArea, name: str | None = None, address: str | None = None) -> ZigbangLocalRegion:
    """결과 머리 `region`. `name`·`address` 는 직방 지역 정보의 이름·주소다.

    이름과 주소는 같은 응답에서 와야 어긋나지 않는다. 지역 정보가 둘 다 줄 때만 그것을 쓰고, 하나라도 없으면 둘 다 찾은 지역의 것이다.
    """
    info_name = text_or_none(name)
    info_address = normalize_address(text_or_none(address))
    address_value: str | None
    if info_name and info_address:
        name_value, address_value = info_name, info_address
    else:
        name_value, address_value = area.region.name, area.region.address
    return ZigbangLocalRegion(
        name=name_value,
        level=area.level,
        address=address_value,
        legal_division_code=full_legal_division_code(area.code),
    )


def dong_not_applicable(level: LocalLevel) -> frozenset[str]:
    """동 단위 조회는 줄의 동(`dong`)이 해당 없어 키를 뺀다. 구 단위에서만 키가 있다 (`LOCAL_DONG_DESCRIPTION`)."""
    return frozenset({'dong'}) if level == '동' else frozenset()


def local_sort_of(trade: LocalTrade, sort: str | None, sorts: dict[str, SortValueT]) -> tuple[str, SortValueT]:
    """정렬 이름을 (웹 이름, 서버 정렬 값) 으로 바꾼다. 안 주면 그 거래의 첫 정렬이고 (웹 기본), 빈칸 없는 이름('최신등록순')도 받는다.

    Args:
        trade: 거래 유형. 에러 문장에 쓴다.
        sort: `--sort` 값.
        sorts: 그 거래의 웹 정렬 이름 → 서버 정렬 값 (웹 순서, 첫 항목이 웹 기본).

    Raises:
        JibsaError: 그 거래에 없는 정렬일 때 (INVALID_ARGUMENT). 지역을 찾기 전에 부른다.
    """
    if sort is None:
        label = next(iter(sorts))
        return label, sorts[label]
    compact = sort.strip().replace(' ', '')
    for label, value in sorts.items():
        if label.replace(' ', '') == compact:
            return label, value
    raise JibsaError(
        code='INVALID_ARGUMENT',
        message=f"--trade {trade} 에 없는 --sort 값입니다: '{sort}'",
        hint=f"--trade {trade} 에서는 이 중에서 고르세요: {', '.join(sorts)}. 다른 거래의 정렬이면 --trade 를 바꾸세요",
    )
