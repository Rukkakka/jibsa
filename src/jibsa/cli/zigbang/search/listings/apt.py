"""직방 `jibsa zigbang search listings apt` 명령: 아파트 매물."""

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
    infer_trade_types,
    split_csv,
    validate_ranges,
)
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.common.paging import NextOption, decode_next, encode_next
from jibsa.cli.zigbang.common import SOURCE
from jibsa.cli.zigbang.search.listings.common import (
    LatOption,
    LngOption,
    listings_app,
    require_center,
)
from jibsa.core.errors import RegionNotFoundError
from jibsa.core.korean import quoted
from jibsa.core.notes import note
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.apt.constants import APT_TRADE_TYPES
from jibsa.providers.zigbang.service.apt.models.search import ZigbangAptConditions
from jibsa.providers.zigbang.service.apt.search import apt_dong_at, search_apt_listings
from jibsa.providers.zigbang.service.common.constants import MAX_LIST_LIMIT
from jibsa.providers.zigbang.service.complex.search import school_has_assigned_complexes
from jibsa.providers.zigbang.service.region import (
    region_from_search_item,
    region_scope_items,
    resolve_apt_region,
    search_items,
)

from typing import Annotated


AptLimitOption = Annotated[int, typer.Option(min=1, max=MAX_LIST_LIMIT, help=f'조회할 매물 수 (제외 전, 최대 {MAX_LIST_LIMIT}건)')]


