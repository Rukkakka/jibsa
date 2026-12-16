"""동 안 학교·유치원·어린이집 목록 (search schools)."""


from jibsa.core.address import normalize_address
from jibsa.core.notes import UPDATE_MAYBE_NEEDED, note
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.common import (
    REGION_INFO_PAGE_LIMIT,
    DabangSchoolEstablishmentType,
)
from jibsa.providers.dabang.api.models.request.school.search import (
    DabangRegionInfoSchoolRegionalV5RequestParameterModel,
)
from jibsa.providers.dabang.api.models.response.school.search import (
    DabangRegionalSchoolModel,
)
from jibsa.providers.dabang.service.common.constants import (
    ESTABLISHMENT_BY_LABEL,
    NURSERY_ESTABLISHMENT_BY_LABEL,
    REGION_INFO_MAX_LIMIT,
)
from jibsa.providers.dabang.service.common.models import DabangPage
from jibsa.providers.dabang.service.common.paging import (
    fetch_pages,
    finished_total,
    region_info_list_notes,
)
from jibsa.providers.dabang.service.region.models import DabangDong
from jibsa.providers.dabang.service.school.constants import (
    REGIONAL_PATH_BY_LEVEL,
    EducationLevel,
)
from jibsa.providers.dabang.service.school.models.search import (
    DabangRegionalAdvancement,
    DabangRegionalSchool,
    DabangSchoolListResult,
)


def establishment_labels(level: EducationLevel) -> dict[str, DabangSchoolEstablishmentType]:
    """그 단계의 설립 구분 이름 → 다방 값 (어린이집만 공공·민간·가정·직장·협동)."""
    return NURSERY_ESTABLISHMENT_BY_LABEL if level == '어린이집' else ESTABLISHMENT_BY_LABEL


def search_schools(
    client: DabangClient,
    dong: DabangDong,
    level: EducationLevel,
    *,
    establishment: str | None,
    limit: int,
) -> DabangSchoolListResult:
    """동 안 학교·유치원·어린이집 목록 (30곳마다 요청 1회). 웹 동네정보 '학군' 상세 목록과 같은 목록·순서·전체 수다.

    Args:
        dong: 찾은 동 (`resolve_dong`).
        establishment: 설립 구분 이름 (`establishment_labels(level)` 의 키). None 이면 전체.
    """
    place, gid = dong
    establishment_type = establishment_labels(level)[establishment] if establishment is not None else None

    def fetch(page: int) -> DabangPage[DabangRegionalSchoolModel] | None:
        result = client.run_request_region_info_school_regional_v5(DabangRegionInfoSchoolRegionalV5RequestParameterModel(
            level=REGIONAL_PATH_BY_LEVEL[level], region_gid=gid, school_establishment_type=establishment_type, page=page,
        )).result
        if result is None or result.list_ is None:
            return None
        return DabangPage(result.list_, result.total, result.has_more, result.null_items('list_'))

    pages = fetch_pages(fetch, limit, page_size=REGION_INFO_PAGE_LIMIT, max_limit=REGION_INFO_MAX_LIMIT)
    # 웹 목록 칩도 같은 표로 바꾸고 모르는 값은 빈 칩이다 (school-regional 청크 `f`). labels 는 다방 값 → 설립 구분 이름
    labels: dict[str, str] = {value: label for label, value in establishment_labels(level).items()}
    schools = [
        DabangRegionalSchool(
            school_code=row.school_code,
            level=level,
            name=row.school_name,
            establishment=labels.get(row.school_establishment_type or ''),
            address=normalize_address(row.address),
            advancement=None if row.advancement_list is None else [
                DabangRegionalAdvancement(destination=item.advancement_type_name, percent=item.advancement_percentage)
                for item in row.advancement_list
            ],
        )
        for row in pages.rows
        if row.school_code
    ]
    no_code = sum(1 for row in pages.rows if not row.school_code)
    # 좁힐 옵션을 아직 고르지 않았을 때만 좁히라고 권한다
    narrow = '설립 구분(--establishment) 조건' if establishment is None else None
    notes = ([note(
        '제외', f'다방이 학교 코드(schoolCode)를 주지 않은 {place.name} {level} {no_code}곳은 상세(school)를 열 수 없어 뺐습니다. {UPDATE_MAYBE_NEEDED}',
    )] if no_code else []) + region_info_list_notes(pages, limit, subject=f'{place.name} {level}', narrow=narrow)
    # 리뷰 오탐 (2026-12-16): 학교 코드가 없는 줄을 빼도 uncounted 로 넘기지 않는다. 이 목록은 쪽 번호로 받는 지역 목록이라 쪽끼리 겹치지 않아 그 줄도
    # 그 동의 학교 하나이고(다방 total 도 센다), uncounted 는 쪽끼리 겹쳐 한 곳으로 셀 수 없는 줄(단지 지도 검색)만이다 (finished_total)
    return DabangSchoolListResult(
        region=place,
        level=level,
        establishment='전체' if establishment is None else establishment,
        total=finished_total(pages),
        total_approximate=False,
        limit=limit,
        has_more=None if pages.failed else pages.has_more,
        items=None if pages.failed else schools,
        notes=notes,
    )
