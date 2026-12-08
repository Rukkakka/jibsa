"""다방 `jibsa dabang search listings villa` 명령: 주택·빌라 매물 검색."""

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


@listings_app.command('villa')
def villa_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    radius: RadiusOption = None,
    trade: Annotated[list[str] | None, trade_option('villa')] = None,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    rent_includes_manage_cost: RentIncludesManageOption = False,
    area_pyeong_min: Annotated[int | None, area_option('villa', '하한')] = None,
    area_pyeong_max: Annotated[int | None, area_option('villa', '상한')] = None,
    built_within: BuiltWithinOption = None,
    floor: FloorOption = None,
    room: Annotated[list[str] | None, room_option('villa')] = None,
    condition: Annotated[list[str] | None, condition_option('villa')] = None,
    limit: LimitOption = DEFAULT_LIST_LIMIT,
    next_: NextOption = None,
    details: DetailsOption = False,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """주택·빌라 (다방 '주택·빌라' 목록). 방 하나짜리 빌라도 나온다 (property_type '빌라').

    예: jibsa dabang search listings villa 성수동1가 --trade 전세 --deposit-max 30000 --room 투룸,쓰리룸
    """
    search(
        'villa', query=query, lat=lat, lng=lng, radius=radius, trade=trade, deposit_min=deposit_min, deposit_max=deposit_max,
        rent_min=rent_min, rent_max=rent_max, price_min=price_min, price_max=price_max,
        rent_includes_manage_cost=rent_includes_manage_cost, area_pyeong_min=area_pyeong_min, area_pyeong_max=area_pyeong_max,
        built_within=built_within, floor=floor, room=room, condition=condition, households_min=None, households_max=None,
        parking_per_household_min=None, limit=limit, next_=next_, details=details, fields=fields, pretty=pretty,
    )
