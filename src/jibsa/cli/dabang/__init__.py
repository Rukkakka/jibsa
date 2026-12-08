"""다방 `jibsa dabang` 명령 묶음.

명령 모듈은 import 할 때 데코레이터로 등록되므로 새 명령 파일을 만들면 여기 import 에 더한다.
"""

from jibsa.cli.dabang import (
    complex,
    listing,
    nearby,
    nearby_complexes,
    price_trend,
    real_price,
    region_hot_places,
    region_info,
    region_popular_listings,
    region_ranking,
    sale,
    sale_schedule,
    school,
    search,
    station_prices,
    trade_ranking,
    trending_complexes,
)
from jibsa.cli.dabang.common import app
from jibsa.cli.dabang.hints import CHANGED_USAGE, USAGE_HINTS
from jibsa.cli.dabang.search.common import search_app


app.add_typer(search_app, name='search')
