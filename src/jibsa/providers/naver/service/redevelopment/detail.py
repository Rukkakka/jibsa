"""재개발 구역 정보 (redevelopment)."""

from jibsa.core.address import normalize_address
from jibsa.core.errors import JibsaError
from jibsa.core.numbers import TRADE_KEY_BY_NAME
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.api.models.request.redevelopment.detail import (
    NaverComplexRedevelopmentAreaArticleStatsV1RequestParameterModel,
    NaverComplexRedevelopmentV1RequestParameterModel,
)
from jibsa.providers.naver.api.models.response.redevelopment.detail import (
    NaverRedevelopmentModel,
)
from jibsa.providers.naver.service.common.constants import (
    TRADE_CODE_BY_NAME,
)
from jibsa.providers.naver.service.common.price import (
    asking_ranges,
    trade_article_counts,
)
from jibsa.providers.naver.service.common.response import (
    unwrap,
)
from jibsa.providers.naver.service.redevelopment.constants import REDEVELOPMENT_URL
from jibsa.providers.naver.service.redevelopment.models.detail import (
    NaverRedevelopmentDetail,
)


def require_redevelopment_area(client: NaverClient, area_number: int) -> NaverRedevelopmentModel:
    """재개발 구역 정보를 받고, 없는 구역 번호면 멈춘다 (1회 호출).

    없는 구역 번호도 성공 응답에 빈 객체를 줘(2026-10-10 확인) 이름으로 있는지 가린다.

    Raises:
        JibsaError: 없는 구역 번호면 NOT_FOUND.
    """
    info = unwrap(
        client.run_request_complex_redevelopment_v1(
            NaverComplexRedevelopmentV1RequestParameterModel(redevelopment_area_number=area_number)
        ),
        '재개발 구역',
    )
    if not info.name:
        raise JibsaError(
            code='NOT_FOUND',
            message=f'네이버 재개발 구역을 찾지 못했습니다: {area_number}',
            hint='구역 번호는 naver search redevelopments 결과의 redevelopment_id 를 쓰세요',
        )
    return info


def get_redevelopment(
    client: NaverClient,
    area_number: int,
    *,
    trade_types: list[str] | None = None,
) -> NaverRedevelopmentDetail:
    """재개발 구역 하나의 기본 정보와 현재 매물 수·호가 범위 (2회 호출).

    Args:
        trade_types: `TRADE_CODE_BY_NAME` 의 이름. 주면 매물 수·호가 범위를 그 거래 유형 매물로만 센다 (서버 필터).

    Raises:
        JibsaError: 없는 구역 번호면 NOT_FOUND.
    """
    info = require_redevelopment_area(client, area_number)
    stats = unwrap(
        client.run_request_complex_redevelopment_area_article_stats_v1(
            NaverComplexRedevelopmentAreaArticleStatsV1RequestParameterModel(
                redevelopment_area_number=area_number,
                trade_types=[TRADE_CODE_BY_NAME[name] for name in trade_types or []],
            )
        ),
        '재개발 구역 매물 통계',
    )
    counts, prices = stats.count, stats.price
    ratio = info.building_ratio_info
    # 서버가 고른 거래 유형만 세고 나머지를 0 으로 준다. 세지 않은 유형은 0건이 아니라 해당 없음이라 호가 범위의 키도 없고, 0건 거래도 키가 없다
    selected_keys = {TRADE_KEY_BY_NAME[name] for name in trade_types or ()}
    # 웹 지도 재개발 목록 카드(FavoriteRedevelopmentItem)가 같은 통계의 월세·단기임대 호가도 '보증금 / 월세' 범위로 그린다 (번들 확인 2026-12-09). 단지 호가와 같은 규칙으로 읽는다
    ranges = asking_ranges(prices)
    asking_by_trade = None if ranges is None else {
        key: value for key, value in ranges.items() if not trade_types or key in selected_keys
    }
    trade_counts = None if counts is None else trade_article_counts(counts)
    return NaverRedevelopmentDetail(
        redevelopment_id=area_number,
        name=info.name,
        legal_division=normalize_address(info.legal_division_address) if info.legal_division_address else None,
        planned_household_count=info.total_household_number,
        business_step=info.business_step or None,
        construction_company=info.construction_company or None,
        floor_area_ratio_percent=ratio.floor_area_ratio if ratio else None,
        building_coverage_ratio_percent=ratio.building_coverage_ratio if ratio else None,
        # 서버가 고른 거래 유형만 세고 나머지를 0 으로 준다 (매매만 고르면 전세·월세 0). 세지 않은 유형은 0건이 아니라 해당 없음이다
        listing_counts=None if trade_counts is None else {
            key: count for key, count in trade_counts.items() if not trade_types or key in selected_keys
        },
        asking_ranges=asking_by_trade,
        url=REDEVELOPMENT_URL.format(area_number),
    )
