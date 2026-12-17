"""직방 `jibsa zigbang search listings --complex` 단지 매물 (그룹 콜백)."""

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
    split_ints,
)
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE, require_complex_id
from jibsa.cli.zigbang.hints import COMPLEX_HINTS
from jibsa.cli.zigbang.search.listings.common import listings_app, room_conditions
from jibsa.core.notes import note
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.apt.constants import APT_TRADE_TYPES
from jibsa.providers.zigbang.service.common.constants import (
    CONDITIONS,
    FLOOR_FILTERS,
    MAX_LIST_LIMIT,
    OPTION_FILTERS,
    ROOM_TYPES,
    TRADE_TYPES,
)
from jibsa.providers.zigbang.service.common.room import room_filter_of
from jibsa.providers.zigbang.service.complex.listings import list_complex_listings

from typing import Annotated


@listings_app.callback()
def complex_listings_command(
    ctx: typer.Context,
    complex_id: Annotated[str | None, typer.Option('--complex', help='아파트·오피스텔 단지 ID (apt-… / officetel-…)')] = None,
    trade: Annotated[
        list[str] | None,
        typer.Option('--trade', help='거래 유형: 전세, 월세, 매매, 단기임대(오피스텔만). 반복하거나 쉼표로 구분. 기본 전체')
    ] = None,
    pyeong: Annotated[
        list[str] | None,
        typer.Option('--pyeong-id', metavar='<int>', help='평형 ID (complex 결과의 pyeongs[].pyeong_id, 아파트만. 아파트 매물의 pyeong_id 와 같은 번호). 반복하거나 쉼표로 구분 (OR)')
    ] = None,
    limit: Annotated[int | None, typer.Option(min=1, max=MAX_LIST_LIMIT, help='최대 결과 수. 기본 아파트 20, 오피스텔 15')] = None,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    room: Annotated[
        list[str] | None,
        typer.Option('--room', help=f"방 구조 (오피스텔만): {', '.join(ROOM_TYPES)}. 반복하거나 쉼표로 구분 (OR)")
    ] = None,
    manage_cost_min: Annotated[int | None, typer.Option(min=0, help='월 관리비 하한 (만원, 오피스텔만)')] = None,
    manage_cost_max: Annotated[int | None, typer.Option(min=0, help='월 관리비 상한 (만원, 오피스텔만)')] = None,
    no_manage_cost: Annotated[bool, typer.Option('--no-manage-cost', help='관리비 없는 매물만 (오피스텔만, 관리비 범위와 함께 못 씀)')] = False,
    area_min: Annotated[float | None, typer.Option(min=0, help='전용면적 하한 (㎡, 오피스텔만)')] = None,
    area_max: Annotated[float | None, typer.Option(min=0, help='전용면적 상한 (㎡, 오피스텔만)')] = None,
    area_pyeong_min: Annotated[float | None, typer.Option(min=0, help='면적 하한 (평, 오피스텔만)')] = None,
    area_pyeong_max: Annotated[float | None, typer.Option(min=0, help='면적 상한 (평, 오피스텔만)')] = None,
    floor: Annotated[
        list[str] | None,
        typer.Option('--floor', help=f"층 (오피스텔만): {', '.join(FLOOR_FILTERS)}. 반복하거나 쉼표로 구분 (OR)")
    ] = None,
    bathroom: Annotated[int | None, typer.Option(min=1, max=3, help='욕실 수 (오피스텔만). 1·2 는 정확히 그 수, 3 은 3개 이상')] = None,
    option: Annotated[
        list[str] | None,
        typer.Option('--option', help=f"옵션 (오피스텔만): {', '.join(OPTION_FILTERS)}. 반복하거나 쉼표로 구분 (AND)")
    ] = None,
    condition: Annotated[
        list[str] | None,
        typer.Option('--condition', help=f"시설 조건 (오피스텔만): {', '.join(CONDITIONS)}. 반복하거나 쉼표로 구분 (AND)")
    ] = None,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """단지 하나의 매물 목록 (직방 목록 순, 거리가 없다). 조건은 직방 서버에서 거른다.

    상세는 결과의 id 로 jibsa zigbang listing <id>. 아파트의 가격 범위(mixed_prices true) 줄은 가격이 묶음 최저가라
    매물별 가격은 jibsa zigbang catalog <catalog_id>.

    예: jibsa zigbang search listings --complex apt-68579 --trade 전세 --deposit-max 150000
        jibsa zigbang search listings --complex officetel-20227 --trade 월세 --rent-max 100 --option 침대 --condition 반려동물
    """
    if ctx.invoked_subcommand is not None:
        supplied = [
            name for name in ctx.params
            if (source := ctx.get_parameter_source(name)) is not None and source.name == 'COMMANDLINE'
        ]
        if supplied:
            raise typer.BadParameter(
                '유형별 검색 옵션은 room·apt·store·stay 뒤에 지정하세요. --complex 모드와 함께 사용할 수 없습니다',
            )
        return
    if complex_id is None:
        raise typer.BadParameter('--complex를 주거나 room·apt·store·stay 중 하나를 선택하세요', param_hint='--complex')
    # 단지 모드는 위치 인자가 아니라 --complex 옵션으로 받는다
    require_complex_id(complex_id, param_hint='--complex')
    pyeong_ids = split_ints(pyeong, '--pyeong-id')
    if limit is None:
        limit = 15 if complex_id.strip().startswith('officetel-') else 20
    with handle_errors(SOURCE):
        conditions = room_conditions(
            deposit_min=deposit_min,
            deposit_max=deposit_max,
            rent_min=rent_min,
            rent_max=rent_max,
            price_min=price_min,
            price_max=price_max,
            room=room,
            manage_cost_min=manage_cost_min,
            manage_cost_max=manage_cost_max,
            no_manage_cost=no_manage_cost,
            area_min=area_min,
            area_max=area_max,
            area_pyeong_min=area_pyeong_min,
            area_pyeong_max=area_pyeong_max,
            floor=floor,
            bathroom=bathroom,
            option=option,
            condition=condition,
            hints=COMPLEX_HINTS,
        )
    has_building_filters = bool(conditions.room_types) or any(
        value is not None and value != [] for value in room_filter_of(conditions).values()
    )
    if complex_id.strip().startswith('apt-') and has_building_filters:
        raise typer.BadParameter('관리비·방 구조·면적·층·욕실·옵션·시설 조건은 officetel-... 건물 ID 에만 사용할 수 있습니다')
    is_apt = complex_id.strip().startswith('apt-')
    given_trades = split_csv(trade, TRADE_TYPES, '--trade')
    apt_trade_notes: list[str] = []
    if is_apt and '단기임대' in given_trades:
        # search listings apt 처럼 조회 전에 알린다. 그대로 보내면 단기임대만일 때 안내 없이 0건이고
        # 단지가 있는지도 확인하지 않았다 (2026-10-10 실측: 없는 단지 ID 도 0건 성공)
        given_trades = [trade_type for trade_type in given_trades if trade_type != '단기임대']
        if not given_trades:
            raise typer.BadParameter(
                '아파트 단지에는 단기임대가 없습니다. 단기임대는 오피스텔 건물(officetel-…)에만 있습니다',
                param_hint='--trade',
            )
        apt_trade_notes.append(note('거래', f"아파트 단지에는 단기임대가 없어 {'·'.join(given_trades)}만 찾았습니다"))
    trade_types, trade_notes = infer_trade_types(
        given_trades,
        rent=rent_min is not None or rent_max is not None,
        price=price_min is not None or price_max is not None,
        deposit=deposit_min is not None or deposit_max is not None,
        # 보증금 조건만 주면 전세·월세·단기임대로 좁히는데, 아파트에는 단기임대가 없다
        allowed=APT_TRADE_TYPES if is_apt else None,
    )
    trade_notes = apt_trade_notes + trade_notes
    with handle_errors(SOURCE), ZigbangClient() as client:
        result = list_complex_listings(
            client,
            complex_id.strip(),
            conditions=conditions.model_copy(update={'trade_types': trade_types}),
            pyeong_ids=pyeong_ids,
            limit=limit,
        )
        emit(result, pretty, notes=trade_notes, fields=fields)
