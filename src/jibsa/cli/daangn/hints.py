"""당근 CLI 의 사용법 오류 힌트 표와 그것만 쓰는 안내 문구."""

from jibsa.cli.common.options import ChangedUsage, UsageHints, renamed_options
from jibsa.providers.daangn.service.common.constants import (
    FLOOR_FILTER_BY_LABEL,
    OPTION_FILTER_BY_LABEL,
    ROOM_COUNT_FILTER_BY_LABEL,
    STRUCTURE_FILTER_BY_LABEL,
)


NO_APPLIANCE_FILTER: str = '당근에는 가전·가구 옵션 조건이 없습니다'


NO_DIRECTION_FILTER: str = '당근에는 방향 조건이 없습니다'


NO_BATHROOM_FILTER: str = '당근에는 욕실 수 조건이 없습니다'


NO_BALCONY_FILTER: str = '당근에는 베란다·테라스 조건이 없습니다'


AREA_IN_M2: str = '당근 면적은 ㎡ 로 주세요: --area-min·--area-max (1평 = 3.3058㎡)'


MANAGE_COST_WITH_RENT: str = '당근은 관리비만 따로 거르지 않습니다. 월세와 관리비 합으로 거르려면 --rent-max 와 --rent-includes-manage-cost'


# 같은 이름 지역을 고르던 --city 를 없앤 명령 (#215). 동·구를 받는 명령은 매물 검색을 포함해 모두 CHANGED_USAGE 가 이 안내를 준다. 매물 검색도
# LISTING_HINTS 에 두었더니 '-' 로 시작하는 안내라 옵션 줄로 읽혀 '이 명령에서는 이렇게 주세요: --city 를 없앴습니다' 가 됐다 (2026-11-12 리뷰)
SAME_NAME_REGION_HINT: str = "같은 이름 지역은 '강남구 신사동'·'서울 중구' 처럼 이름 앞에 구·시·도를 붙여 주세요"


CITY_REMOVED_HINT: str = f'--city 를 없앴습니다. {SAME_NAME_REGION_HINT}'


# 매물 조건 옵션에 다른 소스 표현을 옮겨 쓴 사용법 오류의 안내. 매물 조건을 같이 받는 search listings·search commute 가 함께 쓴다.
# 위치·범위 옵션의 안내는 명령마다 따로 둔다 (LISTING_HINTS·COMMUTE_HINTS)
CONDITION_OPTION_HINTS: dict[str, str] = {
    '--facility': '--condition',
    # 네이버 --move-in 90일내 처럼 더 넓은 조건도 여기로 온다 (바로입주 는 by_value 가 먼저 안내한다)
    '--move-in': '당근 입주일 조건은 즉시입주뿐입니다: --move-in-now',
    '--bathroom': NO_BATHROOM_FILTER,
    '--direction': NO_DIRECTION_FILTER,
    '--sort': '당근 동·지도 범위 목록은 최근 게시 순, 역·대학 주변 목록은 당근 목록 순으로만 줍니다',
    '--area-pyeong-min': AREA_IN_M2,
    '--area-pyeong-max': AREA_IN_M2,
    '--supply-area-pyeong-min': AREA_IN_M2,
    '--supply-area-pyeong-max': AREA_IN_M2,
    '--contract-area-pyeong-min': AREA_IN_M2,
    '--contract-area-pyeong-max': AREA_IN_M2,
    '--manage-cost-min': MANAGE_COST_WITH_RENT,
    '--manage-cost-max': MANAGE_COST_WITH_RENT,
}


