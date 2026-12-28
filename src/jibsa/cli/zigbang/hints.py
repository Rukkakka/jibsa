"""직방 사용법 오류 힌트 표."""

from jibsa.cli.common.options import ChangedUsage, UsageHints, renamed_options
from jibsa.providers.zigbang.service.common.constants import (
    CONDITIONS,
    FLOOR_FILTERS,
    OPTION_FILTERS,
    ROOM_TYPES,
)


NO_DIRECT_DEAL: str = (
    '직방에는 직거래 조건이 없습니다. 직거래는 jibsa daangn search listings --deal 직거래 또는 '
    'jibsa peterpanz search listings room·villa·officetel·store·apt --condition 직거래 로 찾으세요'
)
NO_BALCONY_FILTER: str = '직방에는 베란다·테라스 조건이 없습니다'
NO_HOUSEHOLD_FILTER: str = (
    '직방에는 세대수 조건이 없습니다. 세대수는 jibsa naver search listings·jibsa daangn search listings·jibsa dabang search listings apt 의 '
    '--household-min·--household-max 또는 jibsa peterpanz search listings apt --household 로 거릅니다'
)
_HOUSEHOLD_OPTIONS: tuple[str, ...] = ('--household', '--household-min', '--household-max')
# room·--complex 에 다른 소스 표현을 옮겨 쓴 사용법 오류의 힌트 (UsageHints). 이 명령의 다른 옵션 값과, 뜻이 같은 다른 소스
# 표현이다 (당근 --condition 반려동물가능·대출가능, --structure 오픈형, --room 2개, 네이버 --move-in 바로입주·--facility,
# 피터팬 --room 쓰리룸이상·1.5룸, --floor 반지층/지하·2층~5층·6층~9층·10층이상·2~5층·6~9층·2층이상, --condition 전세자금대출·
# 즉시입주가능·풀옵션·직거래·베란다/테라스)
# 리뷰 오탐 (2026-12-02): room 은 평(--area-pyeong-*)·㎡(--area-*) 를 둘 다 받아 APT_HINTS 의 '면적은 ㎡ 로 주세요' 안내를 두지 않는다.
# 다방 이름(--supply-area-pyeong-* 등)은 표에 없으면 일반 안내가 그 이름이 있는 다방 명령을 알린다
# 당근에 0.12.0 까지 있던 --city·--expand 는 이 명령에서 지금도 맞는 사용법을 알린다 (2026-12-03 사용자 결정)
ROOM_HINTS: UsageHints = UsageHints(
    by_value={
        **{value: f'--room {value}' for value in ROOM_TYPES},
        **{value: f'--floor {value}' for value in FLOOR_FILTERS},
        **{value: f'--option {value}' for value in OPTION_FILTERS},
        **{value: f'--condition {value}' for value in CONDITIONS},
        '반려동물가능': '--condition 반려동물',
        '대출가능': '--condition 전세대출',
        '주차가능': '--condition 주차',
        '바로입주': '--condition 즉시입주',
        '옥탑': '--floor 옥탑방',
        '지하층': '--floor 반지하',
        '복층': '--room 복층형원룸',
        '오픈형': '--room 오픈형원룸',
        '분리형': '--room 분리형원룸',
        '원룸': '-t 원룸',
        '2개': '--room 투룸',
        '3개': '--room 쓰리룸',
        '4개이상': '--room 포룸이상',
        '쓰리룸이상': '--room 쓰리룸,포룸이상',
        '반지층/지하': '--floor 반지하',
        '전세자금대출': '--condition 전세대출',
        '즉시입주가능': '--condition 즉시입주',
        '직거래': NO_DIRECT_DEAL,
        **dict.fromkeys(('베란다/테라스', '베란다', '테라스'), NO_BALCONY_FILTER),
        '풀옵션': '직방에는 풀옵션 조건이 없습니다. 가전·가구는 --option 에어컨,냉장고,세탁기 처럼 고릅니다',
        '1.5룸': '직방에는 1.5룸 구분이 없습니다. 원룸 구조는 --room 오픈형원룸·분리형원룸·복층형원룸',
        **dict.fromkeys(
            ('2층~5층', '6층~9층', '10층이상', '2~5층', '6~9층', '2층이상'),
            '직방에는 층 구간 조건이 없습니다. 지상 층은 --floor 지상',
        ),
    },
    by_option_value={
        # 네이버 --bathroom 은 '1개', 직방은 숫자다. '2개' 가 방 수(--room 투룸)로 가지 않게 이 옵션에서 먼저 본다
        '--bathroom': {'1개': '--bathroom 1', '2개': '--bathroom 2', '3개': '--bathroom 3', '4개이상': '--bathroom 3'},
        '--type': {
            '투룸': '--room 투룸',
            '쓰리룸': '--room 쓰리룸',
            '아파트': 'jibsa zigbang search listings apt',
            '상가': 'jibsa zigbang search listings store',
            '사무실': 'jibsa zigbang search listings store',
        },
    },
    by_option={
        '--facility': '--option (가전·가구) 이나 --condition (엘리베이터·주차 등)',
        # 리뷰 오탐 (2026-12-03): 값 안내(by_value 의 '오픈형'·'분리형'·'복층')가 먼저라 값마다 맞는 --room 을 권한다. 이 줄은
        # 값이 표에 없을 때만 쓰인다
        '--structure': '--room 오픈형원룸',
        # 네이버 --move-in 90일내 처럼 더 넓은 조건도 여기로 온다 (바로입주 는 by_value 가 먼저 안내한다)
        '--move-in': '직방 입주일 조건은 즉시입주뿐입니다: --condition 즉시입주',
        '--move-in-now': '--condition 즉시입주',
        '--direction': '--condition 남향 (직방은 남향만 거른다)',
        '--city': "직방에는 --city 가 없습니다. 지역 이름 앞에 구 이름을 붙이세요 (예: '강남구 신사동')",
        '--deal': NO_DIRECT_DEAL,
        **dict.fromkeys(_HOUSEHOLD_OPTIONS, NO_HOUSEHOLD_FILTER),
        '--sort': '직방 room 은 직방 목록 순서(안심추천·안심일반·일반)로만 줍니다. 가까운 매물은 결과의 distance_km 로 고르세요',
        '--rent-includes-manage-cost': '직방은 월세와 관리비를 따로 거릅니다: --rent-max 와 --manage-cost-max',
        '--expand': '주변까지 보려면 search listings room 에서 --radius 로 반경을 넓히세요 (최대 5km). 단지 매물(--complex)에는 반경이 없습니다',
    },
)


