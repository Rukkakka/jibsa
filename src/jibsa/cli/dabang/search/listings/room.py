"""다방 `jibsa dabang search listings room` 명령: 원룸·투룸 매물 검색."""

from jibsa.cli.common.options import (
    DepositMaxOption,
    DepositMinOption,
    FieldsOption,
    PrettyOption,
    RentMaxOption,
    RentMinOption,
)
from jibsa.cli.common.paging import NextOption
from jibsa.cli.dabang.search.common import LatOption, LngOption, QueryArgument
from jibsa.cli.dabang.search.listings.common import (
    BuiltWithinOption,
    DetailsOption,
    FloorOption,
    LimitOption,
    RadiusOption,
    RentIncludesManageOption,
    area_option,
    condition_option,
    listings_app,
    room_option,
    search,
    trade_option,
)
from jibsa.providers.dabang.service.common.constants import DEFAULT_LIST_LIMIT

from typing import Annotated


@listings_app.command('room')
def room_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    radius: RadiusOption = None,
    trade: Annotated[list[str] | None, trade_option('room')] = None,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    rent_includes_manage_cost: RentIncludesManageOption = False,
    area_pyeong_min: Annotated[int | None, area_option('room', '하한')] = None,
    area_pyeong_max: Annotated[int | None, area_option('room', '상한')] = None,
    built_within: BuiltWithinOption = None,
    floor: FloorOption = None,
    room: Annotated[list[str] | None, room_option('room')] = None,
    condition: Annotated[list[str] | None, condition_option('room')] = None,
    limit: LimitOption = DEFAULT_LIST_LIMIT,
    next_: NextOption = None,
    details: DetailsOption = False,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """원룸·투룸 (다방 '원룸·투룸' 목록). 원룸은 방 하나짜리라 원룸형 오피스텔도 나온다. 매매는 없다.

    다방 목록 순으로 준다 (거리순이 아니다). 단기임대를 받는 월세 매물은 short_term: true 다.

    예: jibsa dabang search listings room 역삼동 --trade 월세 --deposit-max 1000 --rent-max 70
        jibsa dabang search listings room 강남역 --room 투룸 --condition 주차,엘리베이터
        jibsa dabang search listings room 역삼동 --trade 월세 --next <앞 결과의 next>
    """
    search(
        'room', query=query, lat=lat, lng=lng, radius=radius, trade=trade, deposit_min=deposit_min, deposit_max=deposit_max,
        rent_min=rent_min, rent_max=rent_max, price_min=None, price_max=None, rent_includes_manage_cost=rent_includes_manage_cost,
        area_pyeong_min=area_pyeong_min, area_pyeong_max=area_pyeong_max, built_within=built_within, floor=floor, room=room,
        condition=condition, households_min=None, households_max=None, parking_per_household_min=None, limit=limit, next_=next_,
        details=details, fields=fields, pretty=pretty,
    )
