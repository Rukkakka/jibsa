"""다방 `jibsa dabang search listings apt` 명령: 아파트 매물 검색."""

import typer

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


@listings_app.command('apt')
def apt_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    radius: RadiusOption = None,
    trade: Annotated[list[str] | None, trade_option('apt')] = None,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    rent_includes_manage_cost: RentIncludesManageOption = False,
    area_pyeong_min: Annotated[int | None, area_option('apt', '하한')] = None,
    area_pyeong_max: Annotated[int | None, area_option('apt', '상한')] = None,
    built_within: BuiltWithinOption = None,
    room: Annotated[list[str] | None, room_option('apt')] = None,
    condition: Annotated[list[str] | None, condition_option('apt')] = None,
    households_min: Annotated[int | None, typer.Option('--household-min', min=0, help='단지 세대수 하한')] = None,
    households_max: Annotated[int | None, typer.Option('--household-max', min=0, help='단지 세대수 상한')] = None,
    parking_per_household_min: ParkingMinOption = None,
    limit: LimitOption = DEFAULT_LIST_LIMIT,
    next_: NextOption = None,
    details: DetailsOption = False,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """아파트 (다방 '아파트' 목록, 주상복합·도시형 포함). 다방이 동 검색을 주지 않아 동 이름은 동 경계를 덮는 사각형으로 받아
    그 동 매물만 남긴다 (다른 동 매물만큼 returned 가 줄 수 있다).

    예: jibsa dabang search listings apt 대치동 --trade 매매 --price-max 300000
        jibsa dabang search listings apt 강남역 --trade 전세 --household-min 500
        jibsa dabang search listings apt 강남역 --trade 매매 --condition 세안고
    """
    search(
        'apt', query=query, lat=lat, lng=lng, radius=radius, trade=trade, deposit_min=deposit_min, deposit_max=deposit_max,
        rent_min=rent_min, rent_max=rent_max, price_min=price_min, price_max=price_max,
        rent_includes_manage_cost=rent_includes_manage_cost, area_pyeong_min=area_pyeong_min, area_pyeong_max=area_pyeong_max,
        built_within=built_within, floor=None, room=room, condition=condition, households_min=households_min,
        households_max=households_max, parking_per_household_min=parking_per_household_min, limit=limit, next_=next_,
        details=details, fields=fields, pretty=pretty,
    )
