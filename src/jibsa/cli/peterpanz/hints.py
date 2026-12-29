"""피터팬 CLI 의 사용법 오류 힌트 표."""

from collections.abc import Iterable

from jibsa.cli.common.options import (
    ChangedUsage,
    UsageHints,
)
from jibsa.providers.peterpanz.service.common.constants import (
    BUILDING_AGE_LABELS,
    CONDITION_LABELS,
    FLOOR_LABELS,
    HOUSEHOLD_LABELS,
    MULTILAYER_LABEL,
    ROOM_LABELS,
    SORT_ORDERS,
    TRADE_TYPES,
    ListingKind,
)
from jibsa.providers.peterpanz.service.common.filters import compact_label


# 힌트의 키와 이름표는 값 검사가 비교하는 꼴(공백을 뺀 꼴)이다. 힌트대로 그대로 넣으면 받힌다
TYPE_HINT: str = '피터팬은 매물 유형을 하위 명령으로 고릅니다: search listings room·villa·officetel·store·apt'
NO_BATHROOM: str = '피터팬에는 욕실 수 조건이 없습니다'
NO_APPLIANCE: str = '피터팬에는 가전·가구를 하나씩 고르는 조건이 없습니다. 모두 갖춘 방은 --condition 풀옵션'
NO_STRUCTURE: str = '피터팬에는 원룸 구조(오픈형·분리형) 조건이 없습니다. 방 구조는 --room 으로 고릅니다'
NO_SECURITY: str = '피터팬에는 보안 시설 조건이 없습니다. 보안 시설은 listing 상세의 safety 로 봅니다'
STORE_NO_CONDITION: str = (
    '피터팬 상가 목록에는 이 조건이 없습니다. 상가는 --condition 직거래·네이버확인·집주인인증·위반건축물제외 와 --floor 로 거릅니다'
)
# 네이버 '집주인 확인' 이 피터팬 '집주인 인증' 과 같은 방식인지 확인하지 못해 비슷한 조건으로만 알린다 (네이버 표의 `SIMILAR_OWNER_CHECK` 와 짝)
SIMILAR_OWNER_CHECK: str = '비슷한 조건은 --condition 집주인인증 입니다. 확인 방식은 사이트마다 다를 수 있습니다'
STORE_NO_AREA: str = '피터팬 상가 목록에는 면적 조건이 없습니다'
ROOM_THREE_OR_MORE: str = '피터팬은 방 3개 이상을 --room 쓰리룸이상 하나로 고릅니다'
APT_ROOM_COUNT: str = '피터팬 아파트 방 수는 --room 원룸·투룸·쓰리룸이상 으로만 고릅니다'
APT_NO_MULTILAYER: str = '피터팬 아파트 목록에는 복층 조건이 없습니다'
APT_FLOOR: str = '피터팬 아파트 층은 --floor 1층·저층·중층·고층·탑층 으로만 고릅니다'
APT_ONLY_FLOOR: str = (
    '피터팬에서 저층·중층·고층·탑층은 아파트(search listings apt)에만 있습니다. 여기서는 --floor 1층·2층~5층·6층~9층·10층이상 으로 고릅니다'
)
NON_COMPLIANT_STORE_ONLY: str = (
    '피터팬에서 위반건축물제외 는 상가(search listings store)에만 있습니다. 위반건축물인지는 listing 상세의 non_compliant_building 으로 봅니다'
)
# 아파트 지역 검색과 단지 매물(--complex)은 한 명령·한 표다. 옵션이나 이름을 권하는 안내 끝에 붙인다 (`_AptUsageHints`)
_APT_COMPLEX_SUFFIX: str = ' (--complex 단지 매물에는 이름·조건을 함께 줄 수 없습니다)'
# 안내 글에 '--' 없이 이름을 넣으라고 권하는 옵션
_NAME_HINT_OPTIONS: tuple[str, ...] = ('--city', '--station', '--university')
# 숫자만 준 값은 옵션마다 뜻이 달라 --room 에서만 안내한다
_ROOM_OPTION_VALUES: dict[str, dict[str, str]] = {
    '--room': {'1': '--room 원룸', '2': '--room 투룸', **dict.fromkeys(('3', '4'), ROOM_THREE_OR_MORE)},
}

