"""단지·평형별 실거래가의 조회·변환 함수. 모델은 같은 폴더의 models 에 있다."""

from datetime import date
from math import (
    atan,
    cos,
    degrees,
    exp,
    log,
    pi,
    radians,
    tan,
)

from jibsa.core.dates import (
    holding_unread_dates,
    keep_unread_dates,
    months_ago,
    read_date,
    years_ago,
)
from jibsa.core.errors import JibsaError
from jibsa.core.geo import (
    KM_PER_LAT_DEGREE,
    box_around,
    haversine_km,
)
from jibsa.core.korean import particle
from jibsa.core.listing import floor_text
from jibsa.core.notes import (
    SAME_AREA_PYEONG_TRADES_NOTE,
    note,
    null_items_note,
)
from jibsa.core.numbers import (
    rescale,
    won_to_manwon,
)
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.api.models.request.common import (
    NaverComplexPyeongGroupsV1RequestParameterModel,
    NaverComplexVillaV1RequestParameterModel,
)
from jibsa.providers.naver.api.models.request.real_price import (
    NaverComplexPyeongRealPriceGroupV1RequestParameterModel,
    NaverComplexPyeongRealPriceListV1RequestParameterModel,
    NaverComplexPyeongRealPriceV2RequestParameterModel,
    NaverComplexVillaRealPriceAroundV1RequestParameterModel,
    NaverComplexVillaRealPricePageV1RequestParameterModel,
    NaverComplexVillaRealPricePyeongPriceV1RequestParameterModel,
)
from jibsa.providers.naver.api.models.response.common import NaverResponseModel
from jibsa.providers.naver.api.models.response.real_price import (
    NaverRealPriceListModel,
    NaverRealPriceModel,
    NaverVillaAroundModel,
    NaverVillaAroundPriceModel,
)
from jibsa.providers.naver.service.common.constants import (
    PERIOD_MONTHS_BY_NAME,
    SALE_JEONSE_CODE_BY_NAME,
    TRADE_CODE_BY_NAME,
)
from jibsa.providers.naver.service.common.paging import unknown_more_note
from jibsa.providers.naver.service.common.price import (
    kst_today,
)
from jibsa.providers.naver.service.common.pyeong import (
    check_pyeong_numbers,
    group_pyeong_numbers,
)
from jibsa.providers.naver.service.common.response import (
    result_or_empty,
    result_or_none,
    unwrap,
)
from jibsa.providers.naver.service.real_price.constants import (
    AROUND_TRADES_LIMIT,
    AROUND_WEB_DEGREES_PER_PX,
    AROUND_WEB_MAP_HEIGHT_PX,
    AROUND_WEB_MAP_WIDTH_PX,
    AROUND_ZOOM,
    DEFAULT_REAL_PRICE_LIMIT,
    MAX_REAL_PRICE_LIMIT,
    MAX_VILLA_PERIOD_PAGES,
    NEARBY_TRADES_LIMIT_NOTE,
    PRICE_PER_PYEONG_YEARS,
    PYEONG_GROUP_TRADES_NOTE,
    REAL_PRICE_PAGE_SIZE,
)
from jibsa.providers.naver.service.real_price.models import (
    NaverNearbyTrade,
    NaverNearbyTransactions,
    NaverRealPrice,
    NaverRealPricePerPyeong,
    NaverRealPricePyeongGroup,
    NaverRealPriceResult,
)

from typing import TypeVar


T = TypeVar('T')


def _trade_list(items: list[T] | None) -> list[T]:
    """본 실거래 목록을 꺼낸다. null 이면 목록을 받지 못한 것이라 빈 쪽(0건, 끝)으로 읽지 않고 에러로 낸다."""
    # 리뷰 오탐 (2026-12-10): 거래가 없으면 네이버는 list 를 null 이 아니라 [] 로 준다 (171999 평형 1 월세 실측: items [], total 0).
    # 그래서 null 은 0건이 아니라 받지 못한 것이다
    if items is None:
        # 리뷰 오탐 (2026-12-10): 이 hint 는 공용 에러 hint(`service/common/response.py` `unwrap`)와 같은 문구다 (`_find_pyeong_group` 도).
        # UPDATE_MAYBE_NEEDED 는 성공 결과의 notes 에 붙여 매일 API 감시가 잡게 하는 문구라 에러 hint 와 쓰임이 다르다 (감시는 에러를 종료 코드로 잡는다)
        raise JibsaError(
            code='UPSTREAM_ERROR',
            message='네이버가 실거래 목록을 주지 않았습니다',
            hint='잠시 뒤 다시 시도하세요. 비공식 API 라 스펙이 바뀌었을 수 있습니다',
        )
    return items


