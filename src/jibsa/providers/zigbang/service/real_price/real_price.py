"""아파트 실거래가의 조회·변환 함수. 모델은 같은 폴더의 models 에 있다."""

from datetime import datetime

from jibsa.core.dates import (
    KST,
    read_date,
)
from jibsa.core.errors import JibsaError
from jibsa.core.listing import floor_text
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    note,
    null_items_note,
)
from jibsa.core.numbers import rescale
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.api.models.request.real_price import (
    ZigbangDanjisRoomTypesRtPricesRequestParameterModel,
    ZigbangDanjisRtPricesRequestParameterModel,
)
from jibsa.providers.zigbang.api.models.response.real_price import (
    ZigbangDanjisRtPricesResponseModel,
    ZigbangRtPriceModel,
)
from jibsa.providers.zigbang.service.common.constants import (
    APT_DANJI_URL,
    UNEXPECTED_FORMAT_TEXT,
    UPSTREAM_RETRY_HINT,
)
from jibsa.providers.zigbang.service.common.danji import (
    fetch_danji,
    pyeong_info_missing_error,
)
from jibsa.providers.zigbang.service.common.ids import (
    parse_complex_id,
)
from jibsa.providers.zigbang.service.common.text import text_or_none
from jibsa.providers.zigbang.service.real_price.constants import (
    REAL_PRICE_CATEGORY_BY_METHOD,
    REAL_PRICE_DEAL_TYPE_BY_TRADE,
    REAL_PRICE_MAX_LIMIT,
    REAL_PRICE_MAX_PAGES,
    REAL_PRICE_PAGE_SIZE,
    RT_DEAL_DATE_PATTERN,
    TRADE_BY_RT_DEAL_TYPE,
    RealPriceTradeType,
)
from jibsa.providers.zigbang.service.real_price.models import (
    ZigbangRealPrice,
    ZigbangRealPriceResult,
)


def rt_deal_date(value: str | None) -> str | None:
    """직방 계약일 '26. 9. 8' 을 2026-09-08 로 바꾼다. 두 자리 연도는 올해 이후면 1900년대로 본다.

    날짜로 읽지 못하면(꼴이 다르거나 달력에 없는 날) None 이고 원래 글자를 [참고] 로 알린다 (`read_date`).
    """
    if value is None:
        return None
    text = value.strip()
    match = RT_DEAL_DATE_PATTERN.match(text)
    if match is None:
        return read_date(text, '계약일')
    year, month, day = (int(part) for part in match.groups())
    if year < 100:
        this_year = datetime.now(KST).year
        year += 2000 if 2000 + year <= this_year + 1 else 1900
    return read_date(f'{year:04d}{month:02d}{day:02d}', '계약일', raw=text)


def rt_price_to_real_price(transaction: ZigbangRtPriceModel, *, show_trade_type: bool = False) -> ZigbangRealPrice | None:
    """실거래 한 건을 `ZigbangRealPrice` 로 바꾼다. 거래 유형을 모르면 None. `show_trade_type` 이면 거래마다 유형을 낸다."""
    trade_type = TRADE_BY_RT_DEAL_TYPE.get(transaction.deal_type or '')
    if trade_type is None:
        return None
    is_sale = trade_type == '매매'
    # 실거래 신고에는 전용면적만 있어 같은 전용면적의 평형이 여럿이면 직방이 후보를 모두 준다. 웹은 첫 후보의 ㎡ 이름과 나머지
    # 후보 수로 '107A㎡외4' 처럼 보여 준다. areaInfos 전부를 후보로 세고 평 이름이 빈 후보 자리는 모름(None)으로 남겨, 수와
    # 첫 후보를 웹(getTypeOrPrice·getType)과 맞춘다. 후보가 없으면(빈 목록) 직방이 후보를 주지 않은 것이라 pyeong_names 는 null
    names = [text_or_none(info.p) for info in transaction.area_infos]
    # 후보 목록에서 빈 항목(null)을 뺐으면 후보 수를 몰라 '외 N' 을 만들지 않는다. 받은 후보(pyeong_names)는 그대로 낸다
    dropped = transaction.null_items('area_infos')
    # 거래 방식이 빈 글자면 모름(null), 표에 없는 방식은 직방 글자 그대로
    method = text_or_none(transaction.method)
    return ZigbangRealPrice(
        trade_type=trade_type,
        show_trade_type=show_trade_type,
        dropped_candidates=dropped,
        trade_date=rt_deal_date(transaction.deal_date),
        area_m2=transaction.area_m2,
        pyeong_name=None if dropped else (
            (f'{names[0]} 외 {len(names) - 1}' if len(names) > 1 else names[0]) if names and names[0] else None
        ),
        pyeong_names=names or None,
        # 매물 목록·상세(Listing 검증기)와 당근 실거래가처럼 지하층을 '지하1' 로 맞춘다
        floor=floor_text(transaction.floor),
        price_manwon=transaction.price if is_sale else None,
        deposit_manwon=None if is_sale else transaction.price,
        rent_manwon=transaction.price_rent if trade_type == '월세' else None,
        deal_type=None if method is None else REAL_PRICE_CATEGORY_BY_METHOD.get(method, method),
        cancelled=transaction.is_cancellation,
        presale=text_or_none(transaction.offer_type),
        building_dong=text_or_none(transaction.dong_name),
        # 직방은 등기·신고가·신저가를 참일 때만 값을 준다. 신고가·신저가는 표시가 없으면 아닌 것이지만(false), 등기는
        # 표시가 없는 이유를 알 수 없어 null 로 둔다 (2023년 이전 계약이거나 아직 등기 전)
        registered=True if transaction.is_registration else None,
        new_high=bool(transaction.is_new_highest),
        new_low=bool(transaction.is_new_lowest),
        price_per_pyeong_manwon=transaction.pyn_price,
        jeonse_ratio_percent=rescale(transaction.charter_rate, '100'),
        presale_price_diff_manwon=transaction.offer_price_diff,
    )


