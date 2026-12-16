"""동 하나의 동네정보 (region-info)."""
from collections.abc import Callable

from jibsa.core.korean import particle
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    LookupFailures,
    lookup_failure_reason,
    note,
    null_items_note,
)
from jibsa.core.numbers import AmountSet
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.neighborhood.info import (
    SUMMARY_TYPE_FIELD_BY_TOPIC,
    DabangRegionInfoCountTopic,
    DabangRegionInfoRegionalCountV5RequestParameterModel,
    DabangRegionInfoRegionalSummaryV5RequestParameterModel,
    DabangRegionInfoSummaryTopic,
)
from jibsa.providers.dabang.api.models.response.neighborhood.info import (
    DabangCountModel,
    DabangDistributionModel,
    DabangRankingGroupModel,
    DabangRegionInfoSummaryResultModel,
)
from jibsa.providers.dabang.service.common.constants import OPTIONAL_LOOKUP_ERRORS
from jibsa.providers.dabang.service.common.text import (
    count_of,
)
from jibsa.providers.dabang.service.neighborhood.common import base_month
from jibsa.providers.dabang.service.neighborhood.constants import (
    COUNT_TOPIC_BY_LABEL,
    FIELD_BY_TOPIC,
    NEIGHBORHOOD_TOPICS,
    RANK_TYPES_BY_TOPIC,
    NeighborhoodTopic,
)
from jibsa.providers.dabang.service.neighborhood.models.info import (
    DabangAgeGroup,
    DabangCategoryRank,
    DabangCountStats,
    DabangNeighborhood,
    DabangPopulation,
    DabangPriceStats,
    DabangRank,
    DabangTypeCount,
    DabangTypePrice,
)
from jibsa.providers.dabang.service.region.models import DabangDong

from typing import (
    Any,
    TypeVar,
)


R = TypeVar('R')


def _rank(group: DabangRankingGroupModel | None) -> DabangRank | None:
    if group is None:
        return None
    return DabangRank(
        national_rank=count_of(group.formatted_national_rank),
        sido_rank=count_of(group.formatted_state_rank),
        sido=group.state_name,
        sigungu_rank=count_of(group.formatted_city_rank),
        sigungu=group.city_name,
    )


def _type_list(result: DabangRegionInfoSummaryResultModel) -> tuple[str, list[DabangDistributionModel] | None]:
    """매물 유형 목록으로 쓸 칸 (파이썬 필드 이름, 목록). 거래 유형 나눔이 든 distributionDetailList 를 먼저 쓰고, 그것이
    비었으면(null·[]. 빈 항목만 와서 뺀 것은 빈 것이 아니다) distributionList 를 쓴다. 둘 다 null·빈 목록이면 목록이 None(모름)이다
    (다방은 0건도 유형을 늘 다 주거나 null 로 줘서, 빈 목록은 0건이 아니라 유형 행이 빠진 응답이다). 둘 다 null 은 다방에 그 동의
    정보가 없는 것이라(`_no_info`) 부르는 쪽이 [실패] 가 아니라 [참고] 로 알린다."""
    if result.distribution_detail_list or result.null_items('distribution_detail_list'):
        return 'distribution_detail_list', result.distribution_detail_list
    if result.distribution_list or result.null_items('distribution_list'):
        return 'distribution_list', result.distribution_list
    return 'distribution_detail_list', None


def _no_info(result: DabangRegionInfoSummaryResultModel, *, prices: bool = False) -> bool:
    """다방에 그 동의 유형 정보가 없다 (유형 목록이 모두 null). 다방 웹은 이 응답에 '조회되는 정보가 없습니다' 를 보이고 순위만
    보인다 (2026-12-15 웹 확인: 가회동 매물정보·시세정보). 시세는 distributionList 하나만 읽는다. 빈 목록([])은 여기 들지 않는다."""
    if prices:
        return result.distribution_list is None
    return result.distribution_detail_list is None and result.distribution_list is None


def _dropped_types(result: DabangRegionInfoSummaryResultModel) -> int:
    """`_type_counts` 가 읽는 목록에서 뺀 빈 항목 수."""
    return result.null_items(_type_list(result)[0])


