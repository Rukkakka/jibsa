"""주소 다듬기: 시·도 줄임말을 정식 이름으로 맞추고 주소 조각을 잇는다. 모든 소스의 service 가 쓴다."""

from typing import overload


# 시·도 줄임말 → 정식 명칭. 직방·네이버는 '서울시'·'강원도'·'제주도' 처럼 줄이거나 옛 이름을 쓰고
# 당근은 정식 명칭을 써서, 합친 결과에서 같은 지역이 달라 보이지 않도록 정식 명칭으로 맞춘다.
SIDO_OFFICIAL_NAMES: dict[str, str] = {
    '서울': '서울특별시',
    '서울시': '서울특별시',
    '부산': '부산광역시',
    '부산시': '부산광역시',
    '대구': '대구광역시',
    '대구시': '대구광역시',
    '인천': '인천광역시',
    '인천시': '인천광역시',
    # 광주광역시·전라남도는 전남광주통합특별시로 합쳐졌다 (2026-10-10 실측: 당근·직방·네이버 모두 이 이름).
    # 주소 첫 단어만 보므로 경기도 광주시('경기도 광주시 …')와 섞이지 않는다.
    '광주': '전남광주통합특별시',
    '광주시': '전남광주통합특별시',
    '광주광역시': '전남광주통합특별시',
    # 네이버 자동완성·시·도 목록과 직방은 '전남광주시 광산구' 처럼 줄인다 (2026-10-11 네이버 실측)
    '전남광주': '전남광주통합특별시',
    '전남광주시': '전남광주통합특별시',
    '대전': '대전광역시',
    '대전시': '대전광역시',
    '울산': '울산광역시',
    '울산시': '울산광역시',
    '세종': '세종특별자치시',
    '세종시': '세종특별자치시',
    '경기': '경기도',
    '강원': '강원특별자치도',
    '강원도': '강원특별자치도',
    '충북': '충청북도',
    '충남': '충청남도',
    '전북': '전북특별자치도',
    # 네이버 시·도 목록의 이름 (legalDivisionName, 2026-10-11)
    '전북도': '전북특별자치도',
    '전라북도': '전북특별자치도',
    '전남': '전남광주통합특별시',
    '전라남도': '전남광주통합특별시',
    '경북': '경상북도',
    '경남': '경상남도',
    '제주': '제주특별자치도',
    '제주도': '제주특별자치도',
}
# 시·도 표에 옛 광주광역시로 있지만 사용자가 지역 이름으로 주면 경기도 광주시인 이름 (옛 광주광역시는 '광주'·'전남광주').
# 주소 첫 단어는 늘 시·도라 주소 정규화는 표를 그대로 쓰고, 사용자가 준 이름을 시·도로 넓힐 때만 이 이름을 뺀다.
# 소스마다 따로 두면 한쪽만 빠뜨린다 (2026-10-28: 다방 동 이름 앞 낱말 '광주시' 가 빠져 '광주시 송정동' 이 두 곳에 맞았다)
CITY_NAMES_NOT_SIDO: frozenset[str] = frozenset({'광주시'})


@overload
def normalize_address(address: str) -> str: ...


@overload
def normalize_address(address: None) -> None: ...


@overload
def normalize_address(address: str | None) -> str | None: ...


def normalize_address(address: str | None) -> str | None:
    """주소 첫 단어(시·도)를 정식 명칭으로 바꾼다 ('서울시 강남구' → '서울특별시 강남구').

    세종은 시·군·구가 없는데 소스가 '세종시 세종 반곡동'·'세종시 세종시 반곡동' 처럼 시를 한 번 더
    넣으므로 그 단어를 뺀다. 첫 단어가 이미 정식 명칭이어도 뺀다 (2026-10-10 실측: 직방 아파트 목록은
    '세종특별자치시 세종 반곡동', 2026-10-11 실측: 직방 상가 목록·상세는 local1·local2 가 둘 다
    '세종특별자치시'). 모르는 시·도거나 공백뿐이면 그대로 둔다.
    """
    words = address.split() if address else []
    if not words:
        return address
    first, *rest = words
    sido = SIDO_OFFICIAL_NAMES.get(first) or (first if first in SIDO_OFFICIAL_NAMES.values() else None)
    if sido is None:
        return address
    if sido == '세종특별자치시' and rest and rest[0] in ('세종', '세종시', '세종특별자치시'):
        rest = rest[1:]
    return ' '.join([sido, *rest])


def join_address(*parts: str | None) -> str | None:
    """주소 조각(시/구/동/번지)을 빈 값 없이 이어 붙인다."""
    address = ' '.join(part for part in parts if part)
    return address or None
