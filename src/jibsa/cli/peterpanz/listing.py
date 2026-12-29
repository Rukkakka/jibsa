"""피터팬 `jibsa peterpanz listing` 명령: 매물 상세."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.peterpanz.common import SOURCE, app
from jibsa.providers.peterpanz.api.client import PeterpanzClient
from jibsa.providers.peterpanz.service.common.constants import LISTING_ID_PATTERN
from jibsa.providers.peterpanz.service.listing.detail import get_listing

from typing import Annotated


@app.command('listing')
def listing_command(
    listing_id: Annotated[
        str,
        typer.Argument(help='피터팬 매물 번호 (search listings 결과의 id, 예 20324788)'),
    ],
    pretty: PrettyOption = None,
) -> None:
    """피터팬 매물 상세 (요청 1회). 웹 상세 페이지의 표에서 관리비 포함 항목·입주 가능일·건축물 용도·시설을 읽는다.

    거래가 끝났거나 비공개·없는 매물은 LISTING_UNAVAILABLE.

    예: jibsa peterpanz listing 20324788
    """
    value = listing_id.strip()
    if LISTING_ID_PATTERN.fullmatch(value) is None:
        raise typer.BadParameter(
            f"피터팬 매물 번호 형식이 아닙니다: '{listing_id}'. 검색 결과의 id(숫자)를 그대로 주세요",
            param_hint='listing_id',
        )
    with handle_errors(SOURCE), PeterpanzClient() as client:
        emit(get_listing(client, value), pretty)
