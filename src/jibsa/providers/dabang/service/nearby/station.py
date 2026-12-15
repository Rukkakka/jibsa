"""역 둘레 평균 매물가 (station-prices)."""


from jibsa.core.errors import JibsaError
from jibsa.core.geo import box_around
from jibsa.core.numbers import AmountSet
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.api.models.request.common import DabangOneTwoFiltersModel
from jibsa.providers.dabang.api.models.request.nearby.station import (
    DabangMarkersCategoryV5RequestParameterModel,
)
from jibsa.providers.dabang.service.common.bbox import bbox_of
from jibsa.providers.dabang.service.common.constants import UPSTREAM_MISSING_HINT
from jibsa.providers.dabang.service.common.models import DabangPlace
from jibsa.providers.dabang.service.common.text import manwon_from_text
from jibsa.providers.dabang.service.nearby.constants import (
    BUILDING_LABEL_BY_CATEGORY,
    ROOM_LABELS,
    STATION_BOX_KM,
)
from jibsa.providers.dabang.service.nearby.models.station import (
    DabangStationPrice,
    DabangStationPrices,
)


def get_station_prices(client: DabangClient, place: DabangPlace) -> DabangStationPrices:
    """역 둘레 평균 매물가 (원룸·투룸 지도 집계 1회). 다방 화면의 '평균 매물가' 로, 실거래가가 아니라 지금 올라온 매물 가격의
    평균이다. 다방 원룸·투룸 목록(방 1~2개)으로 셈해 쓰리룸 이상은 없다.

    Raises:
        JibsaError: 역이 아니거나 (INVALID_ARGUMENT), 다방이 그 역의 평균을 주지 않을 때 (NOT_FOUND), 다방이 지도 집계나 그 역 목록을
            주지 않았거나, 역 목록에 빈 항목이나 번호 없는 역이 있는데 그 역을 찾지 못했을 때 (UPSTREAM_ERROR).
    """
    if place.kind != 'station' or place.place_id is None:
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message=f'역 이름이 아닙니다: {place.name}',
            hint="지하철역 이름(예: '강남역')을 주세요",
        )
    result = client.run_request_markers_category_v5(DabangMarkersCategoryV5RequestParameterModel(
        category='one-two',
        filters=DabangOneTwoFiltersModel(),
        bbox=bbox_of(*box_around(place.lat, place.lng, STATION_BOX_KM)),
    )).result
    # 다방은 둘레에 매물이 없어도 result 를 null 로 주지 않아 (2026-11-29 실측: 바다 위 지도 집계도 빈 목록) null 은 '없음' 이 아니라 '못 받음' 이다
    if result is None:
        raise JibsaError(code='UPSTREAM_ERROR', message=f'다방이 {place.name} 둘레 지도 집계를 주지 않았습니다', hint=UPSTREAM_MISSING_HINT)
    if result.subway_list is None:
        raise JibsaError(code='UPSTREAM_ERROR', message=f'다방이 {place.name} 둘레 지도 집계의 역 목록을 주지 않았습니다', hint=UPSTREAM_MISSING_HINT)
    # 찾는 역은 번호로 고르고 이름은 장소 검색의 이름(place.name)을 쓴다. 다른 역은 번호가 있으면 찾는 역이 아니라 세지 않는다.
    # 빈 항목(null)과 번호 없는 역은 찾는 역이었을 수 있어 '평균을 주지 않았다' 고 단정하지 않는다 (correctness-20)
    station = next((item for item in result.subway_list if item.id is not None and item.id == place.place_id), None)
    numberless = sum(1 for item in result.subway_list if item is not station and item.id is None)
    dropped = result.null_items('subway_list') + numberless
    if station is None and dropped:
        raise JibsaError(
            code='UPSTREAM_ERROR',
            message=f'다방이 {place.name} 둘레 지도 집계의 역 목록에 빈 항목이나 번호 없는 역 {dropped}개를 줘 {place.name}의 평균 매물가를 찾지 못했습니다',
            hint=UPSTREAM_MISSING_HINT,
        )
    if station is None or station.average_price_list is None:
        raise JibsaError(
            code='NOT_FOUND',
            message=f'다방이 {place.name}의 평균 매물가를 주지 않았습니다',
            hint='역 둘레 매물은 jibsa dabang search listings room <역> 으로 직접 보세요',
        )
    prices = []
    for item in station.average_price_list:
        deposit, _, rent = (item.monthly_rent or '').partition('/')
        monthly_deposit = manwon_from_text(deposit) if rent else None
        monthly_rent = manwon_from_text(rent) if rent else None
        prices.append(DabangStationPrice(
            property_type=BUILDING_LABEL_BY_CATEGORY.get(item.building_category, item.building_category) if item.building_category and item.building_category.strip() else None,
            room_type=ROOM_LABELS.get(item.room_type, item.room_type) if item.room_type and item.room_type.strip() else None,
            asking_averages={
                'jeonse': None if (lease := manwon_from_text(item.lease)) is None else AmountSet(deposit_manwon=lease),
                'wolse': None if monthly_deposit is None and monthly_rent is None else AmountSet(
                    deposit_manwon=monthly_deposit,
                    rent_manwon=monthly_rent,
                ),
            },
        ))
    return DabangStationPrices(
        station_name=station.name or place.name,
        radius_m=station.radius,
        basis="다방 '평균 매물가': 역 반경 안에 지금 올라온 원룸·투룸 목록 매물(방 1~2개)의 평균 (실거래가 아님)",
        prices=prices,
    )