APT_HINTS: UsageHints = UsageHints(
    by_option={
        '--type': '아파트만 찾는 명령이라 -t 없이 부르세요. 원룸·오피스텔·빌라는 jibsa zigbang search listings room',
        '-t': '아파트만 찾는 명령이라 -t 없이 부르세요. 원룸·오피스텔·빌라는 jibsa zigbang search listings room',
        '--pyeong': '평형은 단지 매물에서 고릅니다: jibsa zigbang search listings --complex <apt-ID> --pyeong-id <평형 ID>',
        '--pyeong-id': '평형은 단지 매물에서 고릅니다: jibsa zigbang search listings --complex <apt-ID> --pyeong-id <평형 ID>',
        '--area-pyeong-min': '면적은 ㎡ 로 주세요: --area-min (전용) 이나 --supply-area-min (공급), 1평 = 3.3058㎡',
        '--area-pyeong-max': '면적은 ㎡ 로 주세요: --area-max (전용) 이나 --supply-area-max (공급), 1평 = 3.3058㎡',
        '--supply-area-pyeong-min': '면적은 ㎡ 로 주세요: --area-min (전용) 이나 --supply-area-min (공급), 1평 = 3.3058㎡',
        '--supply-area-pyeong-max': '면적은 ㎡ 로 주세요: --area-max (전용) 이나 --supply-area-max (공급), 1평 = 3.3058㎡',
        '--contract-area-pyeong-min': '면적은 ㎡ 로 주세요: --area-min (전용) 이나 --supply-area-min (공급), 1평 = 3.3058㎡',
        '--contract-area-pyeong-max': '면적은 ㎡ 로 주세요: --area-max (전용) 이나 --supply-area-max (공급), 1평 = 3.3058㎡',
        '--deal': NO_DIRECT_DEAL,
        **dict.fromkeys(_HOUSEHOLD_OPTIONS, NO_HOUSEHOLD_FILTER),
    },
)


