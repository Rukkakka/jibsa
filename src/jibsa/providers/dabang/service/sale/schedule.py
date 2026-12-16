"""청약 일정 (sale-schedule)."""
from datetime import (
    date,
    timedelta,
)

from jibsa.core.address import normalize_address
from jibsa.core.dates import (
    iso_date,
    normalize_date,
    read_date,
)
from jibsa.core.errors import JibsaError
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    LookupFailures,
    lookup_failure_reason,
    more_hint,
    note,
    null_items_note,
)
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.sale.schedule import (
    DabangSaleInLotsListScheduleSearchV3RequestParameterModel,
    DabangSaleInLotsListScheduleV3RequestParameterModel,
)
from jibsa.providers.dabang.api.models.response.sale.schedule import (
    DabangSaleScheduleTableRowModel,
)
from jibsa.providers.dabang.service.common.constants import OPTIONAL_LOOKUP_ERRORS
from jibsa.providers.dabang.service.region.region import (
    state_name,
)
from jibsa.providers.dabang.service.sale.common import in_lots_fields
from jibsa.providers.dabang.service.sale.constants import (
    SALE_SCHEDULE_MAX_LIMIT,
    SCHEDULE_REGION_PATTERN,
)
from jibsa.providers.dabang.service.sale.models.schedule import (
    DabangSaleSchedule,
    DabangSaleScheduleItem,
    DabangSaleScheduleSale,
)


