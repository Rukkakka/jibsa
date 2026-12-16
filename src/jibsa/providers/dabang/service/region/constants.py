"""위치 찾기의 안내 문구·이름 패턴·후보 수."""
import re

from jibsa.core.notes import UPDATE_MAYBE_NEEDED


# 같은 이름 후보를 에러에 몇 곳까지 보일지
AMBIGUOUS_CANDIDATES: int = 5
# 시·군·구 이름 ('강남구', '성남시', '양평군'). 다방 장소 검색은 시·군·구를 주지 않고 그 안의 동을 준다 (2026-10-25 실측).
# 낱말 하나를 볼 때는 '입구' 로 끝나는 역 이름을 거르는 `is_district_word` 를 쓴다
DISTRICT_PATTERN: re.Pattern[str] = re.compile(r'^[가-힣]+[구군시]$')
REGION_HINT: str = (
    "동 이름(예: '역삼동', 같은 이름이 여럿이면 '강남구 신사동'), 역 이름(예: '강남역'), 대학 이름(예: '홍익대학교')으로 "
    '찾거나 --lat/--lng 로 좌표를 주세요'
)
SCOPE_HINT: str = "'전국', 시·도 이름(예: '서울'), 시·군·구 이름(예: '강남구', '성남시 분당구') 중 하나를 주세요"
# 동도 범위로 받는 곳(단지 순위)의 안내
DONG_SCOPE_HINT: str = (
    "'전국', 시·도 이름(예: '서울'), 시·군·구 이름(예: '강남구', '성남시 분당구'), 동 이름(예: '역삼동', '강남구 신사동') 중 "
    '하나를 주세요'
)

NATIONAL_NAMES: frozenset[str] = frozenset({'전국', '전체', '대한민국'})

# 다방 장소 검색이 종류마다 주는 후보 수 상한 (2026-11-29 리뷰·재현: '신'·'자이'·'강남' 에서 종류마다 50곳)
LOC_SEARCH_MAX: int = 50
# 이름으로 위치를 찾을 때(resolve_places) 고르라고 보일 후보 수. '봉래동' 은 같은 이름·'○가' 동이 진주·부산 영도구·서울 중구 8곳이다 (2026-12-14 캡처)
PLACE_CANDIDATES: int = 10
# 동만 받는 명령(region-info·region-popular-listings·region-hot-places·search schools)과 역만 받는 명령(station-prices)의 찾지 못함·빈 검색어 hint
DONG_ONLY_HINT: str = "동 이름(예: '역삼동', 같은 이름이 여럿이면 '강남구 신사동')으로 찾으세요"
STATION_ONLY_HINT: str = "역 이름(예: '강남역')으로 찾으세요"
# 전국·시·도 이름을 위치로 받지 않을 때의 hint (받는 종류마다)
STATE_PLACE_HINT: str = "그 안의 동 이름(예: '역삼동')이나 역 이름(예: '강남역')으로 주거나, --lat/--lng 와 --radius 로 반경을 주세요"
STATE_DONG_HINT: str = "그 안의 동 이름(예: '역삼동')으로 주세요"
STATE_STATION_HINT: str = "역 이름(예: '강남역')으로 주세요"
# 장소 검색어가 비었을 때 (search locations)
LOCATIONS_QUERY_HINT: str = "동·역·대학·단지 이름을 주세요 (예: '역삼동', '강남역', '은마')"
# 이름 고르기에서 묻는 hint. {example} 은 첫 후보를 다시 줄 이름
PLACE_PICK_HINT: str = "후보 하나를 골라 그 이름 그대로 다시 주세요 (예: '{example}')"
PLACE_NEAR_HINT: str = "이름이 똑같은 곳이 아니라 대신 고르지 않았습니다. 맞으면 그 이름 그대로 다시 주세요 (예: '{example}')"
# 앞 낱말을 줬는데 역·대학이 그 동에 있는지 모를 때의 hint (예: '양평군 양평역'). {context} 는 앞 낱말, {example} 은 첫 후보를 다시 줄 이름
PLACE_CONTEXT_HINT: str = (
    "'{context}' 안의 곳인지 다방이 알려 주지 않아 대신 고르지 않았습니다. 후보의 노선·이름을 보고 맞으면 그 이름 그대로 다시 주세요 (예: '{example}')"
)
# 후보 목록이 다 오지 않았을 때 hint 끝에 붙이는 문장
PLACE_UNKNOWN_TEXT: str = f'다방 장소 검색 목록에 빈 항목이나 번호·좌표·전체 이름이 빈 후보가 와서 빠진 후보가 있을 수 있습니다. {UPDATE_MAYBE_NEEDED}'
PLACE_CAPPED_TEXT: str = f'다방 장소 검색은 종류마다 {LOC_SEARCH_MAX}곳까지만 줘서 빠진 후보가 있을 수 있습니다'
REGION_LIST_UNKNOWN_TEXT: str = f'다방 시·도·시·군·구 목록에 빈 항목이 와서 빠진 곳이 있을 수 있습니다. {UPDATE_MAYBE_NEEDED}'
