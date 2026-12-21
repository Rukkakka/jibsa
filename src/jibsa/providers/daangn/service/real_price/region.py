"""지역 실거래가 (region-real-price)."""

import logging

from jibsa.core.address import normalize_address
from jibsa.core.dates import read_date
from jibsa.core.listing import floor_text
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    note,
)
from jibsa.providers.daangn.api.client import DAANGN_WEB_URL, DaangnClient
from jibsa.providers.daangn.api.models.request.real_price.region import (
    DaangnRealsaleFeedInputModel,
    DaangnRealsaleFeedRequestPayloadModel,
    DaangnRealsaleFeedSummaryRequestPayloadModel,
    DaangnRealsaleNewHighFeedInputModel,
    DaangnRealsaleNewHighFeedRequestPayloadModel,
    DaangnRealsaleSummaryInputModel,
)
from jibsa.providers.daangn.api.models.response.common import (
    DaangnPageInfoModel,
)
from jibsa.providers.daangn.api.models.response.real_price.region import (
    DaangnRealsaleFeedItemModel,
    DaangnRealsaleFeedModel,
)
from jibsa.providers.daangn.service.common.complex import is_rent_type
from jibsa.providers.daangn.service.common.constants import OPTIONAL_LOOKUP_ERRORS
from jibsa.providers.daangn.service.common.response import (
    code_label,
    partial_failure_note,
    unwrap_graphql,
)
from jibsa.providers.daangn.service.real_price.common import (
    collect_pages,
    contract_type_of,
    site_note,
)
from jibsa.providers.daangn.service.real_price.constants import (
    DEAL_TYPE_LABELS,
    PREVIOUS_HIGH_PERCENT_DIGITS,
    REALSALE_SORT_BY_TRADE_TYPE,
    REALSALE_SORT_LABEL_BY_SORT,
)
from jibsa.providers.daangn.service.real_price.models.region import (
    DaangnRealsaleSummary,
    DaangnRegionRealPrice,
    DaangnRegionRealPriceResult,
)
from jibsa.providers.daangn.service.region.area import resolve_realsale_region


logger = logging.getLogger(__name__)


