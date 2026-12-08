"""당근 `jibsa daangn` 명령 묶음.

명령 모듈은 import 할 때 데코레이터로 등록되므로 새 명령 파일을 만들면 여기 import 에 더한다.
"""

from jibsa.cli.daangn import (
    compare,
    complex,
    good_neighborhoods,
    listing,
    nearby_complexes,
    preschool,
    preschools,
    price_trend,
    real_price,
    region_popular_listings,
    region_real_price,
    region_reviews,
    school,
    search,
    trending_complexes,
)
from jibsa.cli.daangn.common import app
from jibsa.cli.daangn.hints import CHANGED_USAGE, USAGE_HINTS
from jibsa.cli.daangn.search.common import search_app


app.add_typer(search_app, name='search')