def _nameless_note(what: str, count: int) -> list[str]:
    """이름을 주지 않아 넣지 못한 동네정보 항목의 [제외] 안내. 이름이 출력 객체의 키라 null 로 둘 수 없다."""
    if not count:
        return []
    return [note('제외', f'다방이 이름을 주지 않은 동네정보 {what} 항목 {count}개는 이름이 키라 넣지 못하고 뺐습니다. {UPDATE_MAYBE_NEEDED}')]


def _dropped_type_notes(result: DabangRegionInfoSummaryResultModel | None, topic: str, field: str) -> list[str]:
    """유형 목록에서 빈 항목을 뺐으면 그 주제의 합계(`<field>.count`)를 모른다는 안내."""
    dropped = 0 if result is None else _dropped_types(result)
    return [null_items_note(f'다방 동네정보 {topic} 유형별', dropped, (f'{field}.count',))] if dropped else []


def _composition_gaps(result: DabangRegionInfoSummaryResultModel | None) -> tuple[int, int, int]:
    """(거래별 구성을 주지 않은 유형 수, 구성 목록에서 뺀 빈 항목 수, 거래 이름이 없어 뺀 구성 항목 수)."""
    # 리뷰 오탐 (2026-12-15): 빈 구성 목록을 0건으로 읽지 않는다. 다방은 0건 유형도 compositionList 에 매매·전세·월세를 value 0 으로
    # 채워 준다 (청운동·부암동 원본). distributionList 로 넘어간 응답은 그 목록에 거래 나눔 칸이 없어 거래별 수를 정말 모르므로 [실패] 가 맞다
    details = None if result is None else _type_list(result)[1]
    empty = nulls = nameless = 0
    for item in details or []:
        dropped = item.null_items('composition_list')
        nulls += dropped
        if not item.composition_list and not dropped:
            empty += 1
        nameless += sum(1 for part in item.composition_list if part.name is None)
    return empty, nulls, nameless


def _type_counts(result: DabangRegionInfoSummaryResultModel) -> DabangCountStats:
    _, details = _type_list(result)
    if details is None:
        return DabangCountStats(count=None, by_type=None, ranking=_rank(result.ranking_group))
    by_type = []
    for item in details:
        parts = {part.name: int(part.value) if part.value is not None else None for part in item.composition_list if part.name is not None}
        by_type.append(DabangTypeCount(
            property_type=item.name,
            count=int(item.value) if item.value is not None else None,
            counts={'sale': parts.get('매매'), 'jeonse': parts.get('전세'), 'wolse': parts.get('월세')},
        ))
    counts = [item.count for item in by_type]
    # 유형 하나의 수라도 모르거나 빈 항목을 뺐으면 합계를 모른다 (모름을 0 으로 더하면 적은 합계가 완전한 값처럼 나간다)
    # by_type 이 빈 목록인 경우는 빈 항목을 모두 뺀 때뿐이다 (`_type_list` 가 빈 목록을 None 으로 읽는다)
    count = sum(value for value in counts if value is not None) if by_type and None not in counts and not _dropped_types(result) else None
    return DabangCountStats(count=count, by_type=by_type, ranking=_rank(result.ranking_group))


def _count_items(items: list[DabangCountModel]) -> tuple[dict[str, int | None], int]:
    """(이름 → 수, 이름이 없어 뺀 항목 수)."""
    values = {
        label: count_of(item.formatted_count)
        for item in items
        if (label := item.facility_name or item.establishment_type_name or item.academy_type_name)
    }
    return values, sum(1 for item in items if not (item.facility_name or item.establishment_type_name or item.academy_type_name))


