"""다방 `jibsa dabang search listings officetel` 명령: 오피스텔 매물 검색."""

from jibsa.cli.common.options import (
    DepositMaxOption,
    DepositMinOption,
    FieldsOption,
    PrettyOption,
    PriceMaxOption,
    PriceMinOption,
    RentMaxOption,
    RentMinOption,
)
from jibsa.cli.common.paging import NextOption
from jibsa.cli.dabang.search.common import LatOption, LngOption, QueryArgument
from jibsa.cli.dabang.search.listings.common import (
    BuiltWithinOption,
    DetailsOption,
    LimitOption,
    ParkingMinOption,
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


@listings_app.command('officetel')
def officetel_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    radius: RadiusOption = None,
    trade: Annotated[list[str] | None, trade_option('officetel')] = None,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    rent_includes_manage_cost: RentIncludesManageOption = False,
    area_pyeong_min: Annotated[int | None, area_option('officetel', '하한')] = None,
    area_pyeong_max: Annotated[int | None, area_option('officetel', '상한')] = None,
    built_within: BuiltWithinOption = None,
    room: Annotated[list[str] | None, room_option('officetel')] = None,
    condition: Annotated[list[str] | None, condition_option('officetel')] = None,
    parking_per_household_min: ParkingMinOption = None,
    limit: LimitOption = DEFAULT_LIST_LIMIT,
    next_: NextOption = None,
    details: DetailsOption = False,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """오피스텔 (다방 '오피스텔' 목록). 층 조건은 없다.

    예: jibsa dabang search listings officetel 강남역 --trade 월세 --rent-max 100 --condition 주차
        jibsa dabang search listings officetel 강남역 --parking-min 1
    """
    search(
        'officetel', query=query, lat=lat, lng=lng, radius=radius, trade=trade, deposit_min=deposit_min,
        deposit_max=deposit_max, rent_min=rent_min, rent_max=rent_max, price_min=price_min, price_max=price_max,
        rent_includes_manage_cost=rent_includes_manage_cost, area_pyeong_min=area_pyeong_min, area_pyeong_max=area_pyeong_max,
        built_within=built_within, floor=None, room=room, condition=condition, households_min=None, households_max=None,
        parking_per_household_min=parking_per_household_min, limit=limit, next_=next_, details=details, fields=fields,
        pretty=pretty,
    )
