"""매물 상세 (listing)."""
import re

from httpx import HTTPStatusError

from jibsa.core.dates import (
    holding_unread_dates,
    keep_unread_dates,
    read_date,
)
from jibsa.core.errors import ListingUnavailableError
from jibsa.core.listing import (
    move_in_label,
    parking_label,
)
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    note,
)
from jibsa.core.numbers import (
    m2_to_pyeong,
    won_to_manwon,
)
from jibsa.providers.peterpanz.api.client import PeterpanzClient
from jibsa.providers.peterpanz.api.models.request.listing import (
    PeterpanzHouseRequestParameterModel,
)
from jibsa.providers.peterpanz.service.common.constants import (
    LISTING_ID_PATTERN,
    SOURCE,
)
from jibsa.providers.peterpanz.service.common.listing import (
    address_of,
    building_floor_of,
    deal_type_of_trade,
    floor_label,
    listing_url,
    positive_float,
    positive_int,
    price_fields,
    text_or_none,
    trade_type_of,
)
from jibsa.providers.peterpanz.service.listing.models.detail import (
    PeterpanzListingDetail,
)


# 새 꼴 관리비 칸의 조각 머리글 (2026-12-23 실측: '포함 항목' 바로 다음 조각이 항목 글자)
MANAGE_BASIS_PREFIX: str = '관리비 기준'
MANAGE_ITEMS_HEADER: str = '포함 항목'
# 항목별 금액표의 첫 조각과 항목 이름표 (표에 나오는 순서, 2026-12-24 실측 매물 9건)
MANAGE_TABLE_HEADER: str = '관리비 합계'
MANAGE_TABLE_LABELS: tuple[str, ...] = ('공용 관리비', '전기', '수도', '가스', '난방', '인터넷', 'TV', '기타 관리비')
# 금액 조각 ('8만원'·'9만 9천원'·'12,500원'). 숫자로 시작하고 0 이 아닌 숫자가 들며 '원' 으로 끝난다 ('0원' 은 아니다)
MANAGE_AMOUNT_PATTERN: re.Pattern[str] = re.compile(r'(?=\d)(?=.*[1-9]).*원')
# 관리비가 없는 매물의 첫 조각. 둘째 조각이 있어도 집주인·중개사가 쓴 메모다 (2026-12-24 실측 20315640·20315636)
MANAGE_NONE_TEXT: str = '관리비 없음'
# 따로 내는 항목의 제목. 바로 다음 조각이 포함 항목이 아니라 별도 항목이다 (2026-12-28 실측 20251749 `['6만원', '관리비 별도', '전기, 수도']`)
MANAGE_EXCLUDED_HEADER: str = '관리비 별도'
# 입주가능일의 '2027. 01. 03.' 을 공용 `move_in_label` 이 읽는 '2027.01.03' 으로 붙인다
MOVE_IN_DATE_PATTERN: re.Pattern[str] = re.compile(r'(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.?')
# 달 단위로 적은 입주가능일 ('2027. 01. 중순', 2026-12-28 실측 20324788)
MOVE_IN_PERIOD_PATTERN: re.Pattern[str] = re.compile(r'^(\d{4})\.\s*(\d{1,2})\.\s*(초순|중순|하순)')
# 날짜 뒤의 ' 이후' 는 글 끝이나 여는 괄호 앞에 있을 때만 지운다. '이후 입주 가능' 은 공용 `move_in_label` 이 지운다
MOVE_IN_AFTER_PATTERN: re.Pattern[str] = re.compile(r' 이후(?= ?\(|$)')


def _split_items(text: str | None) -> list[str]:
    """쉼표로 이은 글자를 항목으로 나눈다. 앞뒤 공백을 자르고 빈 것·'-' 는 버린다."""
    if text is None:
        return []
    return [item for item in (part.strip() for part in text.split(',')) if item not in ('', '-')]


def _move_in(text: str | None) -> str | None:
    """웹 표 '입주가능일' 글자를 공용 `move_in_label` 이 읽는 꼴로 손질해 바꾼다. 못 읽은 날짜는 손질 전 글자로 `[참고]` 에 알린다.

    달 단위로 적은 글자('2027. 01. 중순 (협의가능)')는 네이버와 같은 꼴 '2027-01 중순 (협의 가능)' 이다. 괄호 설명까지 `move_in_label` 이
    읽도록 그 달 1일로 바꿔 넘긴 뒤 날짜 자리만 되돌린다. 없는 달('2027. 13. 중순')이면 날짜처럼 못 읽은 것이다.
    """
    if text is None:
        return None
    shaped = ' '.join(text.split())
    period = MOVE_IN_PERIOD_PATTERN.match(shaped)
    if period is not None:
        shaped = MOVE_IN_PERIOD_PATTERN.sub(r'\1.\2.1', shaped)
    shaped = MOVE_IN_DATE_PATTERN.sub(r'\1.\2.\3', shaped)
    shaped = MOVE_IN_AFTER_PATTERN.sub('', shaped)
    with holding_unread_dates() as held:
        label = move_in_label(shaped)
    keep_unread_dates([(what, text) for what, _ in held])
    if label is not None and period is not None:
        return f"{label[:len('YYYY-MM')]} {period.group(3)}{label[len('YYYY-MM-DD'):]}"
    return label