def _renewal_by_right(is_renew_request_right: bool | None) -> bool | None:
    """빌라 실거래의 갱신 여부. 갱신 계약 여부 대신 계약갱신요구권 사용 여부만 준다. 썼으면 갱신이지만,
    안 썼어도 합의 갱신일 수 있어 그때는 모름(None)이다."""
    return True if is_renew_request_right else None


def _real_price(item: NaverRealPriceModel, trade_type: str) -> NaverRealPrice:
    return NaverRealPrice(
        trade_type=trade_type,
        trade_date=read_date(item.trade_date, '계약일'),
        floor=floor_text(item.floor),
        price_manwon=won_to_manwon(item.deal_price),
        deposit_manwon=won_to_manwon(item.deposit),
        rent_manwon=won_to_manwon(item.monthly_rent),
        deal_type=item.trade_category or None,
        cancelled=item.is_delete,
        renewal=item.is_renew,
        prev_deposit_manwon=won_to_manwon(item.already_deposit),
        prev_rent_manwon=won_to_manwon(item.already_monthly_rent),
    )


def get_real_prices(
    client: NaverClient,
    complex_number: int,
    pyeong_number: int,
    *,
    trade_type: str = '매매',
    limit: int = DEFAULT_REAL_PRICE_LIMIT,
    period: str | None = None,
    group: bool = False,
    around_km: float | None = None,
    today: date | None = None,
) -> NaverRealPriceResult:
    """평형별 실거래가를 100건 쪽 하나(웹 전체 보기 첫 쪽과 같은 요청)로 받아 앞 `limit` 건을 만원으로 환산한다.

    빌라 단지는 아파트 단지 실거래가가 비어 오므로, 첫 페이지가 비면 평형 번호를 확인하면서 단지 종류를 정하고
    (1~2회 추가) 빌라 단지면 빌라 단지 실거래가로 다시 묻는다. 아파트 단지면 거래가 없는 평형으로 보고 0건이다.
    빌라 단지면 웹 빌라 실거래 탭의 두 칸도 붙인다: 최근 5년 평당 실거래가 `price_per_pyeong_trades`(매매·전세만, 1회 추가)와
    단지 둘레 주변 실거래 `nearby_trades`(단지 좌표 1회 + 주변 실거래 1회 추가).

    Args:
        period: `PERIOD_MONTHS_BY_NAME` 의 이름. 주면 `limit` 대신 그 기간 안 거래를 모두 받는다
            (아파트 단지는 1회 호출). `group` 과 함께 줄 수 없다.
        group: 주면 그 평형이 든 평형 묶음(`complex/pyeongGroups`, 1회 호출)의 모든 평형 거래를 `limit` 건까지 받는다.
            웹 평형 묶음 화면과 같은 요청이다. 묶음이 없는 단지(빌라 단지 등)는 다른 API 로 대신 찾지 않고 에러로 낸다.
        around_km: 빌라 단지의 주변 실거래 범위 (km, 단지 좌표를 가운데로 한 정사각형 한 변의 절반). 빼면 네이버 웹 작은 지도 크기.
            아파트 단지에 주면 단지 종류를 정한 직후 INVALID_ARGUMENT 로 막는다 (그 뒤 요청은 보내지 않는다). `group` 과 함께 줄 수 없다.
        today: 기간의 기준일. Defaults to 오늘(한국 시간).

    Raises:
        ValueError: `group` 과 `period`, `group` 과 `around_km` 을 함께 줬을 때 (CLI 가 먼저 막는다).
        JibsaError: 거래가 0건인데 평형 번호가 그 단지에 없으면 NOT_FOUND. `group` 이면 단지에 평형 묶음이 없을 때와
            묶음에 그 평형 번호가 없을 때 NOT_FOUND (평형 번호를 주지 않은 묶음이 있어 못 찾았으면 UPSTREAM_ERROR).
            아파트 단지에 `around_km` 을 줬으면 INVALID_ARGUMENT. 실거래 목록이 null 이면 UPSTREAM_ERROR.
    """
    if group and period is not None:
        raise ValueError('group 과 period 는 함께 쓸 수 없습니다')
    if group and around_km is not None:
        raise ValueError('group 과 around_km 은 함께 쓸 수 없습니다')
    today = today or kst_today()
    if period is not None:
        result, villa = _get_real_prices_in_period(
            client, complex_number, pyeong_number, trade_type=trade_type, period=period, around_km=around_km, today=today,
        )
    else:
        result, villa = _get_real_prices_by_page(
            client, complex_number, pyeong_number, trade_type=trade_type, limit=limit, group=group, around_km=around_km,
        )
    if villa:
        # 두 조회(평당 실거래가, 주변 실거래)는 `--period`·`--limit` 과 상관없다 (웹 칸도 실거래 목록과 따로 부른다)
        # 빌라 단지 평당 실거래가를 받는 거래 유형. 웹은 매매·전세일 때만 이 칸을 그리고 월세면 칸이 없다 (청크 b042d8aace_1okty1145x932, 2026-11-18)
        if result.trade_type in SALE_JEONSE_CODE_BY_NAME:
            # 시작일은 오늘의 5년 전이다 (웹과 같다). 조회가 실패하면 모름(None)이고 `[실패]` 안내를 붙인다. 거래가 없으면 `[]` 이고, 성공인데 `result` 가 null 이어도 거래 없음(`[]`)이다
            rows = result_or_empty(
                lambda: client.run_request_complex_villa_real_price_pyeong_price_v1(
                    NaverComplexVillaRealPricePyeongPriceV1RequestParameterModel(
                        complex_number=result.complex_id,
                        pyeong_type_number=result.pyeong_id,
                        trade_type=SALE_JEONSE_CODE_BY_NAME[result.trade_type],
                        start_date=years_ago(today, PRICE_PER_PYEONG_YEARS),
                    )
                ),
                list,
                notes=result.notes,
                what='평당 실거래가',
                unknown='모름(null)으로 낸 칸: price_per_pyeong_trades',
            )
            result.price_per_pyeong_trades = None if rows is None else [
                NaverRealPricePerPyeong(trade_date=read_date(row.trade_date, '평당가 실거래 계약일'), price_per_pyeong_manwon=won_to_manwon(row.pyeong_price))
                for row in rows
            ]
            result._price_per_pyeong_scoped = True
        # 단지 둘레 주변 실거래 (단지 좌표 1회 + 주변 실거래 1회). 단지 좌표를 모르거나 조회가 실패하면 모름(None)이다
        complex_ = result_or_none(
            lambda: client.run_request_complex_villa_v1(
                NaverComplexVillaV1RequestParameterModel(complex_number=result.complex_id)
            ),
            notes=result.notes,
            what='단지 좌표',
            unknown='모름(null)으로 낸 칸: nearby_trades',
        )
        # 리뷰 오탐 (2026-12-10): 좌표가 null·0,0 이면 `OptionalCoordinates` 가 모름(None)으로 읽어 nearby_trades 가 [실패] 없이 null 이다.
        # 서버가 보내는 모름 값(세종 리 117곳의 0,0)이라 고장 안내를 붙이지 않고, 모름 → null 이 출력 규약이다
        center = None if complex_ is None else complex_.coordinates
        result.nearby_trades = None
        if center is not None:
            lat, lng = center.y_coordinate, center.x_coordinate
            # 범위는 단지 좌표를 가운데로 `around_km` 을 주면 그 반경을 감싼 사각형(`box_around`), 아니면 웹 작은 지도 크기다
            if around_km is not None:
                south, north, west, east = box_around(lat, lng, around_km)
            else:
                # 웹 주변 실거래 칸이 단지 좌표를 가운데로 잡는 작은 지도의 범위를 (남, 북, 서, 동) 도로 구한다. 경도 폭은 위도와
                # 상관없이 같고, 위도 폭은 메르카토르 투영이라 위도마다 다르다
                half_lng = AROUND_WEB_MAP_WIDTH_PX / 2 * AROUND_WEB_DEGREES_PER_PX
                half_y = AROUND_WEB_MAP_HEIGHT_PX / 2 * radians(AROUND_WEB_DEGREES_PER_PX)
                y = log(tan(pi / 4 + radians(lat) / 2))
                south = degrees(2 * atan(exp(y - half_y)) - pi / 2)
                north = degrees(2 * atan(exp(y + half_y)) - pi / 2)
                west, east = lng - half_lng, lng + half_lng
            around = result_or_empty(
                lambda: client.run_request_complex_villa_real_price_around_v1(
                    NaverComplexVillaRealPriceAroundV1RequestParameterModel(
                        complex_number=result.complex_id,
                        pyeong_type_number=result.pyeong_id,
                        trade_type=TRADE_CODE_BY_NAME[result.trade_type],
                        top=north,
                        bottom=south,
                        left=west,
                        right=east,
                        zoom=AROUND_ZOOM,
                    )
                ),
                NaverVillaAroundModel,
                notes=result.notes,
                what='주변 실거래',
                unknown='모름(null)으로 낸 칸: nearby_trades',
            )
            if around is not None:
                trades: list[NaverNearbyTrade] = []
                # 빈 항목(null)이라 빼고 읽은 수. 서버는 그 자리도 거래로 세어 10건까지 주므로 상한에 닿았는지 볼 때 더한다
                dropped = around.null_items('bundles')
                for bundle in around.bundles or []:
                    dropped += bundle.null_items('trades')
                    point = None if bundle.complex_info is None else bundle.complex_info.coordinates
                    distance_m = (
                        None if point is None
                        else round(haversine_km(lat, lng, point.y_coordinate, point.x_coordinate) * 1000)
                    )
                    for trade in bundle.trades or []:
                        price = trade.price or NaverVillaAroundPriceModel()
                        floor = (trade.floor or '').strip()
                        completion = (trade.completion_year_month or '').strip()
                        trades.append(NaverNearbyTrade(
                            trade_type=result.trade_type,
                            trade_date=read_date(trade.contract_date, '주변 실거래 계약일'),
                            area_m2=trade.exclusive_area,
                            # 준공 연월일(`20100628`)의 연도. 앞 네 자리가 숫자가 아니거나 0000 이면 모름(None)이다
                            completed_year=(
                                (int(completion[:4]) or None)
                                if len(completion) >= 4 and completion[:4].isascii() and completion[:4].isdigit() else None
                            ),
                            floor=None if floor in ('', '-') else floor_text(floor),
                            price_manwon=won_to_manwon(price.deal_price),
                            deposit_manwon=won_to_manwon(price.deposit),
                            rent_manwon=won_to_manwon(price.monthly_rent),
                            renewal_right=_renewal_by_right(trade.is_renew_request_right),
                            distance_m=distance_m,
                            # 네이버가 건물 번호를 주지 않아 단지 좌표와 같은 점인지로 가린다. 좌표의 소수 자릿수가 달라도(6~7자리) 같게 보도록
                            # 반올림한 거리가 0(0.5m 안)이면 같은 건물이다
                            same_complex=None if distance_m is None else distance_m == 0,
                        ))
                # 건물마다 묶어 오는 거래를 한 목록으로 폈다. 웹 표(`ComplexVillaTransactionPriceForAround`)와 같은 순서(계약일 →
                # 준공연도 → 전용면적이 큰 순)로 세우고 값이 없는 칸은 가장 뒤로 보낸다
                trades.sort(key=lambda trade: (trade.trade_date or '', trade.completed_year or 0, trade.area_m2 or 0), reverse=True)
                if len(trades) + dropped >= AROUND_TRADES_LIMIT:
                    result.notes.append(NEARBY_TRADES_LIMIT_NOTE)
                if dropped:
                    result.notes.append(null_items_note('네이버 주변 실거래', dropped))
                # 범위의 길이는 미터로 반올림한 뒤 km 로 바꾼다 (`rescale` 은 더 반올림하지 않는다)
                height_m = round((north - south) * KM_PER_LAT_DEGREE * 1000)
                width_m = round((east - west) * KM_PER_LAT_DEGREE * cos(radians(lat)) * 1000)
                result.nearby_trades = NaverNearbyTransactions(
                    height_km=rescale(height_m, '0.001') or 0.0, width_km=rescale(width_m, '0.001') or 0.0, trades=trades,
                )
        result._nearby_scoped = True
    return result