# 매물 검색에 다른 소스 표현을 옮겨 쓴 사용법 오류의 힌트 (UsageHints). 이 명령의 다른 옵션 값과, 뜻이 같은 다른 소스
# 표현이다 (직방 --condition 반려동물·전세대출·주차·즉시입주, --room 오픈형원룸·투룸, --floor 옥탑방, 네이버 --facility,
# 피터팬 --room 쓰리룸이상·1.5룸, --floor 반지층/지하·2층~5층·6층~9층·2층이상, --condition 전세자금대출·즉시입주가능·남향·직거래·베란다/테라스)
LISTING_HINTS: UsageHints = UsageHints(
    by_value={
        **{value: f'--floor {value}' for value in FLOOR_FILTER_BY_LABEL},
        **{value: f'--room {value}' for value in ROOM_COUNT_FILTER_BY_LABEL},
        **{value: f'--structure {value}' for value in STRUCTURE_FILTER_BY_LABEL},
        **{value: f'--condition {value}' for value in OPTION_FILTER_BY_LABEL},
        **dict.fromkeys(
            ('에어컨', '냉장고', '세탁기', '가스레인지', '인덕션', '전자레인지', '책상', '책장', '침대', '옷장', '신발장', '싱크대', '풀옵션'),
            NO_APPLIANCE_FILTER,
        ),
        '반려동물': '--condition 반려동물가능',
        '전세대출': '--condition 대출가능',
        '주차': '--condition 주차가능',
        '옥탑방': '--condition 옥탑',
        '복층형원룸': '--condition 복층',
        '오픈형원룸': '--structure 오픈형',
        '분리형원룸': '--structure 분리형',
        '원룸': '-t 원룸',
        '투룸': '--room 2개',
        '쓰리룸': '--room 3개',
        '포룸이상': '--room 4개이상',
        '즉시입주': '--move-in-now',
        '바로입주': '--move-in-now',
        '지하층': '--floor 반지하',
        '지상': '--floor 1층,2~5층,6~9층,10층이상',
        '쓰리룸이상': '--room 3개,4개이상',
        '반지층/지하': '--floor 반지하',
        '2층~5층': '--floor 2~5층',
        '6층~9층': '--floor 6~9층',
        '2층이상': '--floor 2~5층,6~9층,10층이상',
        '전세자금대출': '--condition 대출가능',
        '즉시입주가능': '--move-in-now',
        '1.5룸': '당근에는 1.5룸 구분이 없습니다. 원룸 구조는 --structure 오픈형·분리형',
        '남향': NO_DIRECTION_FILTER,
        **dict.fromkeys(('베란다/테라스', '베란다', '테라스'), NO_BALCONY_FILTER),
        '직거래': '--deal 직거래',
    },
    by_option_value={
        '--type': {
            '빌라': '당근에는 빌라 분류가 없습니다. 작성자가 방 수로 고른 -t 원룸,투룸 으로 찾으세요 (투룸은 투룸 이상)',
            '쓰리룸': '-t 투룸 (투룸 이상)',
            '단독·다가구': '-t 주택',
        },
    },
    by_option={
        **CONDITION_OPTION_HINTS,
        # 통근 검색에는 단지 세대수 옵션이 없어 CONDITION_OPTION_HINTS 에 두지 않는다
        '--household': (
            '당근 세대수는 숫자 범위로 줍니다: --household-min·--household-max (500세대 이상이면 --household-min 500). '
            '아파트·오피스텔 조건이고 --complex·--station·--university 와는 함께 쓸 수 없습니다'
        ),
        '--radius': (
            '당근 웹에는 반경이 없어 지도 화면 범위로 찾습니다. 범위 크기는 --zoom 으로 줍니다 (구 이름·--lat/--lng·--address 와 함께. '
            '--station·--university 주변 목록은 당근이 범위를 정합니다)'
        ),
        '--expand': '당근 웹에 주변 동을 합쳐 보는 기능이 없어 뺐습니다. 주변 동은 동마다 따로 찾으세요',
    },
)


# 통근 검색은 역 주변 매물 목록이라 단지 세대수·주차대수 조건을 서버가 받지 않아 옵션을 두지 않는다 (2026-10-31 실측:
# 강남역 10분 안 역들의 아파트 전세 19건이 --household-min 500 을 줘도 같았다). search listings 에서 옮겨 쓰면 동 이름 검색으로 안내한다
COMPLEX_CONDITION_IN_COMMUTE: str = (
    '통근 검색(역 주변 매물 목록)은 단지 세대수·주차대수 조건을 받지 않습니다. 이 조건은 '
    'jibsa daangn search listings <동 이름> -t 아파트 --household-min … 처럼 동 이름으로 찾으세요'
)


