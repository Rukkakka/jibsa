"""직방 `jibsa zigbang search listings store` 명령: 상가·사무실 매물."""

import typer

from jibsa.cli.common.options import (
    FieldsOption,
    PrettyOption,
    check_choice,
    require_finite,
    split_csv,
)
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE
from jibsa.cli.zigbang.search.listings.common import (
    AreaMinOption,
    LatOption,
    LimitOption,
    LngOption,
    QueryArgument,
    ScopeRadiusOption,
    listings_app,
    require_center,
    resolve_search_center,
)
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.core.korean import is_dong_code
from jibsa.core.notes import note
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.common.constants import UNEXPECTED_FORMAT_TEXT
from jibsa.providers.zigbang.service.common.models import ZigbangRegion
from jibsa.providers.zigbang.service.region import (
    boundary_missing_note,
    lacks_dong_code,
    merged_dong_region,
    region_from_search_item,
    resolve_region_scope,
    search_item_has_dong_code,
    search_item_name,
    wide_area_note,
)
from jibsa.providers.zigbang.service.store.constants import (
    STORE_BUSINESS_NAMES,
    STORE_TRADE_TYPES,
)
from jibsa.providers.zigbang.service.store.models import ZigbangStoreConditions
from jibsa.providers.zigbang.service.store.store import (
    search_store_listings,
    store_price_trade,
)

from typing import Annotated


def _store_scope(
    client: ZigbangClient,
    query: str | None,
    lat: float | None,
    lng: float | None,
    radius: float | None,
) -> tuple[ZigbangRegion, list[str], list[ZigbangRegion] | None, float]:
    """상가 검색 중심과 범위를 정한다. 동 이름에 --radius·좌표가 없으면 반경 대신 그 동(직방 서버의 법정동 코드 조회)을 찾는다.

    '○가' 로만 나뉜 동(성수동 → 성수동1가·2가)은 그 동들을 함께 넘긴다 (서버가 코드 여럿을 한 번에 받는다). 리·구·시·역·학교
    이름은 중심 반경으로 찾는다. 형제 동 중 직방이 법정동 코드를 주지 않은 동(고른 동 포함)은 빼고 받은 동만 찾고 `[범위]` 로 알린다.

    Returns:
        (검색 중심, 안내, 찾을 동들 또는 None, 반경 km).
    """
    radius_km = radius or DEFAULT_RADIUS_KM
    if lat is not None and lng is not None:
        region, notes = resolve_search_center(client, query, lat, lng, radius_km)
        return region, notes, None, radius_km
    region, split_note, split_items = resolve_region_scope(client, query or '')
    notes = []
    dongs: list[ZigbangRegion] | None = None
    # '○가' 동의 좌표는 법정동 코드를 받은 동 안을 찾을 때만 쓴다. 코드가 없는 동은 이름만 안내에 써서, 반경 검색이나
    # 받은 동만 찾을 때 쓰지 않는 좌표가 없다고 막히지 않게 코드를 받은 동만 바꾼다
    split = split_items if radius is None else []
    received = [region_from_search_item(item) for item in split if search_item_has_dong_code(item)]
    # 고른 동에 법정동 코드가 없어도 코드를 받은 형제 '○가' 동이 있으면 그 동들 안을 찾는다 (room 의 `scope` 도 형제 동 전체를 본다)
    if radius is None and (received or is_dong_code(region.legal_division_code)):
        missing = [search_item_name(item) for item in split if not search_item_has_dong_code(item)]
        dongs = received or [region]
        if received:
            region = merged_dong_region(region, received)
            split_note = None
        notes.append(note('범위', f'{region.name} 안을 찾았습니다 (반경으로 찾으려면 --radius)'))
        if missing:
            notes.append(note(
                '범위',
                f"직방이 {'·'.join(missing)} 법정동 코드를 주지 않아 "
                f"{'·'.join(dong.name for dong in received)} 안만 찾았습니다. {UNEXPECTED_FORMAT_TEXT}",
            ))
    elif radius is None and lacks_dong_code(region):
        # 동 이름인데 직방이 법정동 코드를 주지 않아 동 안을 찾을 수 없다. 말없이 반경으로 바꾸지 않고 알린다
        # '○가' 동이면 형제 동도 모두 코드를 받지 못한 것이다 (하나라도 받았으면 위 갈래)
        notes.append(boundary_missing_note(region, radius_km, missing='법정동 코드를', dongs=split))
    elif wide_note := wide_area_note(query or '', region, radius_km):
        notes.append(wide_note)
    # --radius 로 찾으면 반경 안의 '○가' 동 매물이 이미 결과에 들어 있어 '빠졌다' 는 안내는 맞지 않다
    if split_note and radius is None:
        notes.append(split_note)
    return region, notes, dongs, radius_km


