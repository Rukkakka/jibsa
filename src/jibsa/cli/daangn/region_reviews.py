"""당근 `jibsa daangn region-reviews` 명령: 동·구 후기."""

import typer

from jibsa.cli.common.options import PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.daangn.common import REGION_ARGUMENT_HELP, SOURCE, app, complex_name_hint
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.review.constants import TOP_DEFAULT, TOP_MAX
from jibsa.providers.daangn.service.review.review import get_region_reviews

from typing import Annotated


@app.command('region-reviews')
def region_reviews_command(
    region: Annotated[str, typer.Argument(help=REGION_ARGUMENT_HELP)],
    top: Annotated[
        int,
        typer.Option('--limit', min=1, max=TOP_MAX, help='후기 많은 단지·건물 수 (동은 그 동의 단지·건물, 구의 단지는 당근 구 후기 페이지의 20곳까지)'),
    ] = TOP_DEFAULT,
    pretty: PrettyOption = None,
) -> None:
    """동네 거주 후기가 있는지·몇 개인지와 후기 많은 단지·건물, 구는 동별 후기 수. 후기 내용은 url 의 원 사이트에서."""
    with handle_errors(SOURCE), DaangnClient() as client, complex_name_hint(client, region):
        result = get_region_reviews(client, region, top=top)
        emit(result, pretty)