def _manage_items(texts: list[str] | None) -> list[str] | None:
    """웹 표 '관리비' 행의 글자 조각에서 포함 항목을 읽는다. 항목을 보여 주지 않았으면 None (모름), 관리비가 없으면 [] 다.

    행은 네 꼴이다.
    - 항목별 금액표: 첫 조각이 '관리비 합계'. 이름표 바로 다음 조각이 0 이 아닌 금액인 항목만 포함 항목이다 (이름은 공백을 뺀다).
    - 새 꼴: '포함 항목' 조각 바로 다음 조각이 항목이다 (2026-12-23 실측).
    - 관리비 없음: 첫 조각이 '관리비 없음'. 관리비가 없으니 든 항목도 없다 ([]). 둘째 조각은 자유 메모라 읽지 않는다.
    - 옛 꼴: 첫 조각이 0 이 아닌 금액이면 둘째 조각이 항목이다. 둘째 조각이 '관리비 별도' 면 별도 항목만 보여 준 것이라 None,
      금액이 아니면 둘째 조각이 메모일 수 있어 None.
    """
    if texts is None:
        return None
    if texts[:1] == [MANAGE_TABLE_HEADER]:
        return [
            label.replace(' ', '') for label, amount in zip(texts, texts[1:])
            if label in MANAGE_TABLE_LABELS and MANAGE_AMOUNT_PATTERN.fullmatch(amount)
        ] or None
    # 메모가 '관리비 기준'·'포함 항목' 이어도 새 꼴로 읽지 않게 먼저 본다
    if texts[:1] == [MANAGE_NONE_TEXT]:
        return []
    if any(piece.startswith(MANAGE_BASIS_PREFIX) or piece == MANAGE_ITEMS_HEADER for piece in texts):
        if MANAGE_ITEMS_HEADER not in texts:
            return None
        index = texts.index(MANAGE_ITEMS_HEADER) + 1
        # 항목 글자가 비면 빈 조각이 빠져 다음 제목이 이 자리에 온다
        if index >= len(texts) or texts[index].startswith(MANAGE_BASIS_PREFIX) or texts[index] == MANAGE_EXCLUDED_HEADER:
            return None
        return _split_items(texts[index]) or None
    if len(texts) < 2 or MANAGE_AMOUNT_PATTERN.fullmatch(texts[0]) is None or texts[1] == MANAGE_EXCLUDED_HEADER:
        return None
    return _split_items(texts[1]) or None


def _yes_no(code: int | None) -> bool | None:
    """aptInfo 의 있음/없음 코드(1·0)를 읽는다. 그 밖의 값은 모름(None)이다 (위반건축물은 웹 표가 '-' 인 매물에 2 가 온다)."""
    return code == 1 if code in (0, 1) else None


