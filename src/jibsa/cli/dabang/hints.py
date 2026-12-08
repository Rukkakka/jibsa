"""다방 CLI 의 사용법 오류 힌트 표."""

from jibsa.cli.common.options import ChangedUsage, UsageHints, renamed_options


AREA_PYEONG_HINT: str = (
    '다방은 방 크기를 평으로만 거릅니다: --area-pyeong-{0}(room·villa)·--contract-area-pyeong-{0}(officetel)·'
    '--supply-area-pyeong-{0}(apt) (1평 = 3.3058㎡). 단지 매물(search listings --complex)은 면적 대신 --pyeong-id 로 평형을 고릅니다'
)
# 다른 소스 표현을 옮겨 쓴 사용법 오류의 힌트 (UsageHints). 이 명령에 없는 조건은 없다고 알린다
# 리뷰 오탐 (2026-12-02): 다른 소스의 옛 이름(`--room-count`·`--one-room-shape`)은 어느 소스에도 없는 이름이라 안내하지
# 않는다. 옛 안내는 값과 상관없이 하나로 나가 틀렸다 (docs/development/output-contract.md "입력 이름 규칙")
# 당근에 0.12.0 까지 있던 --city 는 이 명령에서 지금도 맞는 사용법을 알린다 (2026-12-03 사용자 결정)
LISTING_HINTS: UsageHints = UsageHints(
    by_value={
        '주차가능': '--condition 주차',
        '엘리베이터': '--condition 엘리베이터',
        '단기': '--condition 단기임대',
        '분리형원룸': '--condition 분리형',
        '복층형원룸': '--condition 복층',
        '오픈형원룸': '--room 원룸',
        '옥탑방': '--floor 옥탑',
        '지상': '--floor 1층,2층이상',
        '2개': '--room 투룸',
        '3개': '--room 쓰리룸',
        '4개이상': '--room 포룸이상',
        '단기임대': '--condition 단기임대 (다방 단기임대는 월세 매물에 붙는 표시다)',
        '반려동물': '다방에는 반려동물 조건이 없습니다. 반려동물은 jibsa zigbang search listings room --condition 반려동물 로 찾으세요',
        '반려동물가능': '다방에는 반려동물 조건이 없습니다. 반려동물은 jibsa zigbang search listings room --condition 반려동물 로 찾으세요',
        '전세대출': '다방에는 전세대출 조건이 없습니다. 융자는 listing 상세의 loan 으로 봅니다',
    },
    by_option={
        '--type': '다방은 매물 유형을 하위 명령으로 고릅니다: search listings room·villa·officetel·apt',
        '-t': '다방은 매물 유형을 하위 명령으로 고릅니다: search listings room·villa·officetel·apt',
        '--area-min': AREA_PYEONG_HINT.format('min'),
        '--area-max': AREA_PYEONG_HINT.format('max'),
        '--supply-area-min': AREA_PYEONG_HINT.format('min'),
        '--supply-area-max': AREA_PYEONG_HINT.format('max'),
        '--manage-cost-max': '다방은 관리비를 따로 거르지 않습니다. 월세+관리비 상한은 --rent-max 와 --rent-includes-manage-cost',
        '--manage-cost-min': '다방은 관리비를 따로 거르지 않습니다',
        '--no-manage-cost': '다방은 관리비를 따로 거르지 않습니다',
        '--option': '다방은 가전·가구 옵션으로 거르지 않습니다. 시설은 --condition 주차,엘리베이터',
        '--facility': '--condition 주차,엘리베이터',
        '--bathroom': '다방에는 욕실 수 조건이 없습니다',
        '--details': '다방 --details 는 search listings room·villa·officetel·apt 뒤에 줍니다. 단지 매물 상세는 jibsa dabang listing <id> 로 봅니다',
        '--sort': (
            '다방 동·역·대학 매물 목록은 다방 목록 순으로만 줍니다 (다방 웹에도 정렬이 없습니다). 단지 매물은 '
            'search listings --complex <단지 ID> --sort 로 정렬합니다'
        ),
        '--parking-min': '세대당 주차 대수(--parking-min)는 search listings officetel·apt 에서 1 이상의 정수로 줍니다. 주차 가능 여부는 --condition 주차',
        '--structure': '--condition 분리형 이나 --condition 복층',
        '--move-in': '다방에는 입주일 조건이 없습니다',
        '--move-in-now': '다방에는 입주일 조건이 없습니다',
        '--city': "같은 이름의 동이 여럿이면 구 이름을 붙이세요 (예: '강남구 신사동')",
    },
)
USAGE_HINTS: dict[str, UsageHints] = {
    'jibsa dabang search listings room': LISTING_HINTS,
    'jibsa dabang search listings villa': LISTING_HINTS,
    'jibsa dabang search listings officetel': LISTING_HINTS,
    'jibsa dabang search listings apt': LISTING_HINTS,
    'jibsa dabang search listings': LISTING_HINTS,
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