@listings_app.command('store')
def store_command(
    query: QueryArgument = None,
    lat: LatOption = None,
    lng: LngOption = None,
    trade: Annotated[
        str | None,
        typer.Option('--trade', help=f"거래 유형: {', '.join(STORE_TRADE_TYPES)} (임대는 월세·전세). 기본 전체")
    ] = None,
    business: Annotated[
        list[str] | None,
        typer.Option(
            '--business',
            help=(
                '업종 또는 업종 대분류 (예: 카페/커피, 편의점/슈퍼, 휴게음식점). 반복하거나 쉼표로 구분 (OR). '
                '대분류는 휴게음식점, 일반음식/주류점, 스포츠/마사지/오락, 판매업, 기타. '
                '결과 뒤에 직방 웹처럼 이 지역 비어있는 상가(업종과 상관없는 공실, vacant_section true) 줄이 이어지고 total 에 든다. '
                '업종 조건으로 공실 줄은 줄지 않는다'
            )
        )
    ] = None,
    first_floor: Annotated[bool, typer.Option('--first-floor', help='1층 매물만')] = False,
    area_min: AreaMinOption = None,
    area_max: Annotated[float | None, typer.Option(min=0, help='면적 상한 (㎡, 미만)')] = None,
    deposit_min: Annotated[int | None, typer.Option(min=0, help='보증금/전세금 하한 (만원, 포함)')] = None,
    deposit_max: Annotated[int | None, typer.Option(min=0, help='보증금/전세금 상한 (만원, 포함)')] = None,
    rent_min: Annotated[int | None, typer.Option(min=0, help='월세 하한 (만원, 포함)')] = None,
    rent_max: Annotated[int | None, typer.Option(min=0, help='월세 상한 (만원, 포함)')] = None,
    price_min: Annotated[int | None, typer.Option(min=0, help='매매가 하한 (만원, 포함)')] = None,
    price_max: Annotated[int | None, typer.Option(min=0, help='매매가 상한 (만원, 포함)')] = None,
    manage_cost_min: Annotated[int | None, typer.Option(min=0, help='월 관리비 하한 (만원, 포함)')] = None,
    manage_cost_max: Annotated[int | None, typer.Option(min=0, help='월 관리비 상한 (만원, 포함)')] = None,
    key_money_min: Annotated[int | None, typer.Option(min=0, help='권리금 하한 (만원, 포함)')] = None,
    key_money_max: Annotated[int | None, typer.Option(min=0, help='권리금 상한 (만원, 포함)')] = None,
    radius: ScopeRadiusOption = None,
    limit: LimitOption = 15,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """상가·사무실을 직방 목록 순서 그대로 조회한다 (거리순 아님, 거리는 distance_km). 가격은 요약을 받은 뒤 거른다. 모르는 금액은 제외한다.

    동 이름을 주고 --radius 를 주지 않으면 그 동 안을, 역·구 이름·좌표·--radius 는 중심에서 반경 안을 찾는다.

    직방이 이 지역 비어있는 상가(업종과 상관없는 공실) 묶음을 주면 직방 웹처럼 결과 뒤에 그 줄(vacant_section true)이 이어지고
    total 에 든다 (업종 조건이 없어도). 업종 조건으로 공실 줄은 줄지 않으니 업종 매물만 보려면 vacant_section 이 false 인 줄을 읽는다.

    상세는 결과의 id(store-123) 로 jibsa zigbang listing <id>.

    예: jibsa zigbang search listings store 성수동 --trade 임대 --first-floor --business 카페/커피
        jibsa zigbang search listings store 강남역 --area-min 66 --radius 0.5
    """
    require_center(query, lat, lng)
    require_finite('--radius', radius)
    store_trade = check_choice(trade, STORE_TRADE_TYPES, '--trade') if trade is not None else '전체'
    # 금액 범위는 store_price_trade 가 거꾸로 된 범위를 거절한다. 면적은 float 이라 inf 가 typer 의 min=0 을 통과해
    # 요청 JSON 인코딩에서 PARSE_ERROR 로 끝났다 (2026-10-11 실측: --area-min inf). 상한이 '미만' 이라 같은 값도 막아야 해서
    # validate_ranges(min > max 만 거절) 대신 유한한지만 보고 범위는 아래 검사 하나로 본다
    require_finite('--area-min', area_min)
    require_finite('--area-max', area_max)
    # 상한이 '미만' 이라 0 은 맞는 매물이 없다. 요청 모델(gt=0)이 지역 검색·경계 요청을 보낸 뒤 영어 메시지로 막던 것을
    # 요청 전에 막는다 (2026-10-12 실측: --area-max 0 이 요청 3회 뒤 'Input should be greater than 0')
    if area_max is not None and area_max <= 0:
        raise typer.BadParameter('--area-max 는 0 보다 커야 합니다 (상한은 미만 조건)', param_hint='--area-max')
    if area_min is not None and area_max is not None and area_min >= area_max:
        raise typer.BadParameter('--area-max 는 --area-min 보다 커야 합니다', param_hint='--area-max')
    with handle_errors(SOURCE):
        effective_trade = store_price_trade(store_trade, {
            'deposit_manwon': (deposit_min, deposit_max),
            'rent_manwon': (rent_min, rent_max),
            'price_manwon': (price_min, price_max),
            'manage_cost_manwon': (manage_cost_min, manage_cost_max),
            'key_money_manwon': (key_money_min, key_money_max),
        })
    price_notes = []
    if trade is None and effective_trade != '전체':
        price_notes.append(note('거래', f'가격 조건에 맞춰 거래 유형을 {effective_trade}로 좁혔습니다'))
    businesses = split_csv(business, STORE_BUSINESS_NAMES, '--business')
    with handle_errors(SOURCE), ZigbangClient() as client:
        region, notes, dongs, radius_km = _store_scope(client, query, lat, lng, radius)
        result = search_store_listings(
            client,
            region,
            conditions=ZigbangStoreConditions(
                trade=effective_trade,
                first_floor=first_floor,
                businesses=businesses,
                area_min_m2=area_min,
                area_max_m2=area_max,
                deposit_min=deposit_min,
                deposit_max=deposit_max,
                rent_min=rent_min,
                rent_max=rent_max,
                price_min=price_min,
                price_max=price_max,
                manage_cost_min=manage_cost_min,
                manage_cost_max=manage_cost_max,
                key_money_min=key_money_min,
                key_money_max=key_money_max,
            ),
            radius_km=radius_km,
            dongs=dongs,
            limit=limit,
        )
        emit(result, pretty, notes=price_notes + notes, fields=fields)
