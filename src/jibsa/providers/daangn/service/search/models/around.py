"""`around.py` 의 결과·조건 모델 (docs/development/provider-conventions.md '모듈 구성')."""

from pydantic import (
    ConfigDict,
    Field,
)

from jibsa.core.listing import Page
from jibsa.providers.daangn.service.common.models import (
    DaangnNearbyListing,
)
from jibsa.providers.daangn.service.region.models.station import DaangnStation
from jibsa.providers.daangn.service.region.models.university import DaangnUniversity

from typing import (
    Annotated,
    Any,
)


class DaangnStationListing(DaangnNearbyListing):
    """역 주변 매물. `distance_km` 는 역까지의 직선거리다."""

    walk_minutes: Annotated[
        int | None,
        Field(description='매물에서 역까지 도보 (분). 당근이 알려 주지 않으면 null')
    ] = None


class DaangnStationSearchResult(Page[DaangnStationListing]):
    """역 주변 매물 검색 결과.

    `total`: 당근은 전체 수를 주지 않는다. 끝까지 받았고(더 없음·멈춤 없음·첫 쪽 페이지 정보 있음) 빈 항목을 빼지 않았으면 받은 서로 다른 매물 수, 아니면 `null`. 이어 받기(`--next`)로 받은 결과는 앞 쪽 수를 몰라 `null`.
    `items`: 당근 웹 역 주변 목록 순서 매물.
    `notes`: 조회 한도·제외 안내
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    region: Annotated[
        DaangnStation,
        Field(description='찾은 역 (검색 중심). 다른 검색의 region 과 같은 자리라 이름을 맞췄다')
    ]
    next_position: Annotated[
        dict[str, Any] | None,
        Field(exclude=True, description='이어 받을 위치 ({"after": 당근 커서, "region": 역의 동, "sidos": 찾은 시·도}). 더 없으면 None')
    ] = None


class DaangnUniversitySearchResult(Page[DaangnNearbyListing]):
    """대학 주변 매물 검색 결과 (웹 대학 페이지의 매물 목록).

    `total`: 당근은 전체 수를 주지 않는다. 끝까지 받았고(더 없음·멈춤 없음·첫 쪽 페이지 정보 있음) 빈 항목을 빼지 않았으면 받은 서로 다른 매물 수, 아니면 `null`. 이어 받기(`--next`)로 받은 결과는 앞 쪽 수를 몰라 `null`.
    `items`: 웹 대학 페이지 목록 순서 매물 (대체로 가까운 순). distance_km 는 대학까지의 직선거리다.
    `notes`: 조회 한도·제외 안내
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    region: Annotated[
        DaangnUniversity,
        Field(description='찾은 대학 캠퍼스 (검색 중심). 다른 검색의 region 과 같은 자리라 이름을 맞췄다')
    ]
    next_position: Annotated[
        dict[str, Any] | None,
        Field(exclude=True, description='이어 받을 위치 ({"after": 당근 커서, "region": 대학이 있는 동, "sidos": 찾은 시·도}). 더 없으면 None')
    ] = None
