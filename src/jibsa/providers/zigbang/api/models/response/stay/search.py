"""응답 모델: 단기임대 매물 검색 (search listings stay): 지도 핀과 지역·역·학교 검색 ID 목록."""

from pydantic import Field

from jibsa.providers.zigbang.api.models.response.common import ZigbangBaseResponseModel

from typing import Annotated


# ---------------------------------------------------------------------------
# GET stay-apis.zigbang.com/guest/items/markers
# ---------------------------------------------------------------------------

class ZigbangStayMarkerModel(ZigbangBaseResponseModel):
    """단기임대 매물 위치 핀. 웹 지도 목록은 화면 안 핀을 이 값들로 세운다 (번들 `sortStayMarkers`)."""

    id: Annotated[
        int,
        Field(description='단기임대 매물 ID')
    ]
    lat: Annotated[
        float | None,
        Field(description='위도. null 이면 범위 안인지 알 수 없어 그 핀은 뺀다 (요약 by-ids 의 좌표와 같다. 2026-11-15 실측 71건)')
    ]
    lng: Annotated[
        float | None,
        Field(description='경도')
    ]
    weekly_price: Annotated[
        int | None,
        Field(
            description='주당 임대료+관리비 (만원, 만원 미만 버림. 2026-11-15 실측 71건 모두). 웹 지도 목록 가격순은 `weekly_total_price` 로 센다',
            alias='weeklyPrice'
        )
    ] = None
    weekly_total_price: Annotated[
        int | float | None,
        Field(
            description=(
                '주당 임대료+관리비 (**원**, 반올림 없음). `weekly_price` 는 이 값을 만원 미만 버린 것이다 '
                '(2026-11-19 표본 1,608건 모두 weeklyTotalPrice // 10000 == weeklyPrice). 웹은 숫자면 정수가 아니어도 이 값으로 가격순을 센다'
            ),
            alias='weeklyTotalPrice'
        )
    ] = None
    has_discount: Annotated[
        bool | None,
        Field(description='할인 여부', alias='hasDiscount')
    ] = None
    reviewed_at: Annotated[
        str | None,
        Field(description='검수 완료(노출 시작) 일시 (UTC ISO 8601, 요약과 같다). 웹 지도 목록 최신순의 기준', alias='reviewedAt')
    ] = None
    total_score: Annotated[
        float | None,
        Field(description='직방 추천 점수 (예: 0.85). 웹 지도 목록 추천순의 기준 (높을수록 앞)', alias='totalScore')
    ] = None


class ZigbangGuestItemsSearchResponseModel(ZigbangBaseResponseModel):
    """지역·역·학교 조건에 맞는 단기임대 ID 목록. 요청한 정렬(`sort`) 순서이고, 웹 검색 결과 목록이 이 순서 그대로다."""

    item_ids: Annotated[
        list[int | None],
        Field(description='조건에 맞는 단기임대 매물 ID. null 원소는 서비스가 빼고 센다 (`_search_stay_by_search_api`)', alias='itemIds')
    ]
    total_count: Annotated[
        int | None,
        Field(
            description='서버 검색 결과 수. itemIds 를 자르지 않아 보통 itemIds 수와 같다 '
            '(페이지 인자 없음. 2026-10-11 실측: 서울시 1,491·경기도 568건). 더 크면 itemIds 가 모자란 것이고, 더 작으면 어느 쪽이 맞는지 모른다',
            alias='totalCount'
        )
    ]


class ZigbangGuestItemsMarkersResponseModel(ZigbangBaseResponseModel):
    """단기임대 매물 위치 응답."""

    markers: Annotated[
        list[ZigbangStayMarkerModel],
        Field(description='geohash 칸 안의 매물 핀')
    ] = []
