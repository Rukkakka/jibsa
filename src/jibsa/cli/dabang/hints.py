"""다방 CLI 의 사용법 오류 힌트 표."""

from jibsa.cli.common.options import ChangedUsage, UsageHints, renamed_options
from jibsa.providers.dabang.service.common.constants import ListingKind


AREA_PYEONG_HINT: str = (
    '다방은 방 크기를 평으로만 거릅니다: --area-pyeong-{0}(room·villa)·--contract-area-pyeong-{0}(officetel)·'
    '--supply-area-pyeong-{0}(apt) (1평 = 3.3058㎡). 단지 매물(search listings --complex)은 면적 대신 --pyeong-id 로 평형을 고릅니다'
)
# 다른 소스 표현을 옮겨 쓴 사용법 오류의 힌트 (UsageHints). 이 명령에 없는 조건은 없다고 알린다
# 리뷰 오탐 (2026-12-02): 다른 소스의 옛 이름(`--room-count`·`--one-room-shape`)은 어느 소스에도 없는 이름이라 안내하지
# 않는다. 옛 안내는 값과 상관없이 하나로 나가 틀렸다 (docs/development/output-contract.md "입력 이름 규칙")
# 당근에 0.12.0 까지 있던 --city 는 이 명령에서 지금도 맞는 사용법을 알린다 (2026-12-03 사용자 결정)
STRUCTURE_ROOM_ONLY: str = '방 구조(분리형·복층) 조건은 jibsa dabang search listings room 의 --condition 분리형·복층 에만 있습니다'
ROOM_COUNT_ELSEWHERE: str = (
    '다방 원룸·투룸 목록(room)은 방을 원룸·투룸으로만 거릅니다. 방 3개 이상은 jibsa dabang search listings '
    'villa·officetel·apt 의 --room 쓰리룸·포룸이상 으로 찾습니다'
)
NO_FLOOR: str = '다방 오피스텔·아파트 목록에는 층 조건이 없습니다. 층은 jibsa dabang search listings room·villa 의 --floor 로 거릅니다'
APT_NO_PARKING: str = '다방 아파트 목록에는 주차 가능 조건이 없습니다. 단지 세대당 주차 대수는 --parking-min 으로 거릅니다'
APT_NO_ELEVATOR: str = '다방 아파트 목록에는 엘리베이터 조건이 없습니다'
COMPLEX_NO_FILTER: str = (
    '다방 단지 매물(--complex)은 --trade·--pyeong-id·보증금·월세·매매가 범위로만 거릅니다. 다른 조건은 jibsa dabang search '
    'listings room·villa·officetel·apt 에서 줍니다'
)
NO_OPTION: str = '다방은 가전·가구 옵션으로 거르지 않습니다'
NO_MOVE_IN: str = '다방에는 입주일 조건이 없습니다'
NO_FLOOR_RANGE: str = '다방에는 층 구간 조건이 없습니다. 2층부터는 --floor 2층이상'
NO_MANAGE_COST: str = '다방은 관리비를 따로 거르지 않습니다'
TYPE_HINT: str = '다방은 매물 유형을 하위 명령으로 고릅니다: search listings room·villa·officetel·apt'
HOUSEHOLD_APT_ONLY: str = '다방에서 세대수 조건은 아파트(search listings apt --household-min·--household-max)에만 있습니다'
NO_BALCONY_FILTER: str = '다방에는 베란다·테라스 조건이 없습니다'
PARKING_ELSEWHERE: str = '세대당 주차 대수(--parking-min)는 search listings officetel·apt 에서 1 이상의 정수로 줍니다. 주차 가능 여부는 --condition 주차'
OPTION_FACILITY: str = '다방은 가전·가구 옵션으로 거르지 않습니다. 시설은 --condition 주차,엘리베이터'
SORT_HINT: str = (
    '다방 동·역·대학 매물 목록은 다방 목록 순으로만 줍니다 (다방 웹에도 정렬이 없습니다). 단지 매물은 '
    'search listings --complex <단지 ID> --sort 로 정렬합니다'
)

