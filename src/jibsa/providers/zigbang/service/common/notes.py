"""직방 안내 문구 공용: 여러 명령이 같은 문장으로 내는 [제외] 안내."""

from collections.abc import Iterable

from jibsa.core.notes import UPDATE_MAYBE_NEEDED, note
from jibsa.providers.zigbang.service.common.text import text_or_none


def unlocated_listings_note(count: int) -> str:
    """직방이 좌표를 주지 않아 범위(동 경계·반경) 안인지 알 수 없어 뺀 매물의 [제외] 안내. room·stay·store 매물 검색이 함께 쓴다."""
    return note(
        '제외',
        f'직방이 좌표를 주지 않은 매물 {count}건은 범위 안인지 알 수 없어 뺐습니다 (total 은 셀 수 없어 null). {UPDATE_MAYBE_NEEDED}',
    )


def unnamed_stations_note(names: Iterable[str | None]) -> str | None:
    """인근 역 이름 가운데 없거나 빈 글자인 것(`station_label` 이 빼는 역)을 세어 [제외] 안내. 그런 역이 없으면 None.

    원룸·빌라·오피스텔·상가·단기임대 상세가 함께 쓴다. 세는 기준은 `station_label` 과 같은 `text_or_none` 이다.
    """
    count = sum(1 for name in names if text_or_none(name) is None)
    if not count:
        return None
    return note('제외', f'직방이 이름을 주지 않은 인근 역 {count}건은 뺐습니다. {UPDATE_MAYBE_NEEDED}')
