"""피터팬 `jibsa peterpanz search listings room` 명령: 원룸·투룸 매물 검색."""

from jibsa.cli.common.options import (
    DepositMinOption,
    FieldsOption,
    PrettyOption,
    PriceMinOption,
    RentMinOption,
)
from jibsa.cli.common.paging import NextOption
from jibsa.cli.peterpanz.search.common import (
    LatOption,
    LngOption,
    QueryArgument,
)
from jibsa.cli.peterpanz.search.listings.common import (
    AreaMaxOption,
    AreaMinOption,
    DepositMaxOption,
    LimitOption,
    PriceMaxOption,
    RadiusOption,
    RentIncludesManageOption,
    RentMaxOption,
    SortOption,
    TradeOption,
    condition_labels,
    condition_option,
    floor_option,
    listings_app,
    room_option,
    search,
)
from jibsa.providers.peterpanz.service.common.constants import (
    DEFAULT_LIST_LIMIT,
    FLOOR_LABELS,
    ROOM_LABELS,
)

from typing import Annotated


@listings_app.command('room')
def room_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    radius: RadiusOption = None,
    trade: TradeOption = None,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    rent_includes_manage_cost: RentIncludesManageOption = False,
    area_min: AreaMinOption = None,
    area_max: AreaMaxOption = None,
    floor: Annotated[list[str] | None, floor_option(FLOOR_LABELS['room'])] = None,
    room: Annotated[list[str] | None, room_option(ROOM_LABELS['room'])] = None,
    condition: Annotated[list[str] | None, condition_option(condition_labels('room'))] = None,
    sort: SortOption = None,
    limit: LimitOption = DEFAULT_LIST_LIMIT,
    next_: NextOption = None,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """피터팬 원룸·투룸 매물을 찾는다. 피터팬 '원/투룸' 목록이라 아파트·오피스텔 원룸도 섞여 오니 property_type 으로 구별한다.

    이름이 동이면 그 동 전체, 역이면 피터팬이 정한 역 범위(약 700m), 대학·좌표는 반경 1km 안을 찾는다. --radius 를 주면 이름의
    중심에서 반경 사각형으로 받아 반경 밖을 뺀다. 기본은 피터팬 최신순이다 (--sort 기본순은 피터팬이 무작위로 섞은 순서).

    예: jibsa peterpanz search listings room 신림역 --trade 월세 --deposit-max 1000 --rent-max 50
        jibsa peterpanz search listings room 신림역 --sort 기본순
    """
    search(
        'room', query=query, lat=lat, lng=lng, radius=radius, complex_id=None, trade=trade, deposit_min=deposit_min,
        deposit_max=deposit_max, rent_min=rent_min, rent_max=rent_max, price_min=price_min, price_max=price_max,
        rent_includes_manage_cost=rent_includes_manage_cost, area_min=area_min, area_max=area_max, floor=floor, room=room,
        condition=condition, household=None, building_age=None, sort=sort, limit=limit, next_=next_, fields=fields, pretty=pretty,
    )