# 다른 소스 이름이라 유형과 상관없이 맞는 안내 (단지 매물에도)
_OTHER_SOURCE_VALUES: dict[str, str] = {
    **dict.fromkeys(
        ('반려동물', '반려동물가능'),
        '다방에는 반려동물 조건이 없습니다. 반려동물은 jibsa zigbang search listings room --condition 반려동물 또는 '
        'jibsa peterpanz search listings room·villa·officetel·apt --condition 반려동물 로 찾으세요',
    ),
    # '전세자금대출'·'즉시입주가능'·'풀옵션'·'직거래'·'베란다/테라스' 는 피터팬 이름이다
    **dict.fromkeys(('전세대출', '전세자금대출', '대출가능'), '다방에는 전세대출 조건이 없습니다. 융자는 listing 상세의 loan 으로 봅니다'),
    **dict.fromkeys(('즉시입주', '즉시입주가능', '바로입주'), NO_MOVE_IN),
    '풀옵션': NO_OPTION,
    '직거래': (
        '다방에는 직거래 조건이 없습니다. 직거래는 jibsa daangn search listings --deal 직거래 또는 '
        'jibsa peterpanz search listings room·villa·officetel·store·apt --condition 직거래 로 찾으세요'
    ),
    **dict.fromkeys(('베란다/테라스', '베란다', '테라스'), NO_BALCONY_FILTER),
    '남향': '다방에는 방향 조건이 없습니다. 방향은 listing 상세의 direction 으로 봅니다',
}
# 네 유형이 같이 받는 값
_LIST_VALUES: dict[str, str] = {
    **_OTHER_SOURCE_VALUES,
    '단기': '--condition 단기임대',
    '단기임대': '--condition 단기임대 (다방 단기임대는 월세 매물에 붙는 표시다)',
    '오픈형원룸': '--room 원룸',
    '2개': '--room 투룸',
    '1.5룸': '다방에는 1.5룸 구분이 없습니다. 원룸은 --room 원룸',
}
_PARKING_ELEVATOR_VALUES: dict[str, str] = {'주차가능': '--condition 주차', '엘리베이터': '--condition 엘리베이터'}
# '반지층/지하' 와 층 구간은 피터팬·당근 이름이다
_FLOOR_RANGES: tuple[str, ...] = ('2층~5층', '6층~9층', '10층이상', '2~5층', '6~9층')
_FLOOR_VALUES: dict[str, str] = {
    '옥탑방': '--floor 옥탑', '지상': '--floor 1층,2층이상', '반지층/지하': '--floor 반지하',
    **dict.fromkeys(_FLOOR_RANGES, NO_FLOOR_RANGE),
}
_NO_FLOOR_VALUES: dict[str, str] = dict.fromkeys(('옥탑방', '지상', '반지층/지하', *_FLOOR_RANGES, '2층이상'), NO_FLOOR)
_STRUCTURE_ELSEWHERE_VALUES: dict[str, str] = dict.fromkeys(('분리형원룸', '복층형원룸', '분리형', '복층'), STRUCTURE_ROOM_ONLY)
# '쓰리룸이상' 은 피터팬 이름이다
_ROOM_COUNT_VALUES: dict[str, str] = {'3개': '--room 쓰리룸', '4개이상': '--room 포룸이상', '쓰리룸이상': '--room 쓰리룸,포룸이상'}
# 네 유형이 같이 받는 옵션 안내
_LIST_OPTIONS: dict[str, str] = {
    '--type': TYPE_HINT,
    '-t': TYPE_HINT,
    '--area-min': AREA_PYEONG_HINT.format('min'),
    '--area-max': AREA_PYEONG_HINT.format('max'),
    '--supply-area-min': AREA_PYEONG_HINT.format('min'),
    '--supply-area-max': AREA_PYEONG_HINT.format('max'),
    '--manage-cost-max': '다방은 관리비를 따로 거르지 않습니다. 월세+관리비 상한은 --rent-max 와 --rent-includes-manage-cost',
    '--manage-cost-min': NO_MANAGE_COST,
    '--no-manage-cost': NO_MANAGE_COST,
    '--bathroom': '다방에는 욕실 수 조건이 없습니다',
    '--details': '다방 --details 는 search listings room·villa·officetel·apt 뒤에 줍니다. 단지 매물 상세는 jibsa dabang listing <id> 로 봅니다',
    '--sort': SORT_HINT,
    '--move-in': NO_MOVE_IN,
    '--move-in-now': NO_MOVE_IN,
    '--building-age': '다방 사용승인 연차는 햇수 상한만 줍니다: --building-age-max (5년 이내면 5). 20년이상 같은 하한 조건은 없습니다',
    '--city': "같은 이름의 동이 여럿이면 구 이름을 붙이세요 (예: '강남구 신사동')",
}