_APPLIANCES: tuple[str, ...] = (
    '에어컨', '냉장고', '세탁기', '가스레인지', '인덕션', '전자레인지', '책상', '책장', '침대', '옷장', '신발장', '싱크대',
)
_SECURITY_VALUES: tuple[str, ...] = ('CCTV', '보안시설')


class _AptUsageHints(UsageHints):
    """아파트 표. 옵션이나 이름을 권하는 안내 끝에 `--complex` 와는 함께 줄 수 없다는 말을 한 번 붙인다.

    표의 값에 붙이면 여러 값을 한 옵션 줄로 이을 때(`UsageHints.hint`) 옵션 사이에 끼어 그 줄을 그대로 붙여 쓸 수 없다.
    """

    def hint(self, option: str, value: str | None) -> str | None:
        text = super().hint(option, value)
        if text is None or ('--' not in text and option not in _NAME_HINT_OPTIONS):
            return text
        return text + _APT_COMPLEX_SUFFIX


def _option_values(option: str, labels: Iterable[str]) -> dict[str, str]:
    return {compact_label(label): f'{option} {compact_label(label)}' for label in labels}


def _own_values(kind: ListingKind) -> dict[str, str]:
    """`kind` 명령 옵션이 받는 값 → 그 옵션 줄. 없는 옵션에 준 값을 맞는 옵션으로 안내한다."""
    return {
        **_option_values('--trade', TRADE_TYPES),
        **_option_values('--sort', SORT_ORDERS),
        **_option_values('--floor', FLOOR_LABELS[kind]),
        **_option_values('--room', ROOM_LABELS.get(kind, ())),
        **_option_values('--condition', CONDITION_LABELS[kind]),
    }


# 다른 소스에서 옮겨 쓴 값. 모든 유형이 같이 받는다
_LIST_VALUES: dict[str, str] = {'단기': '--trade 단기임대', '연세': '피터팬에는 연세 거래가 없습니다'}
# 원룸·빌라·오피스텔·아파트가 같이 받는 값 ('복층' 은 아파트에 없어 유형마다 둔다)
_HOME_VALUES: dict[str, str] = {
    **_LIST_VALUES,
    '주차': '--condition 주차가능',
    '반려동물가능': '--condition 반려동물',
    **dict.fromkeys(('즉시입주', '바로입주'), '--condition 즉시입주가능'),
    **dict.fromkeys(('전세대출', '대출가능'), '--condition 전세자금대출'),
    **dict.fromkeys(('베란다', '테라스'), '--condition 베란다/테라스'),
    '2개': '--room 투룸',
    **dict.fromkeys(('3개', '4개이상', '쓰리룸', '포룸이상'), ROOM_THREE_OR_MORE),
    **dict.fromkeys(('오픈형원룸', '분리형원룸', '오픈형', '분리형'), NO_STRUCTURE),
    **dict.fromkeys(_APPLIANCES, NO_APPLIANCE),
    **dict.fromkeys(_SECURITY_VALUES, NO_SECURITY),
    '위반건축물제외': NON_COMPLIANT_STORE_ONLY,
}
# 원룸·빌라·오피스텔·상가의 층 (아파트만 층 이름표가 다르다)
_FLOOR_VALUES: dict[str, str] = {
    '옥탑방': '--floor 옥탑',
    **dict.fromkeys(('지하층', '반지하'), '--floor 반지층/지하'),
    '지상': '--floor 1층,2층~5층,6층~9층,10층이상',
    '2~5층': '--floor 2층~5층',
    '6~9층': '--floor 6층~9층',
    '2층이상': '--floor 2층~5층,6층~9층,10층이상',
    **dict.fromkeys(('저층', '중층', '고층', '탑층'), APT_ONLY_FLOOR),
}
# 상가 목록에 없는 집 조건 값
_STORE_MISSING_VALUES: tuple[str, ...] = (
    '주차', '주차가능', '반려동물', '반려동물가능', '즉시입주', '즉시입주가능', '바로입주', '전세대출', '대출가능', '전세자금대출',
    '엘리베이터', '풀옵션', '남향', '복층', '베란다/테라스', '분양권', '전입신고가능', '원룸', '1.5룸', '투룸', '쓰리룸', '포룸이상',
    '쓰리룸이상', '2개', '3개', '4개이상', '복층형원룸', '오픈형원룸', '분리형원룸', '오픈형', '분리형', '베란다', '테라스',
    *_SECURITY_VALUES, *_APPLIANCES,
)

