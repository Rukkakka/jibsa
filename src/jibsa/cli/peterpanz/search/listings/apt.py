"""피터팬 `jibsa peterpanz search listings apt` 명령: 아파트 매물 검색과 `--complex` 단지 매물."""

import typer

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
    compact_value,
    condition_labels,
    condition_option,
    floor_option,
    listings_app,
    room_option,
    search,
)
from jibsa.providers.peterpanz.service.common.constants import (
    BUILDING_AGE_LABELS,
    DEFAULT_LIST_LIMIT,
    FLOOR_LABELS,
    HOUSEHOLD_LABELS,
    ROOM_LABELS,
)
from jibsa.providers.peterpanz.service.common.filters import compact_label

from typing import Annotated


@listings_app.command('apt')
def apt_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    radius: RadiusOption = None,
    complex_id: Annotated[
        int | None,
        typer.Option(
            '--complex', min=1,
            help='단지 번호 (search locations 결과의 complexes.items[].complex_id). 그 단지 매물 전체를 피터팬 단지 화면 순서로 받는다. 다른 조건과 함께 줄 수 없다',
        ),
    ] = None,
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
    floor: Annotated[list[str] | None, floor_option(FLOOR_LABELS['apt'])] = None,
    room: Annotated[list[str] | None, room_option(ROOM_LABELS['apt'])] = None,
    condition: Annotated[list[str] | None, condition_option(condition_labels('apt'))] = None,
    household: Annotated[
        str | None,
        typer.Option(
            '--household', callback=compact_value,
            help=f"단지 세대수: {', '.join(compact_label(label) for label in HOUSEHOLD_LABELS)}. 하나만",
        ),
    ] = None,
    building_age: Annotated[
        str | None,
        typer.Option(
            '--building-age', callback=compact_value,
            help=f"사용승인 연차: {', '.join(compact_label(label) for label in BUILDING_AGE_LABELS)}. 하나만",
        ),
    ] = None,
    sort: SortOption = None,
    limit: LimitOption = DEFAULT_LIST_LIMIT,
    next_: NextOption = None,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """피터팬 아파트 매물을 찾는다. 피터팬 아파트 지도 목록이다.

    이름이 동이면 그 동 전체, 역·대학·좌표는 반경 안을 찾는다 (역은 피터팬 아파트 지도가 역 번호로 거르지 않아 반경 0.7km, 대학·좌표는
    1km). --radius 를 주면 이름의 중심에서 반경 사각형으로 받아 반경 밖을 뺀다. 기본은 피터팬 최신순이다 (--sort 기본순은 피터팬이
    무작위로 섞은 순서).
    --complex 는 그 단지 매물 전체를 피터팬 단지 화면 순서(섞은 순서)로 받는다. 단지 번호는 search locations 로 찾는다.

    예: jibsa peterpanz search listings apt 신림동 --trade 매매
        jibsa peterpanz search listings apt --complex 69793
    """
    search(
        'apt', query=query, lat=lat, lng=lng, radius=radius, complex_id=complex_id, trade=trade, deposit_min=deposit_min,
        deposit_max=deposit_max, rent_min=rent_min, rent_max=rent_max, price_min=price_min, price_max=price_max,
        rent_includes_manage_cost=rent_includes_manage_cost, area_min=area_min, area_max=area_max, floor=floor, room=room,
        condition=condition, household=household, building_age=building_age, sort=sort, limit=limit, next_=next_, fields=fields,
        pretty=pretty,
    )
