"""다방 `jibsa dabang listing` 명령: 매물 상세."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.listing.constants import (
    LISTING_ID_PATTERN,
    LISTING_NUMBER_PATTERN,
)
from jibsa.providers.dabang.service.listing.detail import get_listing

from typing import Annotated


@app.command('listing')
def listing_command(
    listing_id: Annotated[
        str,
        typer.Argument(help='다방 매물 ID (검색 결과의 id, 24자리) 또는 다방 화면의 매물번호 (listing_number, 숫자)'),
    ],
    pretty: PrettyOption = None,
) -> None:
    """매물 상세 (가격·관리비와 포함 항목·면적·층·방향·입주일·주차·옵션·건물 용도). 사진·설명·문의는 url 의 원 사이트에서.

    예: jibsa dabang listing 6abb32f72f9f803f9c6f3830
        jibsa dabang listing 59136486
    """
    value = listing_id.strip()
    if LISTING_ID_PATTERN.fullmatch(value) is None and LISTING_NUMBER_PATTERN.fullmatch(value) is None:
        raise typer.BadParameter(
            f"다방 매물 ID·매물번호 형식이 아닙니다: '{listing_id}'. 검색 결과의 id(24자리)나 listing_number 를 그대로 주세요",
            param_hint='listing_id',
        )
    with handle_errors(SOURCE), DabangClient() as client:
        detail = get_listing(client, value)
        emit(detail, pretty)
