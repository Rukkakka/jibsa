"""당근 단지 공용: 비교 칸·평형 묶음·지역 단지 카드·안내 문구."""

from collections.abc import (
    Callable,
    Sequence,
)

from jibsa.core.dates import read_date
from jibsa.core.errors import JibsaError
from jibsa.core.notes import note, null_items_note
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.api.models.request.compare.common import (
    DaangnComplexCompareRequestPayloadModel,
)
from jibsa.providers.daangn.api.models.response.common import (
    DaangnRegionComplexNodeModel,
)
from jibsa.providers.daangn.api.models.response.compare.common import (
    DaangnCompareAreaGroupModel,
    DaangnCompareComplexModel,
)
from jibsa.providers.daangn.service.common.constants import (
    APARTMENT_COMPLEX_TYPES,
    COMPLEX_TYPE_LABELS,
    COMPLEX_URL,
    REPRESENTATIVE_PRICE_FIELDS,
)
from jibsa.providers.daangn.service.common.models import (
    DaangnRecentTrade,
    DaangnRegionComplex,
    DaangnRepresentativePrice,
)
from jibsa.providers.daangn.service.common.response import (
    T,
    code_label,
    unwrap_graphql,
)

from typing import Any


def truncation_notes(
    received: int,
    limit: int,
    *,
    subject: str = '매물',
    unit: str = '건',
    max_limit: int | None = None,
) -> list[str]:
    """받은 유효 결과를 출력 한도로 자를 때 실제 개수와 다음에 할 일을 알린다.

    `max_limit` 를 주면 `--limit` 이 최대값보다 작을 때 늘리라고 덧붙인다. `--limit` 이 이미 최대값이면 늘리라는
    안내는 옵션 검사에서 막히므로 붙이지 않는다. 매물 목록(`listing_budget_notes`)처럼 `--limit` 안내를 따로 붙이는
    호출부는 `max_limit` 를 넘기지 않는다. 같은 말이 두 번 나온다 (2026-10-11 실측: daangn search listings 역삼동
    --limit 2 에 '검색 범위를 좁혀 주세요' 가 두 번). 실거래는 반대로 `max_limit` 를 넘기고, 이 안내가 나오면 따로
    붙이던 '--limit 을 늘리면' 안내를 빼서 [일부] 를 하나만 낸다 (`collect_pages`).
    """
    if received <= limit:
        return []
    text = f'조회된 {subject} {received}{unit} 중 --limit {limit} 에 맞춰 {limit}{unit}만 보여 줍니다'
    if max_limit is not None and limit < max_limit:
        text += f'. --limit 을 최대 {max_limit}까지 늘리세요'
    return [note('일부', text)]


def complex_not_found(complex_id: str | int) -> JibsaError:
    return JibsaError(
        code='NOT_FOUND',
        message=f'당근 단지를 찾지 못했습니다: {complex_id}',
        hint=(
            "단지 ID 는 'jibsa daangn search locations <단지 이름>' 의 complexes 나 아파트·오피스텔 매물 "
            'item 의 complex_id 에서 얻습니다'
        ),
    )


def compare_column(client: DaangnClient, complex_id: int) -> DaangnCompareComplexModel:
    """단지 비교 칸 (`ComplexCompareColumnQuery`, 요청 1회, 약 78KB). 평형 묶음·평형 타입 코드·노드 ID 도 여기서 받는다.

    단지 비교(`compare`)와 평형을 고르는 실거래·시세 추이(`real-price`·`price-trend`)가 같이 쓴다.

    Raises:
        JibsaError: 없는 단지면 NOT_FOUND.
    """
    response = client.run_request_complex_compare(DaangnComplexCompareRequestPayloadModel(original_id=str(complex_id)))
    output = response.data.complex_by_original_id if response.data else None
    found = output.complex if output else None
    if found is None and not response.errors:
        raise complex_not_found(complex_id)
    return unwrap_graphql(response, found, '단지 비교', conditions=False)


def uses_supply_pyeong(complex_type: str | None, supply_groups: Sequence[object]) -> bool:
    """평형을 공급 평 묶음으로 고르는 단지인지. 당근 웹처럼 아파트형 단지(아파트·주상복합·재개발)에 공급 평 묶음이 있으면 그것으로,
    아니면 전용면적 묶음으로 고른다 (utils `n()`, 2026-11-12 번들 대조). 단지 평형 목록(`complex_pyeongs`)과 비교·실거래의
    평형 고르기(`pyeong_groups`)가 같이 쓴다."""
    return complex_type in APARTMENT_COMPLEX_TYPES and bool(supply_groups)