# 옵션마다 뜻이 다른 값. '--type 원룸' 은 --room 이 아니라 하위 명령이고, '--bathroom 2개' 는 방 수가 아니다
_COMMON_OPTION_VALUES: dict[str, dict[str, str]] = {
    **{option: dict.fromkeys(('원룸', '1.5룸', '투룸', '쓰리룸이상'), TYPE_HINT) for option in ('--type', '-t')},
    '--bathroom': dict.fromkeys(('1개', '2개', '3개', '4개이상'), NO_BATHROOM),
}
_HOME_OPTION_VALUES: dict[str, dict[str, str]] = {
    **_COMMON_OPTION_VALUES,
    **_ROOM_OPTION_VALUES,
    '--move-in': {'90일내': '피터팬 입주일 조건은 즉시입주뿐입니다: --condition 즉시입주가능'},
}

_AREA_OPTIONS_ELSEWHERE: tuple[str, ...] = tuple(
    f'--{name}-{bound}'
    for name in ('area-pyeong', 'supply-area', 'supply-area-pyeong', 'contract-area-pyeong')
    for bound in ('min', 'max')
)
# 모든 유형의 없는 옵션
_LIST_OPTIONS: dict[str, str] = {
    **dict.fromkeys(('--type', '-t'), TYPE_HINT),
    '--bathroom': NO_BATHROOM,
    **dict.fromkeys(
        ('--manage-cost-min', '--manage-cost-max', '--no-manage-cost'),
        '피터팬은 관리비를 따로 거르지 않습니다. 월세와 관리비 합으로 거르려면 --rent-max 와 --rent-includes-manage-cost',
    ),
    '--details': '피터팬 목록에는 상세를 붙이지 않습니다. 고른 매물만 jibsa peterpanz listing <id> 로 보세요',
    '--city': "같은 이름의 동이 여럿이면 구 이름을 붙이세요 (예: '강남구 신사동')",
    '--expand': '주변까지 보려면 --radius 로 반경을 주세요 (최대 5km)',
    **dict.fromkeys(('--station', '--university'), "역·대학은 옵션 없이 이름으로 찾습니다 (예: 신림역, '홍익대학교 서울캠퍼스')"),
    '--address': '피터팬은 도로명·지번 주소로 찾지 못합니다. 동·역·대학 이름이나 --lat/--lng 로 찾으세요',
    '--deal': '직거래만 보려면 --condition 직거래 를 주세요',
    '--owner-verified': SIMILAR_OWNER_CHECK,
}
# 원룸·빌라·오피스텔·아파트의 없는 옵션
_HOME_OPTIONS: dict[str, str] = {
    **_LIST_OPTIONS,
    '--facility': '피터팬은 시설을 --condition 으로 고릅니다 (주차가능·엘리베이터·풀옵션·베란다/테라스)',
    '--option': NO_APPLIANCE,
    **dict.fromkeys(('--move-in', '--move-in-now'), '--condition 즉시입주가능'),
    '--direction': '--condition 남향 (피터팬은 남향만 거른다)',
    '--structure': NO_STRUCTURE,
    '--parking-min': '피터팬에는 세대당 주차 대수 조건이 없습니다. 주차 가능 여부는 --condition 주차가능',
    **dict.fromkeys(_AREA_OPTIONS_ELSEWHERE, '피터팬 면적은 전용면적을 ㎡ 정수로 줍니다: --area-min·--area-max (1평 = 3.3058㎡)'),
}
# 아파트에만 있는 사용승인 연차·세대수 조건과 단지 매물을 다른 유형에 줬을 때
_APT_ONLY_OPTIONS: dict[str, str] = {
    **dict.fromkeys(
        ('--building-age', '--building-age-max', '--building-age-min'),
        '피터팬에서 사용승인 연차 조건은 아파트(search listings apt --building-age)에만 있습니다',
    ),
    **dict.fromkeys(
        ('--household', '--household-min', '--household-max'),
        '피터팬에서 세대수 조건은 아파트(search listings apt --household)에만 있습니다',
    ),
    '--complex': (
        '피터팬에서 단지 매물은 아파트(search listings apt --complex)에만 있습니다. 단지 번호는 '
        'jibsa peterpanz search locations <단지 이름> 의 complexes.items[].complex_id 로 찾습니다'
    ),
}


