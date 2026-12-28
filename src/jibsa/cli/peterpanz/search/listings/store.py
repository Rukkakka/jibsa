"""피터팬 `jibsa peterpanz search listings store` 명령: 상가·사무실 매물 검색."""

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
    search,
)
from jibsa.providers.peterpanz.service.common.constants import (
    DEFAULT_LIST_LIMIT,
    FLOOR_LABELS,
)

from typing import Annotated


@listings_app.command('store')
def store_command(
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
    floor: Annotated[list[str] | None, floor_option(FLOOR_LABELS['store'])] = None,
    condition: Annotated[list[str] | None, condition_option(condition_labels('store'))] = None,
    sort: SortOption = None,
    limit: LimitOption = DEFAULT_LIST_LIMIT,
    next_: NextOption = None,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """피터팬 상가·사무실 매물을 찾는다. 피터팬 '상가/사무실·건물/공장/창고·토지/임야' 목록이다.

    이름이 동이면 그 동 전체, 역이면 피터팬이 정한 역 범위(약 700m), 대학·좌표는 반경 1km 안을 찾는다. --radius 를 주면 이름의
    중심에서 반경 사각형으로 받아 반경 밖을 뺀다. 기본은 피터팬 최신순이다 (--sort 기본순은 피터팬이 무작위로 섞은 순서).

    예: jibsa peterpanz search listings store 신림역 --trade 월세 --deposit-max 1000 --rent-max 50
        jibsa peterpanz search listings store 신림역 --sort 기본순
    """
    search(
        'store', query=query, lat=lat, lng=lng, radius=radius, complex_id=None, trade=trade, deposit_min=deposit_min,
        deposit_max=deposit_max, rent_min=rent_min, rent_max=rent_max, price_min=price_min, price_max=price_max,
        rent_includes_manage_cost=rent_includes_manage_cost, area_min=None, area_max=None, floor=floor, room=None,
        condition=condition, household=None, building_age=None, sort=sort, limit=limit, next_=next_, fields=fields, pretty=pretty,
    )
