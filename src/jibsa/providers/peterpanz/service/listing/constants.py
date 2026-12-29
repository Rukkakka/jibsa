"""매물 검색(search listings)의 상수: 한 번에 받는 쪽 수와 안내 문구."""
from jibsa.core.notes import UPDATE_MAYBE_NEEDED
from jibsa.providers.peterpanz.service.common.constants import PAGE_SIZE


# 한 번 부를 때 받는 쪽 수. 쪽이 50줄이면 --limit 200 과 반경 밖 제외까지 넉넉하다. 아파트 지도는 2쪽부터 쪽이 50 − 광고 수라
# 광고가 26건 이상이면 8쪽으로 200줄에 못 닿는다. 그때는 예산을 다 쓴 것으로 보고 [일부]·next 로 이어 받게 한다 (`search_listings`)
PAGE_BUDGET: int = 8

# --sort 이름 → `limit_notes` 가 '○○ 순으로' 로 잇는 정렬 이름. 단지 매물은 정렬을 고를 수 없고 웹 단지 화면이 섞은 순서다
ORDER_TEXTS: dict[str, str] = {'최신순': '피터팬 최신', '기본순': '피터팬 기본'}
COMPLEX_SORT: str = '기본순'
COMPLEX_ORDER_TEXT: str = '피터팬 단지 화면'

SHUFFLED_ORDER_NOTE: str = '기본순은 피터팬이 섞은 순서라 같은 검색을 다시 하면 순서가 바뀝니다'
# 단지 매물은 --sort 를 고를 수 없어 '기본순은' 이라고 하지 않는다
COMPLEX_SHUFFLED_ORDER_NOTE: str = '단지 매물은 피터팬 단지 화면처럼 섞은 순서라 같은 단지를 다시 찾으면 순서가 바뀝니다'
# 위 두 안내의 끝말. 끝까지 받았거나 순서 번호가 없어 이어 받을 위치(`next`)가 없을 때는 붙이지 않는다
SHUFFLED_RESUME_SUFFIX: str = ' (--next 로 이어 받으면 같은 순서를 이어 갑니다)'
AD_FILLS_PAGE_NOTE: str = (
    f'피터팬 광고 칸이 첫 쪽 {PAGE_SIZE}칸을 모두 채워 일반 매물 앞부분 일부를 받지 못했을 수 있습니다'
)
FIRST_PAGE_MISSING_NOTE: str = f'피터팬이 첫 쪽 매물 목록을 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'
RESUME_PAGE_MISSING_NOTE: str = f'피터팬이 이어 받을 쪽 매물 목록을 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'
# 이 호출이 2쪽부터 받은 쪽의 목록이 빠졌을 때 (`.format(page=쪽 번호)`). 요청이 예외로 실패하면 `lookup_failure_note` 를 쓴다
MIDDLE_PAGE_MISSING_NOTE: str = (
    f'피터팬이 {{page}}쪽 매물 목록을 주지 않아 받은 데까지만 냈습니다. --next 로 그 쪽부터 다시 받으세요. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'
)
# 끝까지 넘겼는데(덜 온 쪽의 모자란 줄까지 센 자리 수가 totalCount 에 닿음) 지나간 줄이 서버 totalCount 보다 적을 때
# (`.format(total=서버 수, rows=지나간 줄 수)`). 견주는 수는 마지막으로 받은 totalCount 다. 받는 사이 늘고 주는 것은 따라가고, totalCount 는 받은 줄 수와 맞아 왔으므로(2026-12-23 실측) 그래도 어긋나면 응답이 바뀐 것이다
SHORT_END_NOTE: str = (
    f'피터팬이 매물을 {{total}}건이라 했지만 목록이 {{rows}}건에서 끝났습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'
)
# 줄이 온 응답의 totalCount 가 그때까지 받은 줄 수보다 작을 때 (0 포함. `.format(total=서버 수, rows=그때까지의 줄 수)`). 그 수는 total 과
# 끝 판정에 쓰지 않는다. 줄이 없는 끝을 지난 쪽의 수가 지나간 줄보다 작은 것은 0 이어도 받는 사이 매물이 내려간 것이라 알리지 않는다
COUNT_TOO_SMALL_NOTE: str = (
    f'피터팬이 매물을 {{total}}건이라 했지만 목록에 {{rows}}건 이상이 와 그 수를 쓰지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'
)
# 매물 번호(hidx)가 null 인 매물을 뺐을 때 (`.format(count=수)`). 번호 없이는 주소·상세를 만들 수 없다
UNNUMBERED_NOTE: str = f'피터팬이 매물 번호를 주지 않은 매물 {{count}}건을 뺐습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'
# 한 번 부른 안에서 같은 매물이 다시 왔을 때 (`.format(count=수)`). 받는 사이 새 매물이 올라오면 목록이 밀려 앞 쪽의 매물이 다음 쪽에 또 온다
REPEATED_NOTE: str = '피터팬 목록에 다시 온 같은 매물 {count}건을 뺐습니다'
# 읽지 않는 묶음의 매물 수를 알리는 틀 (`.format(count=수)`). 그 매물도 서버 totalCount 에는 들어 있다
# (아파트 지도 밖에 온 광고 묶음 `agencyApt` 의 매물도 여기에 세는데, 그것은 totalCount 에 들지 않는다고 본다)
UNREAD_SECTIONS_NOTE: str = '피터팬 웹 일반 목록에 없는 묶음의 매물 {count}건은 넣지 않았습니다'
UNREAD_SECTIONS_NOTE_COMPLEX: str = '피터팬 단지 화면이 그리지 않는 묶음(THE 클린매물 등)의 매물 {count}건은 넣지 않았습니다'
NO_ORDER_ID_NOTE: str = f'피터팬이 섞기 순서 번호를 주지 않아 1쪽 뒤를 받을 수 없습니다 (이어 받기도 같습니다). {UPDATE_MAYBE_NEEDED}'
# 순서 번호가 없는데 --limit 이 1쪽 중간에서 끝났을 때. 1쪽의 남은 매물은 --limit 을 늘리면 받는다
NO_ORDER_ID_FIRST_PAGE_NOTE: str = (
    f'피터팬이 섞기 순서 번호를 주지 않아 이어 받을 수 없습니다. --limit 을 {PAGE_SIZE}까지 늘리면 첫 쪽의 매물까지 받습니다. '
    f'{UPDATE_MAYBE_NEEDED}'
)
NO_ORDER_ID_SORT_HINT: str = '--sort 최신순으로 찾으면 이어 받을 수 있습니다'
EMPTY_COMPLEX_NOTE: str = (
    '피터팬에 이 단지 매물이 없습니다. 피터팬은 없는 단지 번호에도 빈 목록을 주므로, 번호가 맞는지 '
    'jibsa peterpanz search locations 의 complexes 로 확인하세요'
)