# 그룹 `search listings` 의 --complex 단지 매물 모드 표. room 표에서 이 모드에 없는 것을 권하는 줄만 바꾼다. 이 모드에는 -t·지역 이름·
# --radius·--sort·--details 가 없고 결과에 distance_km 도 없다 (옵션은 --complex --trade --pyeong-id --limit --deposit-* --rent-* --price-*
# --room --manage-cost-* --no-manage-cost --area-* --area-pyeong-* --floor --bathroom --option --condition)
# 단지 매물 모드는 apt- 단지에서 방·층·옵션·시설·관리비·면적 조건을 막아(`complex.py`) 그 조건을 권하는 안내에 officetel 건물 전용임을 붙인다
_OFFICETEL_ONLY = ' (officetel-… 건물 ID 에만)'


class _ComplexUsageHints(UsageHints):
    """단지 매물 모드 표. 여러 값을 한 옵션 줄로 이을 때(`UsageHints.hint`) 값마다 붙은 officetel 전용 꼬리말을 줄 끝에 한 번만 둔다.

    값마다 붙이면 옵션 사이에 글자가 끼어 그 줄을 그대로 붙여 쓸 수 없다. ' / ' 로 이은 안내는 문장마다 따로 읽혀 그대로 둔다.
    """

    def hint(self, option: str, value: str | None) -> str | None:
        text = super().hint(option, value)
        if text is None or ' / ' in text or text.count(_OFFICETEL_ONLY) < 2:
            return text
        return text.replace(_OFFICETEL_ONLY, '') + _OFFICETEL_ONLY


COMPLEX_HINTS: UsageHints = _ComplexUsageHints(
    by_value={
        # 이 명령의 옵션을 권하지 않는 문장은 건물 ID 와 상관없어 꼬리말을 붙이지 않는다
        value: usage if usage in (NO_DIRECT_DEAL, NO_BALCONY_FILTER) else usage + _OFFICETEL_ONLY
        for value, usage in ROOM_HINTS.by_value.items()
        if not usage.startswith('-t ')
    },
    by_option_value={
        '--bathroom': {value: usage + _OFFICETEL_ONLY for value, usage in ROOM_HINTS.by_option_value['--bathroom'].items()},
        # 'jibsa …' 명령 안내는 건물 ID 와 상관없어 그대로 둔다
        '--type': {
            value: usage + _OFFICETEL_ONLY if usage.startswith('-') else usage
            for value, usage in ROOM_HINTS.by_option_value['--type'].items()
        },
    },
    by_option={
        **ROOM_HINTS.by_option,
        **{
            option: ROOM_HINTS.by_option[option] + _OFFICETEL_ONLY
            for option in ('--facility', '--structure', '--move-in', '--move-in-now', '--direction')
        },
        '--rent-includes-manage-cost': '직방은 월세와 관리비를 따로 거릅니다: --rent-max 와 --manage-cost-max (관리비 조건은 officetel-… 건물 ID 에만)',
        '--sort': '직방 단지 매물은 직방 목록 순서로만 줍니다 (정렬 옵션이 없습니다)',
        '--city': '단지 매물은 --complex <단지 ID> 한 곳의 매물입니다. 지역으로 찾으려면 jibsa zigbang search listings room',
        '--expand': '단지 매물(--complex)에는 반경이 없습니다. 주변까지 보려면 jibsa zigbang search listings room --radius',
    },
)


# 사용법 오류가 난 명령(command_path)으로 힌트 표를 찾는다 (jibsa.cli.app.run)
USAGE_HINTS: dict[str, UsageHints] = {
    'jibsa zigbang search listings room': ROOM_HINTS,
    'jibsa zigbang search listings': COMPLEX_HINTS,
    'jibsa zigbang search listings apt': APT_HINTS,
}