LISTING_HINTS_BY_KIND: dict[ListingKind, UsageHints] = {
    # room: --condition 주차·엘리베이터·단기임대·분리형·복층, --room 원룸·투룸, --floor 있음, --parking-min 없음
    'room': UsageHints(
        by_value={
            **_LIST_VALUES, **_PARKING_ELEVATOR_VALUES, **_FLOOR_VALUES,
            '분리형원룸': '--condition 분리형', '복층형원룸': '--condition 복층',
            **dict.fromkeys(('3개', '4개이상', '쓰리룸', '포룸이상', '쓰리룸이상'), ROOM_COUNT_ELSEWHERE),
        },
        by_option={
            **_LIST_OPTIONS,
            '--household': HOUSEHOLD_APT_ONLY,
            '--option': OPTION_FACILITY,
            '--facility': '--condition 주차,엘리베이터',
            '--structure': '--condition 분리형 이나 --condition 복층',
            '--parking-min': PARKING_ELSEWHERE,
        },
    ),
    # villa: --condition 주차·엘리베이터·단기임대, --room 원룸·투룸·쓰리룸·포룸이상, --floor 있음, --parking-min 없음
    'villa': UsageHints(
        by_value={**_LIST_VALUES, **_PARKING_ELEVATOR_VALUES, **_FLOOR_VALUES, **_STRUCTURE_ELSEWHERE_VALUES, **_ROOM_COUNT_VALUES},
        by_option={
            **_LIST_OPTIONS,
            '--household': HOUSEHOLD_APT_ONLY,
            '--option': OPTION_FACILITY,
            '--facility': '--condition 주차,엘리베이터',
            '--structure': STRUCTURE_ROOM_ONLY,
            '--parking-min': PARKING_ELSEWHERE,
        },
    ),
    # officetel: --condition 주차·엘리베이터·단기임대, --room 4값, --floor 없음, --parking-min 있음
    'officetel': UsageHints(
        by_value={**_LIST_VALUES, **_PARKING_ELEVATOR_VALUES, **_NO_FLOOR_VALUES, **_STRUCTURE_ELSEWHERE_VALUES, **_ROOM_COUNT_VALUES},
        by_option={
            **_LIST_OPTIONS,
            '--household': HOUSEHOLD_APT_ONLY,
            '--option': OPTION_FACILITY,
            '--facility': '--condition 주차,엘리베이터',
            '--structure': STRUCTURE_ROOM_ONLY,
            '--floor': NO_FLOOR,
            '--parking-min': '세대당 주차 대수(--parking-min)는 1 이상의 정수로 줍니다. 주차 가능 여부는 --condition 주차',
        },
    ),
    # apt: --condition 단기임대·세안고, --room 4값, --floor 없음, --parking-min 있음, --household-*
    'apt': UsageHints(
        by_value={
            **_LIST_VALUES, **_NO_FLOOR_VALUES, **_STRUCTURE_ELSEWHERE_VALUES, **_ROOM_COUNT_VALUES,
            '주차가능': APT_NO_PARKING, '주차': APT_NO_PARKING, '엘리베이터': APT_NO_ELEVATOR,
        },
        by_option={
            **_LIST_OPTIONS,
            '--household': '다방 세대수는 숫자 범위로 줍니다: --household-min·--household-max (500세대 이상이면 --household-min 500)',
            '--option': NO_OPTION,
            '--facility': '다방 아파트 목록에는 주차 가능·엘리베이터 조건이 없습니다. 단지 세대당 주차 대수는 --parking-min 으로 거릅니다',
            '--structure': STRUCTURE_ROOM_ONLY,
            '--floor': NO_FLOOR,
            '--parking-min': '세대당 주차 대수(--parking-min)는 1 이상의 정수로 줍니다. 다방 아파트 목록에는 주차 가능 조건이 없습니다',
        },
    ),
}
# 단지 매물(search listings --complex 그룹)은 --trade·--pyeong-id·보증금·월세·매매가·--sort·--limit·--fields 만 받는다.
# 유형 조건 값을 권하지 않고 받는 조건을 알린다. --sort·--city 는 두지 않는다
# (--sort 는 이 명령에 있고, --city 의 동 이름 안내는 단지 ID 를 받는 이 명령과 맞지 않는다)
COMPLEX_LISTING_HINTS: UsageHints = UsageHints(
    by_value=_OTHER_SOURCE_VALUES,
    by_option={
        **dict.fromkeys(
            ('--condition', '--room', '--floor', '--facility', '--structure', '--household', '--building-age'), COMPLEX_NO_FILTER,
        ),
        '--option': NO_OPTION,
        '--manage-cost-max': NO_MANAGE_COST, '--manage-cost-min': NO_MANAGE_COST, '--no-manage-cost': NO_MANAGE_COST,
        '--parking-min': '세대당 주차 대수(--parking-min)는 jibsa dabang search listings officetel·apt 에서 줍니다. 단지 매물(--complex)에는 없습니다',
        '--type': TYPE_HINT,
        '-t': TYPE_HINT,
        '--area-min': AREA_PYEONG_HINT.format('min'),
        '--area-max': AREA_PYEONG_HINT.format('max'),
        '--supply-area-min': AREA_PYEONG_HINT.format('min'),
        '--supply-area-max': AREA_PYEONG_HINT.format('max'),
        '--bathroom': '다방에는 욕실 수 조건이 없습니다',
        '--details': '다방 --details 는 search listings room·villa·officetel·apt 뒤에 줍니다. 단지 매물 상세는 jibsa dabang listing <id> 로 봅니다',
        '--move-in': NO_MOVE_IN,
        '--move-in-now': NO_MOVE_IN,
    },
)
USAGE_HINTS: dict[str, UsageHints] = {
    'jibsa dabang search listings room': LISTING_HINTS_BY_KIND['room'],
    'jibsa dabang search listings villa': LISTING_HINTS_BY_KIND['villa'],
    'jibsa dabang search listings officetel': LISTING_HINTS_BY_KIND['officetel'],
    'jibsa dabang search listings apt': LISTING_HINTS_BY_KIND['apt'],
    'jibsa dabang search listings': COMPLEX_LISTING_HINTS,
}
# 옛 이름으로 부른 사용법 오류에 바뀐 사용법을 알린다 (jibsa.cli.usage.changed_usage_hint). 없앤 명령은 그룹 경로 뒤에 그 이름을 붙여 찾는다
CHANGED_USAGE: dict[str, ChangedUsage] = {
    'jibsa dabang search listings': ChangedUsage(by_option=renamed_options({'--pyeong': '--pyeong-id'})),
    'jibsa dabang search listings room': ChangedUsage(by_option=renamed_options({'--built-within': '--building-age-max'})),
    'jibsa dabang search listings villa': ChangedUsage(by_option=renamed_options({'--built-within': '--building-age-max'})),
    'jibsa dabang search listings officetel': ChangedUsage(by_option=renamed_options({
        '--area-pyeong-min': '--contract-area-pyeong-min',
        '--area-pyeong-max': '--contract-area-pyeong-max',
        '--built-within': '--building-age-max',
    })),
    'jibsa dabang search listings apt': ChangedUsage(by_option=renamed_options({
        '--area-pyeong-min': '--supply-area-pyeong-min',
        '--area-pyeong-max': '--supply-area-pyeong-max',
        '--households-min': '--household-min',
        '--households-max': '--household-max',
        '--built-within': '--building-age-max',
    })),
    'jibsa dabang search sales': ChangedUsage(by_option=renamed_options({'--state': '--status'})),
    'jibsa dabang sale-schedule': ChangedUsage(by_option=renamed_options({'--from': '--start-date'})),
    'jibsa dabang region-hot-places': ChangedUsage(
        by_option=dict.fromkeys(('--type', '-t'), '옵션 이름이 바뀌었습니다: --type(-t) → --guide'),
    ),
    'jibsa dabang hot-places': ChangedUsage('이 명령은 region-hot-places 로 이름이 바뀌었습니다 (예: jibsa dabang region-hot-places 역삼동)'),
    'jibsa dabang popular-listings': ChangedUsage(
        '이 명령은 region-popular-listings 로 이름이 바뀌었습니다 (예: jibsa dabang region-popular-listings 역삼동)',
    ),
    'jibsa dabang nearby': ChangedUsage(by_option=renamed_options({'--sale': '--presale'})),
    'jibsa dabang region-ranking': ChangedUsage(by_option=renamed_options({'--by': '--sort'})),
    'jibsa dabang real-price': ChangedUsage(by_option={
        **renamed_options({'--pyeong': '--pyeong-id'}),
        '--years': "옵션 이름이 바뀌었습니다: --years → --period (값은 다방 웹 실거래 탭의 '1년'·'3년', 예: --period 1년)",
    }),
    'jibsa dabang price-trend': ChangedUsage(by_option=renamed_options({'--pyeong': '--pyeong-id'})),
    'jibsa dabang nearby-complexes': ChangedUsage(by_option=renamed_options({'--pyeong': '--pyeong-id'})),
    'jibsa dabang neighborhood': ChangedUsage('이 명령은 region-info 로 이름이 바뀌었습니다 (예: jibsa dabang region-info 역삼동)'),
    'jibsa dabang trade-rankings': ChangedUsage('이 명령은 trade-ranking 으로 이름이 바뀌었습니다 (예: jibsa dabang trade-ranking)'),
}
