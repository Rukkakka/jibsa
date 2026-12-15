"""범위 안 동·단지 순위 (region-ranking)."""
from collections.abc import Mapping

from jibsa.core.dates import add_unread_date
from jibsa.core.errors import JibsaError
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    more_hint,
    note,
    null_items_note,
)
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.common import (
    REGION_INFO_PAGE_LIMIT,
)
from jibsa.providers.dabang.api.models.request.ranking.region import (
    RANKING_PAGE_LIMIT,
    DabangRankingMetric,
    DabangRegionInfoRankingMetric,
    DabangRegionInfoRankingV5RequestParameterModel,
    DabangRegionInfoRealEstateRankingV5RequestParameterModel,
    DabangRegionInfoRoomRankingV5RequestParameterModel,
    DabangRegionInfoTopic,
    DabangSchoolAdvancementType,
)
from jibsa.providers.dabang.api.models.response.ranking.region import (
    DabangRegionRankingItemModel,
    DabangRegionRankingResultModel,
)
from jibsa.providers.dabang.service.common.constants import (
    COMPLEX_TYPE_BY_LABEL,
    ESTABLISHMENT_BY_LABEL,
    NURSERY_ESTABLISHMENT_BY_LABEL,
    VILLA_LABEL,
)
from jibsa.providers.dabang.service.common.paging import more_after, unknown_more_note
from jibsa.providers.dabang.service.common.text import (
    count_of,
    manwon_from_text,
    number_of,
)
from jibsa.providers.dabang.service.ranking.constants import (
    ACADEMY_KIND_BY_LABEL,
    AGE_YEARS_PATTERN,
    DONG_NAME_PATTERN,
    FACILITY_KIND_BY_LABEL,
    MONTH_TEXT_PATTERN,
    RANKING_TRADE_BY_LABEL,
    REAL_ESTATE_TAB,
    REGION_RANKING_MAX_LIMIT,
    ROOM_RANKING_BUILDING_BY_LABEL,
    ROOM_RANKING_METRIC_BY_LABEL,
    ROOM_TAB,
    TAB_BY_TOPIC,
    VALUE_FIELDS_BY_KIND,
    ValueKind,
    unknown_rank_note,
)
from jibsa.providers.dabang.service.ranking.models.region import (
    DabangRegionRanking,
    DabangRegionRankingEntry,
)
from jibsa.providers.dabang.service.region.models import DabangScope

from typing import (
    Any,
    Literal,
    NamedTuple,
)


class MetricSpec(NamedTuple):
    """부동산 순위 항목 하나 (동·단지): 경로 이름, 값 종류, 받는 거래 유형 꼴, 받는 단지 유형 꼴, 단지만인지.

    `types` 는 웹 랭킹 화면의 단지 유형 고르기 꼴이다 (real-estate 청크, 2026-11-13): 'one' 은 하나만 고르고 기본 아파트
    (평균가·평당가·시세증감·최고가증감), 'many' 는 아파트·오피스텔을 함께 고를 수 있고 기본이 둘 다라 `complexType` 을 빼고
    보내 합산 순위를 받는다 (거래량·매물수·거래증감·매물증감·선호도·전세가율·갭가격, `complexType: size===2 ? null : 하나`),
    'none' 은 받지 않는다. `comparison` 은 증감 항목이 무엇과 견준 수인지 웹 화면 문구다.
    """

    metric: DabangRankingMetric
    kind: ValueKind
    trade: Literal['one', 'many', 'none']
    types: Literal['one', 'many', 'none']
    complex_only: bool = False
    comparison: str | None = None


class InfoMetricSpec(NamedTuple):
    """동네정보 순위 항목 하나 (동만): 주제·항목 경로, 값 종류, 늘 보내는 진학 값, --kind 로 고르는 종류.

    `kinds` 는 --kind 라벨 → 요청 값이고 `kind_field` 요청 칸에 넣는다. `default_kind` 가 있으면 --kind 가 없어도 그 값을
    보낸다 (학원은 종류가 없으면 다방이 빈 목록을 준다).
    """

    topic: DabangRegionInfoTopic
    metric: DabangRegionInfoRankingMetric
    kind: ValueKind
    school_type: Literal['MIDDLE_SCHOOL', 'HIGH_SCHOOL'] | None = None
    advancement: DabangSchoolAdvancementType | None = None
    kind_field: Literal['academy_type', 'school_establishment_type', 'facility_type'] | None = None
    kinds: Mapping[str, str] | None = None
    default_kind: str | None = None