def get_sale_schedule(
    client: DabangClient, *, start: date, days: int, region: str | None = None, details: bool = False, limit: int,
) -> DabangSaleSchedule:
    """`start` 부터 `days` 일(최대 7일)의 청약 일정 (요청 1회).

    `details` 면 일정이 있는 날마다 그 날의 분양 단지 표(`list/schedule/search`, 웹 청약 일정 화면에서 날짜를 누르면 나오는
    표)를 받아 줄마다 주소·유형·세대수·가격을 붙인다 (날마다 요청 1회 더). 내보낼 줄(`limit`)이 든 날만 받는다. 줄은 분양 ID 와
    종류 번호(요약 `type` = 상세 `grouping`)가 모두 같은 상세 줄과 맞춘다. 웹도 두 목록을 같은 서버 순서로 그린다.

    `region` 을 주면 상세를 받아(`details` 와 같다) 주소의 시·도로 거른다. 남긴 줄이 `limit` 을 넘으면(더 있는지 알려고
    `limit`+1 줄) 그 뒤 날은 받지 않고 멈춘다. 뒷날 줄을 일정 글의 시·도만으로 거르면 앞날과 기준이 달라져 아예 보지 않는다.
    상세에서 찾지 못한 줄만 일정 글 앞의 시·도로 보고, 그것도 없으면 지역을 몰라 뺀다.

    Raises:
        JibsaError: `region` 이 시·도 이름이 아닐 때 (INVALID_ARGUMENT).
    """
    wanted = state_name(region.strip()) if region is not None else None
    if region is not None and wanted is None:
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message=f"--region 은 시·도 이름이어야 합니다: '{region}'",
            hint='서울·경기·충북처럼 줄임말이나 충청북도 같은 정식 이름을 주세요. 시·군·구로는 거르지 못합니다',
        )
    details = details or wanted is not None
    end = start + timedelta(days=days - 1)
    schedule = client.run_request_sale_in_lots_list_schedule_v3(
        DabangSaleInLotsListScheduleV3RequestParameterModel(from_date=start, to_date=end)
    )
    # 날짜를 주지 않은 날(null·빈 글자·'-')은 그날 일정 수를 몰라 넣지 못한다 (total 도 모름). 일정이 없다고 확인된 날(일정 수 0,
    # 받은 일정 없음)은 잃은 일정이 없어 세지 않는다 (2026-12-16 리뷰)
    day_rows = [day for day in schedule.root if normalize_date(day.date) is not None]
    dateless = sum(
        normalize_date(day.date) is None
        and (day.schedule_count != 0 or any(group.schedules for group in day.schedule_by_type or []))
        for day in schedule.root
    )
    rows: list[DabangSaleScheduleItem] = []
    # rows 와 같은 순서로, 그 줄을 그 날 분양 단지 표와 맞춰 봤는지 (표를 받았고 분양 ID·종류가 모두 있을 때). 출력 필드는 아니다
    matched_lookup: list[bool] = []
    # rows 와 같은 순서로, 그 줄의 날 분양 단지 표를 받으려다 받지 못했는지 (--details 만일 때 요청이 실패했거나 요청 제한 뒤라
    # 건너뜀). 출력 필드는 아니다
    missed_lookup: list[bool] = []
    # rows 와 같은 순서로, 그 줄의 날 원래 글자. 출력에 든 줄의 날만 읽지 못한 글자를 알리려고 (출력 필드는 아니다)
    raw_dates: list[str | None] = []
    failures = LookupFailures()
    # 날·종류 묶음·일정 어느 층에서든 빈 항목을 뺐으면 일정 수를 셀 수 없다 (받은 줄만 세면 적은 수가 완전한 값처럼 나간다)
    dropped = schedule.null_items() + sum(
        day.null_items('schedule_by_type') + sum(group.null_items('schedules') for group in day.schedule_by_type or [])
        for day in day_rows
    )
    # 일정이 없는 날은 다방이 종류 묶음을 null 로 준다 (schedule_count 0, 2026-12-15 실측). 일정 수가 0 이 아닌데(모르면 포함)
    # 묶음이 null 이거나, 묶음의 일정 목록이 null 이면 그 일정을 몰라 셀 수 없다
    missing = sum(day.schedule_by_type is None and day.schedule_count != 0 for day in day_rows) + sum(
        group.schedules is None for day in day_rows for group in day.schedule_by_type or []
    )
    uncounted = dropped + missing + dateless
    total = None if uncounted else sum(len(group.schedules or []) for day in day_rows for group in day.schedule_by_type or [])
    # 그 날 분양 단지 표(상세)에서 뺀 빈 항목 수
    table_dropped = 0
    unknown = 0
    requests = 0
    # 보낸 하루 표 요청 수 (실패한 요청도 센다)
    sent = 0
    # 지역으로 거르다 limit 을 넘겨 멈춘 날과 그 앞날까지 본 일정 수 (멈추지 않으면 None)
    stopped_at: str | None = None
    seen = 0
    for day in day_rows:
        # 여기서는 안내를 남기지 않는다 (출력에 든 줄의 날만 아래에서 알린다)
        day_date = iso_date(normalize_date(day.date))
        entries = [(group, entry) for group in day.schedule_by_type or [] for entry in group.schedules or []]
        if wanted is not None and entries and len(rows) > limit:
            stopped_at = day.date
            break
        seen += len(entries)
        sales: dict[tuple[str, int], DabangSaleScheduleTableRowModel] | None = None
        missed = False
        # 지역으로 거르지 않으면 앞 limit 줄이 든 날까지만 상세를 받는다 (뒷날 줄은 내보내지 않는다)
        if details and entries and (wanted is not None or len(rows) < limit):
            if failures.stopped:
                # 요청 제한(사이트가 정한 대기 포함)이면 다음 요청도 같은 제한에 걸린다. --region 은 첫 실패에서 에러로 끝나 여기 오지 않는다
                failures.skip()
                missed = True
            else:
                try:
                    if day_date is None:
                        # 날짜로 읽지 못한 날은 그 날 표를 요청할 수 없다. 응답 형식이 바뀐 것이라 형식 오류와 같은 갈래를 탄다
                        raise ValueError(f'청약 일정 날을 읽지 못했습니다: {day.date!r}')
                    sent += 1
                    response = client.run_request_sale_in_lots_list_schedule_search_v3(
                        DabangSaleInLotsListScheduleSearchV3RequestParameterModel(from_date=date.fromisoformat(day_date))
                    )
                except OPTIONAL_LOOKUP_ERRORS as exc:
                    # --region 은 그 날 표의 주소로 거르므로 받지 못하면 거른 결과를 믿을 수 없어 에러로 끝낸다 (전과 같다)
                    if wanted is not None:
                        raise
                    failures.add(exc)
                    missed = True
                else:
                    requests += 1
                    table_dropped += response.null_items()
                    sales = {}
                    for row in response.root:
                        # 분양 ID·종류 번호가 없는 줄은 요약 줄과 맞출 수 없어 넣지 않는다 (그 줄과 맞출 요약 줄은 sale 이 null)
                        if row.id is not None and row.grouping is not None:
                            sales.setdefault((row.id, row.grouping), row)
        for group, entry in entries:
            kind = (group.type_title or '').split(' ')[0] or None
            text = entry.schedule_str if entry.schedule_str is not None and entry.schedule_str.strip() not in ('', '-') else None
            match = SCHEDULE_REGION_PATTERN.match(text) if text is not None else None
            # 글은 '[청약접수] 인천 …' 처럼 시·도 줄임말로 시작하지만 시·도 없이 시나 단지 이름으로 시작하기도 한다
            # (2026-10-25 실측 7일 83건 중 '익산 부송에코르'·'한양립스 에듀포레', 태그가 둘인 '[계약기간]  [무순위] 올 뉴
            # 챔피언스시티'). 칸에는 좌표뿐이라 시·도가 아니면 모름(None)으로 둔다. '광주시' 로 시작하면 경기도 광주시라
            # 다른 시('익산')처럼 모름이다 (`state_name`)
            where = match.group(1) if match and state_name(match.group(1)) else None
            found: DabangSaleScheduleTableRowModel | None = None
            # 종류 번호가 없으면 맞추지 않는다. 분양 ID 만으로 맞추면 같은 날 두 종류(접수·계약)인 단지의 줄을 가르지 못한다
            looked_up = False
            if sales is not None and entry.id is not None and group.type is not None:
                looked_up = True
                found = sales.get((entry.id, group.type))
            if wanted is not None:
                address = normalize_address(found.address) if found is not None else None
                state = state_name(address.split(' ')[0]) if address else state_name(where) if where else None
                if state != wanted:
                    unknown += state is None
                    continue
            rows.append(DabangSaleScheduleItem(
                date=day_date, kind=kind, sido=where, text=text, presale_id=entry.id,
                presale=None if found is None else DabangSaleScheduleSale(**in_lots_fields(found)), fetched=sales is not None or missed,
            ))
            matched_lookup.append(looked_up)
            missed_lookup.append(missed)
            raw_dates.append(day.date)
    shown = rows[:limit]
    for raw_date in dict.fromkeys(raw_dates[:len(shown)]):
        read_date(raw_date, '청약 일정 날')
    # `[일부]` 안내와 출력의 has_more 가 같이 쓰는 판정
    has_more = len(rows) > limit
    # 출력의 total: 지역으로 거르면 거른 뒤 수다. 멈췄으면 뒷날을 세지 못하고, 빈 항목을 뺐으면 셀 수 없어 null
    out_total = total if wanted is None else None if stopped_at is not None or uncounted else len(rows)
    # 맞춰 본 줄만 찾지 못한 것으로 센다. 표를 받았어도 다방이 분양 ID·종류를 주지 않아 맞춰 보지 못한 줄은 따로 센다
    tried = sum(matched_lookup[:len(shown)])
    unmatched = sum(item.presale is None and looked for item, looked in zip(shown, matched_lookup))
    unchecked = sum(item.fetched and not looked and not missed for item, looked, missed in zip(shown, matched_lookup, missed_lookup))
    notes: list[str] = []
    reason = failures.reason(lambda exc: lookup_failure_reason(exc, '다방', '분양 단지 표'))
    if reason is not None:
        notes.append(note('실패', f'일정이 있는 날 {failures.count}곳의 분양 단지 표를 받지 못해 그 날 줄의 presale 이 null 입니다: {reason}'))
    if requests:
        notes.append(note('참고', f'일정이 있는 날 {requests}곳의 분양 단지 표를 더 받았습니다 (요청 {sent + 1}회)'))
    if unmatched:
        # 한 줄도 맞추지 못했으면 다방이 두 목록의 꼴을 바꾼 것이다 (매일 감시가 이 말로 고장을 찾는다)
        notes.append(note(
            '참고',
            f'{unmatched}건은 그 날 분양 단지 표에서 같은 분양·종류를 찾지 못해 presale 이 null 입니다'
            + (f'. {UPDATE_MAYBE_NEEDED}' if unmatched == tried else ''),
        ))
    if unchecked:
        # 맞춰 보지 못했으니 다방이 두 목록의 꼴을 바꾼 신호가 아니다 (업데이트 안내를 붙이지 않는다)
        notes.append(note('참고', f'{unchecked}건은 다방이 분양 ID·종류를 주지 않아 맞춰 보지 못해 presale 이 null 입니다'))
    if wanted is not None and stopped_at is None:
        among = f'{total}건 중 ' if total is not None else ''
        notes.append(note('참고', f"주소의 시·도가 '{region}' 인 일정만 남겼습니다 ({among}{len(rows)}건)"))
    elif wanted is not None:
        seen_count = f'{seen}건' if not uncounted else '일정'
        notes.append(note('참고', (
            f"주소의 시·도가 '{region}' 인 일정만 남겼습니다 ({stopped_at} 전날까지 본 {seen_count} 중 {len(rows)}건). "
            f'--limit 을 넘겨 {stopped_at}부터는 보지 않았습니다'
        )))
    if unknown:
        seen_days = '' if stopped_at is None else f'{stopped_at} 전날까지 본 일정 중 '
        notes.append(note(
            '제외', f'{seen_days}주소도 일정 글의 시·도도 없어 지역을 모르는 {unknown}건을 뺐습니다 (--region 없이 부르면 나옵니다)',
        ))
    if has_more:
        # 더 좁힐 수 있는 조건만 권한다. 이미 하루(--days 1)거나 이미 시·도(--region)로 걸렀으면 그 조건은 권하지 않는다
        narrow_parts = [part for part, open_ in (('기간(--days)', days > 1), ('지역(--region)', wanted is None)) if open_]
        narrow = f"{'·'.join(narrow_parts)} 조건" if narrow_parts else None
        # --limit 이 이미 최대값이면 늘리라고 하지 않는다 (2026-11-10 리뷰). 멈췄으면 뒷날을 보지 않아 남은 수를 모른다
        at_least = '' if stopped_at is None and not uncounted else '적어도 '
        notes.append(note(
            '일부',
            f'일정 {at_least}{len(rows)}건 중 앞 {limit}건입니다. '
            + more_hint(limit, SALE_SCHEDULE_MAX_LIMIT, narrow),
        ))
    if missing:
        notes.append(note(
            '실패',
            f'다방이 날·종류별 일정 목록 {missing}개를 주지 않아 그 일정을 넣지 못했고 total 은 null 입니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}',
        ))
    if dateless:
        notes.append(note('제외', f'다방이 날짜를 주지 않은 청약 일정 날 {dateless}개는 넣지 못하고 뺐습니다. {UPDATE_MAYBE_NEEDED}'))
    if dropped:
        notes.append(null_items_note('다방 청약 일정', dropped, ('total',)))
    if table_dropped:
        notes.append(null_items_note('다방 분양 단지 표', table_dropped))
    return DabangSaleSchedule(
        start_date=start.isoformat(), end_date=end.isoformat(), total=out_total, total_approximate=False, limit=limit, has_more=has_more,
        items=shown, notes=notes,
    )
