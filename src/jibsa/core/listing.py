import re

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
)

from jibsa.core.address import normalize_address
from jibsa.core.dates import (
    add_unread_date,
    iso_date,
)
from jibsa.core.result import Result

from typing import (
    Annotated,
    Any,
    Literal,
    TypeVar,
)


# 입주 가능일 문구 끝의 괄호 설명 ('2026.10.15 이후 입주 가능 (입주협의)'). 괄호 안에 한 겹의 괄호(중개사 글 '잔금(협의)')까지 받는다
MOVE_IN_PAREN_PATTERN: re.Pattern[str] = re.compile(r'^(.*?)\s*\(((?:[^()]|\([^()]*\))*)\)$')
MOVE_IN_NOW: str = '즉시입주'
# 입주 문구 괄호 안에서 협의 가능으로 읽는 설명 (띄어쓰기를 지우고 견준다). 다른 설명은 그대로 붙인다 (`move_in_label`)
MOVE_IN_NEGOTIABLE: str = '협의가능'
# 네이버 매물의 지하층 표기 ('B1' = 지하 1층)
BASEMENT_FLOOR_PATTERN: re.Pattern[str] = re.compile(r'^B(\d+)$')
RELATIVE_FLOOR_LABELS: dict[str, str] = {'저': '저층', '중': '중층', '고': '고층'}

# 거래 유형별로 원래 존재하지 않는 가격 필드. 출력에서 키째 뺀다. 연세(당근 제주)만 1년치 월세 `yearly_rent_manwon` 이 있고
# 월세 `rent_manwon` 은 없다 (연세를 월세로 나눈 값은 당근 웹에도 없다)
NOT_APPLICABLE_PRICE_FIELDS: dict[str, frozenset[str]] = {
    '매매': frozenset({'deposit_manwon', 'rent_manwon', 'yearly_rent_manwon'}),
    '전세': frozenset({'price_manwon', 'rent_manwon', 'yearly_rent_manwon'}),
    '월세': frozenset({'price_manwon', 'yearly_rent_manwon'}),
    '단기임대': frozenset({'price_manwon', 'yearly_rent_manwon'}),
    '연세': frozenset({'price_manwon', 'rent_manwon'}),
}

Source = Literal['naver', 'zigbang', 'daangn', 'dabang', 'peterpanz']
# 연세는 1년치 월세를 한 번에 내는 제주 거래로, 당근만 준다 (YearTrade)
TradeType = Literal['매매', '전세', '월세', '단기임대', '연세']
# 다섯 소스가 함께 쓰는 거래 유형. 연세가 없는 소스의 거래 유형 안내(`infer_trade_types`)에 연세를 섞지 않는다
SHARED_TRADE_TYPES: tuple[TradeType, ...] = ('매매', '전세', '월세', '단기임대')
# 예약 상태를 알려 주는 소스(당근)의 거래 상태. 거래완료는 내보내지 않는다 (만료 매물)
ListingStatus = Literal['판매중', '예약중']