def get_real_prices(
    client: ZigbangClient,
    complex_id: str,
    *,
    trade_type: RealPriceTradeType = '매매',
    pyeong_id: int | None = None,
    limit: int = 120,
) -> ZigbangRealPriceResult:
    """아파트 단지(또는 평형 하나)의 실거래가를 최근 계약 순으로 `limit` 건 모은다.

    직방은 전세·월세를 한데 묶어 줘서(`rent`), 한쪽만 고르면 받은 뒤에 거르고 쪽을 더 넘긴다.
    '전체' 는 직방이 매매와 전월세를 계약일 최신 순으로 합쳐 주는 순서 그대로(`all`) 낸다 (거래마다 유형을 붙인다).
    거래 유형을 모르는 거래(`rtDealType` 이 모르는 값·null·없음)는 어느 조회에서든 빼고 `[제외]` 로 알린다
    (받은 줄을 차례로 보며 낸 거래 수가 `--limit` 에 닿은 뒤의 줄은 같은 쪽 안이라도 세지 않는다. 어차피 보이지 않는다).
    `REAL_PRICE_MAX_PAGES` 쪽(최근 1200건)에서 멈추고, 그래도 모자라면 본 범위를 `notes` 로 알린다.
    갱신 계약 여부는 직방이 주지 않는다. 거래 목록·평형 후보 목록(`areaInfos`)에 빈 항목(null)이 섞여 오면 빼고 읽고 `[제외]` 로 알린다
    (후보에서 뺐으면 후보 수를 몰라 `pyeong_name` 은 null).

    Raises:
        JibsaError: 단지 ID 형식이 맞지 않거나 오피스텔 건물·없는 평형일 때 (INVALID_ARGUMENT), 없는 단지일 때 (NOT_FOUND),
            평형을 지정했는데 직방이 단지 평형 정보를 주지 않았을 때 (UPSTREAM_ERROR). 평형 정보가 비어 있는 단지에 평형을 지정했을 때
            (INVALID_ARGUMENT, 단지가 있는지 확인한 뒤).
    """
    kind, number = parse_complex_id(complex_id)
    if kind != 'apt':
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message='직방 실거래가는 아파트 단지만 있습니다',
            hint='아파트 단지 ID(apt-…)를 주세요. 오피스텔 시세는 naver real-price 나 daangn real-price --listing 으로 보세요',
        )
    deal_type = REAL_PRICE_DEAL_TYPE_BY_TRADE[trade_type]
    all_types = trade_type == '전체'
    # 고른 거래 (받은 꼴 그대로). --limit 에서 자른 뒤에 출력 꼴로 바꾼다 (아래 `transactions`)
    kept: list[ZigbangRtPriceModel] = []
    # 마지막으로 받은 쪽의 다음 쪽 여부. 직방이 주지 않으면 None(모름)이다
    has_next: bool | None = False
    # 거래 유형을 몰라 뺀 줄 수. 낸 거래 수가 --limit 에 닿은 뒤의 줄은 `[제외]` 안내에 세지 않는다 (`unknown`)
    unknown = 0
    # 받은 줄 전부 중 거래 유형을 모르는 줄이 있었는지. 모르는 줄이 어떤 거래인지 몰라 total 을 셀 수 없다
    unknown_seen = False
    # 쪽의 거래 목록에서 뺀 빈 항목(null) 수 (받은 쪽 전부의 합)
    dropped_transactions = 0
    # 실제로 받은 거래 자리 수 (빈 항목 포함)와, 직방이 다음 쪽이 있다면서 빈 쪽을 줘 멈췄는지
    received_rows = 0
    empty_after_next = False
    page = 0
    while len(kept) < limit and page < REAL_PRICE_MAX_PAGES:
        if pyeong_id is None:
            response: ZigbangDanjisRtPricesResponseModel = client.run_request_danjis_rt_prices(
                ZigbangDanjisRtPricesRequestParameterModel(
                    danji_id=number, deal_type=deal_type, offset=page, limit=REAL_PRICE_PAGE_SIZE,
                )
            )
        else:
            response = client.run_request_danjis_room_types_rt_prices(
                ZigbangDanjisRoomTypesRtPricesRequestParameterModel(
                    danji_id=number, room_type_id=pyeong_id, deal_type=deal_type, offset=page, limit=REAL_PRICE_PAGE_SIZE,
                )
            )
        if page == 0:
            # 없는 단지·평형이면 0건 대신 에러로 알린다. 실거래 API 는 없는 단지에도 빈 성공을 준다.
            # 없는 단지는 평형 정보가 비어 오고, 거래가 없는 단지도 평형 정보는 온다 (2026-10-10 실측: 없는 단지 2곳
            # 0개, 실제 단지 3곳 8~30개, 2028년 입주 예정 단지 8개). 평형을 지정해도 단지 전체 평형이 온다.
            # 평형이 아직 없는 새 단지일 수도 있어, 비었을 때만 단지 정보로 있는지 확인한다 (요청 1회, 없으면 NOT_FOUND)
            # 평형 정보가 키 없음·null(모름)이면 평형을 지정했을 때만 에러다. 확인을 건너뛰면 다른 단지의 평형 ID 를 막지 못한다
            # (`price-trend` 의 `_check_pyeong` 과 같다). 지정하지 않았으면 평형 정보는 단지가 있는지 보는 데만 써서 비었을 때처럼 확인한다
            if response.pyeongs is None and pyeong_id is not None:
                raise JibsaError(
                    code='UPSTREAM_ERROR',
                    message=f'직방이 {complex_id} 단지의 평형 정보를 주지 않아 평형을 확인할 수 없습니다',
                    hint=UPSTREAM_RETRY_HINT,
                )
            if not response.pyeongs:
                fetch_danji(client, complex_id, number)
                if pyeong_id is not None:
                    # 평형 정보가 비어 오면 준 평형이 이 단지의 것인지 알 수 없다 (실거래 API 가 경로의 단지를 보지 않으면 다른 단지 거래가 나간다)
                    raise pyeong_info_missing_error(complex_id, [pyeong_id])
            elif pyeong_id is not None and str(pyeong_id) not in response.pyeongs:
                raise JibsaError(
                    code='INVALID_ARGUMENT',
                    message=f'{complex_id} 단지에 없는 평형 ID 입니다: {pyeong_id}',
                    hint=f'jibsa zigbang complex {complex_id} 결과의 pyeongs[].pyeong_id 를 --pyeong-id 에 주세요',
                )
        page += 1
        has_next = response.has_next
        dropped_transactions += response.null_items('transactions')
        page_rows = len(response.transactions) + response.null_items('transactions')
        received_rows += page_rows
        for transaction in response.transactions:
            # 거래 유형은 `rt_price_to_real_price` 와 같은 표로 가린다
            transaction_trade = TRADE_BY_RT_DEAL_TYPE.get(transaction.deal_type or '')
            if transaction_trade is None:
                unknown_seen = True
                if len(kept) < limit:
                    unknown += 1
            elif all_types or transaction_trade == trade_type:
                kept.append(transaction)
        # 빈 항목만 온 쪽을 빈 쪽으로 보고 멈추지 않는다
        if not page_rows:
            empty_after_next = bool(has_next)
            break
        if not has_next:
            break
    notes: list[str] = []
    if deal_type == 'rent' and has_next and len(kept) < limit:
        # 몇 건 중에서 골랐는지 설명이라 [참고] 다. 더 있다는 [일부] 는 아래 안내 하나 (2026-11-10 실측: 헬리오시티 월세
        # --limit 1200 에 '최근 거래 1200건 중 월세만' [참고] 과 '직방에서 직접 확인' [일부])
        chosen = f'직방은 전세·월세를 함께 줘서 최근 거래 {received_rows}건 중 {trade_type}만 골랐습니다'
        # 빈 쪽에서 멈췄으면 더 오래된 거래를 받으려 했으나 직방이 주지 않은 것이라 아래 [참고] 가 알린다
        notes.append(note('참고', chosen if empty_after_next else f'{chosen}. 더 오래된 거래는 보지 않았습니다'))
    if all_types:
        notes.append(note(
            '참고',
            '매매와 전월세를 계약일 최신 순으로 합친 목록입니다 (거래마다 trade_type). '
            '전월세가 많은 단지는 앞쪽이 전월세뿐일 수 있으니 매매만 보려면 --trade 매매',
        ))
    # 직방이 다음 쪽 여부를 주지 않았으면 더 있는지 모른다 (None). 끝으로 읽으면 '끝까지 받았습니다' 로 일부를 전부처럼 냈다 (2026-11-28 리뷰)
    # 다음 쪽이 있다면서 빈 쪽이 왔으면 더 받을 수 없어 has_more 는 False 다 (실거래에는 next 가 없어 --limit 을 늘려도 같은 쪽에서 멈춘다)
    has_more = True if len(kept) > limit else (False if empty_after_next else has_next)
    filled = len(kept) >= limit
    # 잘려 안 보일 거래까지 바꾸면 그 계약일을 못 읽은 날짜 안내([참고], `rt_deal_date`)에 세어 건수가 출력과 어긋난다.
    # 거래 유형을 위에서 가렸으므로 None 은 나오지 않는다
    transactions = [
        real_price for transaction in kept[:limit]
        if (real_price := rt_price_to_real_price(transaction, show_trade_type=all_types)) is not None
    ]
    url = APT_DANJI_URL.format(number)
    if empty_after_next:
        notes.append(note('참고', f'직방이 다음 쪽이 있다면서 거래를 더 주지 않아 받은 데까지입니다. {UNEXPECTED_FORMAT_TEXT}'))
    # 다음 쪽 여부를 주지 않았는데 --limit 보다 많이 받아 더 있는 것은 알아도, 응답 형식이 달라진 것은 알린다 (매일 감시가 이 문구로 잡는다)
    if has_next is None and has_more:
        notes.append(note('참고', f'직방이 다음 쪽이 있는지 알려 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    if has_more is None:
        notes.append(note(
            '참고',
            f'직방이 다음 쪽이 있는지 알려 주지 않아 받은 실거래 {len(kept)}건까지입니다 (더 있는지 모름). '
            f'API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}',
        ))
    elif not has_more:
        # 빈 쪽이면 위 [참고] 하나로 충분하다
        if not empty_after_next:
            notes.append(note('참고', '직방이 주는 실거래를 끝까지 받았습니다'))
    elif filled and page < REAL_PRICE_MAX_PAGES:
        # --limit 에서 멈췄으면 늘려서 더 받을 수 있다. 직방에서 직접 보라는 안내는 쪽 상한까지 보고도 남았을 때만 맞다.
        # 당근 `_collect_pages` 와 달리 `limit < REAL_PRICE_MAX_LIMIT` 는 보지 않는다. 직방은 요청한 수만큼만 줘서 --limit 1200
        # 은 24쪽째에야 차 위 조건(page < 24)에서 이미 빠진다 (2026-11-11 리뷰·실측: 헬리오시티 apt-38487 매매 limit 10·50·100
        # 이 10·50·100건, 전월세 limit 50 이 50건)
        notes.append(note(
            '일부',
            '더 조회할 실거래가가 있습니다. '
            f'--limit 을 늘리면 (최대 {REAL_PRICE_MAX_LIMIT}건) 더 오래된 거래까지 받습니다',
        ))
    else:
        notes.append(note('일부', f'더 조회할 실거래가가 있습니다. 더 오래된 거래는 직방에서 직접 확인하세요: {url}'))
    if unknown:
        notes.append(note('제외', f'거래 유형이 없거나 jibsa 가 모르는 유형인 실거래 {unknown}건은 금액이 매매가인지 보증금인지 알 수 없어 뺐습니다 (total 은 셀 수 없어 null). {UPDATE_MAYBE_NEEDED}'))
    elif unknown_seen and has_next is False:
        # --limit 뒤에만 모르는 거래 유형이 있어 [제외] 로 세지 않았지만, 그 줄이 어느 거래인지 몰라 total 을 셀 수 없다
        notes.append(note(
            '참고',
            f'--limit 뒤에 받은 실거래 중 거래 유형이 없거나 jibsa 가 모르는 유형인 거래가 있어 total 은 셀 수 없어 null 입니다. {UPDATE_MAYBE_NEEDED}',
        ))
    if dropped_transactions:
        notes.append(null_items_note('직방 실거래', dropped_transactions, ('total',)))
    if dropped_candidates := sum(transaction.dropped_candidates for transaction in transactions):
        notes.append(null_items_note('직방 실거래 평형 후보', dropped_candidates, ('pyeong_name',)))
    return ZigbangRealPriceResult(
        complex_id=complex_id,
        trade_type=trade_type,
        pyeong_id=pyeong_id,
        total=None if has_next is not False or dropped_transactions or unknown_seen else len(kept),
        total_approximate=False,
        limit=limit,
        has_more=has_more,
        items=transactions,
        url=url,
        notes=notes,
    )