def _require_villa_for_around_km(around_km: float | None, villa: bool) -> None:
    """`--radius` 는 빌라 단지의 주변 실거래 범위라 아파트 단지에 주면 막는다.

    단지 종류는 실거래 응답을 받고서야 알 수 있어 그 직후에 부른다 (옵션을 빼고 다시 부르면 성공한다).
    """
    if around_km is not None and not villa:
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message='--radius 는 빌라 단지의 주변 실거래 범위입니다',
            hint='옵션을 빼고 다시 부르세요',
        )


def _get_real_prices_by_page(
    client: NaverClient,
    complex_number: int,
    pyeong_number: int,
    *,
    trade_type: str,
    limit: int,
    group: bool,
    around_km: float | None,
) -> tuple[NaverRealPriceResult, bool]:
    """실거래를 앞 `limit` 건까지 받는다 (`get_real_prices` 의 `period` 를 주지 않은 갈래).

    `REAL_PRICE_PAGE_SIZE` 건 쪽 하나(웹 전체 보기 첫 쪽과 같은 요청)를 받고, 받은 것이 `limit` 을 넘으면 앞 `limit` 건만 남긴다.

    Returns:
        tuple[NaverRealPriceResult, bool]: 결과, 빌라 단지인지.
    """
    # 묶음 조회는 이 목록 요청 앞에서 한다 (없는 묶음이면 요청 없이 멈춘다)
    pyeong_group, group_numbers = _find_pyeong_group(client, complex_number, pyeong_number) if group else (None, [])

    def fetch_page() -> NaverResponseModel[NaverRealPriceListModel]:
        if pyeong_group is not None:
            return client.run_request_complex_pyeong_real_price_group_v1(
                NaverComplexPyeongRealPriceGroupV1RequestParameterModel(
                    complex_number=complex_number,
                    pyeong_type_numbers=group_numbers,
                    trade_type=TRADE_CODE_BY_NAME[trade_type],
                    page=0,
                    size=REAL_PRICE_PAGE_SIZE,
                )
            )
        return client.run_request_complex_pyeong_real_price_v2(
            NaverComplexPyeongRealPriceV2RequestParameterModel(
                complex_number=complex_number,
                pyeong_type_number=pyeong_number,
                trade_type=TRADE_CODE_BY_NAME[trade_type],
                page=0,
                size=REAL_PRICE_PAGE_SIZE,
            )
        )

    # 거래와 그 거래의 못 읽은 계약일. `limit` 으로 자른 뒤 남은 거래의 것만 `[참고]` 로 알린다
    rows: list[tuple[NaverRealPrice, list[tuple[str, str]]]] = []
    # 더 오래된 거래가 있는지. 받은 쪽의 hasNextPage 를 따르고 (null 이면 모름이라 `[참고]` 로 알린다), 빈 쪽이면 없다
    has_more: bool | None = False
    result = unwrap(fetch_page(), '실거래가')
    items = _trade_list(result.items)
    # 빈 항목(null)이라 빼고 읽은 수. 서버는 그 자리도 거래로 센 쪽이라 쪽이 비었는지 볼 때 더한다
    dropped = result.null_items('items')
    empty = not items and not dropped
    # 아파트 목록이 비어 오면 평형 번호를 확인하면서 단지 종류를 정한다. 묶음으로 받을 때는 그 평형이 든 묶음을 이미
    # 찾았으니 빌라 단지가 아니다 (빌라 단지는 묶음을 찾는 데서 에러). 목록이 비지 않았으면 아파트 단지다
    villa = (
        empty and pyeong_group is None
        and check_pyeong_numbers(client, complex_number, [pyeong_number], pyeong_required=True)
    )
    # 아파트 단지에는 주변 실거래 범위가 없어 막는다 (거래 없는 아파트 평형도 단지 종류는 정해졌다)
    _require_villa_for_around_km(around_km, villa)
    if villa:
        rows, has_more, dropped = _villa_real_prices(
            client, complex_number, pyeong_number, trade_type=trade_type, size=REAL_PRICE_PAGE_SIZE, max_pages=1,
        )
    elif not empty:
        # 리뷰 오탐 (2026-11-28): 빈 쪽(`empty`)이면 hasNextPage 와 상관없이 끝(`has_more` False)으로 본다. 빈 쪽은 네이버가 거래가 없다고
        # 답한 것이고 마지막 쪽 뒤도 빈 목록으로 온다 (`_villa_real_prices` 주석). 빈 항목(null)만 온 쪽은 `empty` 가 아니다
        for item in items:
            with holding_unread_dates() as dates:
                rows.append((_real_price(item, trade_type), dates))
        has_more = result.has_next_page
    # 서버가 더 없다고 했는지는 자르기 전 값으로 본다 (자른 뒤 has_more 는 True 라 total 판정에 쓰지 않는다)
    received = len(rows)
    complete = has_more is False and not dropped
    if received > limit:
        # 받은 쪽이 `limit` 을 넘었다. 자른 것이 있으니 더 있다
        rows = rows[:limit]
        has_more = True
    transactions = [row for row, _ in rows]
    keep_unread_dates(held for _, dates in rows for held in dates)
    # 네이버는 같은 거래를 면적이 다른 평형 여러 곳에 함께 주기도 하고 거래마다 면적은 주지 않아 가려낼 수 없다
    # (2026-10-24 실측: 단지 65 전세 평형 1·2 응답에 2026-09-11 3층 19억 등 3건이 같이 있었다. 요청의 pyeongTypeNumber 는
    # 1·2 로 달랐다. 당근 실거래로는 84.81㎡ 거래). docs/naver.md 가 당근 area_m2 로 확인하라고 안내하고, 전용면적이 같은
    # 평형끼리는 거의 모두 겹쳐 결과에도 SAME_AREA_PYEONG_TRADES_NOTE 를 붙인다
    notes: list[str] = []
    if transactions and pyeong_group is not None:
        notes.append(PYEONG_GROUP_TRADES_NOTE)
    elif transactions and not villa:
        notes.append(SAME_AREA_PYEONG_TRADES_NOTE)
    if has_more:
        notes.append(_more_limit_note(limit, len(transactions), group))
    elif has_more is None:
        notes.append(unknown_more_note(f'실거래 {len(transactions)}건'))
    if dropped:
        notes.append(null_items_note('네이버 실거래', dropped, ('total',)))
    real_prices = NaverRealPriceResult(
        complex_id=complex_number,
        pyeong_id=pyeong_number,
        trade_type=trade_type,
        pyeong_group=pyeong_group,
        # 마지막까지 받았고(더 없음) 빈 항목을 빼지 않았을 때만 거래 수가 전체 수다 (자르기 전 받은 수)
        total=received if complete else None,
        total_approximate=False,
        limit=limit,
        has_more=has_more,
        items=transactions,
        notes=notes,
    )
    return real_prices, villa


