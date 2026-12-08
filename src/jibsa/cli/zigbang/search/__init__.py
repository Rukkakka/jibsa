"""직방 `jibsa zigbang search` 명령 묶음: 장소 후보·단지 찾기와 `search listings` 그룹.

명령 모듈은 import 할 때 데코레이터로 등록되므로 새 명령 파일을 만들면 여기 import 에 더한다.
"""

from jibsa.cli.zigbang.search import complexes, listings, locations
from jibsa.cli.zigbang.search.common import search_app
from jibsa.cli.zigbang.search.listings.common import listings_app


search_app.add_typer(listings_app, name='listings')