def _facility(topic: DabangRegionInfoTopic, metric: DabangRegionInfoRankingMetric) -> InfoMetricSpec:
    return InfoMetricSpec(topic, metric, 'count', kind_field='facility_type', kinds=FACILITY_KIND_BY_LABEL[metric])


def _school_count(metric: DabangRegionInfoRankingMetric, kinds: Mapping[str, str]) -> InfoMetricSpec:
    # 학교·유치원 수의 --kind 는 search schools --establishment 와 같은 설립 구분 표다 (어린이집만 공공·민간·가정·직장·협동)
    return InfoMetricSpec('school', metric, 'count', kind_field='school_establishment_type', kinds=kinds)


def _advancement(school_type: Literal['MIDDLE_SCHOOL', 'HIGH_SCHOOL'], advancement: DabangSchoolAdvancementType) -> InfoMetricSpec:
    return InfoMetricSpec('school', 'school-advancement', 'percent', school_type=school_type, advancement=advancement)


# constants.py 로 옮기지 않는다: 이 표는 MetricSpec·도우미 함수로 만들어져 constants 가 models·함수를 가져다 써야 한다 (2026-11-27 정리)
# 다방 '부동산 랭킹' 항목 (real-estate 청크의 이름표와 요청 값, 2026-10-25)과 동네정보 랭킹 항목 (동만)
METRIC_BY_LABEL: dict[str, MetricSpec | InfoMetricSpec] = {
    '평균가': MetricSpec('average-price', 'price', 'one', 'one'),
    '평당가': MetricSpec('pyeong-price', 'price', 'one', 'one'),
    '거래량': MetricSpec('trade-volume', 'count', 'many', 'many'),
    '매물수': MetricSpec('room-count', 'count', 'many', 'many'),
    '시세증감': MetricSpec('average-price-change', 'change', 'one', 'one'),
    '최고가증감': MetricSpec('max-price-change', 'change', 'one', 'one'),
    # 거래증감·매물증감은 웹 기본이 아파트·오피스텔 합산, 매매·전세·월세 모두다 (real-estate 청크 TradeVolumeChange·
    # RoomCountChange 스토어, 2026-11-13). 비교 기준은 웹 화면 문구 그대로다 (같은 청크의 설명 글 '전월대비'·'최근 30일 전 대비')
    '거래증감': MetricSpec('trade-volume-change', 'count-change', 'many', 'many', comparison='전월대비'),
    '매물증감': MetricSpec('room-count-change', 'count-change', 'many', 'many', comparison='최근 30일 전 대비'),
    '선호도': MetricSpec('reaction-score', 'score', 'many', 'many'),
    '세대수': MetricSpec('household-count', 'count', 'none', 'none'),
    '연식': MetricSpec('age', 'age', 'none', 'none'),
    '전세가율': MetricSpec('lease-rate', 'percent', 'none', 'many', complex_only=True),
    '갭가격': MetricSpec('gap-price', 'price', 'none', 'many', complex_only=True),
    # 진학률은 그 동 학교 졸업생 기준 (학교알리미 공시): 중학교 → 고교 유형, 고등학교 → 대학
    '과학고진학률': _advancement('MIDDLE_SCHOOL', 'SCIENCE_HIGH_SCHOOL'),
    '외국어고진학률': _advancement('MIDDLE_SCHOOL', 'FOREIGN_HIGH_SCHOOL'),
    '자사고진학률': _advancement('MIDDLE_SCHOOL', 'AUTONOMOUS_PRIVATE_HIGH_SCHOOL'),
    '예술체육고진학률': _advancement('MIDDLE_SCHOOL', 'ART_PHYSICAL_HIGH_SCHOOL'),
    '대학교진학률': _advancement('HIGH_SCHOOL', 'UNIVERSITY'),
    '전문대학진학률': _advancement('HIGH_SCHOOL', 'COLLEGE'),
    '학원수': InfoMetricSpec(
        'school', 'academy', 'count', kind_field='academy_type', kinds=ACADEMY_KIND_BY_LABEL, default_kind='입시',
    ),
    '초등학교수': _school_count('elementary-school', ESTABLISHMENT_BY_LABEL),
    '중학교수': _school_count('middle-school', ESTABLISHMENT_BY_LABEL),
    '고등학교수': _school_count('high-school', ESTABLISHMENT_BY_LABEL),
    '유치원수': _school_count('kinder-school', ESTABLISHMENT_BY_LABEL),
    '어린이집수': _school_count('nursery-school', NURSERY_ESTABLISHMENT_BY_LABEL),
    '인구': InfoMetricSpec('population', 'count', 'count'),
    '인구증감': InfoMetricSpec('population', 'year-of-year-change', 'population-change'),
    '생활편의시설': _facility('amenity', 'living'),
    '의료시설': _facility('amenity', 'medical'),
    '외식시설': _facility('amenity', 'dining'),
    '대형쇼핑시설': _facility('amenity', 'shopping'),
    '체육시설': _facility('amenity', 'sports'),
    '교통시설': _facility('mobility', 'transit'),
    '주차시설': _facility('mobility', 'parking-lot'),
    '주유시설': _facility('mobility', 'charge-station'),
    '차량관리시설': _facility('mobility', 'maintenance-shop'),
    '안전시설': _facility('life-safety', 'safety-facility'),
    '안전기관': _facility('life-safety', 'safety-organization'),
    '불편요소': _facility('life-safety', 'inconvenience'),
}