class Listing(BaseModel):
    """소스와 무관하게 정규화한 매물 한 건 (목록 결과).

    jibsa 는 탐색용이라 매물을 고르는 데 필요한 정보만 담고, 사진·연락처·
    본문처럼 원 사이트를 대신하게 되는 정보는 담지 않는다. 확인과
    문의는 `url` 의 원 사이트에서 한다.

    소스마다 가격 단위가 다르므로(네이버: 원, 직방·당근: 만원) 모든 금액은
    **만원** 으로 통일한다. LLM 이 단위를 혼동하지 않도록 필드명에 단위를 붙인다.

    출력에서 값이 없는 필드는 의미에 따라 다르게 나타낸다.

    - 해당 없음 (그 거래 유형에 원래 없는 항목, 예: 월세의 `price_manwon`): 키를 뺀다
    - 모름 (해당은 되지만 소스가 알려 주지 않은 항목): `null`

    목록에서 소스가 늘 주지 않는 필드(당근 `manage_cost_manwon`·`registered_date`, 네이버
    `room_type`)도 키를 빼지 않고 `null` 이다. 키를 빼면 해당 없음으로 읽혀 관리비 없는 매물로 셈한다 (`null` 이면 상세를
    보라고 docs/llm.md 가 이른다). 결과 전체가 같은 값인 `source`·`trade_type` 도 소스를 섞어 비교할 때 매물 하나만 보고
    읽도록 남긴다. 출력을 줄이는 길은 `--fields` 다 (2026-10-23 실측: 직방 room 30건 14,424자 → docs/llm.md 권장 9필드
    7,540자, 48% 감소. 당근 목록에서 늘 null 인 세 필드는 매물 출력의 15%).

    Args:
        source: 매물을 가져온 소스.
        id: 소스 안에서의 매물 ID. 상세 명령에 그대로 넘긴다.
        url: 원 사이트 매물 페이지 URL.
        trade_type: 거래 유형.
        status: 거래 상태 ('판매중', '예약중'). 예약 상태를 알려 주는 소스(당근)만 채운다. 그 밖의 소스는 해당 없음이라
            출력에서 키를 뺀다. Defaults to None.
        property_type: 매물 유형 (원룸, 오피스텔, 빌라, 아파트 ...). 소스가 유형을 주지 않으면 null.
        room_type: 방 구조 (오픈형원룸 ... 포룸이상). 소스가 알려줄 때만.
            Defaults to None.
        title: 매물 한 줄 제목. Defaults to None.
        price_manwon: 매매가(만원). Defaults to None.
        deposit_manwon: 보증금 또는 전세금(만원). Defaults to None.
        rent_manwon: 월세(만원). Defaults to None.
        yearly_rent_manwon: 연세(만원). 1년치 월세를 한 번에 내는 제주 거래(당근 연세)에만 있다.
            Defaults to None.
        manage_cost_manwon: 월 관리비(만원). Defaults to None.
        area_m2: 전용면적(㎡). Defaults to None.
        area_pyeong: 전용면적(평). Defaults to None.
        floor: 해당 층 (예 '3', '반지하', '지하1', '옥탑'). 숫자로 온 지하층은
            `normalize_floor` 로 맞춘다. Defaults to None.
        building_floor: 건물 전체 층수. Defaults to None.
        address: 지번 주소. 소스가 번지를 주면 번지까지, 아니면 동까지. 시·도는 정식
            명칭으로 맞춘다 (`normalize_address`). Defaults to None.
        lat: 위도. 거리 계산용이며 출력하지 않는다. Defaults to None.
        lng: 경도. 거리 계산용이며 출력하지 않는다. Defaults to None.
        has_center: 검색 중심에서 거리를 재는 조회인지. 출력하지 않는다. Defaults to False.
        distance_km: 검색 중심점에서의 거리(km). Defaults to None.
        registered_date: 등록·노출 시작일 (YYYY-MM-DD). Defaults to None.
        approved_date: 사용승인일 (YYYY-MM-DD).
            Defaults to None.
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    source: Annotated[
        Source,
        Field(description='매물을 가져온 소스')
    ]
    id: Annotated[
        str,
        Field(description='소스 안에서의 매물 ID. 상세 명령에 그대로 넘긴다')
    ]
    url: Annotated[
        str,
        Field(description='원 사이트 매물 페이지 URL. 확인·문의·계약은 여기서')
    ]
    trade_type: Annotated[
        TradeType,
        Field(description='거래 유형')
    ]
    status: Annotated[
        ListingStatus | None,
        Field(description='거래 상태 (판매중, 예약중). 예약중은 계약이 깨질 수 있어 내보낸다. 예약 상태가 없는 소스는 키를 뺀다')
    ] = None
    property_type: Annotated[
        str | None,
        Field(description='매물 유형 (원룸, 오피스텔, 빌라, 아파트 ...). 소스가 유형을 주지 않으면 null')
    ]
    room_type: Annotated[
        str | None,
        Field(description='방 구조 (오픈형원룸, 분리형원룸, 복층형원룸, 투룸, 쓰리룸, 포룸이상). 소스가 알려줄 때만. 당근 투룸 이상은 목록에 방 수가 없어 null')
    ] = None
    title: Annotated[
        str | None,
        Field(description='매물 한 줄 제목')
    ] = None
    price_manwon: Annotated[
        float | None,
        Field(description='매매가 (만원)')
    ] = None
    deposit_manwon: Annotated[
        float | None,
        Field(description='보증금 또는 전세금 (만원)')
    ] = None
    rent_manwon: Annotated[
        float | None,
        Field(description='월세 (만원)')
    ] = None
    yearly_rent_manwon: Annotated[
        float | None,
        Field(description='연세 (만원, 1년치를 한 번에 낸다. 월세 아님). 제주 연세 거래(당근)에만 있고 그 밖에는 키가 없다')
    ] = None
    manage_cost_manwon: Annotated[
        float | None,
        Field(description='월 관리비 (만원)')
    ] = None
    area_m2: Annotated[
        float | None,
        Field(description='전용면적 (㎡)')
    ] = None
    area_pyeong: Annotated[
        float | None,
        Field(description='전용면적 (평)')
    ] = None
    floor: Annotated[
        str | None,
        Field(description="해당 층 (예 '3', '반지하', '지하1', '옥탑', '중층'). 출력에는 숫자 floor_number 가 뒤에 붙는다")
    ] = None
    building_floor: Annotated[
        str | None,
        Field(description='건물 전체 층수')
    ] = None
    address: Annotated[
        str | None,
        Field(description='지번 주소 (소스가 주면 번지까지, 아니면 동까지)')
    ] = None
    lat: Annotated[
        float | None,
        Field(exclude=True, description='위도. 거리 계산용, 출력 안 함')
    ] = None
    lng: Annotated[
        float | None,
        Field(exclude=True, description='경도. 거리 계산용, 출력 안 함')
    ] = None
    has_center: Annotated[
        bool,
        Field(exclude=True, description='검색 중심에서 거리를 재는 조회인지. 출력하지 않는다. 참이면 거리를 모를 때 distance_km 가 null(모름), 거짓이면 distance_km 키를 뺀다(해당 없음)')
    ] = False
    distance_km: Annotated[
        float | None,
        Field(description='검색 중심점에서의 거리 (km)')
    ] = None
    registered_date: Annotated[
        str | None,
        Field(description='등록·노출 시작일 (YYYY-MM-DD, 한국 날짜)')
    ] = None
    approved_date: Annotated[
        str | None,
        Field(description='사용승인일 (YYYY-MM-DD)')
    ] = None

    @field_validator('address')
    @classmethod
    def official_sido_name(cls, value: str | None) -> str | None:
        if value is None or value.strip() in ('', '-'):
            return None
        return normalize_address(value)

    @field_validator('floor')
    @classmethod
    def unified_floor_label(cls, value: str | None) -> str | None:
        if value is None or value.strip() in ('', '-'):
            return None
        return normalize_floor(value)

    def not_applicable_fields(self) -> frozenset[str]:
        """이 매물에 원래 존재하지 않는 필드. 출력에서 키째 뺀다.

        거래 유형에 없는 가격 필드와, 중심 없는 조회(`has_center` 거짓)라 거리가 없는
        경우(단지 매물 목록 등)의 `distance_km`, 예약 상태를 알려 주지 않는 소스의 `status` 다.
        """
        fields = NOT_APPLICABLE_PRICE_FIELDS.get(self.trade_type, frozenset())
        if self.distance_km is None and not self.has_center:
            fields = fields | {'distance_km'}
        if self.status is None:
            fields = fields | {'status'}
        return fields

    @model_serializer(mode='wrap')
    def drop_not_applicable(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        for field in self.not_applicable_fields():
            data.pop(field, None)
        # 층이 해당 없는 매물(네이버 토지 등)은 floor 키가 없어 층 숫자도 붙지 않는다
        # 층이 '3'·'지하1'·'중층' 처럼 섞여 와 층으로 거르거나 정렬하기 어려워 숫자를 floor 바로 뒤에 붙인다
        return with_floor_number(data)


ListingT = TypeVar('ListingT', bound=Listing)


class ListingDetail(Listing, Result):
    """상세 조회로 보강한 매물. 매물을 고르는 데 필요한 사실만 더한다.

    사진, 본문, 중개사 연락처, 도로명 주소, 조회수는 담지 않는다.

    `move_in`·`parking` 은 모든 소스가 같은 꼴이다 (`move_in_label`·`parking_label`: '2026-10-24', '즉시입주',
    뒤에 ' (협의 가능)' / '가능', '불가', '가능 (총 4대)'). 네이버 `move_in` 만 '2026-12-01 이내'·'2026-12-01 이후' 도,
    네이버·피터팬만 '2026-11 초순'(중순·하순도)도 쓴다. 네이버 단지 유형(아파트·오피스텔·재건축·분양권) `parking` 만 가능·불가 없이 단지 대수
    `'단지 전체 N대 (세대당 M대)'` 다 (웹 칸에 주차가능여부가 없어 `parking_label` 을 쓰지 않는다). `nearby_stations` 는 소스 표기대로라 괄호 안 내용이 소스마다 다르다 (노선 / 도보 분).

    Args:
        room_count: 방 수. Defaults to None.
        bathroom_count: 욕실 수. Defaults to None.
        direction: 방향. Defaults to None.
        move_in: 입주 가능일. Defaults to None.
        parking: 주차 가능 여부·대수. Defaults to None.
        has_elevator: 엘리베이터 유무. Defaults to None.
        options: 옵션·시설. 소스가 주지 않으면 None, 줬는데 없으면 []. Defaults to None.
        manage_cost_includes: 관리비 포함 항목. Defaults to None.
        nearby_stations: 인근 지하철역. Defaults to None.
    """

    room_count: Annotated[
        int | None,
        Field(description='방 수')
    ] = None
    bathroom_count: Annotated[
        int | None,
        Field(description='욕실 수')
    ] = None
    direction: Annotated[
        str | None,
        Field(description='방향')
    ] = None
    move_in: Annotated[
        str | None,
        Field(
            description="입주 가능일 ('2026-10-24', '즉시입주', 협의 가능하면 뒤에 ' (협의 가능)'. 네이버는 "
            "'2026-12-01 이내'·'2026-12-01 이후'·'2026-11 초순'·연월만 온 '2026-12' 도, 날짜 없이 협의만 가능하면 '협의 가능'. "
            "피터팬도 '2026-11 초순' 을 쓴다)"
        )
    ] = None
    parking: Annotated[
        str | None,
        Field(description="주차 ('가능', '불가', 대수가 있으면 '가능 (총 4대)'. 가능 여부를 모르면 대수만)")
    ] = None
    has_elevator: Annotated[
        bool | None,
        Field(description='엘리베이터 유무')
    ] = None
    options: Annotated[
        list[str] | None,
        Field(description='옵션·시설 (에어컨, 세탁기 ...). 소스가 알려 주지 않으면 null')
    ] = None
    manage_cost_includes: Annotated[
        list[str] | None,
        Field(description='관리비 포함 항목. 소스가 알려 주지 않거나 소스가 빈 항목을 줘 셀 수 없으면 null')
    ] = None
    nearby_stations: Annotated[
        list[str] | None,
        Field(description='인근 지하철역. 소스가 알려 주지 않으면 null. 직방은 노선, 당근은 도보 시간을 붙인다')
    ] = None

    def not_applicable_fields(self) -> frozenset[str]:
        # 상세 조회에는 검색 중심점이 없어 거리가 해당 없다.
        return super().not_applicable_fields() | {'distance_km'}


def normalize_floor(floor: str | None) -> str | None:
    """숫자·B 로 온 지하층을 직방 표기에 맞추고 ('0.5' → '반지하', '-1'·'B1' → '지하1'), 저·중·고를 저층·중층·고층으로 맞춘다.

    당근은 반지하를 0.5, 지하를 음수로, 네이버는 지하를 음수나 'B1' 로 준다. 직방은 처음부터
    '반지하' 로 준다. 층을 숫자 대신 밝힌 매물은 직방·네이버가 '저'·'중'·'고', 당근이 '저층'·'중층'·'고층' 으로 준다
    (2026-10-20 실측: 강남역·역삼동 목록). 그 밖의 값('3', '옥탑방' ...)은 그대로 둔다.
    """
    if floor is None:
        return None
    if floor in RELATIVE_FLOOR_LABELS:
        return RELATIVE_FLOOR_LABELS[floor]
    basement = BASEMENT_FLOOR_PATTERN.match(floor)
    if basement is not None:
        return f'지하{int(basement.group(1))}'
    try:
        number = float(floor)
    except ValueError:
        return floor
    if number == 0.5:
        return '반지하'
    if number < 0 and number.is_integer():
        return f'지하{int(-number)}'
    return floor


def floor_number(floor: str | None) -> int | None:
    """정규화한 층(`normalize_floor`)의 숫자. 지상은 양수, 지하는 음수다 ('3' → 3, '지하1' → -1).

    반지하·저층·옥탑처럼 몇 층인지 모르는 표기는 None (모름)이다. 층으로 거르거나 정렬할 때 쓴다.
    """
    if floor is None:
        return None
    # isdigit 은 int() 가 못 읽는 위첨자('²')도 받아 직렬화 중에 ValueError 가 난다. isdecimal 은 int() 가 읽는 숫자만 받는다
    if floor.isdecimal():
        return int(floor)
    if floor.startswith('지하') and floor[2:].isdecimal():
        return -int(floor[2:])
    return None


def insert_after(data: dict[str, Any], anchor: str, key: str, value: Any) -> dict[str, Any]:
    """`anchor` 키 바로 뒤에 `key` 를 넣은 새 dict. `anchor` 가 없으면 맨 뒤에 넣는다 (출력 JSON 의 키 순서를 맞출 때)."""
    if anchor not in data:
        return {**data, key: value}
    result: dict[str, Any] = {}
    for name, item in data.items():
        result[name] = item
        if name == anchor:
            result[key] = value
    return result


def floor_text(value: int | str | None) -> str | None:
    """거래·실거래 행의 층 값을 매물과 같은 글자로 쓴다. None 은 None (`3` → '3', `-1` → '지하1')."""
    if value is None:
        return None
    return normalize_floor(str(value))


def with_floor_number(data: dict[str, Any]) -> dict[str, Any]:
    """직렬화한 dict 에 `floor` 키가 있으면 바로 뒤에 `floor_number` 를 붙인다. 층 키가 없으면(해당 없음) 그대로 돌려준다."""
    if 'floor' not in data:
        return data
    return insert_after(data, 'floor', 'floor_number', floor_number(data['floor']))


def move_in_label(value: str | None, *, negotiable: bool = False) -> str | None:
    """입주 가능일을 모든 소스가 같은 꼴로 쓴다: 날짜는 `YYYY-MM-DD`, 날짜 없이 바로면 `즉시입주`, 협의 가능하면
    뒤에 ` (협의 가능)`.

    직방 옛 상세 API 의 문장('즉시 입주 가능 (협의가능)', '2026.10.15 이후 입주 가능 (입주협의)')도 받는다. 괄호 안이
    '협의가능'(띄어쓰기 무시)이면 협의 가능, 즉시입주면 뺀다. 그 밖의 설명('입주협의'·'현세입자 빠른협의')은 직방 웹 화면처럼
    뒤에 그대로 붙인다 (2026-11-26 사용자 결정: 전에는 '협의' 가 든 설명을 모두 '협의 가능' 으로 바꿔 중개사가 쓴 뜻이 사라졌다).
    날짜를 읽지 못하면 모름(None)이고 원래 문구는 `[참고]` 안내로 알린다 (`read_date`). 날짜 자리가 비었거나 `-` 면 소스가
    값 없음으로 준 것이라 안내 없는 모름이다.
    """
    # 소스가 값 없음으로 주는 '-' 는 안내 없는 모름이다 (read_date 와 같다)
    if value is None or value.strip() in ('', '-'):
        return None
    text = value.strip()
    match = MOVE_IN_PAREN_PATTERN.match(text)
    head, extra = (match.group(1).strip(), match.group(2).strip()) if match else (text, '')
    if extra.replace(' ', '') == MOVE_IN_NEGOTIABLE:
        negotiable, extra = True, ''
    elif extra.replace(' ', '') == MOVE_IN_NOW:
        extra = ''
    head = head.replace('이후 입주 가능', '').strip()
    if head in ('', '-'):
        # 날짜 자리가 값 없음이면 괄호 설명만 있어도 안내 없는 모름이다 (read_date 와 같다)
        return None
    if '즉시' in head:
        label = MOVE_IN_NOW
    else:
        date = iso_date(head)
        if date is None:
            # 못 읽은 입주일은 받은 글자를 내지 않고 모름(None)이다. 원래 글자(괄호 안 협의 문구 포함)는 `[참고]` 안내로 알린다
            # (`read_date` 와 같다, 2026-11-26 사용자 결정)
            add_unread_date('입주일', text)
            return None
        label = date
    if extra:
        label += f' ({extra})'
    return with_negotiable(label, negotiable)


def with_negotiable(label: str, negotiable: bool | None) -> str:
    """입주 시기 글자 뒤에 협의 가능이면 ` (협의 가능)` 을 붙인다. 소스마다 같은 꼴로 쓰도록 접미사를 한 곳에 둔다."""
    return label + (' (협의 가능)' if negotiable else '')


def parking_label(available: bool | None, detail: str | None = None) -> str | None:
    """주차를 모든 소스가 같은 꼴로 쓴다: `가능`·`불가`, 대수가 있으면 괄호로 붙인다 (`가능 (총 4대)`). 가능 여부를 모르면 대수만."""
    status = None if available is None else '가능' if available else '불가'
    if status and detail:
        return f'{status} ({detail})'
    return status or detail


def listing_model_field_names(model: type[BaseModel]) -> list[str]:
    """그 모델이 출력에 내는 필드 이름을 선언 순서대로. `floor` 가 있으면 바로 뒤에 `floor_number` (`with_floor_number` 와 같은 규칙)."""
    names = [name for name, field in model.model_fields.items() if not field.exclude]
    if 'floor' in names:
        names.insert(names.index('floor') + 1, 'floor_number')
    return names


def listing_field_names() -> frozenset[str]:
    """출력에 나올 수 있는 매물 필드 이름 (`Listing` 과 소스별 하위 모델·상세, `floor` 가 있는 모델은 `floor_number` 도). `--fields` 를 검증한다.

    하위 모델은 소스 모듈을 불러온 뒤에야 보이므로 명령을 모두 등록한 뒤(옵션을 읽을 때) 부른다.
    """
    names: set[str] = set()
    models: list[type[Listing]] = [Listing]
    while models:
        model = models.pop()
        names.update(listing_model_field_names(model))
        models.extend(model.__subclasses__())
    return frozenset(names)


def listing_as(model: type[ListingT], listing: Listing, **extra: Any) -> ListingT:
    """`listing` 을 필드를 더한 하위 모델(역 도보 시간·통근 시간·순위·상세·건물 용도)로 옮긴다.

    `model_dump()` 는 출력에서 빼는 필드(`lat`·`lng` 처럼 `exclude=True`)를 버리므로 쓰지 않고 필드 값을 그대로 옮긴다.
    `extra` 는 옮긴 칸을 덮어쓴다.
    """
    return model(**{**{name: getattr(listing, name) for name in type(listing).model_fields}, **extra})