def select_pyeong_groups(
    complex_type: str | None,
    supply_groups: list[T] | None,
    exclusive_groups: list[T] | None,
) -> tuple[bool, list[T] | None]:
    """단지의 평형 묶음과, 그것이 공급 평 묶음인지 (`uses_supply_pyeong`). 묶음 모델이 달라도 같은 규칙으로 고르게 타입 변수로 받는다.

    묶음 목록이 None 이면 모름이다 (`[]` 은 묶음이 없는 단지). 아파트형 단지인데 공급 평 묶음 목록이 null 이면 웹은 그 묶음으로 평형을
    고를 단지라 전용면적 묶음으로 바꿔 고르면 다른 묶음이 되므로 모름이고, 그 밖에는 쓸 전용면적 묶음 목록이 null 이면 모름이다.
    """
    if supply_groups is not None and uses_supply_pyeong(complex_type, supply_groups):
        return True, supply_groups
    if supply_groups is None and complex_type in APARTMENT_COMPLEX_TYPES:
        return False, None
    return False, exclusive_groups


def pyeong_groups(column: DaangnCompareComplexModel) -> tuple[bool, list[DaangnCompareAreaGroupModel] | None]:
    """단지 비교 칸의 평형 묶음과 공급 평 묶음 여부 (`select_pyeong_groups`). 단지 비교와 실거래·시세 추이의 평형 고르기가 같이 쓴다.

    단지 공공 정보가 없는 단지는 평형 묶음이 없는 단지로 본다 (`[]`).
    """
    danji = column.proptier_danji
    if danji is None:
        return False, []
    return select_pyeong_groups(column.type, danji.supply_pyeong_area_groups, danji.exclusive_area_groups)


def pyeong_null_items(column: DaangnCompareComplexModel) -> int:
    """대표 평형을 고르는 목록(평형 묶음과 그 안의 평형)에서 빈 항목을 빼고 읽은 수.

    그 목록에서 대표 묶음(`is_representative` 없으면 첫 묶음)과 묶음의 세대수 최다 평형을 고르므로, 빈 항목을 뺐으면 고른 평형이
    웹의 대표 평형이 아닐 수 있다. 호출부가 `null_items_note` 로 알린다.
    """
    danji = column.proptier_danji
    if danji is None:
        return 0
    groups = (danji.supply_pyeong_area_groups or []) + (danji.exclusive_area_groups or [])
    return danji.null_items('supply_pyeong_area_groups', 'exclusive_area_groups') + sum(
        group.null_items('py_infos') for group in groups
    )


def most_households(infos: Sequence[T], households: Callable[[T], int | None]) -> T | None:
    """평형 목록에서 세대수가 가장 많은 평형 (같으면 앞 평형, 웹 reduce 도 더 클 때만 바꾼다). 없으면 None.

    비교 화면(`compare.complexes._select_pyeong`)과 인기 급상승 단지(`list_trending_complexes`)가 같이 쓴다. 두 응답 모델의 세대수 칸 이름이 달라 칸을 함수로 받는다.
    세대수를 모르는 평형은 0 으로 센다.
    """
    return max(infos, key=lambda info: households(info) or 0) if infos else None


def is_year_month(value: str | None) -> bool:
    """연월이 'YYYYMM' 꼴이고 달이 1~12 인지. 단지 비교 관리비와 시세 추이가 같이 쓴다.

    당근이 값 없음을 빈 문자열이나 '-' 로 주기도 해 그런 값은 거짓이다. 공백은 지우지 않는다 (' 202601' 을 맞는 꼴로 보면
    뒤에서 달 번호를 틀리게 읽는다).
    """
    return value is not None and len(value) == 6 and value.isdecimal() and 1 <= int(value[4:6]) <= 12


def is_rent_type(monthly_rent: int | None, trade_type: str) -> bool:
    """전월세 거래가 고른 유형(전세·월세)인지. 당근이 전세·월세를 섞어 주므로 웹이 전세·월세 표시를 가르는 월세로 가른다.

    월세가 0 보다 크면 월세, 아니면(0·없음) 전세다. 단지·매물 실거래(웹 실거래 표 TransactionTableRows `V`)와 지역 실거래(웹 카드
    RealsaleFeedListQuery `d`)가 같은 식을 쓴다 (서버 `type` 은 보지 않는다). 단지 카드(`_recent_trades`)는 웹 식이 달라 쓰지 않는다.
    """
    monthly = (monthly_rent or 0) > 0
    return monthly if trade_type == '월세' else not monthly


