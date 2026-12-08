"""당근 `jibsa daangn region-popular-listings` 명령: 동·구 인기 매물."""

import typer

from jibsa.cli.common.options import FieldsOption, PrettyOption, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import SOURCE, app
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.popular.constants import (
    POPULAR_MAX_LIMIT,
    POPULAR_PROPERTY_TYPES,
)
from jibsa.providers.daangn.service.popular.popular import list_popular_listings
from jibsa.providers.daangn.service.region.area import resolve_dong

from typing import Annotated


@app.command('region-popular-listings')
def popular_listings_command(
    region: Annotated[str, typer.Argument(help='동 이름 (예: 역삼동). 순위는 그 동이 속한 구 전체다 (구가 없는 세종은 그 동 안)')],
    property_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=f"{', '.join(POPULAR_PROPERTY_TYPES)} 중 하나 (당근 웹 순위 화면이 받는 종류). 기본 전체")
    ] = None,
    limit: Annotated[
        int, typer.Option(min=1, max=POPULAR_MAX_LIMIT, help=f'조회할 매물 수 (제외 전). 웹처럼 {POPULAR_MAX_LIMIT}위까지')
    ] = POPULAR_MAX_LIMIT,
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """구 전체에서 조회수 많은 매물 순위 (당근 웹처럼 30위까지). 요청 2회.

    예: jibsa daangn region-popular-listings 역삼동 -t 원룸
    """
    # 하나만 받지만 목록으로 받는다. 한 값 옵션을 두 번 주면 공통 층 `repeated_option`(cli/usage.py)이 요청 전에 막지만 list 옵션은
    # 세지 않아, 두 개 이상이 이 함수까지 와 아래 전용 문구로 알릴 수 있다 (2026-11-12 리뷰, 2026-11-20 고침. 당근의 다른 명령 -t 는 반복을 받는다)
    property_types = split_csv(property_type, POPULAR_PROPERTY_TYPES, '--type')
    if len(property_types) > 1:
        # 웹 순위 화면은 URL 로 종류 하나만 받아 부른다 (salesTypes:[종류]). 여러 종류를 한 순위로 섞어 보여 주는 화면은 없다
        raise typer.BadParameter('매물 종류는 하나만 받습니다 (당근 웹 순위 화면은 종류 하나로 열린다)', param_hint='--type')
    with handle_errors(SOURCE), DaangnClient() as client:
        result = list_popular_listings(
            client, resolve_dong(client, region), property_type=property_types[0] if property_types else None, limit=limit,
        )
        emit(result, pretty, fields=fields)