def _manwon(text: str | None) -> float | None:
    """'61.1억', '4,762만', '+1.2억' 같은 금액 글을 만원으로. 부호는 지킨다."""
    if not text:
        return None
    value = text.strip()
    sign = -1 if value.startswith('-') else 1
    amount = manwon_from_text(value.lstrip('+-').removesuffix('만'))
    return None if amount is None else sign * amount


def _month(text: str | None) -> str | None:
    """'26년 10월' → '2026-10'. 꼴이 다르거나 달력에 없는 달('26년 13월')이면 None."""
    match = MONTH_TEXT_PATTERN.search(text or '')
    return f'20{match.group(1)}-{int(match.group(2)):02d}' if match and 1 <= int(match.group(2)) <= 12 else None


def _price_month(text: str | None, field: str, unreadable: set[str]) -> str | None:
    """다방 기준 달 글자('26년 10월')를 'YYYY-MM' 으로. 값이 없으면('-'·빈 글자) 안내 없이 None 이고, 글자가 있는데 읽지 못하면
    None 으로 내면서 `unreadable` 에 그 칸 이름을 넣고 공용 모음(`add_unread_date`)에 넣어 `emit` 이 칸별로 한 줄 알린다.
    """
    if text is None or text.strip() in ('', '-'):
        return None
    month = _month(text)
    if month is None:
        unreadable.add(field)
        add_unread_date('시세 기준 달' if field == 'price_month' else '앞 최고가 달', text)
    return month


