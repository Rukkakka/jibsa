"""위치 찾기의 안내 문구."""
from jibsa.core.geo import DEFAULT_RADIUS_KM
from jibsa.providers.peterpanz.service.common.constants import STATION_RADIUS_KM


NATIONAL_NAME: str = '전국'

NOT_FOUND_HINT: str = (
    '피터팬은 법정동·역·대학 이름으로 찾습니다 (구·행정동·도로명·지번 주소로는 찾지 못합니다). --lat/--lng 로 찾을 수도 있습니다'
)
AMBIGUOUS_HINT: str = (
    "피터팬은 같은 이름의 곳을 대신 고르지 않습니다. 후보 이름 하나를 그대로 넣거나(동은 시·구를 붙여 예: '강남구 신사동') "
    '--lat/--lng 로 찾으세요'
)
# REGION_AMBIGUOUS 의 `candidates` 에 싣는 후보 수. 짧은 검색어('동' 은 3,775곳)는 다 실으면 맥락만 차지한다
AMBIGUOUS_CANDIDATES_SHOWN: int = 10
# 후보를 잘랐을 때만 hint 끝에 붙인다 (`.format(shown=보인 수, query=그 후보를 준 검색어)`). 번호 없는 후보뿐일 때는
# search locations 에 그 후보가 없어 붙이지 않는다
MORE_CANDIDATES_HINT: str = (
    ". 후보는 앞의 {shown}곳만 보였습니다. 더 긴 이름으로 찾거나 jibsa peterpanz search locations '{query}' --limit 100 으로 더 보세요"
)
# 후보 이름이 모두 다른데 그중 하나가 검색어와 같아 그 이름을 다시 넣어도 같은 에러일 때 (`.format(query=검색어, name=조사를 붙인 검색어)`,
# 주소를 모르는 동). 번호 있는 다른 후보가 있으면 뒤에 `OTHER_CANDIDATES_HINT` 를 붙인다
NAME_SAME_AS_QUERY_HINT: str = (
    "후보 {name} 이름이 검색어와 같아 이름으로는 고를 수 없습니다. 그곳은 jibsa peterpanz search locations '{query}' 결과의 "
    '좌표를 --lat/--lng 로 주세요'
)
OTHER_CANDIDATES_HINT: str = '. 번호가 있는 다른 후보는 이름 그대로 넣으면 됩니다'
# 같은 이름의 후보 중 번호 없는 후보가 있어 하나로 고를 수 없을 때
UNNUMBERED_AMBIGUOUS_HINT: str = (
    '피터팬이 같은 이름의 곳을 더 주었지만 번호가 없어 jibsa 가 그곳으로 찾을 수 없습니다. '
    '찾던 곳이 번호 있는 후보면 그 이름 그대로 넣고, 아니면 --lat/--lng 로 찾으세요'
)
# 같은 이름의 후보가 모두 번호 없이 왔을 때 (번호 있는 후보와 함께 오면 `UNNUMBERED_AMBIGUOUS_HINT`)
UNNUMBERED_ONLY_HINT: str = (
    '피터팬이 같은 이름의 곳을 주었지만 번호가 없어 jibsa 가 그곳으로 찾을 수 없습니다 (search locations 결과에도 없습니다). '
    '--lat/--lng 로 찾으세요'
)
# 이름이 같은 후보가 둘 이상이라 이름으로는 가를 수 없을 때 (`.format(query=검색어)`). 뒤에 아래 두 문장을 상황에 따라 붙인다.
# 후보 수는 넣지 않는다: 번호 없는 후보가 끼면 message 는 'N곳 이상' 이라 보인 후보 수와 어긋난다
SAME_NAME_HINT: str = (
    "후보의 이름이 같아 이름으로는 가를 수 없습니다. jibsa peterpanz search locations '{query}' 결과에서 곳마다 "
    '좌표를 볼 수 있습니다. 그 좌표를 --lat/--lng 로 주세요'
)
SAME_NAME_STATION_HINT: str = (
    f' (좌표 검색은 반경 {DEFAULT_RADIUS_KM:g}km 라, 피터팬 역 범위(약 {STATION_RADIUS_KM * 1000:g}m)에 맞추려면 --radius {STATION_RADIUS_KM:g})'
)
SAME_NAME_UNNUMBERED_HINT: str = ' (피터팬이 번호 없이 준 곳은 search locations 결과에도 없습니다)'
# 이름이 검색어와 다른 후보 중 이름이 같은 것이 보일 때 `AMBIGUOUS_HINT` 뒤에 붙인다 (`.format(name=보이는 첫 겹친 이름)`)
DUPLICATE_NAME_HINT: str = (
    ". 이름이 같은 후보(예: '{name}')는 이름으로 가를 수 없습니다. jibsa peterpanz search locations '{name}' 결과의 좌표를 "
    '--lat/--lng 로 주세요'
)
# 보이는 겹친 후보에 역이 있어 노선을 붙였을 때 (`SAME_NAME_STATION_HINT` 뒤에 붙인다)
LINE_NOT_IN_NAME_HINT: str = '. 괄호 안 노선은 곳을 가르려고 붙인 것이라 이름에 넣지 않습니다'
# 시·구를 붙인 역·대학 이름이라 못 찾았을 때 (`.format(name=후보 이름)`)
QUALIFIED_PLACE_HINT: str = "피터팬은 역·대학을 시·구 없이 이름으로만 찾습니다. '{name}' 만 넣고 매물의 주소가 맞는지 확인하세요"
# 위와 같은데 그 이름의 곳이 둘 이상이라 이름만 넣어도 다시 모호할 때 (`.format(name=후보 이름)`). 뒤에 `SAME_NAME_STATION_HINT`·
# `SAME_NAME_UNNUMBERED_HINT` 를 상황에 따라 붙인다
QUALIFIED_SAME_NAME_HINT: str = (
    "피터팬은 역·대학을 시·구 없이 이름으로만 찾는데, 이름이 '{name}' 인 곳이 둘 이상이라 이름으로는 가를 수 없습니다. "
    "jibsa peterpanz search locations '{name}' 결과에서 곳마다 좌표를 볼 수 있습니다. 그 좌표를 --lat/--lng 로 주고 매물의 주소가 맞는지 확인하세요"
)
# 앞에 붙인 시·도·구에 맞는 동이 없어 다른 동을 보일 때 붙인다 (`.format(qualifiers=앞 낱말)`). '강남 신사동' 처럼 줄인 구 이름도 맞지
# 않는 것으로 보므로 다른 지역이라고 단정하지 않는다
ELSEWHERE_DONG_HINT: str = (
    ". 앞에 붙인 '{qualifiers}' 에 맞는 동을 찾지 못해, 찾은 동은 다른 지역일 수 있습니다. 찾던 곳이 맞는지 확인하세요"
)
# 시·구를 붙였는데 이름이 같거나 그 낱말로 시작하는 역·대학을 후보로 보일 때 안내 끝에 붙인다. 역·대학 후보에는 주소가 없어 시·구를 견줄 수 없다
UNCHECKED_QUALIFIER_HINT: str = '. 역·대학은 앞에 붙인 시·구가 맞는지 가릴 수 없으니 매물의 주소가 맞는지 확인하세요'
# 아파트 검색이 이름을 못 찾을 때 단지 번호로 찾는 길
APT_COMPLEX_HINT: str = (
    '단지 안 매물은 jibsa peterpanz search locations <단지 이름> 의 complexes.items[].complex_id 를 search listings apt --complex 로 주세요'
)
NOT_SUPPORTED_HINT: str = '법정동·역·대학 이름(예: 역삼동, 강남역)이나 --lat/--lng 로 찾으세요'
# 장소·단지 후보 검색어가 비었을 때 (search locations)
LOCATIONS_QUERY_HINT: str = "동·역·대학·단지 이름을 주세요 (예: '신림동', '신림역', '관악드림타운')"