def _more_limit_note(limit: int, count: int, group: bool) -> str:
    """`--limit` 만큼 받은 뒤에도 더 오래된 거래가 있을 때의 `[일부]` 안내. 이미 최대값이면 늘리라고 하지 않는다."""
    found = f'거래 {count}건을 받았고 더 오래된 거래가 있습니다'
    if limit < MAX_REAL_PRICE_LIMIT:
        return note('일부', f'{found}. 더 보려면 --limit 을 늘리세요 (최대 {MAX_REAL_PRICE_LIMIT})')
    if group:
        return note('일부', f'{found}. --limit 의 최대값은 {MAX_REAL_PRICE_LIMIT}입니다')
    return note(
        '일부',
        f'{found}. --limit 의 최대값은 {MAX_REAL_PRICE_LIMIT}입니다. 더 오래된 거래는 --limit 대신 --period 로 기간을 정해 보세요',
    )


def _find_pyeong_group(
    client: NaverClient,
    complex_number: int,
    pyeong_number: int,
) -> tuple[NaverRealPricePyeongGroup, list[int]]:
    """평형이 든 평형 묶음을 찾는다 (1회 호출). 조회가 실패하면 삼키지 않고 `unwrap` 이 에러로 올린다.

    웹은 단지형 빌라에서 묶음을 부르지 않는다. 묶음이 없는 단지(빌라 단지 등)는 다른 API 로 대신 찾지 않고 묶음 없이 부르라고 알린다.
    없는 단지 번호와 빌라 단지가 모두 `isSuccess: true, result: []` 로 와서(없는 단지 99999999·빌라 단지 673573·572549, 2026-11-18 실측)
    응답으로 둘을 가를 수 없다. `result: null` 도 같게 본다.

    Returns:
        tuple[NaverRealPricePyeongGroup, list[int]]: 출력용 묶음 정보, 요청에 보낼 평형 번호 (웹과 같게 대표 번호가 먼저, 나머지는 번호순).

    Raises:
        JibsaError: 단지에 평형 묶음이 없거나 묶음에 그 평형 번호가 없으면 NOT_FOUND. 평형 번호를 주지 않은 묶음(빈 항목 포함)이
            있는데 그 평형 번호를 못 찾았으면 그 묶음에 있을 수 있어 UPSTREAM_ERROR. 조회가 실패하면(`isSuccess` false) UPSTREAM_ERROR.
    """
    response = client.run_request_complex_pyeong_groups_v1(NaverComplexPyeongGroupsV1RequestParameterModel(complex_number=complex_number))
    # 성공인데 result 가 null 이어도 `[]` 와 같다 (`unwrap` 은 이것을 다른 NOT_FOUND 로 낸다). 실패 응답은 그대로 `unwrap` 이 에러로 올린다
    groups = [] if response.is_success and response.result is None else unwrap(response, '평형 묶음')
    # 빈 항목(null)이라 빼고 읽은 묶음 수. 그 묶음에 평형이 들었는지 알 수 없다
    dropped = response.null_items('result')
    if not groups and not dropped:
        raise JibsaError(
            code='NOT_FOUND',
            message=f'단지 {complex_number} 의 평형 묶음을 찾지 못했습니다 (없는 단지 번호이거나 단지형 빌라처럼 평형 묶음이 없는 단지)',
            # 번호 끝자리마다 '로/으로' 가 갈려 조사 없이 쓴다 (convention-2)
            hint=f'단지가 있는지 확인하고(jibsa naver complex {complex_number}), 있으면 --group 없이 평형 하나의 실거래를 조회하세요',
        )
    # 네이버가 평형 번호를 주지 않은 묶음(`pyeongTypes` null·빈 목록 등)은 번호를 짝지을 수 없어 건너뛴다. 그 묶음에 평형이 있을 수 있어
    # 못 찾으면 없다고 단정하지 않는다
    numbers_by_group = [(item, group_pyeong_numbers(item)) for item in groups]
    known = [(item, numbers) for item, numbers in numbers_by_group if numbers is not None]
    found = next(((item, numbers) for item, numbers in known if pyeong_number in numbers), None)
    unknown = len(groups) - len(known) + dropped
    if found is None and unknown:
        raise JibsaError(
            code='UPSTREAM_ERROR',
            message=f'네이버가 단지 {complex_number} 의 평형 묶음 {unknown}개의 평형 번호를 주지 않아 평형 {pyeong_number} 의 묶음을 알 수 없습니다',
            hint='--group 없이 평형 하나의 실거래를 조회하세요. 비공식 API 라 스펙이 바뀌었을 수 있습니다',
        )
    if found is None:
        available = '; '.join(f"{item.representative_pyeong_name or '이름 없음'}: {', '.join(map(str, numbers))}" for item, numbers in known)
        raise JibsaError(
            code='NOT_FOUND',
            message=f'단지 {complex_number} 의 평형 묶음에 없는 평형 번호입니다: {pyeong_number}',
            hint=f'묶음별 평형 번호: {available}. 위 묶음의 평형 번호 중 하나로 다시 부르세요',
        )
    group, numbers = found
    request_numbers = sorted(numbers, key=lambda number: (number != group.representative_pyeong_number, number))
    return NaverRealPricePyeongGroup(name=group.representative_pyeong_name, pyeong_ids=numbers), request_numbers


