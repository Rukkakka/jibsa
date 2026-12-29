"""소스 전체(여러 기능)가 같이 쓰는 피터팬 상수·이름표·정렬."""
import re

from jibsa.core.http.errors import OPTIONAL_LOOKUP_BASE_ERRORS
from jibsa.core.listing import (
    Source,
    TradeType,
)
from jibsa.core.ratelimit import RateLimitedError
from jibsa.providers.peterpanz.api.client import PETERPANZ_WEB_URL

from typing import Literal


SOURCE: Source = 'peterpanz'
# 출력 url 칸의 웹 페이지 주소 틀 (`.format(hidx=번호)`)
LISTING_URL: str = f'{PETERPANZ_WEB_URL}/house/{{hidx}}'
# 매물 번호 꼴 (`fullmatch` 로 쓴다). 실측 번호는 8자리(16180029·20324788)다. 0 과 아주 긴 숫자는 요청 전에 막는다
LISTING_ID_PATTERN: re.Pattern[str] = re.compile(r'[1-9]\d{0,9}')

# 명령의 매물 유형
ListingKind = Literal['room', 'villa', 'officetel', 'store', 'apt']
# 유형 → 목록 조건 글자 `buildingType` 의 값 (피터팬 웹 이름표). 웹은 buildingType 이 없으면 목록을 부르지 않아 늘 넣는다
BUILDING_TYPES: dict[ListingKind, tuple[str, ...]] = {
    'room': ('원/투룸',),
    'villa': ('빌라/주택',),
    'officetel': ('오피스텔',),
    'store': ('상가/사무실', '건물/공장/창고', '토지/임야'),
    'apt': ('아파트',),
}
TRADE_TYPES: tuple[TradeType, ...] = ('월세', '전세', '매매', '단기임대')

# 웹 목록 한 쪽 크기
PAGE_SIZE: int = 50
# 2쪽 이후 목록 요청이 실패해도 앞 쪽에서 받은 매물은 돌려줄 예외. 공통 범위(`OPTIONAL_LOOKUP_BASE_ERRORS`)에 요청 제한을 더한다
OPTIONAL_LOOKUP_ERRORS: tuple[type[Exception], ...] = (*OPTIONAL_LOOKUP_BASE_ERRORS, RateLimitedError)
# 매물 검색 --limit 의 기본·최대 (2026-12-23 사용자 결정)
DEFAULT_LIST_LIMIT: int = 50
MAX_LIST_LIMIT: int = 200
# 역에서 받는 반경. 역 번호로 받은 신림역 952건이 모두 역에서 700m 안이었다 (2026-12-21 실측)
STATION_RADIUS_KM: float = 0.7
# 목록·상세 `floor_type`: 2 는 집주인이 층을 숨긴 매물이다. 웹은 이때 저층·중층·고층 글자만 보여 준다
HIDDEN_FLOOR_TYPE: int = 2
RELATIVE_FLOOR_TEXTS: frozenset[str] = frozenset({'저층', '중층', '고층'})

# 목록 묶음 이름 (모바일 번들 `changeHouseCount`). 서버가 묶음을 이어 붙이는 순서도 이 순서다
SECTION_NAMES: dict[str, str] = {'recommend': '추천매물', 'hasOwner': 'THE 클린매물', 'withoutFee': '이 지역 좋은 방'}
# 읽지 않는 묶음. agencyApt 는 아파트 광고 칸이고 같은 매물이 일반 목록에 다시 있다 (2026-12-23 실측: 14/14). jjin 은 웹이 그리지 않는다
SKIPPED_SECTIONS: frozenset[str] = frozenset({'agencyApt', 'jjin'})
AD_SECTION: str = 'agencyApt'
# 웹 단지 화면 `filterHouseList` 가 그리는 묶음
COMPLEX_SECTIONS: tuple[str, ...] = ('recommend', 'withoutFee')

# 목록 조건의 금액은 원 단위 글자다 (만원 입력 × 이 값)
WON_PER_MANWON: int = 10_000
# 금액 범위 한쪽이 '제한 없음' 일 때 웹이 보내는 값
UNBOUNDED_AMOUNT: str = '999'
AREA_MIN: str = '0'
# 면적 범위 위쪽이 '제한 없음' 일 때 보내는 값. 서버는 면적 999 를 어느 쪽이든 제한 없음으로 읽어 (2026-12-23 응답 debug:
# `999~1500` 은 realSizeFrom null, `0~999` 는 realSizeTo null) 면적 옵션은 998 이하만 받는다
AREA_MAX: str = '999'

# 이름표 (값은 피터팬 웹 이름표 그대로, 공백 포함). 아파트만 층·방 이름표가 다르고, 상가만 방 이름표가 없고 조건 이름표가 다르다
_FLOOR_LABELS: tuple[str, ...] = ('1층', '2층~5층', '6층~9층', '10층 이상', '반지층/지하', '옥탑')
_HOME_ROOM_LABELS: tuple[str, ...] = ('원룸', '1.5룸', '투룸', '쓰리룸 이상')
_HOME_CONDITION_LABELS: tuple[str, ...] = (
    '주차가능', '풀옵션', '남향', '반려동물', '전세자금대출', '엘리베이터', '직거래',
    '즉시입주가능', '베란다/테라스', '네이버확인', '집주인 인증', '분양권', '전입신고 가능',
)
FLOOR_LABELS: dict[ListingKind, tuple[str, ...]] = {
    'room': _FLOOR_LABELS,
    'villa': _FLOOR_LABELS,
    'officetel': _FLOOR_LABELS,
    'store': _FLOOR_LABELS,
    'apt': ('1층', '저층', '중층', '고층', '탑층'),
}
# 방 구조 (상가에는 없다)
ROOM_LABELS: dict[ListingKind, tuple[str, ...]] = {
    'room': _HOME_ROOM_LABELS,
    'villa': _HOME_ROOM_LABELS,
    'officetel': _HOME_ROOM_LABELS,
    'apt': ('원룸', '투룸', '쓰리룸 이상'),
}
CONDITION_LABELS: dict[ListingKind, tuple[str, ...]] = {
    'room': _HOME_CONDITION_LABELS,
    'villa': _HOME_CONDITION_LABELS,
    'officetel': _HOME_CONDITION_LABELS,
    'apt': _HOME_CONDITION_LABELS,
    'store': ('직거래', '네이버확인', '집주인 인증', '위반건축물 제외'),
}
# 웹 '복층만 보기'. room·villa·officetel 의 --condition 에만 더한다
MULTILAYER_LABEL: str = '복층'
HOUSEHOLD_LABELS: tuple[str, ...] = ('200세대 이하', '200세대 이상', '500세대 이상', '1000세대 이상')
BUILDING_AGE_LABELS: tuple[str, ...] = ('5년 이내', '10년 이내', '15년 이내', '20년 이내', '20년 이상')

# 정렬 (웹 `selectOrderTypeOptions`). 기본은 최신순이다 (2026-12-23 사용자 결정: 웹 기본은 '기본순'(무작위 섞기))
SORT_ORDERS: dict[str, Literal['latest', 'random']] = {'최신순': 'latest', '기본순': 'random'}
DEFAULT_SORT: str = '최신순'
