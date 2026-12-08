"""네이버 `jibsa naver` 명령 묶음.

명령 모듈은 import 할 때 데코레이터로 등록되므로 새 명령 파일을 만들면 여기 import 에 더한다.
"""

from jibsa.cli.naver import (
    complex,
    listing,
    market_price,
    real_price,
    redevelopment,
    region_trend,
    regions,
    school,
    search,
)
from jibsa.cli.naver.common import app
from jibsa.cli.naver.hints import CHANGED_USAGE, USAGE_HINTS
from jibsa.cli.naver.search.common import search_app


app.add_typer(search_app, name='search')