def _villa_real_prices(
    client: NaverClient,
    complex_number: int,
    pyeong_number: int,
    *,
    trade_type: str,
    size: int,
    max_pages: int,
    since: str | None = None,
) -> tuple[list[tuple[NaverRealPrice, list[tuple[str, str]]]], bool | None, int]:
    """빌라 단지 실거래를 최근 순으로 `max_pages` 쪽까지 받는다. `since` 를 주면 그보다 오래된 거래가 나온 쪽에서 멈춘다.

    `check_pyeong_numbers` 로 빌라 단지임을 정한 뒤에만 부른다. 빌라 단지에 그 거래가 없으면 서버는 실패가 아니라
    빈 목록을 주므로(서진빌라 724112 월세: isSuccess true·0건, 2026-10-10) 실패 응답은 0건으로 보지 않고 에러로 낸다.

    Returns:
        tuple[list[tuple[NaverRealPrice, list[tuple[str, str]]]], bool | None, int]: 거래와 그 거래의 못 읽은 날짜
            (`holding_unread_dates` 가 맡아 둔 것. 부르는 쪽이 남길 거래의 것만 `keep_unread_dates` 로 넣는다), 쪽 수 상한에
            걸려 멈췄는지 (더 있을 수 있음. None 은 마지막 쪽이 다음 쪽이 있는지 주지 않아 모름), 빈 항목(null)이라 빼고 읽은 수.
    """
    transactions: list[tuple[NaverRealPrice, list[tuple[str, str]]]] = []
    dropped = 0
    # 마지막으로 받은 쪽의 hasNextPage. 쪽을 받지 않았으면(max_pages 0) 더 있을 수 있는 것으로 둔다
    last_has_next: bool | None = True
    for page in range(max_pages):
        result = unwrap(
            client.run_request_complex_villa_real_price_page_v1(
                NaverComplexVillaRealPricePageV1RequestParameterModel(
                    complex_number=complex_number,
                    pyeong_type_number=pyeong_number,
                    trade_type=TRADE_CODE_BY_NAME[trade_type],
                    page=page,
                    size=size,
                )
            ),
            '실거래가',
        )
        page_dropped = result.null_items('items')
        dropped += page_dropped
        items = _trade_list(result.items)
        recent: list[tuple[NaverRealPrice, list[tuple[str, str]]]] = []
        for item in items:
            with holding_unread_dates() as dates:
                recent.append((NaverRealPrice(
                    trade_type=trade_type,
                    trade_date=read_date(item.trade_date, '계약일'),
                    floor=floor_text(item.floor),
                    price_manwon=won_to_manwon(item.deal_price),
                    deposit_manwon=won_to_manwon(item.deposit),
                    rent_manwon=won_to_manwon(item.monthly_rent),
                    deal_type=item.trade_category or None,
                    cancelled=item.is_canceled,
                    renewal_right=_renewal_by_right(item.is_renew_request_right),
                    # 종전 보증금·월세: 빌라 실거래 행에도 alreadyDeposit·alreadyMonthlyDeposit(아파트의 alreadyMonthlyRent 와 키 이름이
                    # 다르다)가 오고, 웹 빌라 실거래 표는 isRenewRequestRight 행에 '기존 …' 으로 보여 준다 (2026-11-18 번들 청크
                    # 1un70f33iojlw). drop_not_applicable 이 아파트와 같은 규칙(갱신 전세·월세만, 전세는 종전 월세 삭제)으로 키를 지운다
                    prev_deposit_manwon=won_to_manwon(item.already_deposit),
                    prev_rent_manwon=won_to_manwon(item.already_monthly_deposit),
                ), dates))
        # 계약일을 모르는 거래(None)는 서버가 준 거래라 남기되, 기간 안인지 알 수 없으므로 멈춤 판정(`len(kept) < len(recent)`)
        # 에는 세지 않는다 (모르는 날짜 하나 때문에 다음 쪽의 기간 안 거래를 놓치지 않게). 그래서 멈춤은 날짜가 있고 `since`
        # 보다 오래된 거래가 있을 때만 일어난다. 날짜 판정으로는 멈추지 않는다 (네이버가 다음 쪽이 없다고 하거나 빈 쪽을 주면
        # 거기서 끝나고, 아니면 쪽 수 상한에서 멈춘다)
        kept = recent if since is None else [row for row in recent if row[0].trade_date is None or row[0].trade_date >= since]
        transactions.extend(kept)
        # 마지막 쪽을 넘겨도 result=null 이 아니라 빈 목록이 와서(hasNextPage false) unwrap 이 에러를 내지
        # 않는다 (2026-10-09 확인). 빈 항목(null)만 온 쪽은 비지 않은 쪽이다 (서버가 그 자리를 거래로 센다)
        if len(kept) < len(recent) or (not items and not page_dropped) or result.has_next_page is False:
            return transactions, False, dropped
        last_has_next = result.has_next_page
    return transactions, last_has_next, dropped


