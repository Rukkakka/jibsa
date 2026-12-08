"""네이버 `jibsa naver listing` 명령: 매물 상세."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.naver.common import NUMBER_PATTERN, SOURCE, app
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.listing.detail import get_listing

from typing import (
    Annotated,
)


@app.command('listing')
def listing_command(
    listing_id: Annotated[str, typer.Argument(help='매물 ID (search listings 결과의 id)')],
    pretty: PrettyOption = None,
) -> None:
    """매물 상세 (가격·면적·층·방향·입주일·관리비·시설). 사진·상세 설명·문의는 url 의 원 사이트에서."""
    # 단지 번호처럼 붙여 넣은 공백을 떼고 먼저 검사한다. 요청 모델의 pattern 검사에 맡기면 영어 오류가 나온다
    listing_id = listing_id.strip()
    if NUMBER_PATTERN.fullmatch(listing_id) is None:
        raise typer.BadParameter('매물 ID 는 숫자입니다 (search listings 결과의 id)', param_hint='listing_id')
    with handle_errors(SOURCE), NaverClient() as client:
        detail = get_listing(client, listing_id)
        emit(detail, pretty)