def _entry(row: DabangRegionRankingItemModel, kind: ValueKind, unreadable: set[str]) -> DabangRegionRankingEntry:
    text = (
        row.formatted_price or row.formatted_count or row.formatted_percentage or row.formatted_age
        or row.formatted_change_rate or row.formatted_score or row.formatted_volume
    )
    entry = DabangRegionRankingEntry(
        rank=row.rank,
        name=row.complex_name or row.region_name,
        area=row.parent_region_name,
        complex_id=row.complex_id,
        value_text=text,
        pyeong_name=row.formatted_pyeong,
        price_month=_price_month(row.formatted_price_date, 'price_month', unreadable),
        price_detail=row.formatted_price_detail,
    )
    if kind == 'price':
        entry.value_manwon = _manwon(row.formatted_price)
    elif kind == 'count':
        # 매물정보 탭 거래량은 formattedVolume 으로 온다
        entry.count = count_of(row.formatted_count or row.formatted_volume)
    elif kind == 'percent':
        entry.percent = number_of(row.formatted_percentage)
    elif kind == 'score':
        entry.score = count_of(row.formatted_score)
    elif kind == 'change':
        entry.value_text = row.formatted_change_rate or text
        entry.change_percent = number_of(row.formatted_change_rate, signed=True)
        entry.change_manwon = _manwon(row.formatted_price)
        if entry.change_manwon is not None and entry.change_percent is not None and entry.change_percent < 0:
            entry.change_manwon = -abs(entry.change_manwon)
        # 최고가증감은 앞 최고가가 formattedMaxPrice 로 온다 (시세증감은 formattedPrevPrice)
        entry.prev_price_manwon = _manwon(row.formatted_prev_price or row.formatted_max_price)
        entry.prev_price_month = _price_month(row.formatted_max_price_date, 'prev_price_month', unreadable)
    elif kind == 'population-change':
        _fill_count_change(entry, row, row.formatted_year_of_year_change_count, row.formatted_year_of_year_change_percentage)
    elif kind == 'count-change':
        # 거래증감·매물증감: formattedCount 가 변화 수, 앞·지금 수가 따로 온다 (2026-11-13 강남구 논현동 '73개' = 72 → 145)
        _fill_count_change(entry, row, row.formatted_count, row.formatted_change_rate)
    else:
        # '44년 6개월' → 44, '1개월 미만'·'8개월' → 0
        years = AGE_YEARS_PATTERN.search(row.formatted_age or '')
        entry.age_years = int(years.group(1)) if years else (0 if '개월' in (row.formatted_age or '') else None)
    return entry


def _fill_count_change(
    entry: DabangRegionRankingEntry,
    row: DabangRegionRankingItemModel,
    change_text: str | None,
    rate_text: str | None,
) -> None:
    """인구증감·거래증감·매물증감 값. 변화 수는 부호 없이('327명', '73개') 온다.

    변화 수는 앞·지금 수가 둘 다 오면 그 차로 낸다. 차는 늘 `formattedCount`·`formattedYearOfYearChangeCount` 와 같았다
    (2026-11-14 약 700행). 둘 중 하나라도 없으면 부호 없는 변화 수에 changeStatus(DECREASE)·변화율 부호로 부호를 붙인다
    (2026-10-25 강남구 도곡동 -0.6%). changeStatus 는 모든 행에 왔지만 빠지고 변화율이 '0%' 로 반올림되면 줄어도 부호를 모른다.
    다방이 '-' 로 주는 칸은 값이 없는 것이라 `value_text` 에 붙이지 않는다 (둘 다 '-' 면 '-').
    """
    shown = [text for text in (change_text, rate_text) if text and text.strip() != '-']
    entry.value_text = f'{shown[0]} ({shown[1]})' if len(shown) == 2 else (shown[0] if shown else change_text or rate_text)
    entry.count = count_of(row.formatted_curr_count)
    entry.prev_count = count_of(row.formatted_prev_count)
    entry.change_percent = number_of(rate_text, signed=True)
    if entry.count is not None and entry.prev_count is not None:
        entry.change_count = entry.count - entry.prev_count
        return
    change = count_of(change_text)
    decreased = row.change_status == 'DECREASE' or (entry.change_percent is not None and entry.change_percent < 0)
    entry.change_count = -abs(change) if change is not None and decreased else change


def is_room_ranking(complex_types: list[str]) -> bool:
    """`-t` 에 빌라가 있어 동네정보 '매물정보' 탭 순위(`region-info/room/ranking`)로 받는지. 부동산 순위('시세정보' 탭)는 아파트·
    오피스텔 단지만 있어 주택/빌라를 받는 순위는 이 탭뿐이다."""
    return VILLA_LABEL in complex_types


def takes_dong_scope(metric_label: str, unit: Literal['동', '단지']) -> bool:
    """동 이름을 범위로 받는 순위인지. 웹 랭킹은 단지 순위(부동산 항목)만 고른 동을 범위로 보낸다. 동 순위와 동네정보 순위는
    시·군·구·시·도만 보낸다 (real-estate·school·facility·population 청크 `city.gid → state.gid`, 2026-11-13). 동 안의 동 순위는 없다.
    """
    return unit == '단지' and not isinstance(METRIC_BY_LABEL[metric_label], InfoMetricSpec)