def get_neighborhood(
    client: DabangClient, dong: DabangDong, topics: list[NeighborhoodTopic], *, ranks: bool = False,
) -> DabangNeighborhood:
    """동 하나의 다방 동네정보. 주제마다 요청 1회 (매물·거래·시세·인구는 요약과 순위, 학교·편의·교통·안전은 항목별 수).

    Args:
        dong: 찾은 동 (`resolve_dong`).
        ranks: 학교·편의·교통·안전 주제의 종류마다 웹 요약 칸(`regional/summary`)을 더 받아 합계·구성·순위를 붙일지. 종류마다
            요청 1회 (주제마다 `RANK_TYPES_BY_TOPIC` 의 종류 수만큼). 고른 주제의 종류만 받는다. Defaults to False.
    """
    place, gid = dong
    chosen = list(topics or NEIGHBORHOOD_TOPICS)
    data: dict[str, Any] = {}
    update_dates: list[str | None] = []
    notes: list[str] = []

    # 주제 요청이 실패해도(서버 오류·요청 제한·응답 형식 변경) 받은 주제는 버리지 않는다. 실패한 주제는 그 칸만 모름(null)이고
    # 끝에 [실패] 하나로 모아 알린다. 요청 제한이 오면 남은 주제는 요청하지 않는다 (다음 요청도 같은 제한에 걸린다). 고른 주제를
    # 하나도 받지 못했으면 낼 것이 없어 첫 실패로 끝낸다 (2026-12-15: 주제 하나의 실패가 받은 주제까지 버렸다)
    failures = LookupFailures()
    failed_fields: list[str] = []
    first_error: Exception | None = None
    received = 0
    last_failed = False

    def fetch(request: Callable[[], R]) -> R | None:
        """요청 하나. 실패했거나 요청 제한 뒤라 보내지 않았으면 None 이고 `last_failed` 가 참이다."""
        nonlocal first_error, received, last_failed
        last_failed = False
        if failures.stopped:
            failures.skip()
            last_failed = True
            return None
        try:
            response = request()
        except OPTIONAL_LOOKUP_ERRORS as exc:
            failures.add(exc)
            first_error = first_error or exc
            last_failed = True
            return None
        received += 1
        return response

    def missing(what: str, field: str) -> None:
        """다방이 result 를 주지 않은 주제의 안내. 다방은 결과가 없어도 result 를 null 로 주지 않아 (2026-11-29 실측) 모름이다.
        바로 앞 요청이 실패했으면 안내는 끝의 [실패] 하나에 모으고 칸 이름만 남긴다."""
        if last_failed:
            failed_fields.append(field)
            return
        notes.append(note('실패', f'다방이 동네정보 {what}{particle(what, "을/를")} 주지 않아 {field} 를 알 수 없습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))

    def no_info(what: str, field: str) -> None:
        """다방에 그 동의 정보가 없는 주제의 안내 (`_no_info`). API 가 바뀐 것이 아니라 업데이트 문구를 붙이지 않는다."""
        notes.append(note('참고', f"다방에 이 동의 {what} 정보가 없어 {field} 가 null 입니다 (다방 웹도 '조회되는 정보가 없습니다' 로 보입니다)"))

    def composition_notes(result: DabangRegionInfoSummaryResultModel | None, topic: str, field: str) -> None:
        """유형별 거래 구성(`counts`)을 못 읽은 안내: 구성이 빈 유형 [실패], 구성의 빈 항목·이름 없는 항목 [제외]."""
        empty, nulls, nameless = _composition_gaps(result)
        if empty:
            missing(f'{topic} 유형 {empty}개의 거래별 수', f'{field}.by_type[].counts')
        if nulls:
            notes.append(null_items_note(f'다방 동네정보 {topic} 거래별 구성', nulls, (f'{field}.by_type[].counts',)))
        notes.extend(_nameless_note(f'{topic} 거래별 구성', nameless))

    def summary(
        topic: DabangRegionInfoSummaryTopic | DabangRegionInfoCountTopic, summary_type: str | None = None,
    ) -> DabangRegionInfoSummaryResultModel | None:
        """요약 하나. 다방이 result 를 주지 않거나 요청이 실패하면 None 이고, 부르는 쪽은 그 주제를 모름(null)으로 둔다 (빈 값이면 없다로 읽힌다).

        종류(`summary_type`)는 그 탭이 받는 칸(`SUMMARY_TYPE_FIELD_BY_TOPIC`)에 담아 보낸다. 인구는 종류가 없다.
        """
        params: dict[str, Any] = {'topic': topic, 'region_gid': gid}
        if summary_type is not None:
            params[SUMMARY_TYPE_FIELD_BY_TOPIC[topic]] = summary_type
        response = fetch(lambda: client.run_request_region_info_regional_summary_v5(
            DabangRegionInfoRegionalSummaryV5RequestParameterModel.model_validate(params)
        ))
        result = None if response is None else response.result
        if result is not None:
            update_dates.append(result.update_date)
        return result

    if '매물' in chosen:
        result = summary('room', 'ROOM_COUNT')
        stats = None if result is None else _type_counts(result)
        data['listings'] = stats
        if stats is None:
            missing('매물', 'listings')
        elif stats.by_type is None and result is not None and _no_info(result):
            no_info('매물', 'listings.by_type·count')
        elif stats.by_type is None:
            missing('매물 유형별 수', 'listings.by_type·count')
        notes += _dropped_type_notes(result, '매물', 'listings')
        composition_notes(result, '매물', 'listings')
    if '거래' in chosen:
        result = summary('room', 'TRADE_VOLUME')
        stats = None if result is None else _type_counts(result)
        data['trades'] = stats
        if stats is None:
            missing('거래', 'trades')
        elif stats.by_type is None and result is not None and _no_info(result):
            no_info('거래', 'trades.by_type·count')
        elif stats.by_type is None:
            missing('거래 유형별 수', 'trades.by_type·count')
        notes += _dropped_type_notes(result, '거래', 'trades')
        composition_notes(result, '거래', 'trades')
    if '시세' in chosen:
        result = summary('real-estate', 'AVERAGE_PRICE')
        if result is None:
            missing('시세', 'prices')
        else:
            # 목록이 null 이거나 빈 항목도 없이 비었으면 유형 행이 빠진 응답이라 모름이다
            no_types = not result.distribution_list and not result.null_items('distribution_list')
            if no_types and _no_info(result, prices=True):
                no_info('시세', 'prices.by_type')
            elif no_types:
                missing('시세 유형별 평균가', 'prices.by_type')
        data['prices'] = None if result is None else DabangPriceStats(
            by_type=None if no_types or result.distribution_list is None else [
                DabangTypePrice(complex_type=item.name, trade_averages={
                    'sale': None if item.sale_price is None else AmountSet(price_manwon=item.sale_price),
                    'jeonse': None if item.lease_price is None else AmountSet(deposit_manwon=item.lease_price),
                })
                for item in result.distribution_list
            ],
            ranking=_rank(result.ranking_group),
        )
    if '인구' in chosen:
        result = summary('population')
        if result is None:
            data['population'] = None
            missing('인구', 'population')
        else:
            genders = None if result.gender_distribution_list is None else {
                group.gender_type_name: group.count for group in result.gender_distribution_list
            }
            if genders is None:
                missing('인구 성별', 'population.male·female')
            if result.age_distribution_list is None:
                missing('인구 연령대', 'population.ages')
            data['population'] = DabangPopulation(
                population=result.total_count,
                male=None if genders is None else genders.get('남성'),
                female=None if genders is None else genders.get('여성'),
                ages=None if result.age_distribution_list is None else [
                    DabangAgeGroup(age=group.age_type_name or None, count=group.count, percent=group.percent)
                    for group in result.age_distribution_list
                ],
                ranking=_rank(result.ranking_group),
            )
    for topic, api_topic in COUNT_TOPIC_BY_LABEL.items():
        if topic not in chosen:
            continue
        count_response = fetch(lambda: client.run_request_region_info_regional_count_v5(
            DabangRegionInfoRegionalCountV5RequestParameterModel(topic=api_topic, region_gid=gid)
        ))
        counts = None if count_response is None else count_response.result
        if counts is None:
            data[FIELD_BY_TOPIC[topic]] = None
            missing(topic, FIELD_BY_TOPIC[topic])
            continue
        # 시설·학교 종류 이름(묶음과 그 안 항목)은 다방이 보내는 이름표 그대로 키로 쓴다. 거래 키(sale 등)와 달리 어떤 이름이 올지
        # 미리 다 알 수 없어, 영어로 바꾸려면 다방에 없는 대응 표를 jibsa 가 지어야 하고 표에 없는 새 이름은 한국어로 섞이거나 빠진다
        # (출력 규약 '칸 이름 규칙' 의 예외)
        groups = counts.school_count_list if topic == '학교' else counts.facility_count_list
        if groups is None:
            data[FIELD_BY_TOPIC[topic]] = None
            missing(f'{topic} 종류별 수', FIELD_BY_TOPIC[topic])
            continue
        values: dict[str, dict[str, int | None]] = {}
        nameless = 0
        for group in groups:
            name = group.amenity_type_name or group.mobility_type_name or group.life_safety_type_name or group.school_type_name
            if name:
                values[name], skipped = _count_items(group.count_list)
                nameless += skipped
            else:
                # 이름 없는 묶음은 1개로 센다 (안의 항목은 세지 않는다)
                nameless += 1
        if counts.academy_count is not None:
            # 학원은 다방이 이름 없이 따로 주는 칸이라 jibsa 가 키를 붙이지만, 같은 객체의 다른 키(초등학교 등)가 다방 이름표라
            # 한 객체 안에서 두 말이 섞이지 않게 한국어로 둔다 (출력 규약 '칸 이름 규칙' 의 예외)
            values['학원'], skipped = _count_items(counts.academy_count.count_list)
            nameless += skipped
        data[FIELD_BY_TOPIC[topic]] = values
        notes += _nameless_note(topic, nameless)
    rank_list: list[DabangCategoryRank] = []
    if ranks:
        for topic, types in RANK_TYPES_BY_TOPIC.items():
            if topic not in chosen:
                continue
            api_topic = COUNT_TOPIC_BY_LABEL[topic]
            for label, value in types.items():
                result = summary(api_topic, value)
                if result is None:
                    # 다방이 result 를 주지 않으면 그 종류는 모름(null)이다
                    rank_list.append(DabangCategoryRank(topic=topic, type=label))
                    missing(f'{topic} {label} 요약', f'ranks 의 {topic} {label} 합계·구성·순위')
                    continue
                if result.distribution_list is None:
                    missing(f'{topic} {label} 구성', f'ranks 의 {topic} {label} 구성(counts)')
                else:
                    notes += _nameless_note(f'{topic} {label} 구성', sum(1 for item in result.distribution_list if not item.name))
                rank_list.append(DabangCategoryRank(
                    topic=topic,
                    type=label,
                    count=count_of(result.formatted_total_count),
                    # 다방이 구성을 null 로 주면 모름(null), 빈 목록으로 주면 없음({})이다
                    # 구성 항목 이름도 다방 이름표 그대로 키로 쓴다 (위 학교·시설 수와 같은 예외)
                    counts=None if result.distribution_list is None else {
                        name: item.count if item.count is not None else count_of(item.formatted_count)
                        for item in result.distribution_list
                        if (name := item.name)
                    },
                    ranking=_rank(result.ranking_group),
                ))
    unnamed = sum(
        1
        for stats in (data.get('listings'), data.get('trades'))
        if stats is not None and stats.by_type
        for item in stats.by_type
        if item.property_type is None
    )
    prices = data.get('prices')
    if prices is not None and prices.by_type:
        unnamed += sum(1 for item in prices.by_type if item.complex_type is None)
    population = data.get('population')
    if population is not None and population.ages:
        unnamed += sum(1 for group in population.ages if group.age is None)
    if first_error is not None and not received:
        raise first_error
    reason = failures.reason(lambda exc: lookup_failure_reason(exc, '다방', '동네정보'))
    if reason is not None:
        notes.append(note('실패', f"동네정보 요청 {failures.count}회를 받지 못해 {'·'.join(failed_fields)} 는 모름(null)입니다: {reason}"))
    if unnamed:
        notes.append(note('참고', f'다방이 이름을 주지 않은 동네정보 항목 {unnamed}개는 property_type·complex_type·age 칸이 null 입니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    return DabangNeighborhood(
        region=place,
        base_month=base_month(update_dates),
        topics=chosen,
        ranks=rank_list,
        with_ranks=ranks,
        notes=notes,
        **data,
    )
