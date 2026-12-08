"""다방 `jibsa dabang search listings --complex` 단지 매물 (그룹 콜백)."""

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
from jibsa.cli.dabang.common import SOURCE, one, require_complex_id
from jibsa.cli.dabang.search.listings.common import (
    LimitOption,
    listings_app,
    validate_listing_ranges,
)
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import (
    DEFAULT_LIST_LIMIT,
    TRADE_TYPES_BY_KIND,
)
from jibsa.providers.dabang.service.common.models import DabangListingConditions
from jibsa.providers.dabang.service.complex.constants import (
    COMPLEX_SORT_BY_LABEL,
    DEFAULT_COMPLEX_SORT,
)
from jibsa.providers.dabang.service.complex.listings import list_complex_listings

from typing import Annotated


@listings_app.callback()
def complex_listings_command(
    ctx: typer.Context,
    complex_id: Annotated[str | None, typer.Option('--complex', help='아파트·오피스텔 단지 ID (28자리)')] = None,
    pyeong: Annotated[
        list[str] | None,
        typer.Option('--pyeong-id', metavar='<int>', help='평형 번호 (complex 결과의 pyeongs[].pyeong_id). 반복하거나 쉼표로 구분 (OR). 기본 전체'),
    ] = None,
    trade: Annotated[list[str] | None, typer.Option('--trade', help='거래 유형: 월세, 전세, 매매. 반복하거나 쉼표로 구분. 기본 전체')] = None,
    deposit_min: DepositMinOption = None,
    deposit_max: DepositMaxOption = None,
    rent_min: RentMinOption = None,
    rent_max: RentMaxOption = None,
    price_min: PriceMinOption = None,
    price_max: PriceMaxOption = None,
    sort: Annotated[
        list[str] | None,
        typer.Option('--sort', help=(
            f"단지 매물 순서 (다방 웹 단지 매물 정렬): {', '.join(COMPLEX_SORT_BY_LABEL)}. 기본 {DEFAULT_COMPLEX_SORT}. "
            '다방이 정렬한 순서 그대로 준다'
        )),
    ] = None,
    limit: LimitOption = DEFAULT_LIST_LIMIT,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """단지 하나의 매물 (기본 다방 랭킹순, --sort 로 다방 웹 정렬). 조건은 다방 서버가 거른다. 상세는 결과의 id 로
    jibsa dabang listing <id>.

    예: jibsa dabang search listings --complex 58291f830ff9bd73a07ca123c632 --trade 전세
        jibsa dabang search listings --complex 58291f830ff9bd73a07ca123c632 --trade 매매 --sort 낮은가격순
    """
    if ctx.invoked_subcommand is not None:
        supplied = [
            name for name in ctx.params
            if (source := ctx.get_parameter_source(name)) is not None and source.name == 'COMMANDLINE'
        ]
        if supplied:
            raise typer.BadParameter('유형별 검색 옵션은 room·villa·officetel·apt 뒤에 주세요. --complex 와 함께 쓸 수 없습니다')
        return
    if complex_id is None:
        raise typer.BadParameter('--complex 를 주거나 room·villa·officetel·apt 중 하나를 고르세요', param_hint='--complex')
    value = require_complex_id(complex_id, '--complex')
    space_seqs = split_ints(pyeong, '--pyeong-id')
    chosen_sort = one(sort, tuple(COMPLEX_SORT_BY_LABEL), '--sort', DEFAULT_COMPLEX_SORT)
    validate_listing_ranges(
        ('deposit', deposit_min, deposit_max),
        ('rent', rent_min, rent_max),
        ('price', price_min, price_max),
    )
    trade_types, trade_notes = infer_trade_types(
        split_csv(trade, TRADE_TYPES_BY_KIND['apt'], '--trade'),
        rent=rent_min is not None or rent_max is not None,
        price=price_min is not None or price_max is not None,
        deposit=deposit_min is not None or deposit_max is not None,
        allowed=TRADE_TYPES_BY_KIND['apt'],
    )
    with handle_errors(SOURCE), DabangClient() as client:
        conditions = DabangListingConditions(
            trade_types=trade_types,
            deposit_min=deposit_min,
            deposit_max=deposit_max,
            rent_min=rent_min,
            rent_max=rent_max,
            price_min=price_min,
            price_max=price_max,
        )
        result = list_complex_listings(
            client, value, conditions=conditions, space_seqs=space_seqs, sort=chosen_sort, limit=limit,
        )
        emit(result, pretty, notes=trade_notes, fields=fields)
