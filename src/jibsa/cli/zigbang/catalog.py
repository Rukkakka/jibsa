"""직방 `jibsa zigbang catalog` 명령: 아파트 같은 호 묶음."""

import typer

from jibsa.cli.common.options import FieldsOption, PrettyOption
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.zigbang.common import SOURCE, app
from jibsa.providers.zigbang.api.client import ZigbangClient
from jibsa.providers.zigbang.service.apt.detail import get_catalog

from typing import Annotated


@app.command('catalog')
def catalog_command(
    catalog_id: Annotated[
        str,
        typer.Argument(help='아파트 매물 묶음 ID. search listings apt·search listings --complex <apt-…> 결과의 catalog_id 그대로 (예: 8260358-trade)')
    ],
    fields: FieldsOption = None,
    pretty: PrettyOption = None,
) -> None:
    """같은 호를 여러 중개사가 올린 아파트 매물 묶음(직방 웹 묶음 화면)의 매물 전부. 매물마다 가격·관리비·입주일 등 listing 상세와 같은 필드.

    검색 결과의 mixed_prices 가 true 면 가격이 묶음 최저가라, 매물별 가격을 이 명령 한 번으로 본다 (매물은 20건마다 요청 1회,
    다 받은 뒤 호 정보 요청 1회를 더 해 호의 직방시세·공시가격·분양가를 붙인다. 호 정보를 못 받으면 그 값만 null 이고 [실패] 로 알린다).

    예: jibsa zigbang catalog 8260358-trade --fields id,price_manwon,floor,move_in
    """
    # 묶음 ID 형식은 서비스(`parse_catalog_id`)가 요청 전에 검사해 INVALID_ARGUMENT 로 낸다
    with handle_errors(SOURCE), ZigbangClient() as client:
        result = get_catalog(client, catalog_id.strip())
        emit(result, pretty, fields=fields)