# 통근 검색의 안내는 매물 조건 안내에 통근 검색의 위치·범위 안내를 더한다. 매물 검색의 안내를 통째로 물려받았더니 통근 검색에
# 한 번도 없던 --city·--expand 를 '없앴습니다'·'뺐습니다' 라고 했다 (2026-11-12 리뷰)
COMMUTE_HINTS: UsageHints = LISTING_HINTS._replace(by_option={
    **CONDITION_OPTION_HINTS,
    # 매물 검색의 --sort 안내(동·지도 범위는 최근 순, 역·대학 주변은 당근 목록 순)는 통근 검색의 순서와 다르다 (2026-11-19 리뷰)
    '--sort': (
        '당근 출퇴근 검색은 지하철 시간이 짧은 역부터(같으면 당근 순서) 주고, 역 안의 매물은 당근이 준 순서 그대로라 '
        '정렬 옵션이 없습니다'
    ),
    '--city': f'통근 검색에는 --city 가 없습니다. 회사 위치의 {SAME_NAME_REGION_HINT}',
    '--expand': '통근 검색에는 --expand 가 없습니다. 어느 역까지 넣을지는 --subway-minutes-max(회사 역까지 지하철 시간)로 정합니다',
    # 매물 검색의 --radius 안내(--zoom 으로 범위)는 통근 검색에 --zoom 이 없어 맞지 않는다 (2026-11-12 리뷰). 매물 검색에도
    # --radius 가 없어 역 하나는 반경 없이 역 주변 목록으로 안내한다 (같은 날 리뷰: 안내대로 --radius 를 주면 또 오류였다)
    '--radius': (
        '통근 검색은 반경을 받지 않고 역마다 당근 역 주변 매물을 줍니다. 어느 역까지 넣을지는 --subway-minutes-max(회사 역까지 지하철 시간)로 '
        '정합니다. 역 하나의 주변 매물은 jibsa daangn search listings --station <역> 으로 찾으세요 (범위는 당근이 정합니다)'
    ),
    '--zoom': (
        '통근 검색은 지도 화면 범위를 받지 않고 역마다 당근 역 주변 매물을 줍니다. 어느 역까지 넣을지는 --subway-minutes-max 로 정합니다'
    ),
    '--household': COMPLEX_CONDITION_IN_COMMUTE,
    '--household-min': COMPLEX_CONDITION_IN_COMMUTE,
    '--household-max': COMPLEX_CONDITION_IN_COMMUTE,
    '--parking-min': COMPLEX_CONDITION_IN_COMMUTE,
})


# 사용법 오류가 난 명령(command_path)으로 힌트 표를 찾는다 (jibsa.cli.app.run). 통근 검색도 매물 조건을 같이 받는다
USAGE_HINTS: dict[str, UsageHints] = {
    'jibsa daangn search listings': LISTING_HINTS,
    'jibsa daangn search commute': COMMUTE_HINTS,
}


# 단지 ID 자리에 단지·지역 이름처럼 숫자가 아닌 값이나 preschools 의 예전 사용법을 줬을 때 단지 ID 를 찾는 법.
# 다음에 할 일을 알리는 힌트라 '--help 로 사용법을 확인하세요' 를 붙이지 않는다 (UsageHints·--fields·--next 힌트와 같다)
COMPLEX_ID_HINT: str = (
    "단지 ID 는 'jibsa daangn search complexes <동>' 이나 'jibsa daangn search locations <단지 이름>' 으로 찾습니다"
)


# 개발 호재 명령을 뺀 뒤 재개발·재건축 구역을 보는 곳
REDEVELOPMENT_HINT: str = (
    "당근 웹이 개발 호재를 없애 이 명령을 뺐습니다. 재개발·재건축 구역은 'jibsa naver search redevelopments <지역>' 으로 "
    "찾고 'jibsa naver redevelopment <구역 번호>' 로 봅니다"
)


# 매물 조건 옵션 중 이름이 바뀐 것 (search listings·search commute 공용)
RENAMED_CONDITION_OPTIONS: dict[str, str] = renamed_options({
    '--with-manage-cost': '--rent-includes-manage-cost',
    '--option': '--condition',
    '--room-count': '--room',
    '--approval': '--building-age',
})