def previous_high_change_percent(price: int | None, previous_high: int | None) -> float | None:
    """직전 최고가 대비 변화율 (%, 소수 둘째 자리). 당근 웹 실거래 카드(RealsaleFeedListQuery `g`)의 '직전 최고가 대비 ±N%' 와 같은 비율.

    웹은 정수로 반올림하고(JS `Math.round`) 0 이 되면 소수 첫째 자리(최소 0.1)로 보여 준다. jibsa 는 자릿수를 늘려 소수 셋째
    자리에서 .5 를 올려 반올림한다 (2026-11-13 사용자 결정, [웹과 다른 점](docs/development/providers/daangn.md)). 값이 바뀌었는데
    0.00 이 되면 웹처럼 0 대신 가장 작은 값(±0.01)이다. 반올림은 정수로 셈해 0.125 같은 경계가 부동소수 오차로 내려가지 않게
    한다. 예전에는 웹처럼 정수였고, 0 일 때의 소수 자리 반올림에 Python `round` 를 써 0.25% 가 웹(0.3)과 다른 0.2 였다
    (2026-11-13 리뷰). 직전 최고가가 없거나 0 이하면 없다.
    """
    if price is None or previous_high is None or previous_high <= 0:
        return None
    diff = price - previous_high
    if diff == 0:
        return 0.0
    scale = 10 ** PREVIOUS_HIGH_PERCENT_DIGITS
    # |diff| / previous_high * 100 * scale 를 .5 올림한 정수 (floor(x + 0.5))
    units = max((abs(diff) * 100 * scale * 2 + previous_high) // (2 * previous_high), 1)
    return units / scale * (1 if diff > 0 else -1)


def _card_name(item: DaangnRealsaleFeedItemModel) -> str | None:
    """웹 실거래 카드(MapShell `Ol`)의 건물 이름 `danjiAreaNm ?? complex.name`. JS `??` 라 `danjiAreaNm` 이 빈 글자여도 `complex.name` 으로 넘어가지 않고 그대로 쓴다."""
    danji = item.danji
    if danji is not None and danji.name is not None:
        return danji.name
    return item.complex.name if item.complex else None


def realsale_to_real_price(item: DaangnRealsaleFeedItemModel, trade_type: str, new_high: bool) -> DaangnRegionRealPrice:
    """지역 피드 한 칸을 `DaangnRegionRealPrice` 로 바꾼다. 금액은 원래 만원이다.

    신고가 배지와 '직전 최고가 대비' 는 웹 카드(MapShell `yc`)와 같다: 신고가는 `priceInsight.isNewHigh` 가 true 이고 해제되지
    않은 거래, 비율은 해제되지 않은 매매에만 `previousMaxPrice` 와 견준다. 일반 피드와 신고가 피드가 같은 카드라 둘 다 낸다.
    매매인데 비교 자료(`priceInsight`)나 그 `isNewHigh` 가 null 이면 신고가인지 모르는 것이라 `new_high` 가 null 이다 (해제된 거래는 false).
    """
    realsale = item.realsale
    assert realsale is not None
    danji = item.danji
    insight = item.price_insight
    buy = trade_type == '매매'
    cancelled = realsale.cancel is True
    name = _card_name(item)
    assert name  # 이름 없는 거래는 `get_region_real_prices` 가 이미 뺐다
    return DaangnRegionRealPrice(
        trade_type=trade_type,
        from_new_high_feed=new_high,
        trade_date=read_date(realsale.contact_date, '계약일'),
        published_date=None if new_high else read_date(item.data_date, '공개일'),
        address=normalize_address(item.region_name),
        building_name=name,
        complex_id=item.complex.original_id if item.complex else None,
        household_count=danji.households if danji else None,
        approved_date=read_date(danji.build_date, '사용승인일') if danji else None,
        area_m2=realsale.exclusive_area,
        floor=floor_text(realsale.floor),
        price_manwon=realsale.trade_price if buy else None,
        deposit_manwon=None if buy else realsale.deposit,
        rent_manwon=realsale.month_rent_fee if trade_type == '월세' else None,
        cancelled=realsale.cancel,
        deal_type=code_label(DEAL_TYPE_LABELS, realsale.transaction_type) if buy else None,
        contract_type=None if buy else contract_type_of(realsale.lease_contract_type),
        new_high=(
            None if not buy
            else False if cancelled
            else None if insight is None or insight.is_new_high is None
            else insight.is_new_high
        ),
        prev_high_manwon=insight.previous_max_price if buy and insight else None,
        prev_high_date=read_date(insight.previous_max_contact_date, '직전 최고가 계약일') if buy and insight else None,
        prev_high_diff_percent=(
            previous_high_change_percent(realsale.trade_price, insight.previous_max_price if insight else None)
            if buy and not cancelled else None
        ),
    )


def realsale_summary(client: DaangnClient, region_id: int, notes: list[str]) -> DaangnRealsaleSummary | None:
    """지역 실거래 화면 머리의 요약 (`realsaleFeedSummary`, 요청 1회). 덤 조회라 실패하면 None 과 `notes` 로 알린다.

    요청 제한(`RateLimitedError`)도 올리지 않고 같은 `[실패]` 안내로 남긴다. 이 요약은 실거래 피드를 다 받은 뒤의 마지막
    요청이라 뒤에 막힐 요청이 없고, 올리면 모아 둔 거래를 모두 버린다 (2026-11-13 리뷰·재현: 역삼동 피드 5건을 받은 뒤 요약만
    RateLimitedError 로 바꾸니 exit 1 에 stdout 이 비었다).
    """
    try:
        response = client.run_request_realsale_feed_summary(
            DaangnRealsaleFeedSummaryRequestPayloadModel(
                input=DaangnRealsaleSummaryInputModel(region_id=region_id),
                new_high_input=DaangnRealsaleSummaryInputModel(region_id=region_id),
            )
        )
        data = unwrap_graphql(response, response.data, '실거래 요약', conditions=False)
    except OPTIONAL_LOOKUP_ERRORS as exc:
        logger.warning('daangn realsale summary failed (%s); continuing without summary', exc)
        notes.append(note('실패', partial_failure_note(exc, '실거래 요약', '공개일 요약을')))
        return None
    sale = data.realsale_feed_summary
    new_high = data.realsale_new_high_feed_summary
    return DaangnRealsaleSummary(
        latest_published_date=read_date(sale.data_date, '최근 공개일') if sale else None,
        sale_count=sale.sale_count if sale else None,
        new_high_count=new_high.new_high_count if new_high else None,
    )


def get_region_real_prices(
    client: DaangnClient,
    query: str,
    *,
    trade_type: str = '매매',
    new_high: bool = False,
    previous_days: bool = False,
    limit: int = 120,
) -> DaangnRegionRealPriceResult:
    """동·구의 최근 실거래(`realsaleFeed`) 또는 신고가 매매(`realsaleNewHighFeed`)를 모은다.

    당근 웹 실거래 화면(`RealsaleFeedListQuery`)은 늘 매매를 가격 순(`TRADE_PRICE_DESC`: 최근 공개일부터, 같은 공개일 안에서
    가격 높은 순)으로 부르고 정렬·거래 유형을 바꾸는 버튼이 없다. 매매는 웹처럼 가격 순이고 정렬 옵션은 없다 (예전에는 기본
    최신 순에 `--sort` 가 있었다, #215). 전세·월세는 같은 API(`tradeType: BORROW`)로 받는 jibsa 옵션이고, 서버가 가격 순을
    거절해 최신 순(`LATEST`)이다 (`REALSALE_SORT_BY_TRADE_TYPE`). 당근은 전월세를 섞어 주므로 전세·월세는 50건씩 최근 1200건까지
    넘겨 보며 월세 유무(`monthRentFee`, 웹 카드가 전세·월세 표시를 가르는 값)로 고른다 (`collect_pages`). 주소(`regionName`)는
    웹 카드처럼 그대로 준다 (예전에는 읍·면으로 조회하면 리 앞에 읍·면을 끼워 넣었다, #215).

    신고가는 매매만이고 웹처럼 가격 높은 순이다. 웹 신고가 화면처럼 가장 최근 공개일의 신고가만 받고, `previous_days` 를
    주면 이전 공개일 신고가까지 받는다 (`includePreviousDays`, 2026-11-12 사용자 결정).

    당근이 첫 쪽의 피드 목록(`edges`)을 null 로 주면 거래가 0건인 것이 아니라 모름이라 `items`·`has_more`·`total` 을 null 로 내고
    알린다 (단지 실거래와 같다). 첫 쪽의 피드 자체가 null 이면 `UPSTREAM_ERROR` 다 (`unwrap_graphql`). 이어 받는 쪽이 null 이면 앞 쪽에서 받은 거래를 두고 멈춘다.

    웹 카드(`Ol`, 2026-12-21 번들 확인)는 건물 이름이 없거나 금액(매매가·보증금)이 null 인 거래를 그리지 않아 같이 뺀다. 뺀 자리를
    더 받아 채우지 않고(`limit` 안에서 뺀다) `total` 에는 센다. 이유와 수는 `[제외]` 로 알린다.

    Raises:
        RegionNotFoundError: 지역을 찾지 못했을 때.
        JibsaError: GraphQL 에러면 UPSTREAM_ERROR.
        FeedQueryRejectedError: 웹이 실거래 쿼리를 바꿨을 때.
    """
    region, notes = resolve_realsale_region(client, query, sejong_whole=True)
    buy = trade_type == '매매'
    sort = REALSALE_SORT_BY_TRADE_TYPE[trade_type]

    def fetch(count: int, cursor: str | None) -> DaangnRealsaleFeedModel | None:
        # 이어 받는 쪽(`cursor` 있음)의 피드가 null 이고 GraphQL 에러가 없으면 에러로 끝내지 않고 None 을 돌려준다. 앞 쪽에서 받은 거래를
        # 버리지 않고 멈춘다 (`collect_pages`). 첫 쪽은 에러다 (단지·건물 real-price 의 `page` 와 같은 규칙)
        if new_high:
            response = client.run_request_realsale_new_high_feed(
                DaangnRealsaleNewHighFeedRequestPayloadModel(
                    count=count,
                    cursor=cursor,
                    input=DaangnRealsaleNewHighFeedInputModel(
                        region_id=region.region_id, include_previous_days=previous_days,
                    ),
                )
            )
            high_feed = response.data.realsale_new_high_feed if response.data else None
            if high_feed is None and cursor is not None and not response.errors:
                return None
            return unwrap_graphql(response, high_feed, '신고가', conditions=False)
        feed_response = client.run_request_realsale_feed(
            DaangnRealsaleFeedRequestPayloadModel(
                count=count,
                cursor=cursor,
                input=DaangnRealsaleFeedInputModel(
                    region_id=region.region_id,
                    trade_type='SALE' if buy else 'BORROW',
                    sort=sort,
                ),
            )
        )
        sale_feed = feed_response.data.realsale_feed if feed_response.data else None
        if sale_feed is None and cursor is not None and not feed_response.errors:
            return None
        return unwrap_graphql(feed_response, sale_feed, '지역 실거래', conditions=False)

    def page(
        count: int, cursor: str | None,
    ) -> tuple[list[DaangnRealsaleFeedItemModel] | None, DaangnPageInfoModel | None, int]:
        feed = fetch(count, cursor)
        # 피드나 edges 가 null 이면 거래가 0건인 것(edges []) 과 달라 모름이다 (`collect_pages`). 피드 None 은 이어 받는 쪽뿐이다 (첫 쪽은 `unwrap_graphql` 이 에러로 끝낸다)
        if feed is None or feed.edges is None:
            return None, None, 0
        nodes = [edge.node for edge in feed.edges if edge.node and edge.node.realsale is not None]
        # edges 안의 null 원소와 node 가 null 인 edge, 실거래 내용(`realsale`)이 빈 node 는 빼고 읽은 빈 항목이다
        # (`collect_pages` 가 전체 수를 null 로 둔다. 2026-11-27 실측: 정상 응답에는 realsale 이 빈 줄이 없었다)
        # 리뷰 오탐 (2026-11-28): realsale 이 빈 줄만 있는 쪽은 next_cursor 규칙대로 받은 쪽으로 세지 않고 멈춘다 (매물 목록의 node 가 모두 null 인 쪽과 같다)
        return nodes, feed.page_info, feed.null_items('edges') + len(feed.edges) - len(nodes)

    # 웹에 있는 조회(docstring 의 매매·가장 최근 공개일 신고가)만 당근 웹으로 안내하고, 웹에 없는 조회는 더 받을 수 없다고
    # 알린다 (개발 가이드 지역 실거래 절). 구는 동 이름으로 좁히면 더 받는다
    narrow = region.level == '구'
    if buy and not (new_high and previous_days):
        site = ('동 이름으로 좁혀 다시 조회하거나 ' if narrow else '') + site_note(f'{DAANGN_WEB_URL}/')
    else:
        site = '동 이름으로 좁혀 다시 조회하세요' if narrow else '이 조건의 남은 거래는 당근 웹에도 없어 더 받을 수 없습니다'
    # 매매·전월세는 서버가 `tradeType` 으로 거르고 신고가는 매매만 와 거래 종류를 다시 보지 않는다 (2026-10-11 실측: SALE 피드 172건·BORROW 피드 293건 모두 요청한 종류)
    found = collect_pages(
        page,
        lambda item: item.realsale is not None and (
            buy or is_rent_type(item.realsale.month_rent_fee, trade_type)
        ),
        trade_type, limit,
        site=site,
        remaining='추가 거래가 남아 있습니다',
    )
    notes += found.notes
    shown: list[DaangnRealsaleFeedItemModel] = []
    no_name = no_price = 0
    if not found.unknown:
        for item in found.items:
            realsale = item.realsale
            assert realsale is not None
            if not _card_name(item):
                no_name += 1
            elif (realsale.trade_price if buy else realsale.deposit) is None:
                no_price += 1
            else:
                shown.append(item)
    if no_name or no_price:
        reasons = []
        if no_name:
            reasons.append(f'건물 이름이 없는 거래 {no_name}건')
        if no_price:
            reasons.append(f'{"매매가가" if buy else "보증금이"} 없는 거래 {no_price}건')
        # 앞 [일부] 안내(`collect_pages`)는 빼기 전 수('N건만 보여 줍니다')라 그 수에서 뺐다고 이어 말한다. total 이 null 이면 셀 수가 없어 붙이지 않는다
        counted = ' (total 에는 셉니다)' if found.total is not None else ''
        notes.append(note(
            '제외',
            f'받은 거래 {len(found.items)}건 중 {", ".join(reasons)}은 당근 웹 실거래 카드처럼 뺐습니다{counted}',
        ))
    # 요약은 덤 조회라 본 조회 뒤에 묻는다 (덤 조회가 첫 요청이 되면 첫 화면 실패를 삼키고 본 조회가 브라우저를 다시 띄운다).
    # 마지막 요청이라 요청 제한에 걸려도 받은 거래를 돌려준다 (`realsale_summary`)
    summary = realsale_summary(client, region.region_id, notes)
    # 당근이 첫 쪽의 피드 목록(`edges`)을 주지 않았으면 거래가 0건인 것이 아니라 모름이라 items·has_more·total 을 null 로 내고 알린다
    if found.unknown:
        what = '신고가' if new_high else f'{trade_type} 실거래'
        notes.append(note('실패', f'당근이 이 지역의 {what} 목록을 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    if new_high and not previous_days:
        # 웹처럼 하루치라 동처럼 좁은 지역은 자주 비고(2026-11-12 실측: 역삼동 0건), 빈 목록을 '신고가가 없다' 로 읽지 않게 알린다
        notes.append(note(
            '범위',
            # 없다고 단정하는 것은 거래를 다 받았고(더 없음) 빈 항목을 빼지 않은 경우뿐이다 (`found.total == 0`). 빈 항목을 뺐거나 더 있거나
            # 페이지 정보가 없거나 모르면 total 이 None 이라 단정하지 않는다. 그 까닭은 `[제외]`·`[일부]`·`unpaged_note` 안내가 따로 나간다
            ('가장 최근 공개일에 이 지역 신고가가 없습니다' if found.total == 0 else '당근 웹처럼 가장 최근 공개일의 신고가만 줍니다')
            + '. 이전 공개일 신고가까지 보려면 --previous-days 를 붙이세요',
        ))
    return DaangnRegionRealPriceResult(
        region=region,
        trade_type=trade_type,
        new_high_only=new_high,
        sort=REALSALE_SORT_LABEL_BY_SORT['TRADE_PRICE_DESC' if new_high else sort],
        summary=summary,
        total=None if found.unknown else found.total,
        total_approximate=False,
        limit=limit,
        has_more=None if found.unknown else found.has_more,
        items=None if found.unknown else [realsale_to_real_price(item, trade_type, new_high) for item in shown],
        notes=notes,
    )