def _get_real_prices_in_period(
    client: NaverClient,
    complex_number: int,
    pyeong_number: int,
    *,
    trade_type: str,
    period: str,
    around_km: float | None,
    today: date,
) -> tuple[NaverRealPriceResult, bool]:
    """기간 안 실거래 전부. 아파트 단지는 기간 목록 1회, 비어 오면 평형 번호를 확인하면서 단지 종류를 정하고
    빌라 단지면 빌라 단지 페이지를 기간 시작일까지 넘긴다.

    기간 목록은 빌라 단지에 거래가 있어도 빈 목록을 준다 (서진빌라 전세 4건, 2026-10-10 확인).

    Returns:
        tuple[NaverRealPriceResult, bool]: 결과, 빌라 단지인지.
    """
    since = months_ago(today, PERIOD_MONTHS_BY_NAME[period])
    response = client.run_request_complex_pyeong_real_price_list_v1(
        NaverComplexPyeongRealPriceListV1RequestParameterModel(
            complex_number=complex_number,
            pyeong_type_number=pyeong_number,
            trade_type=TRADE_CODE_BY_NAME[trade_type],
            start_date=since,
            end_date=today.isoformat(),
        )
    )
    items = unwrap(response, '실거래가')
    # 빈 항목(null)이라 빼고 읽은 수. 서버는 그 자리도 거래로 센 목록이라 목록이 비었는지 볼 때 더한다
    dropped = response.null_items('result')
    transactions = [_real_price(item, trade_type) for item in items]
    notes: list[str] = [SAME_AREA_PYEONG_TRADES_NOTE] if transactions else []
    # 기간 목록(아파트)은 한 번에 다 받는다. 빌라 단지만 쪽 수 상한에 걸려 멈출 수 있다 (null 이면 모름이라 `[참고]` 로 알린다)
    truncated: bool | None = False
    # 목록이 비어 오면 평형 번호를 확인하면서 단지 종류를 정한다. 비지 않았으면 아파트 단지다
    villa = not transactions and not dropped and check_pyeong_numbers(
        client, complex_number, [pyeong_number], pyeong_required=True,
    )
    # 아파트 단지에는 주변 실거래 범위가 없어 빌라 실거래를 받기 전에 막는다
    _require_villa_for_around_km(around_km, villa)
    if villa:
        rows, truncated, dropped = _villa_real_prices(
            client, complex_number, pyeong_number,
            trade_type=trade_type, size=REAL_PRICE_PAGE_SIZE, max_pages=MAX_VILLA_PERIOD_PAGES, since=since,
        )
        transactions = [row for row, _ in rows]
        keep_unread_dates(held for _, dates in rows for held in dates)
        if truncated is True:
            cut = f'빌라 단지 실거래를 {MAX_VILLA_PERIOD_PAGES * REAL_PRICE_PAGE_SIZE}건까지만 받았습니다. '
            if PERIOD_MONTHS_BY_NAME[period] == min(PERIOD_MONTHS_BY_NAME.values()):
                # 가장 짧은 기간이라 기간을 줄이라고 할 수 없다
                topic = particle(period, '은/는')
                notes.append(note(
                    '일부',
                    f'{cut}기간 안 거래가 더 있을 수 있습니다 (--period {period}{topic} 가장 짧은 기간이라 더 줄일 수 없습니다)',
                ))
            else:
                notes.append(note('일부', f'{cut}기간 안 거래가 더 있을 수 있으니 --period 를 줄여 보세요'))
        elif truncated is None:
            notes.append(unknown_more_note(f'실거래 {len(transactions)}건'))
    if dropped:
        notes.append(null_items_note('네이버 실거래', dropped, ('total',)))
    real_prices = NaverRealPriceResult(
        complex_id=complex_number,
        pyeong_id=pyeong_number,
        trade_type=trade_type,
        period=period,
        start_date=since,
        total=None if truncated is not False or dropped else len(transactions),
        total_approximate=False,
        limit=None,
        has_more=truncated,
        items=transactions,
        notes=notes,
    )
    return real_prices, villa