# 예전 문서(0.12.0 까지)대로 부른 사용법 오류에 바뀐 사용법을 알린다 (jibsa.cli.usage.changed_usage_hint, #192). 없앤 명령은
# 그룹 경로 뒤에 그 이름을 붙여 찾는다. preschools 는 뺀 옵션을 줬을 때만 알리고, 지역·역 이름(띄어 써도)은 단지 ID
# 검사(`complex_id_value`)가 알린다
CHANGED_USAGE: dict[str, ChangedUsage] = {
    'jibsa daangn preschools': ChangedUsage(by_option=dict.fromkeys(
        ('--lat', '--lng', '--radius', '--type', '-t', '--limit'),
        f'이 명령은 지역·역 이름·반경 대신 단지 ID 하나만 받습니다 (예: jibsa daangn preschools 10697092). {COMPLEX_ID_HINT}',
    )),
    'jibsa daangn price-trend': ChangedUsage(by_option={
        '--years': "--years 를 없앴습니다. 당근 웹 시세 그래프 탭처럼 --period '1년'·'3년'·'전체' 로 주세요 (예: --period 3년)",
        **renamed_options({'--area': '--area-group'}),
    }),
    'jibsa daangn good-neighborhoods': ChangedUsage(by_option={
        '--limit': '--limit 을 없앴습니다. 당근 웹 좋은 동네 추천처럼 늘 5곳입니다. 다른 동은 --region 으로 지역을 바꿔 찾으세요',
    }),
    'jibsa daangn developments': ChangedUsage(REDEVELOPMENT_HINT),
    'jibsa daangn development': ChangedUsage(REDEVELOPMENT_HINT),
    # 이름이 바뀐 옵션 안내. 매물 조건 옵션은 search listings 와 search commute 가 같은 별칭을 쓴다
    'jibsa daangn search listings': ChangedUsage(by_option={'--city': CITY_REMOVED_HINT, **RENAMED_CONDITION_OPTIONS}),
    'jibsa daangn search commute': ChangedUsage(
        by_option={**RENAMED_CONDITION_OPTIONS, **renamed_options({'--max-minutes': '--subway-minutes-max'})},
    ),
    'jibsa daangn search complexes': ChangedUsage(
        by_option={'--city': CITY_REMOVED_HINT, **renamed_options({'--approval': '--building-age'})},
    ),
    'jibsa daangn region-reviews': ChangedUsage(
        by_option={'--city': CITY_REMOVED_HINT, **renamed_options({'--top': '--limit'})},
    ),
    'jibsa daangn real-price': ChangedUsage(by_option={
        **renamed_options({'--item': '--listing', '--area': '--area-group'}),
        '--years': "옵션 이름이 바뀌었습니다: --years → --period (값은 '1년'·'3년'·'전체' 중 하나, 예: --period 3년)",
    }),
    # 동·구를 다 받지 않는 명령은 공용 안내의 예시('강남구 신사동'·'서울 중구')를 따르면 또 막힌다. 인기 급상승 단지는 동을 받지
    # 않아 예전 사용법('역삼동 --city 강남구')의 --city 값인 구를 권한다 (2026-11-13 리뷰·실측: '강남구 신사동' 을 따르면 '동입니다')
    'jibsa daangn trending-complexes': ChangedUsage(by_option={
        '--city': (
            '--city 를 없앴습니다. 이 명령은 동을 받지 않고 시·도·구 이름 하나를 받습니다. --city 에 주던 구 이름을 그대로 주세요 '
            "(예: jibsa daangn trending-complexes 강남구, 같은 이름 구는 '서울 중구' 처럼 시·도를 붙입니다). 지역을 빼면 전국입니다"
        ),
    }),
    'jibsa daangn popular-listings': ChangedUsage('이 명령은 region-popular-listings 로 이름이 바뀌었습니다 (예: jibsa daangn region-popular-listings 역삼동)'),
    'jibsa daangn region-popular-listings': ChangedUsage(by_option={
        '--city': (
            "--city 를 없앴습니다. 이 명령은 동 이름만 받습니다. 같은 이름 동은 '강남구 신사동' 처럼 동 이름 앞에 구·시·도를 붙여 주세요"
        ),
    }),
    # 지역 실거래 정렬은 당근 웹처럼 서버 값 하나(매매 가격 순·전월세 최신 순)라 --sort 를 없앴다 (#215). 안내는 옵션마다 따로라
    # --sort 만 줬을 때 --city 안내가 먼저 나오지 않는다 (2026-11-12 리뷰에서 명령마다 하나인 힌트에 두 옵션을 함께 앞에 두던 문제)
    'jibsa daangn region-real-price': ChangedUsage(by_option={
        '--city': CITY_REMOVED_HINT,
        '--sort': '--sort 를 없앴습니다. 정렬은 당근 웹처럼 매매는 가격 순(최근 공개일부터), 전세·월세는 최신 순으로 정해져 있습니다',
    }),
    # 학교는 같은 이름이 여러 곳이면 후보의 학교 코드로 고른다 (#215)
    'jibsa daangn school': ChangedUsage(by_option={
        '--city': (
            '--city 를 없앴습니다. 같은 이름 학교가 여러 곳이면 에러의 candidates 에 나온 school_code 로 다시 부르세요 '
            '(예: jibsa daangn school B100000749)'
        ),
    }),
}