# 없앤 옵션을 준 사용법 오류에 바뀐 사용법을 알린다 (jibsa.cli.usage.changed_usage_hint). '-' 로 시작하는 안내를 USAGE_HINTS 에
# 두면 옵션 줄로 읽혀 '이 명령에서는 이렇게 주세요: --without-random 은 없앴습니다' 가 되고, 표에 없으면 다른 명령에 있다며 room·
# 다른 소스를 권했다 (2026-11-16 리뷰: apt --radius)
WITHOUT_RANDOM_REMOVED: dict[str, str] = {
    '--without-random': '--without-random 을 없앴습니다. 오피스텔은 늘 직방이 섞지 않은 순서로 받으니 옵션 없이 부르세요',
}


# 이름을 바꾼 옵션과 명령 (2026-12-02 입력 이름 통일). 그룹(search listings)은 --complex 단지 매물의 --pyeong 이 오류 경로다
PYEONG_ID_RENAMED: dict[str, str] = renamed_options({'--pyeong': '--pyeong-id'})


CHANGED_USAGE: dict[str, ChangedUsage] = {
    'jibsa zigbang search listings room': ChangedUsage(by_option=WITHOUT_RANDOM_REMOVED),
    'jibsa zigbang search listings': ChangedUsage(by_option={**WITHOUT_RANDOM_REMOVED, **PYEONG_ID_RENAMED}),
    # --sort 는 이 명령의 옛 이름이 아니라 다른 명령 습관이라 이름 바꿈이 아니라 고르는 법을 알린다
    'jibsa zigbang search complexes': ChangedUsage(by_option={
        **renamed_options({'--order': '--tab'}),
        '--sort': '직방 search complexes 는 웹 탭(인기·최근입주·시세급변동·평당가)을 --tab 으로 고릅니다 (예: --tab 평당가)',
    }),
    'jibsa zigbang region-info': ChangedUsage(by_option=renamed_options({'--range': '--pyeong-range'})),
    'jibsa zigbang region-trades': ChangedUsage(
        '이 명령은 region-real-price 로 이름이 바뀌었습니다 (예: jibsa zigbang region-real-price 송파구)',
    ),
    'jibsa zigbang real-price': ChangedUsage(by_option=PYEONG_ID_RENAMED),
    'jibsa zigbang price-trend': ChangedUsage(by_option=PYEONG_ID_RENAMED),
    'jibsa zigbang search listings apt': ChangedUsage(by_option={
        '--radius': (
            '--radius 를 없앴습니다. 아파트는 직방 웹처럼 동·구 하나의 매물 목록이라 동·구 이름으로 찾고, 역·학교 이름과 '
            '--lat/--lng 는 그 위치가 속한 동의 목록을 줍니다. 역 주변 단지는 jibsa zigbang search complexes <역 이름> 으로 찾으세요'
        ),
        **renamed_options({'--no-new-sale': '--no-presale'}),
    }),
    'jibsa zigbang search listings stay': ChangedUsage(by_option={
        '--details': (
            '--details 를 없앴습니다. 직방 웹은 기간 요금을 로그인해야 보여 줘 기간 비용(period_cost)을 뺐습니다. 그 기간을 예약할 수 '
            '있는지는 jibsa zigbang listing stay-<ID> --check-in <날짜> --check-out <날짜> 의 available 로 보세요'
        ),
        **renamed_options({'--building': '--type(-t)', '--rooms': '--room'}),
    }),
    'jibsa zigbang listing': ChangedUsage(by_option={
        '--pet': (
            '--pet 을 없앴습니다. 직방 웹은 기간 요금을 로그인해야 보여 줘 반려동물 청소비를 넣던 기간 비용(period_cost)을 뺐습니다. '
            '날짜를 주면 예약 가능 여부 available 만 붙습니다. 반려동물 가능 매물은 jibsa zigbang search listings stay --pet 으로 찾으세요'
        ),
    }),
}