def check_scope_name(query: str, *, metric_label: str, unit: Literal['동', '단지'], complex_types: list[str]) -> None:
    """동 범위를 받지 않는 순위(동 순위·동네정보)에 동 모양의 이름이 오면 장소 검색 없이 막는다. 동이 아닌 이름(역·오타)은
    `resolve_scope(dong=False)` 가 요청 없이 REGION_NOT_FOUND 로 막는다 (동을 찾게 두면 요청 1회 뒤 동 이름을 권하는 안내가 나가,
    따르면 다시 막혔다. 2026-11-13 리뷰).

    Args:
        complex_types: `-t` 값. 빌라 순위(`is_room_ranking`)면 동 순위만 있어 hint 가 --unit 단지 를 권하지 않는다.

    Raises:
        JibsaError: 동 범위를 받지 않는 순위에 동 이름을 줄 때 (INVALID_ARGUMENT).
    """
    # 리뷰 오탐 (2026-11-14, 근거 고침 2026-11-20): resolve_scope(dong=False) 와 겹치는 검사가 아니다. resolve_scope 는 동 이름을
    # REGION_NOT_FOUND 로 막아 있는 동을 못 찾았다고 알리고 --unit 단지 를 권하지 못한다. 안내(hint)를 만들려면 지표·단위·빌라
    # 순위 여부가 필요한데 resolve_scope 는 이것들을 받지 않아 여기 따로 둔다
    words = query.split()
    if words and not takes_dong_scope(metric_label, unit) and DONG_NAME_PATTERN.fullmatch(words[-1]):
        info = isinstance(METRIC_BY_LABEL[metric_label], InfoMetricSpec)
        what = f'{metric_label} 순위는 동네정보 항목이라' if info else '동 안의 동 순위는 없어'
        # 빌라 순위('매물정보' 탭)는 동 순위만 있어 --unit 단지 를 권하면 따른 뒤 다시 막힌다 (2026-11-14 리뷰)
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message=f'{what} 동 범위({query.strip()})를 받지 않습니다',
            hint=(
                "시·군·구 이름(예: '강남구')을 범위로 주세요" if info or is_room_ranking(complex_types)
                else "동 안 단지 순위는 --unit 단지 를 주고, 동 순위는 시·군·구 이름(예: '강남구')을 범위로 주세요"
            ),
        )