def _room_hints(kind: ListingKind) -> UsageHints:
    # room·villa·officetel: --room·--floor·면적 있음, --condition 에 복층 있음
    return UsageHints(
        by_value={
            **_own_values(kind), **_option_values('--condition', (MULTILAYER_LABEL,)),
            **_HOME_VALUES, **_FLOOR_VALUES, '복층형원룸': '--condition 복층',
        },
        by_option_value=_HOME_OPTION_VALUES,
        by_option={**_HOME_OPTIONS, **_APT_ONLY_OPTIONS},
    )


LISTING_HINTS_BY_KIND: dict[ListingKind, UsageHints] = {
    'room': _room_hints('room'),
    'villa': _room_hints('villa'),
    'officetel': _room_hints('officetel'),
    # store: --room·면적 없음, --floor 있음
    'store': UsageHints(
        by_value={
            **_LIST_VALUES, **_FLOOR_VALUES, **dict.fromkeys(_STORE_MISSING_VALUES, STORE_NO_CONDITION), **_own_values('store'),
        },
        by_option_value=_COMMON_OPTION_VALUES,
        by_option={
            **_LIST_OPTIONS,
            **_APT_ONLY_OPTIONS,
            **dict.fromkeys(
                ('--room', '--facility', '--option', '--move-in', '--move-in-now', '--direction', '--structure', '--parking-min'),
                STORE_NO_CONDITION,
            ),
            # 직방 상가
            '--first-floor': '--floor 1층',
            **dict.fromkeys(('--area-min', '--area-max', *_AREA_OPTIONS_ELSEWHERE), STORE_NO_AREA),
        },
    ),
    # apt: --room(방 수)·면적·--household·--building-age 있음, --floor 는 아파트 이름표(1층·저층·중층·고층·탑층)
    'apt': _AptUsageHints(
        by_value={
            **_own_values('apt'),
            **_option_values('--household', HOUSEHOLD_LABELS),
            **_option_values('--building-age', BUILDING_AGE_LABELS),
            **_HOME_VALUES,
            **dict.fromkeys(('복층', '복층형원룸'), APT_NO_MULTILAYER),
            **dict.fromkeys(
                ('2층~5층', '6층~9층', '10층이상', '2~5층', '6~9층', '2층이상', '지상', '반지하', '지하층', '반지층/지하', '옥탑', '옥탑방'),
                APT_FLOOR,
            ),
            '1.5룸': APT_ROOM_COUNT,
        },
        by_option_value=_HOME_OPTION_VALUES,
        by_option={
            **_HOME_OPTIONS,
            **dict.fromkeys(
                ('--building-age-max', '--building-age-min'),
                '피터팬 아파트 사용승인 연차는 --building-age 로 고릅니다 (5년이내·10년이내·15년이내·20년이내·20년이상)',
            ),
            **dict.fromkeys(
                ('--household-min', '--household-max'),
                '피터팬 아파트 세대수는 --household 로 고릅니다 (200세대이하·200세대이상·500세대이상·1000세대이상)',
            ),
        },
    ),
}
USAGE_HINTS: dict[str, UsageHints] = {
    'jibsa peterpanz search listings room': LISTING_HINTS_BY_KIND['room'],
    'jibsa peterpanz search listings villa': LISTING_HINTS_BY_KIND['villa'],
    'jibsa peterpanz search listings officetel': LISTING_HINTS_BY_KIND['officetel'],
    'jibsa peterpanz search listings store': LISTING_HINTS_BY_KIND['store'],
    'jibsa peterpanz search listings apt': LISTING_HINTS_BY_KIND['apt'],
}
# 옛 이름으로 부른 사용법 오류에 바뀐 사용법을 알린다 (jibsa.cli.usage.changed_usage_hint). 새 소스라 아직 없다
CHANGED_USAGE: dict[str, ChangedUsage] = {}
