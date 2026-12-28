"""네이버 사용법 오류 힌트 표."""

from jibsa.cli.common.options import (
    ChangedUsage,
    UsageHints,
    renamed_options,
)
from jibsa.providers.naver.service.common.constants import (
    ONE_ROOM_SHAPE_CODE_BY_NAME,
)
from jibsa.providers.naver.service.search.constants import (
    BATHROOM_CODE_BY_NAME,
    DIRECTION_FILTER_CODE_BY_NAME,
    FACILITY_CODE_BY_NAME,
    FLOOR_CODE_BY_NAME,
    MOVE_IN_CODE_BY_NAME,
    PARKING_CODE_BY_NAME,
    ROOM_COUNT_CODE_BY_NAME,
)


NO_PET_FILTER: str = '네이버에는 반려동물 조건이 없습니다 (직방 --condition 반려동물, 당근 --condition 반려동물가능, 피터팬 --condition 반려동물)'
# 없앤 search listings --sort 가까운순 (지역 검색에만 안내한다). 지도 칸 여러 개의 매물을 합쳐 거리로 다시 세운 목록이라 네이버 웹에 없었다
NEAREST_SORT_HINT: str = (
    '네이버 정렬에는 거리순이 없어 가까운순을 없앴습니다. 가까운 매물은 --radius 를 줄이거나 결과의 distance_km 로 고르세요'
)
NO_DIRECT_DEAL: str = (
    '네이버에는 직거래 조건이 없습니다. 직거래는 jibsa daangn search listings --deal 직거래 또는 '
    'jibsa peterpanz search listings room·villa·officetel·store·apt --condition 직거래 로 찾으세요'
)
# 피터팬 '집주인 인증' 이 네이버 '집주인 확인' 과 같은 방식인지 확인하지 못해 비슷한 조건으로만 알린다 (피터팬 표의 `SIMILAR_OWNER_CHECK` 와 짝)
SIMILAR_OWNER_CHECK: str = (
    '비슷한 조건은 --owner-verified (집주인 확인 매물) 입니다. 확인 방식은 사이트마다 다를 수 있습니다. '
    '--complex·--redevelopment 에는 이 조건이 없습니다'
)
AREA_IN_M2: str = '네이버 면적은 ㎡ 로 주세요: --area-min·--area-max (1평 = 3.3058㎡)'
# 지역 매물 검색에 다른 소스 표현을 옮겨 쓴 사용법 오류의 힌트 (UsageHints). 이 명령의 다른 옵션 값과, 뜻이 같은 다른 소스
# 표현이다 (직방 --room 오픈형원룸·--floor 옥탑방·--condition 즉시입주, 당근 --condition 주차가능·--room 2개, 피터팬 --room 쓰리룸이상·1.5룸,
# --floor 반지층/지하·2층~5층·6층~9층·10층이상·2~5층·6~9층·2층이상·옥탑, --condition 즉시입주가능·전세자금대출·베란다/테라스·직거래·전입신고가능·네이버확인·위반건축물제외). '2개'·'3개' 는 욕실 수
# 값과 겹치지만 거절되는 곳은 --room 이 흔해 방 수로 안내한다. 네이버는 반지하를 따로 두지 않고 지하층(B1)으로 준다
# 리뷰 오탐 (2026-12-02): 다른 소스의 옛 이름(`--room-count`·`--one-room-shape`)은 어느 소스에도 없는 이름이라 안내하지
# 않는다. 옛 안내는 값과 상관없이 하나로 나가 틀렸다 (docs/development/output-contract.md "입력 이름 규칙")
# 리뷰 오탐 (2026-12-28): 피터팬 --condition 의 전입신고가능·네이버확인·집주인인증·분양권·위반건축물제외 안내는 네이버에만 둔다. 네이버에는
# --condition 이 없어 안내가 없으면 상관없는 --facility·--move-in 을 권한다. 직방·당근·다방은 --condition 이 있어 에러가 가능한 값을 모두 보여 주고,
# 이 값에 맞는 검색 조건도 없다
# 당근에 0.12.0 까지 있던 --city·--expand 는 이 명령에서 지금도 맞는 사용법을 알린다 (2026-12-03 사용자 결정)
LISTING_HINTS: UsageHints = UsageHints(
    by_value={
        **{value: f'--room {value}' for value in ROOM_COUNT_CODE_BY_NAME},
        **{value: f'--floor {value}' for value in FLOOR_CODE_BY_NAME},
        **{value: f'--direction {value}' for value in DIRECTION_FILTER_CODE_BY_NAME},
        **{value: f'--bathroom {value}' for value in BATHROOM_CODE_BY_NAME},
        **{value: f'--facility {value}' for value in FACILITY_CODE_BY_NAME},
        **{value: f'--structure {value}' for value in ONE_ROOM_SHAPE_CODE_BY_NAME},
        **{value: f'--move-in {value}' for value in MOVE_IN_CODE_BY_NAME},
        **{value: f'--complex-parking {value}' for value in PARKING_CODE_BY_NAME},
        '주차가능': '--facility 주차',
        '복층형원룸': '--facility 복층',
        '오픈형원룸': '--structure 오픈형',
        '분리형원룸': '--structure 분리형',
        '즉시입주': '--move-in 바로입주',
        '반지하': '--floor 지하층',
        '지상': '--floor 1층,저층,중층,고층,탑층',
        '2개': '--room 투룸',
        '3개': '--room 쓰리룸',
        '4개이상': '--room 포룸이상',
        '쓰리룸이상': '--room 쓰리룸,포룸이상',
        '반지층/지하': '--floor 지하층',
        '반려동물': NO_PET_FILTER,
        '반려동물가능': NO_PET_FILTER,
        '주택': '-t 단독·다가구',
        '즉시입주가능': '--move-in 바로입주',
        '분양권': '-t 분양권',
        '직거래': NO_DIRECT_DEAL,
        '집주인인증': SIMILAR_OWNER_CHECK,
        **dict.fromkeys(('전세자금대출', '전세대출', '대출가능'), '네이버에는 전세대출 조건이 없습니다. 융자금은 --loan 으로 거릅니다'),
        **{
            value: f'네이버에는 {value} 조건이 없습니다'
            for value in ('전입신고가능', '네이버확인', '위반건축물제외')
        },
        '1.5룸': '네이버에는 1.5룸 구분이 없습니다. 원룸 구조는 --structure 오픈형·분리형',
        **dict.fromkeys(
            ('2층~5층', '6층~9층', '10층이상', '2~5층', '6~9층', '2층이상'),
            '네이버에는 층 구간 조건이 없습니다. 층은 --floor 1층·저층·중층·고층·탑층·지하층',
        ),
        **dict.fromkeys(('옥탑', '옥탑방'), '네이버에는 옥탑 조건이 없습니다. 층은 --floor 1층·저층·중층·고층·탑층·지하층'),
        '베란다/테라스': '네이버는 베란다와 테라스를 따로 거릅니다: --facility 베란다 또는 --facility 테라스',
    },
    by_option_value={
        # 숫자만 준 값은 옵션마다 뜻이 달라 그 옵션에서만 안내한다. 한 표에 두면 --room 2 에 --bathroom 2개 를 안내했다
        '--room': {'1': '--room 원룸', '2': '--room 투룸', '3': '--room 쓰리룸', '4': '--room 포룸이상'},
        # 직방 --bathroom 은 숫자(3 은 3개 이상)다
        '--bathroom': {'1': '--bathroom 1개', '2': '--bathroom 2개', '3': '--bathroom 3개,4개이상'},
        # 없앤 --sort 가까운순의 안내 (지역 검색에만)
        '--sort': {'가까운순': NEAREST_SORT_HINT},
    },
    by_option={
        '--condition': '--facility (시설) 이나 --move-in (입주) · --direction (방향)',
        '--option': '--facility',
        '--move-in-now': '--move-in 바로입주',
        '--city': "네이버에는 --city 가 없습니다. 지역 이름 앞에 시·구를 붙이세요 (예: '강남구 신사동')",
        '--details': '네이버 목록에는 상세를 붙이지 않습니다. 고른 매물만 jibsa naver listing <id> 로 보세요',
        '--expand': '주변까지 보려면 지역 이름·좌표로 찾을 때 --radius 로 반경을 넓히세요 (최대 3km). --complex·--redevelopment 에는 반경이 없습니다',
        '--rent-includes-manage-cost': '네이버는 월세와 관리비를 따로 거릅니다: --rent-max 와 --manage-cost-max',
        '--deal': NO_DIRECT_DEAL,
        '--household': (
            '네이버 세대수는 숫자 범위로 줍니다: --household-min·--household-max (500세대 이상이면 --household-min 500). '
            '--complex·--redevelopment 에는 이 조건이 없습니다'
        ),
        '--building-age': (
            '네이버 사용승인 연차는 햇수 숫자로 줍니다: --building-age-max·--building-age-min (5년 이내면 --building-age-max 5). '
            '--complex·--redevelopment 에는 이 조건이 없습니다'
        ),
        '--area-pyeong-min': AREA_IN_M2,
        '--area-pyeong-max': AREA_IN_M2,
        '--supply-area-pyeong-min': AREA_IN_M2,
        '--supply-area-pyeong-max': AREA_IN_M2,
        '--contract-area-pyeong-min': AREA_IN_M2,
        '--contract-area-pyeong-max': AREA_IN_M2,
    },
)
# 같은 이름이지만 다른 소스에서는 뜻이 다른 옵션의 안내. 한 뜻만 알리면 옮겨 쓴 사람에게 틀린 옵션을 권한다
PARKING_HINT: str = (
    '옵션 이름이 바뀌었습니다: 단지 주차 조건(세대당1대·세대당1.5대·전기차충전)은 --complex-parking 입니다. '
    '주차 가능한 매물만 찾으려면(직방 --parking) --facility 주차 를 쓰세요'
)
PYEONG_ID_HINT: str = (
    '옵션 이름이 바뀌었습니다: --pyeong → --pyeong-id. 값은 평수가 아니라 네이버 평형 번호입니다 '
    '(jibsa naver complex <단지> 결과의 pyeongs[].pyeong_id. 당근 --pyeong 32 같은 평수는 받지 않습니다)'
)
# 사용법 오류가 난 명령(command_path)으로 힌트 표를 찾는다 (jibsa.cli.app.run)
USAGE_HINTS: dict[str, UsageHints] = {'jibsa naver search listings': LISTING_HINTS}
# 옛 이름으로 부른 사용법 오류에 바뀐 사용법을 알린다 (jibsa.cli.usage.changed_usage_hint). 없앤 명령은 그룹 경로 뒤에 그 이름을 붙여 찾는다
CHANGED_USAGE: dict[str, ChangedUsage] = {
    'jibsa naver complexes': ChangedUsage(
        '이 명령은 search complexes 로 바뀌었습니다 (예: jibsa naver search complexes 역삼동). 단지 하나의 정보는 jibsa naver complex <단지>',
    ),
    'jibsa naver items': ChangedUsage(
        '이 명령은 search listings --complex 로 바뀌었습니다 (예: jibsa naver search listings --complex 헬리오시티)',
    ),
    'jibsa naver item': ChangedUsage('이 명령은 listing 으로 이름이 바뀌었습니다 (예: jibsa naver listing 2512345678)'),
    'jibsa naver trend': ChangedUsage('이 명령은 region-trend 로 이름이 바뀌었습니다 (예: jibsa naver region-trend 역삼동)'),
    'jibsa naver search redevelopment': ChangedUsage(
        '이 명령은 redevelopments 로 이름이 바뀌었습니다 (예: jibsa naver search redevelopments 한남동)',
    ),
    'jibsa naver complex': ChangedUsage(
        by_option={**renamed_options({'--dong': '--building-dong'}), '--pyeong': PYEONG_ID_HINT},
    ),
    'jibsa naver real-price': ChangedUsage(
        by_option={
            **renamed_options({'--around-km': '--radius'}),
            '--pyeong': PYEONG_ID_HINT,
            '--pages': '옵션 이름이 바뀌었습니다: --pages → --limit (쪽 수가 아니라 거래 수입니다. --pages 는 쪽당 10건이었으니 --pages 2 는 --limit 20)',
        },
    ),
    'jibsa naver market-price': ChangedUsage(by_option={'--pyeong': PYEONG_ID_HINT}),
    'jibsa naver school': ChangedUsage(by_option=renamed_options({'--complexes': '--assigned-complexes'})),
    'jibsa naver search listings': ChangedUsage(by_option={
        **renamed_options({
            '--one-room-shape': '--structure',
            '--subway-minutes': '--walk-minutes-max',
            '--dong': '--building-dong',
        }),
        '--parking': PARKING_HINT,
        '--pyeong': PYEONG_ID_HINT,
    }),
}