@listings_app.command('apt')
def search_apt_command(
    query: Annotated[
        str | None,
        typer.Argument(help='동·구 이름 (예: 역삼동, 강남구). 역 이름(예: 강남역)을 주면 그 역이 속한 동을 찾는다. --lat/--lng 를 주면 생략')
    ] = None,
    lat: LatOption = None,
    lng: LngOption = None,
    trade: Annotated[
        list[str] | None,
        typer.Option('--trade', help='거래 유형: 매매, 전세, 월세. 반복하거나 쉼표로 구분. 기본 전체')
    ] = None,
    limit: AptLimitOption = 20,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    area_min: Annotated[float | None, typer.Option(min=0, help='전용면적 하한 (㎡). 직방이 받지 않아 받은 뒤 거른다')] = None,
    area_max: Annotated[float | None, typer.Option(min=0, help='전용면적 상한 (㎡). 직방이 받지 않아 받은 뒤 거른다')] = None,
    supply_area_min: Annotated[
        float | None, typer.Option(min=0, help='공급면적 하한 (㎡). 직방 서버에서 거른다'),
    ] = None,
    supply_area_max: Annotated[
        float | None, typer.Option(min=0, help='공급면적 상한 (㎡). 직방 서버에서 거른다'),
    ] = None,
    no_new_sale: Annotated[
        bool,
        typer.Option('--no-presale', help='신규분양 매물을 빼고 본다 (직방 웹의 "신규 분양 포함" 을 끈 목록)'),
    ] = False,
    next_: NextOption = None,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """아파트 매물. 동·구 하나의 직방 지역 목록을 직방 순서 그대로 준다 (거리 없음).

    역·학교 이름이나 --lat/--lng 를 주면 그 위치가 속한 동의 목록을 준다 (직방 웹 지도의 '○○동 주변 매물보기').
    그 위치에서 가까운 순이 아니고, 직방 지역 목록이라 그 동 단지 뒤에 이웃 동 단지가 이어 올 수 있다. 성수동(성수동1가·2가)·성남시(분당구·수정구·중원구)처럼 직방이
    따로 보여 주는 지역 여럿에 걸리는 이름은 REGION_AMBIGUOUS 로 후보를 알려 주니 하나를 골라 다시 찾는다.
    결과는 같은 호·거래 유형의 매물을 묶은 것이다 (realtor_count 는 같은 호를 올린 중개사 수). 상세는 결과의 id 로 jibsa zigbang listing <id>.
    가격 범위(mixed_prices true) 줄은 가격이 묶음 최저가라 매물별 가격은 jibsa zigbang catalog <catalog_id>.

    예: jibsa zigbang search listings apt 강남구 --trade 매매 --price-max 200000
        jibsa zigbang search listings apt 역삼동 --trade 전세 --area-min 59
        jibsa zigbang search listings apt 강남역 --trade 전세
        jibsa zigbang search listings apt 역삼동 --supply-area-min 80 --supply-area-max 110
        jibsa zigbang search listings apt 파주시 --no-presale

    --no-presale 은 신규분양 매물(listing_kind 신규분양)을 빼고 total 도 그만큼 준다. 단지 매물(--complex)에는 없다.

    결과에 next 가 있으면 같은 지역·조건에 --next <결과의 next 값> 을 붙여 이어 받는다.
    """
    position = decode_next(next_)
    require_center(query, lat, lng)
    validate_ranges(
        ('deposit', deposit_min, deposit_max),
        ('rent', rent_min, rent_max),
        ('price', price_min, price_max),
        ('area', area_min, area_max),
        ('supply-area', supply_area_min, supply_area_max),
    )
    trade_types, trade_notes = infer_trade_types(
        split_csv(trade, APT_TRADE_TYPES, '--trade'),
        rent=rent_min is not None or rent_max is not None,
        price=price_min is not None or price_max is not None,
        deposit=deposit_min is not None or deposit_max is not None,
        allowed=APT_TRADE_TYPES,
    )
    with handle_errors(SOURCE), ZigbangClient() as client:
        conditions = ZigbangAptConditions(
            trade_types=trade_types,
            deposit_min=deposit_min,
            deposit_max=deposit_max,
            rent_min=rent_min,
            rent_max=rent_max,
            price_min=price_min,
            price_max=price_max,
            area_min_m2=area_min,
            area_max_m2=area_max,
            supply_area_min_m2=supply_area_min,
            supply_area_max_m2=supply_area_max,
            exclude_new_sale=no_new_sale,
        )
        if lat is not None and lng is not None:
            district = apt_dong_at(client, lat, lng)
            notes = [note(
                '범위',
                f"좌표가 속한 {district.name}의 아파트 목록입니다 (직방 웹 지도의 '{district.name} 주변 매물보기'). "
                '좌표에서 가까운 순이 아니고, 그 동 단지 뒤에 이웃 동 단지가 이어 올 수 있습니다',
            )]
        else:
            found = search_items(client, query or '')
            try:
                district, notes = resolve_apt_region(client, query or '', found=found)
            except RegionNotFoundError:
                # 동·구가 아닌 곳(역·학교)은 웹 아파트 지도처럼 그 위치가 속한 동의 목록으로 찾는다. 반경 안 단지의 매물을 거리순으로
                # 잇는 목록은 웹에 없다 (2026-11-15 캡처: 역을 고르면 주변 단지 목록과 지도 가운데 동의 매물 목록만 있다).
                # 지역(시·도, 행정동처럼 결과가 없는 이름)은 동 이름으로 다시 찾으라는 에러를 그대로 낸다. 좌표를 보지 않으므로
                # 좌표 없는 시·도가 좌표 에러(UPSTREAM_ERROR)로 바뀌지 않게, 지역으로 바꾸기 전의 검색 결과로 먼저 가른다
                place_item, _ = region_scope_items(query or '', found[0], dropped=found[1])
                if place_item.type == 'address':
                    raise
                place = region_from_search_item(place_item)
                district = apt_dong_at(client, place.lat, place.lng, query=query)
                # `search complexes` 에 권할 검색어. 검색어에 앞 낱말이 있으면 찾은 이름 앞에 붙인다. 사용자가 구·동 낱말을 붙여 같은
                # 이름의 역·학교 중 하나를 가렸으면('영등포구 양평역', '강서구 가락초') 이름만 권하면 그 명령이 어느 곳인지 다시 묻고 멈춘다
                # (REGION_AMBIGUOUS). 이름에 이미 든 낱말은 붙이지 않는다. 공백이 있으면 작은따옴표로 감싼다
                chosen = ' '.join([*(word for word in (query or '').split()[:-1] if word not in place.name), place.name])
                complexes_command_text = 'jibsa zigbang search complexes ' + (f"'{chosen}'" if len(chosen.split()) > 1 else chosen)
                # search complexes 가 찾는 역·학교만 권한다. 배정단지 목록이 없는 학교(학교 코드가 없거나 'NL_' 로 시작)는 그 명령이
                # INVALID_ARGUMENT 라 권하지 않는다 (`school_has_assigned_complexes`). 이름에 공백이 든 역·학교('부산대 양산캠퍼스역')는
                # 그 명령이 검색어 마지막 낱말로 찾아 어떤 검색어로도 찾지 못해 권하지 않는다 (2026-12-17 실측: INVALID_ARGUMENT·REGION_NOT_FOUND)
                recommend = ' ' not in place.name
                notes = [note(
                    '범위',
                    f"{quoted(query or '', '은/는')} 동·구가 아니라 그 위치가 속한 {district.name}의 아파트 목록을 찾았습니다 "
                    f"(직방 웹 지도의 '{district.name} 주변 매물보기'). {place.name}에서 가까운 순이 아니고, 그 동 단지 뒤에 이웃 동 단지가 이어 올 수 있습니다"
                    + (
                        f'. 역 주변 단지는 {complexes_command_text}'
                        if recommend and place.subway_id is not None
                        else f'. 학교 배정단지는 {complexes_command_text}'
                        if recommend and place.search_type == 'school' and school_has_assigned_complexes(place_item) else ''
                    ),
                )]
        result = search_apt_listings(client, district, conditions=conditions, limit=limit, start=position)
        emit(result, pretty, notes=trade_notes + notes, next_token=encode_next(result.next_position), fields=fields)