def _recent_trades(node: DaangnRegionComplexNodeModel) -> tuple[list[DaangnRecentTrade] | None, int]:
    """학교 배정 단지 카드의 최근 매매 1건 (웹 카드와 같다). (최근 매매, 빈 거래 수) 를 돌려준다.

    해제(취소)된 매매는 뺀다. 당근이 실거래 연결(`transactions`)이나 그 목록(`edges`)을 null 로 주면 거래가 없는 것이 아니라
    모름이라 None 이다 (빈 목록 `[]` 은 거래가 없다).

    목록 안 null 원소나 `node` 가 null 인 edge(빈 거래)가 하나라도 있으면 자리와 상관없이 모름(None)이고 그 수를 돌려준다. 빈 거래
    뒤의 더 오래된 거래를 최근 거래로 내지 않는다 (인기 급상승 단지·단지 비교와 같은 기준).

    금액을 주지 않은 거래는 건너뛰지 않고 그 자리에 두고 금액만 None 이다. 웹 카드는 금액을 보지 않고 거래를 고른다 (2026-12-21 번들 확인).
    """
    if node.transactions is None or node.transactions.edges is None:
        return None, 0
    edges = node.transactions.edges
    blank = node.transactions.null_items('edges') + sum(edge.node is None for edge in edges)
    if blank > 0:
        return None, blank
    for edge in edges:
        transaction = edge.node
        if transaction is None or transaction.deal_canceled:
            continue
        return [DaangnRecentTrade(area_m2=transaction.exclusive_use_area, price_manwon=transaction.deal_amount)], 0
    return [], 0


def _representative_price(
    node: DaangnRegionComplexNodeModel, trade_type: str, by_area: bool,
) -> DaangnRepresentativePrice | None:
    """지역 단지 카드의 대표 평형 가격에서 요청한 거래 유형의 것. 당근이 주지 않으면 None.

    어느 묶음의 가격인지는 웹(complexPinPrice `d`, 2026-12-v562 번들)과 같이 고른다. 웹의 기본 단위인 평으로 보면 아파트형 단지는 공급 평
    묶음, 그 밖은 전용면적 묶음이고, 단위가 ㎡ 면 모두 전용면적 묶음이다. jibsa 의 면적 조건은 ㎡ 라 `by_area` 면 ㎡ 로 본다. 당근은
    면적 조건에 맞는 평형을 전용면적 묶음에만 반영한다 (2026-12-29 실측: 역삼래미안에 80~90㎡ 를 주면 전용 묶음은 80㎡ 로 바뀌고 공급
    묶음은 24평 그대로다). 0 이하 금액은 웹처럼 비운다.
    """
    point = node.map_point
    if point is None:
        return None
    by_pyeong = point.type in APARTMENT_COMPLEX_TYPES and not by_area
    group = point.supply_area_price if by_pyeong else point.exclusive_area_price
    amounts = (
        {'매매': group.price, '전세': group.borrow_deposit, '월세': group.monthly_pay} if group is not None
        else {'매매': point.price, '전세': point.borrow_deposit, '월세': point.month_pay}
    )
    amount = amounts[trade_type]
    area = (group.supply_area if by_pyeong else group.exclusive_area) if group is not None else None
    return DaangnRepresentativePrice.model_validate({
        'pyeong' if by_pyeong else 'area_group': int(area) if area is not None else None,
        REPRESENTATIVE_PRICE_FIELDS[trade_type]: amount if amount is not None and amount > 0 else None,
    })