def get_region_ranking(
    client: DabangClient,
    scope: DabangScope,
    *,
    metric_label: str,
    unit: Literal['동', '단지'],
    complex_types: list[str],
    trades: list[str],
    order: Literal['높은순', '낮은순'],
    limit: int,
    kind_label: str | None = None,
) -> DabangRegionRanking:
    """범위(전국·시도·시군구, 단지 순위는 동도) 안 동·단지 순위 (부동산은 50곳, 동네정보는 30곳마다 요청 1회).

    거래 유형은 항목에 맞게 보낸다: 평균가·평당가·시세증감·최고가증감은 하나(기본 매매), 거래량·매물수·거래증감·매물증감·
    선호도는 여럿(기본 전체). 단지 유형도 웹처럼 보낸다: 평균가·평당가·시세증감·최고가증감은 하나(기본 아파트),
    거래량·매물수·거래증감·매물증감·선호도·전세가율·갭가격은 `complex_types` 가 비거나 둘이면 유형을 빼고 보내
    아파트·오피스텔 합산 순위다 (웹 기본). 동네정보 항목(학교·학원·진학률·인구·시설)은 동 단위만 있고 `kind_label` 로 종류를
    고른다 (학원은 기본 입시). `complex_types` 에 빌라가 있으면(`is_room_ranking`) 매물수·거래량·선호도를 동네정보 '매물정보' 탭
    순위로 받는다: 고른 매물 유형(주택/빌라·오피스텔·아파트) 합산 동 순위이고 30곳씩이다 (웹 값).
    동 범위는 부동산 단지 순위만 받는다 (웹도 같다). 동 범위는 `resolve_scope(dong=takes_dong_scope(...))` 가 그럴 때만 만들고,
    동 이름은 CLI 가 `check_scope_name` 으로 먼저 막는다.
    """
    spec = METRIC_BY_LABEL[metric_label]
    sort: Literal['DESC', 'ASC'] = 'ASC' if order == '낮은순' else 'DESC'
    shown_type: str | None = None
    shown_building: str | None = None
    # 여러 거래 유형을 받는 항목(매물정보 탭·부동산 'many')이 보낼 거래 유형. 고르지 않았으면 전체다 (웹 기본)
    chosen_prices = [RANKING_TRADE_BY_LABEL[trade] for trade in trades] or list(RANKING_TRADE_BY_LABEL.values())
    if isinstance(spec, MetricSpec) and is_room_ranking(complex_types):
        tab = ROOM_TAB
        page_limit = REGION_INFO_PAGE_LIMIT
        room_metric = ROOM_RANKING_METRIC_BY_LABEL[metric_label]
        buildings = [value for label, value in ROOM_RANKING_BUILDING_BY_LABEL.items() if label in complex_types]
        names = [name for _, name in buildings]
        shown_building = names[0] if len(names) == 1 else f"{'·'.join(names)} 합산"

        def fetch(page: int, size: int) -> DabangRegionRankingResultModel | None:
            return client.run_request_region_info_room_ranking_v5(DabangRegionInfoRoomRankingV5RequestParameterModel(
                metric=room_metric,
                scope_region_gid=scope.gid,
                building_category_list=[category for category, _ in buildings],
                price_type_list=chosen_prices,
                sort=sort,
                page=page,
                limit=size,
            )).result
    elif isinstance(spec, MetricSpec):
        tab = REAL_ESTATE_TAB
        page_limit = RANKING_PAGE_LIMIT
        complex_type: Literal['APT', 'OFFICETEL'] | None = None
        chosen_types = complex_types
        if spec.types == 'one':
            shown_type = chosen_types[0] if chosen_types else '아파트'
            complex_type = COMPLEX_TYPE_BY_LABEL[shown_type]
        elif spec.types == 'many':
            # 웹은 둘 다 고르면(기본) complexType 을 빼고 보낸다. 강남구 동 거래량 1위가 합산 역삼동 298개, 아파트만 개포동 233개
            # (2026-11-13 웹 캡처·직접 조회)
            if len(chosen_types) == 1:
                shown_type = chosen_types[0]
                complex_type = COMPLEX_TYPE_BY_LABEL[shown_type]
            else:
                shown_type = '아파트·오피스텔 합산'
        price_type: Literal['SALE', 'LEASE'] | None = None
        price_type_list = None
        if spec.trade == 'one':
            price_type = 'LEASE' if trades[:1] == ['전세'] else 'SALE'
        elif spec.trade == 'many':
            price_type_list = chosen_prices

        def fetch(page: int, size: int) -> DabangRegionRankingResultModel | None:
            assert isinstance(spec, MetricSpec)
            return client.run_request_region_info_real_estate_ranking_v5(DabangRegionInfoRealEstateRankingV5RequestParameterModel(
                unit='complex' if unit == '단지' else 'region',
                metric=spec.metric,
                scope_region_gid=scope.gid,
                complex_type=complex_type,
                price_type=price_type,
                price_type_list=price_type_list,
                sort=sort,
                page=page,
                limit=size,
            )).result
    else:
        tab = TAB_BY_TOPIC[spec.topic]
        page_limit = REGION_INFO_PAGE_LIMIT
        kind_label = kind_label or spec.default_kind
        kinds: dict[str, Any] = {}
        if spec.kind_field and spec.kinds and kind_label:
            kinds[spec.kind_field] = spec.kinds[kind_label]

        def fetch(page: int, size: int) -> DabangRegionRankingResultModel | None:
            assert isinstance(spec, InfoMetricSpec)
            return client.run_request_region_info_ranking_v5(DabangRegionInfoRankingV5RequestParameterModel(
                topic=spec.topic,
                metric=spec.metric,
                scope_region_gid=scope.gid,
                school_type=spec.school_type,
                school_advancement_type=spec.advancement,
                sort=sort,
                page=page,
                limit=size,
                **kinds,
            )).result

    entries: list[DabangRegionRankingEntry] = []
    # 못 읽은 기준 달 칸 이름 (원래 글자는 `add_unread_date` 가 받는다)
    unreadable: set[str] = set()
    total: int | None = None
    # 쪽마다 받은 기준 달 글자. 처음 읽은 달이 base_month 다
    base_texts: list[str] = []
    has_more: bool | None = False
    # 다방이 순위 목록에 섞어 줘서 뺀 빈 항목 수. 뺀 자리도 서버의 순위 칸이라 limit 을 채웠는지 셀 때 더한다 (빼고 센 수로 보면
    # 꽉 찬 쪽을 짧은 쪽으로 보고 쪽을 한 번 더 묻는다)
    dropped = 0
    page = 1
    # 첫 쪽을 못 받았다 (순위가 0곳이면 다방은 result 를 null 로 주지 않고 빈 list 를 준다. 2026-11-29 실측)
    failed = False
    # 앞 쪽이 hasMore 인데 다음 쪽을 못 받아 멈췄다
    cut_short = False
    # 다방이 짧게 줘 건너뛴 순위 칸 수 (짧은 쪽 뒤에 다음 쪽을 물었을 때만 센다)
    skipped = 0
    # 다방은 (page - 1) × limit 번째부터 준다. 쪽마다 크기를 바꾸면 앞 쪽과 겹치거나 건너뛰어 쪽 크기를 고정하고 넘치는 건 자른다
    # (2026-12-14 리뷰: 첫 쪽만 --limit 크기로 묻고 둘째 쪽을 한도 크기로 물어, 첫 쪽이 짧게 오면 51번째 칸부터 받았다)
    page_size = min(page_limit, limit)
    while len(entries) + dropped < limit:
        result = fetch(page, page_size)
        ranking = result.ranking if result else None
        # 순위 목록이 null 이어도 못 받은 것이다
        if result is None or ranking is None or ranking.list_ is None:
            failed = page == 1
            cut_short = not failed
            break
        total = ranking.total if total is None else total
        if result.formatted_price_date is not None:
            base_texts.append(result.formatted_price_date)
        rows = ranking.list_
        page_dropped = ranking.null_items('list_')
        dropped += page_dropped
        taken = [_entry(row, spec.kind, unreadable) for row in rows[:limit - len(entries)]]
        entries += taken
        # 둘째 쪽부터는 한도만큼 받아 limit 에 맞춰 자르므로, 자른 줄이 있으면 서버 hasMore 가 false 여도 더 있다
        # (2026-10-25 실측: 울산 동 84곳을 --limit 70 으로 받으면 둘째 쪽 34곳 중 20곳만 넣는다). 빈 쪽이면 hasMore 가 와도 더 없다
        # 다방이 hasMore 를 주지 않으면 None 이고 거기서 멈춘다
        has_more = more_after(ranking.has_more, len(rows) + page_dropped, cut=len(rows) - len(taken))
        if has_more is not True:
            break
        if len(entries) + dropped < limit and len(rows) + page_dropped < page_size:
            skipped += page_size - len(rows) - page_dropped
        page += 1
    # 다방이 total 을 주지 않았어도 끝까지 받았으면(더 없음, 멈춤·실패·빈 항목·건너뛴 순위 없음) 받은 곳 수가 전체다 (체크리스트 contract-22)
    if total is None and has_more is False and not failed and not cut_short and not dropped and not skipped:
        total = len(entries)
    base_month = next((month for text in base_texts if (month := _month(text))), None)
    unread_base = [text for text in base_texts if text.strip() not in ('', '-')] if base_month is None else []
    if unread_base:
        # 출력 칸 base_month 하나가 null 이라 처음 못 읽은 글자 하나만 알린다
        add_unread_date('순위 기준 달', unread_base[0])
    # 다방은 값이 없는 줄을 '-' 로 준다 (2026-10-25 실측: 세종 동 평균가 33곳 중 8곳). 다른 줄에 값이 있는 칸은 이 항목에
    # 해당하는 칸이라 '-' 인 줄에서는 키를 지우지 않고 null(모름)로 둔다
    applicable = frozenset({'rank', 'name', *VALUE_FIELDS_BY_KIND[spec.kind]})
    applicable |= {key for entry in entries for key, value in entry if value is not None}
    # 글자가 있었는데 못 읽어 null 로 낸 칸은 모름이라 키를 지우지 않는다
    applicable |= unreadable
    for entry in entries:
        entry._applicable = applicable
    shown_kind = kind_label if isinstance(spec, InfoMetricSpec) and spec.kinds else None
    notes = []
    if failed:
        notes.append(note('실패', f'다방이 순위를 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    elif cut_short:
        notes.append(note(
            '일부', f'다방이 다음 쪽 결과를 주지 않아 {len(entries)}곳에서 멈췄습니다 (요청 {limit}곳, 다방은 더 있다고 했음). 다시 찾아 보세요',
        ))
    elif has_more:
        among = f' {total}곳 중' if total is not None else ''
        label = f'{metric_label}({shown_kind or shown_building})' if shown_kind or shown_building else metric_label
        # --limit 이 이미 최대값이면 늘리라고 하지 않는다 (2026-11-10 리뷰·실측: 서울 단지 평균가 --limit 100 11135곳에 '--limit 을
        # 늘리세요'). 시·도·전국은 범위를 좁히라고 하고, 더 좁힐 수 없는 시·군·구는 --order 로 반대쪽 끝을 보라고 한다
        if scope.kind not in ('district', 'dong'):
            # '범위' 만 쓰면 무엇을 좁히라는지(반경·--limit 으로도 읽힌다) 알 수 없어 줄 범위를 예로 든다 (2026-11-11 리뷰)
            into = '시·군·구(예: 강남구)로' if scope.kind == 'state' else '시·도(예: 서울)나 시·군·구로'
            more = (
                f'--limit 의 최대값은 {REGION_RANKING_MAX_LIMIT}입니다. 더 보려면 범위를 {into} 좁히세요'
                if limit >= REGION_RANKING_MAX_LIMIT else f'더 보려면 --limit 을 늘리거나 범위를 {into} 좁히세요'
            )
        else:
            more = more_hint(limit, REGION_RANKING_MAX_LIMIT, None)
            if limit >= REGION_RANKING_MAX_LIMIT:
                more += '. 반대쪽 끝은 --order 를 바꿔 보세요'
        notes.append(note('일부', f'{scope.name} 안 {unit}{among} {label} {order} 앞 {len(entries)}곳입니다. {more}'))
    elif has_more is None:
        notes.append(unknown_more_note())
    if skipped:
        notes.append(note('일부', f'다방이 순위 쪽을 덜 채워 줘 그 뒤 {skipped}곳을 받지 못했습니다. rank 가 이어지지 않을 수 있습니다'))
    if dropped:
        notes.append(null_items_note('다방 순위', dropped))
    if rank_note := unknown_rank_note(sum(entry.rank is None for entry in entries)):
        notes.append(rank_note)
    # 학원수·진학률 순위는 상위 지역을 시·도까지만 준다 (2026-10-25 실측: 전국 외국어 학원 1위 '신사동' area '서울')
    if scope.kind not in ('district', 'dong') and any(entry.area and ' ' not in entry.area for entry in entries):
        notes.append(note('참고', 'area 가 시·도까지만 와서 같은 이름의 동은 어느 시·군·구인지 알 수 없습니다. 범위를 시·군·구로 주면 그 안의 동만 나옵니다'))
    ranking_result = DabangRegionRanking(
        scope=scope, unit=unit, metric=metric_label, tab=tab, complex_type=shown_type, property_type=shown_building, kind=shown_kind,
        comparison=spec.comparison if isinstance(spec, MetricSpec) else None, base_month=base_month, total=total, total_approximate=False,
        limit=limit, has_more=None if failed else has_more, items=None if failed else entries, notes=notes,
    )
    ranking_result._base_month_unread = bool(unread_base)
    return ranking_result
