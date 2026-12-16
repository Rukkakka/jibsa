"""전국에서 기간 안 거래가 많은 단지 (trade-ranking)."""

from jibsa.core.address import normalize_address
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    more_hint,
    note,
    null_items_note,
)
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.ranking.trade import (
    DabangRealPriceTradeRankingsComplexV5RequestParameterModel,
)
from jibsa.providers.dabang.service.common.constants import COMPLEX_TYPE_BY_LABEL
from jibsa.providers.dabang.service.common.text import (
    building_years,
    household_count,
)
from jibsa.providers.dabang.service.ranking.constants import (
    PREVIOUS_TRADE_PERIOD,
    TRADE_PERIOD_BY_LABEL,
    WATCH_RANKING_MAX_LIMIT,
    unknown_rank_note,
)
from jibsa.providers.dabang.service.ranking.models.trade import (
    DabangTradeRanking,
    DabangTradeRankings,
)


def get_trade_rankings(
    client: DabangClient, *, complex_type: str, trade: str, period: str, limit: int,
) -> DabangTradeRankings:
    """전국에서 기간 안 거래가 많은 단지 (요청 1회, 다방은 50곳을 준다)."""
    result = client.run_request_real_price_trade_rankings_complex_v5(DabangRealPriceTradeRankingsComplexV5RequestParameterModel(
        complex_type=COMPLEX_TYPE_BY_LABEL[complex_type],
        real_price_type='SALE' if trade == '매매' else 'LEASE',
        base_on=TRADE_PERIOD_BY_LABEL[period],
    )).result
    rankings = []
    # list 가 null·키 없음이면 모름이다 (웹은 오류로 그린다). [] 만 진짜 빈 순위다
    rows_all = result.list_ if result else None
    unknown = rows_all is None
    received = len(rows_all) if rows_all else 0
    # 응답이 빈 항목(null)을 줘서 뺐으면 전체 수를 알 수 없다
    dropped = result.null_items('list_') if result else 0
    # 웹처럼 50곳을 받아 자른다. limit 을 작게(2) 보내면 다방이 500 을 준다 (2026-10-25 실측: 같은 조건 limit 50 은 200)
    for row in (rows_all or [])[:limit]:
        # '11년차ㆍ3636세대ㆍ서울특별시 송파구 문정동'. 주소 칸을 골라야 해 칸으로 나눠 읽는다
        # 설명이 비면 주소도 모름(null)이다
        parts = [part.strip() for part in (row.description or '').split('ㆍ')]
        address = next((part for part in parts if part and not part.endswith(('년차', '세대'))), None)
        rankings.append(DabangTradeRanking(
            rank=row.rank, complex_id=row.complex_id, name=row.complex_name, trade_count=row.trade_count,
            occupancy_years=building_years(row.description), household_count=household_count(row.description),
            address=normalize_address(address),
        ))
    notes = []
    has_more = None if unknown else received > limit
    if result is None or unknown:
        notes.append(note('실패', f'다방이 거래 순위를 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    else:
        if dropped:
            notes.append(null_items_note('다방 거래 순위', dropped, ('total',)))
        if has_more:
            shown = f'다방 순위에서 앞 {limit}곳입니다.' if dropped else f'다방 순위 {received}곳 중 앞 {limit}곳입니다.'
            notes.append(note('일부', f'{shown} {more_hint(limit, WATCH_RANKING_MAX_LIMIT, None)}'))
        # 순위가 비었다는 안내는 다방이 빈 목록([])을 줬을 때만이다. 빈 항목만 와서 뺀 것은 빈 순위가 아니다 (소스 가이드 거래·조회 순위)
        if not rows_all and not dropped and period in PREVIOUS_TRADE_PERIOD:
            notes.append(note('참고', (
                f'{period} 순위가 비었습니다. 기간이 막 시작돼 다방이 아직 세지 않았을 수 있습니다. '
                f'--period {PREVIOUS_TRADE_PERIOD[period]} 로 보세요'
            )))
    if rank_note := unknown_rank_note(sum(item.rank is None for item in rankings)):
        notes.append(rank_note)
    return DabangTradeRankings(
        complex_type=complex_type,
        trade_type=trade,
        period=period,
        base_period=result.format_base_period if result else None,
        total=None if unknown or dropped else received,
        total_approximate=False,
        limit=limit,
        has_more=has_more,
        items=None if unknown else rankings,
        notes=notes,
    )