def region_complex_of(
    node: DaangnRegionComplexNodeModel, trade_type: str | None = None, *, by_area: bool = False,
) -> DaangnRegionComplex:
    """단지 카드를 `DaangnRegionComplex` 로 바꾼다. 후기 본문·요약은 내보내지 않고 있는지만 알린다.

    가격은 웹 카드처럼 쿼리마다 다르다. 지역 단지 목록은 대표 평형 가격(`representative_price`)이고, 학교 배정 단지는 최근 매매 1건
    (`recent_trades`)이다.

    단지 ID 가 없는 카드는 가리킬 수 없어, 부르는 쪽이 먼저 걸러 이 함수에 넘기지 않는다 (`node.original_id` 가 None·빈 글자면 ValueError).

    Args:
        node: 단지 카드.
        trade_type: 대표 평형 가격의 거래 유형 (지역 단지 목록). None 이면 학교 배정 단지다.
        by_area: 면적 조건(㎡)을 줬는지 (`_representative_price`).
    """
    if not node.original_id:
        raise ValueError('단지 ID 가 없는 단지 카드는 걸러서 넘겨야 합니다')
    danji = node.danji
    counts = node.live_article_count
    # 단지 카드에 거주 후기가 있는지. 쿼리마다 주는 칸이 다르다 (2026-12-v207): 지역 단지 목록(search complexes 클러스터·좌표
    # 목록)은 후기 하이라이트(`livedReviewHighlights`)만, 학교 배정 단지는 후기 요약과 후기 연결(`livedReviews`)을 준다.
    # 하이라이트 키가 왔으면(`model_fields_set`) 그것으로, 아니면 요약·후기 연결로 본다. 2026-12-17 같은 변수로 옛 해시(후기
    # 연결)와 새 해시(하이라이트)를 견주니 클러스터·좌표 목록 단지 4개와 같은 카드 칸을 주는 지도 단지 카드(MapPins) 259개에서
    # 후기가 1건 이상인지가 모두 같았다. 어느 칸이든 당근이 null 로 주면 없는 것이 아니라 모름(None)이다. 리뷰 오탐 (2026-11-19): 쿼리가 그 키를 요청하므로 키가 빠져 null 이 되는 일은 없고,
    # 서버가 null 로 준 것이다. 리뷰 오탐 (2026-12-18): 하이라이트는 후기 중 골라 낸 일부라 비어도 후기가 있을 수 있다는
    # 지적은 맞지 않다. `region-reviews` 의 단지별 후기 수와 견주니 노원구 중계동 61곳·전주 송천동1가 39곳(후기 1건뿐인 단지
    # 4곳 포함)에서 후기가 있는지가 모두 같았고, 웹 카드(ComplexListPanel 의 후기 줄)도 하이라이트가 비면 후기를 그리지 않는다.
    has_reviews: bool | None
    if 'lived_review_highlights' in node.model_fields_set:
        highlights = node.lived_review_highlights
        if highlights is None:
            has_reviews = None
        elif not highlights:
            has_reviews = False
        elif any(item is not None for item in highlights):
            has_reviews = True
        else:
            # 후기가 있다고 온 목록의 원소가 모두 null 이면 있는지 모른다
            has_reviews = None
    elif node.lived_review_summary is not None:
        has_reviews = True
    elif node.lived_reviews is None or node.lived_reviews.edges is None:
        has_reviews = None
    elif not node.lived_reviews.edges:
        has_reviews = False
    elif any(edge is not None for edge in node.lived_reviews.edges):
        has_reviews = True
    else:
        # 후기가 있다고 온 목록의 원소가 모두 null 이면 있는지 모른다
        has_reviews = None
    blank_trades = 0
    price: dict[str, Any]
    if trade_type is None:
        recent_trades, blank_trades = _recent_trades(node)
        price = {'recent_trades': recent_trades}
    else:
        price = {'representative_price': _representative_price(node, trade_type, by_area)}
    return DaangnRegionComplex(
        complex_id=node.original_id,
        name=node.name,
        complex_type=code_label(COMPLEX_TYPE_LABELS, node.type),
        household_count=danji.households if danji else None,
        approved_date=read_date(danji.build_date, '사용승인일') if danji else None,
        listing_counts={
            'sale': counts.buy if counts else None,
            'jeonse': counts.borrow if counts else None,
            'wolse': counts.month if counts else None,
        },
        **price,
        blank_trades=blank_trades,
        # 역 가까움은 학교 배정 단지 카드만 준다 (웹 ComplexListItem 의 역세권 배지). 지역 단지 목록 카드는 키가 없어 넘기지
        # 않고, 출력 모델이 해당 없음으로 키를 뺀다
        **({'near_station': node.near_station} if 'near_station' in node.model_fields_set else {}),
        has_reviews=has_reviews,
        url=COMPLEX_URL.format(node.original_id),
    )


def complex_list_notes(complexes: list[DaangnRegionComplex]) -> list[str]:
    """단지 목록(지역 단지·학교 배정 단지) 공통 안내: 최근 실거래에 날짜가 없고, 대표 평형 가격은 당근 계산값이고, 후기는 있는지만 알린다. 최근 실거래의 빈 항목 `[제외]` 안내도 붙인다.

    매번 같은 안내지만 원룸 종류 안내처럼 docs/llm.md 로 옮기지 않는다. 가이드는 모든 세션이 읽어 이 명령을 쓰지 않는
    세션까지 토큰을 쓰고, 여기서는 이 명령을 부를 때만 나온다 (2026-10-23 실측: `search complexes 대치동` 안내 두 개
    162자 / 출력 21,471자, 0.8%).
    """
    notes: list[str] = []
    blank_trades = sum(complex_.blank_trades for complex_ in complexes)
    if blank_trades > 0:
        notes.append(null_items_note('당근 단지 카드 최근 실거래', blank_trades, ('recent_trades',)))
    if any(complex_.recent_trades for complex_ in complexes):
        notes.append('recent_trades 는 당근 단지 목록의 최근 실거래라 계약일·층이 없습니다. 날짜까지 보려면 real-price <complex_id> 를 쓰세요')
    if any(complex_.representative_price for complex_ in complexes):
        notes.append(
            'representative_price 는 당근이 계산한 대표 평형의 실거래 시세라 거래 한 건의 가격이 아닙니다. '
            '거래를 하나씩 보려면 real-price <complex_id> 를 쓰세요'
        )
    if any(complex_.has_reviews for complex_ in complexes):
        notes.append('거주 후기는 있는지(has_reviews)만 알려 줍니다. 후기 내용은 url 의 단지 페이지에서 확인하세요')
    return notes
