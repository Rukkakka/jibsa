"""직방 `jibsa zigbang` 명령 묶음.

명령 모듈은 import 할 때 데코레이터로 등록되므로 새 명령 파일을 만들면 여기 import 에 더한다.
"""

from jibsa.cli.zigbang import (
    catalog,
    complex,
    listing,
    price_trend,
    real_price,
    region_info,
    region_ranking,
    region_real_price,
    search,
)
from jibsa.cli.zigbang.common import app
from jibsa.cli.zigbang.hints import CHANGED_USAGE, USAGE_HINTS
from jibsa.cli.zigbang.search.common import search_app


app.add_typer(search_app, name='search')