def get_listing(client: PeterpanzClient, listing_ref: str) -> PeterpanzListingDetail:
    """매물 상세 (요청 1회, 번호가 아니면 0회). 본문·사진·연락처·좌표·집주인 정보·호수는 옮기지 않는다.

    웹 상세 페이지 HTML 의 aptInfo 와 상세 표에서 읽는다. 피터팬이 상태를 주지 않으면 상세를 내고 `notes` 에 `[참고]` 로 알린다.
    상세 표를 한 행도 못 읽었을 때도 상세를 내고 `[참고]` 로 알린다.

    Raises:
        ListingUnavailableError: 번호 꼴이 아닌 값, 없는 번호(404), 거래 완료·비공개, 모르는 거래 유형.
    """
    ref = listing_ref.strip()
    if LISTING_ID_PATTERN.fullmatch(ref) is None:
        raise ListingUnavailableError(SOURCE, listing_ref)
    try:
        page = client.run_request_house(PeterpanzHouseRequestParameterModel(hidx=int(ref)))
    except HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise ListingUnavailableError(SOURCE, listing_ref) from None
        raise
    notes: list[str] = []
    if page.status is None:
        # 상태를 모르면 내려간 매물이라고 단정하지 않고 상세를 낸다 (거래 완료·비공개는 aptInfo 없이 제목으로 parser 가 가린다)
        notes.append(note('참고', f'피터팬이 매물 상태를 주지 않아 거래 가능한지 확인하지 못했습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    elif page.status != 'LIVE':
        raise ListingUnavailableError(SOURCE, listing_ref, status=page.status)
    info = page.info
    if info is None:
        # parser 는 aptInfo 를 읽으면 info 를 채우고, info 가 없는 거래 완료·비공개는 위에서 걸려 오지 않는 갈래다
        raise ListingUnavailableError(SOURCE, listing_ref, status='UNKNOWN')
    trade_type = trade_type_of(info.contract_type)
    if trade_type is None:
        raise ListingUnavailableError(SOURCE, listing_ref, reason='UNKNOWN_TRADE_TYPE')

    if not page.rows:
        # 매일 API 감시가 이 안내의 `UPDATE_MAYBE_NEEDED` 문구를 고장으로 본다
        notes.append(note('참고', f'피터팬 상세 표를 읽지 못해 options·safety 등 표에서 읽는 칸이 null(모름)입니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    # 같은 이름의 행이 둘이면 앞의 것을 쓴다
    rows: dict[str, list[str]] = {}
    for row in page.rows:
        rows.setdefault(row.label, row.texts)

    def text(label: str) -> str | None:
        return text_or_none(' '.join(rows[label])) if label in rows else None

    def items(label: str) -> list[str]:
        return _split_items(text(label))

    # 행이 없으면 모름(None), 행이 있는데 항목이 없으면('-'·빈 값) 없음([])
    # 리뷰 오탐 (2026-12-28): 세 줄 중 일부만 있어도 모름이 아니다. 웹 상가 표에는 '생활시설' 줄이 없고, 값이 없는 줄은 빠지지 않고 '-' 로
    # 온다 (실측 상가 20374186·20373799·20365440, 주거 20326338·20375699). 일부만 있을 때 null 로 두면 상가 options 가 모두 사라진다
    option_labels = [label for label in ('냉방시설', '생활시설', '기타시설') if label in rows]
    options = [item for label in option_labels for item in items(label)] if option_labels else None
    safety = items('보안시설') if '보안시설' in rows else None
    area_m2 = positive_float(info.real_size)
    building_type = text_or_none(info.building_type)
    apartment = None if building_type is None else building_type == '아파트'
    apt_dong = text_or_none(info.apt_dong) if apartment else None
    # 피터팬은 모르는 수를 0 으로 준다 (`positive_int`). 동은 글자('B')로도 와서 여기서 거른다
    if apt_dong == '0':
        apt_dong = None
    if apt_dong is not None and not apt_dong.endswith('동'):
        apt_dong = f'{apt_dong}동'
    direction = text_or_none(info.direction)
    return PeterpanzListingDetail(
        source=SOURCE,
        id=ref,
        url=listing_url(int(ref)),
        trade_type=trade_type,
        property_type=text_or_none(info.building_type_text) or text_or_none(info.building_type),
        room_type=text_or_none(info.room_type),
        title=text_or_none(info.subject),
        **price_fields(trade_type, info.deposit, info.monthly_fee),
        manage_cost_manwon=won_to_manwon(info.maintenance_cost),
        area_m2=area_m2,
        area_pyeong=m2_to_pyeong(area_m2),
        supply_area_m2=positive_float(info.supplied_size),
        floor=floor_label(info.floor_type, info.floor_text),
        building_floor=building_floor_of(info.floors),
        address=address_of(info.sido, info.sigungu, info.dong),
        registered_date=read_date(info.live_start_date, '등록일'),
        # 리뷰 오탐 (2026-12-28): 다른 종류의 날짜(`building_date_type_name`)면 사용승인일은 모르는 값이라 null 이다. 이 칸에 다른 뜻의 날짜를 내지 않는다
        approved_date=read_date(info.building_date, '사용승인일') if info.building_date_type_name == '사용승인일' else None,
        room_count=positive_int(info.bedroom_count),
        bathroom_count=positive_int(info.bathroom_count),
        # 리뷰 오탐 (2026-12-24): 서버 direction 은 '남'·'남동' 처럼 방위만 보내 '향' 을 붙인다 (aptInfo `direction` 칸 '남동' 꼴, 2026-12-24 실측 20351944 출력 '남향').
        # '남향' 꼴로 오는 것은 응답 형식이 바뀐 것이다
        direction=None if direction is None else f'{direction}향',
        direction_criterion=text_or_none(info.direction_base_name),
        move_in=_move_in(text_or_none(info.move_text)),
        # 리뷰 오탐 (2026-12-28): 웹 표도 '총주차대수 2대' 와 '주차 불가' 를 함께 보여 준다 (20244198)
        parking=parking_label(
            _yes_no(info.have_parking_lot),
            f'총 {info.total_parking_space}대' if info.total_parking_space else None,
        ),
        has_elevator=_yes_no(info.have_elevator),
        options=options,
        safety=safety,
        heating=text('난방방식'),
        loan=text('융자금'),
        manage_cost_includes=_manage_items(rows.get('관리비')),
        residence_type=text_or_none(info.law_usage_name),
        non_compliant_building=_yes_no(info.illegal_building),
        deal_type=deal_type_of_trade(info.trade_type),
        apartment=apartment,
        complex_id=positive_int(info.apt_id) if apartment else None,
        complex_name=text('아파트명') if apartment else None,
        building_dong=apt_dong,
        household_count=positive_int(info.household) if apartment else None,
        notes=notes,
    )
