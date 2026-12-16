"""다방 목록 쪽 넘김 따라가기와 더 있다·멈췄다·제외 안내."""
from collections.abc import Callable
from math import ceil

from jibsa.core.korean import particle
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    more_hint,
    note,
    null_items_note,
)
from jibsa.providers.dabang.api.models.response.common import (
    DabangRoomItemModel,
    DabangRoomListResultModel,
)
from jibsa.providers.dabang.service.common.constants import (
    MAX_LIST_LIMIT,
    PAGE_SIZE,
    REGION_INFO_MAX_LIMIT,
)
from jibsa.providers.dabang.service.common.models import (
    DabangPage,
    DabangPages,
    T,
)

from typing import Any


def more_after(server_has_more: bool | None, rows: int, *, cut: int = 0) -> bool | None:
    """다방 목록 한 쪽 뒤에 더 있는지.

    limit 에 맞춰 잘라 내고 쓰지 않은 줄(`cut`)이 있으면 서버 hasMore 와 상관없이 더 있다. 잘라 낸 줄이 없으면 서버 hasMore 를
    따르되, 빈 쪽(`rows` 0)이면 hasMore 가 와도 더 없다고 본다 (빈 쪽을 상한까지 묻고 '다방에 더 있음' 이라고 잘못 알리지
    않게, 2026-11-14 리뷰). 서버가 hasMore 를 주지 않으면(None) 잘라 낸 줄이 없고 빈 쪽이 아닐 때 None 이다 (더 있는지 모름.
    부르는 쪽은 거기서 멈추고 `unknown_more_note` 를 낸다).

    Args:
        server_has_more: 서버가 준 hasMore. 주지 않으면 None.
        rows: 그 쪽에 온 줄 수. 빈 항목(null)만 와서 뺀 쪽은 빈 쪽이 아니라 뺀 수까지 더해 준다.
        cut: limit 에 맞춰 잘라 내고 쓰지 않은 줄 수. Defaults to 0.
    """
    if cut > 0:
        return True
    if rows == 0:
        return False
    return server_has_more


def room_list_page(result: DabangRoomListResultModel) -> tuple[DabangPage[DabangRoomItemModel] | None, int]:
    """매물 목록 응답 한 쪽을 (그 쪽, 함께 온 광고 수) 로.

    광고는 첫 쪽에만 와서 쪽마다 더해도 같은 광고를 두 번 세지 않는다 (2026-10-28 실측: 역삼동 원룸 1~3쪽 광고 8·0·0건).
    매물 목록(`roomList`)이 null 이면 그 쪽은 None 이다.
    """
    # 광고 칸에서 뺀 빈 항목도 광고가 있던 자리라 광고 수에 센다
    premium = sum(len(group.room_list) + group.null_items('room_list') for group in result.premium_list)
    if result.room_list is None:
        # 다방은 0건이면 빈 목록을 준다 (2026-11-29 실측). 목록 칸 null 은 못 받은 것이라 result null 과 같이 그 쪽을 None 으로
        # 돌려 fetch_pages 의 failed(첫 쪽)·cut_short(뒤 쪽) 길을 탄다
        return None, premium
    return DabangPage(result.room_list, result.total, result.has_more, result.null_items('room_list')), premium


def fetch_pages(
    fetch: Callable[[int], DabangPage[T] | None],
    limit: int,
    *,
    page: int = 1,
    skip: int = 0,
    page_size: int = PAGE_SIZE,
    max_limit: int = MAX_LIST_LIMIT,
) -> DabangPages[T]:
    """다방 목록(매물·단지 매물·단지·분양, 동네정보 학교·핫플레이스)을 `page` 쪽의 `skip` 칸 뒤부터 `limit` 줄이 찰 때까지 다음 쪽으로 따라간다.

    다방 목록은 번호 쪽 넘김이고 한 쪽이 늘 `PAGE_SIZE` 건은 아니다 (2026-11-13 웹 캡처: 아파트 강남역 1쪽 23건, 대치동 2쪽
    23건). 그래서 쪽 수를 `limit` 을 쪽 크기로 나눠 정하지 않고 `limit` 이 찰 때까지 받으며(상한은 아래 `max_pages`), 이어 받을
    위치도 받은 수로 셈하지 않고 읽은 쪽과 그 쪽에서 쓴 칸으로 둔다. 다음 쪽은 서버 hasMore 로만 본다. hasMore 가 오지 않으면(None)
    거기서 멈추고 `has_more` 는 None 이다. 받은 수가 쪽 크기보다 적다고 끝내면 남은 것을 놓친다. 빈 쪽이면 hasMore 가 와도 더 묻지 않는다 (빈 쪽을 상한까지 묻고 '다방에 더 있음' 이라고
    잘못 알리지 않게). 다방이 목록에 섞어 줘서 뺀 빈 항목(`DabangPage.dropped`)은 `limit` 의 줄로 세지 않는다. 다만 서버의
    칸이라 빈 쪽을 가를 때와 이어 받은 위치의 칸 수(`DabangPages.dropped_used`)에는 더한다.

    Args:
        fetch: 쪽 번호 → 그 쪽. 결과가 없거나(`result` null) 쪽 목록 칸이 null 이면 None 이고 거기서 멈춘다 (has_more 는 그 전 값). 이어 받은 첫 쪽이나
            둘째 쪽 이후가 None 이면 잘린 것(`cut_short`), 새로 받은 첫 쪽이 None 이면 못 받은 것(`failed`)이다.
        limit: 받을 줄 수.
        page: 처음 물을 쪽. Defaults to 1.
        skip: 그 쪽에서 앞 결과가 이미 쓴 칸 수. Defaults to 0.
        page_size: 그 목록의 한 쪽 크기 (동네정보 목록은 30줄). Defaults to `PAGE_SIZE`.
        max_limit: 그 명령의 --limit 최대값. 쪽 수 상한을 정한다. Defaults to `MAX_LIST_LIMIT`.
    """
    # 쪽은 쪽 크기보다 짧을 수 있어(2026-11-14 강남역 아파트 반경 3km 6~8쪽 22·22·21건) --limit 이 찰 때까지 다음 쪽을 받되,
    # 끝없이 묻지 않게 --limit 최대값을 꽉 찬 쪽으로 채우는 쪽 수의 두 배에서 멈춘다. 멈췄는데 다방에 더 있으면
    # `fetch_stop_notes` 로 알린다
    max_pages = 2 * ceil(max_limit / page_size)
    rows: list[T] = []
    total: int | None = None
    # 이어 받는 위치(1쪽 처음이 아님)는 앞 결과가 다방에 더 있다고 했을 때만 만든다. 그래서 이어 받은 첫 쪽이 None 이면 잘린 것
    # (`cut_short`)이고, 새로 받은 첫 쪽이 None 이면 못 받은 것(`failed`)이다. 다방은 0건이면 빈 목록을 줘 새로 받은 첫 쪽의
    # None 이 없음이 아니다 (2026-11-29 실측). 이어 받기도 같은 위치의 next 를 그대로 남겨 앞 결과의 안내와 맞춘다
    # (2026-11-14 리뷰: 이어 받은 첫 쪽이 null 이면 next·안내 없이 '다 받았다' 로 끝났다)
    has_more: bool | None = page > 1 or skip > 0
    capped = False
    cut_short = failed = False
    dropped = dropped_used = 0
    for _ in range(max_pages):
        got = fetch(page)
        if got is None:
            # has_more 가 None 이 되면 위에서 멈추므로 쪽을 더 묻는 이 자리의 값은 늘 bool 이다
            cut_short = bool(has_more)
            failed = not has_more
            break
        if total is None:
            total = got.total
        dropped += got.dropped
        remaining = got.rows[skip:]
        taken = remaining[:limit - len(rows)]
        rows += taken
        if len(taken) < len(remaining):
            # 쪽 중간에서 몫을 채웠다. 남은 칸이 있어 더 있고, 다음에는 같은 쪽의 남은 칸부터 받는다
            skip += len(taken)
            has_more = True
            break
        # 쪽을 다 썼다 (앞 결과가 쓴 칸보다 쪽이 짧아졌으면 남은 칸이 없다). 다음에는 다음 쪽 처음부터 받는다. 빈 항목만 온 쪽은
        # 빈 쪽이 아니다
        dropped_used += got.dropped
        has_more = more_after(got.has_more, len(got.rows) + got.dropped)
        page, skip = page + 1, 0
        if not has_more or len(rows) >= limit:
            break
    else:
        capped = True
    return DabangPages(rows, total, has_more, capped, cut_short, page, skip, page_size, max_pages, dropped, dropped_used, failed)


def unknown_more_note() -> str:
    """다방이 hasMore 를 주지 않아 더 있는지 모를 때의 `[참고]` 안내. 끝말로 매일 API 감시가 응답이 바뀐 것을 잡는다.

    `fetch_pages` 를 쓰지 않는 반복(실거래·순위·인기 매물)도 이 함수를 쓴다.
    """
    return note('참고', f'다방이 다음 쪽이 있는지 알려 주지 않아 더 있는지 알 수 없습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}')


def fetch_stop_notes(
    pages: DabangPages[Any],
    limit: int,
    *,
    cap_next: str,
    cut_next: str = '다시 찾아 보세요',
    unit: str = '건',
) -> list[str]:
    """`fetch_pages` 가 `limit` 을 못 채우고 멈췄는데 다방에 더 있을 때나 첫 쪽을 못 받았을 때나 다방이 hasMore 를 주지 않았을 때의 안내. 그렇지 않으면 빈 목록.

    목록의 [일부] 안내(`limit_notes` 등)는 받은 수가 `limit` 보다 적으면 다 받은 것으로 보고 안내하지 않아, 그대로 두면 더
    있는데 적게 받은 이유를 모른다 (2026-11-14 리뷰). 네 경우는 함께 일어나지 않는다.

    - 쪽 수 상한(`pages.max_pages`)까지 받음 (`pages.capped`). 쪽이 `pages.page_size` 보다 짧게 와야 닿는다.
    - 앞 쪽이 hasMore 인데 다방이 다음 쪽 결과를 주지 않음(result null) (`pages.cut_short`).
    - 새로 받기 시작한 첫 쪽에 다방이 결과를 주지 않음(result null) (`pages.failed`). 다방은 0건이면 빈 목록을 주므로 없음이
      아니라 못 받음이다. 이때만 '[일부]' 가 아니라 '[실패]' 다.
    - 다방이 쪽의 hasMore 를 주지 않음 (`pages.has_more` None). `[참고]` (`unknown_more_note`).

    Args:
        pages: `fetch_pages` 가 받은 쪽 모음. 받은 수는 뺀 것까지 센 `len(pages.rows)` 다.
        limit: 요청한 수.
        cap_next: 쪽 수 상한에서 이어서 할 일 (예: `NEXT_HINT`, `narrow_again(...)`).
        cut_next: 다음 쪽 결과가 없을 때 이어서 할 일. Defaults to '다시 찾아 보세요'.
        unit: 세는 단위 (단지·분양·학교·핫플레이스는 '곳'). Defaults to '건'.
    """
    received = len(pages.rows)
    if pages.failed:
        return [note('실패', f'다방이 첫 쪽 결과를 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}')]
    if pages.capped:
        object_particle = particle(unit, '을/를')
        return [note(
            '일부',
            f'다방이 쪽을 {pages.page_size}{unit}보다 짧게 줘 {pages.max_pages}쪽까지 {received}{unit}{object_particle} 받고 '
            f'멈췄습니다 (요청 {limit}{unit}, 다방에 더 있음). {cap_next}',
        )]
    if pages.cut_short:
        return [note(
            '일부', f'다방이 다음 쪽 결과를 주지 않아 {received}{unit}에서 멈췄습니다 (요청 {limit}{unit}, 다방은 더 있다고 했음). {cut_next}',
        )]
    if pages.has_more is None:
        return [unknown_more_note()]
    return []


def finished_total(pages: DabangPages[Any], *, received_before: int = 0, uncounted: int = 0) -> int | None:
    """목록 결과의 total. `--next` 로 이어 받은 호출이면 앞 호출들이 받은 줄 수(`received_before`)를 더한다.

    다방이 준 total 이 있으면 그것이다. 주지 않았어도 끝까지 받았으면(더 없음, 실패·멈춤·쪽 상한·빈 항목 없음) 받은 줄 수가
    전체다 (리뷰 체크리스트 contract-22). 그 밖에는 모름(None). `uncounted` 는 쪽끼리 겹치는 목록에서 한 곳으로 셀 수 없는 줄
    (다시 온 줄, 번호가 없어 다시 온 줄인지 모르는 줄, `--next` 앞 호출에서 겹치거나 뺀 줄) 수로, 있으면 받은 줄 수가 전체 수보다 클 수 있어 모름(None)이다 (2026-12-15 리뷰 F3).
    """
    if pages.total is not None:
        return pages.total
    if pages.failed or pages.cut_short or pages.capped or pages.dropped or uncounted or pages.has_more is not False:
        return None
    return received_before + len(pages.rows)


def narrow_again(narrow: str) -> str:
    """쪽 수 상한 안내(`fetch_stop_notes`)의 cap_next. 좁힐 조건 이름 뒤에 조사를 맞춘다 (예: '설립 구분(--establishment) 조건을 좁혀 다시 찾으세요')."""
    return f"{narrow}{particle(narrow, '을/를')} 좁혀 다시 찾으세요"


def more_list_notes(
    pages: DabangPages[Any],
    limit: int,
    *,
    seen: str,
    max_limit: int,
    narrow: str | None,
) -> list[str]:
    """'곳' 으로 세는 목록(단지·분양·동네정보)이 다방의 전부가 아닐 때의 안내. 다 받았으면 빈 목록.

    멈춤 안내(`fetch_stop_notes`, hasMore 없음 `[참고]` 포함)가 있으면 그것만 돌려준다. 없으면 `has_more` 만 본다: `fetch_pages` 는 limit 을 채웠거나(쪽
    중간에서 끊음 포함) 다방에 더 없을 때만 상한·끊김 없이 끝나므로, 멈춤 안내가 없고 has_more 면 받은 수가 limit 이상이다.
    그래서 '[일부]' 와 멈춤 안내는 함께 나오지 않는다 (`fetch_stop_notes` 와 같다).

    Args:
        pages: `fetch_pages` 가 받은 쪽 모음.
        limit: 요청한 수.
        seen: 마침표 없는 '본 것' 문장 (예: '역삼동 어린이집 23곳 중 다방 목록 순으로 앞 1곳입니다').
        max_limit: 그 명령의 --limit 최대값.
        narrow: 좁히라고 권할 조건 (예: '설립 구분(--establishment) 조건'). 좁힐 옵션을 아직 고르지 않았을 때만 좁히라고
            권하므로 이미 골랐으면 None.
    """
    # 쪽 수 상한까지 받고도 limit 을 못 채웠으면 --limit 을 늘려도 같은 곳에서 멈춘다 (narrow 가 None 일 때)
    stop = fetch_stop_notes(
        pages, limit, cap_next=narrow_again(narrow) if narrow else '--limit 을 늘려도 같은 곳에서 멈춥니다', unit='곳',
    )
    if stop:
        return stop
    if not pages.has_more:
        return []
    return [note('일부', f'{seen}. {more_hint(limit, max_limit, narrow)}')]


def region_info_list_notes(pages: DabangPages[Any], limit: int, *, subject: str, narrow: str | None) -> list[str]:
    """동네정보 목록(search schools·region-hot-places)이 다방의 전부가 아닐 때의 안내. 다 받았으면 빈 목록.

    안내의 곳 수는 다방 목록에서 받은 줄 수(`len(pages.rows)`)다. 학교는 학교 코드 없는 줄을 빼 결과 수보다 클 수 있고, 뺀 수는
    부른 쪽의 `[제외]` 가 따로 알린다 (리뷰 오탐 (2026-12-15): 두 안내를 합치면 어긋나지 않는다).

    Args:
        pages: `fetch_pages` 가 받은 쪽 모음.
        limit: 요청한 수.
        subject: 안내 앞머리 (예: '역삼동 어린이집', '역삼동 핫플레이스').
        narrow: 좁히라고 권할 조건 (예: '설립 구분(--establishment) 조건'). 좁힐 옵션을 아직 고르지 않았을 때만 좁히라고
            권하므로 이미 골랐으면 None.
    """
    # 다방이 total 을 null 로 줘도 hasMore 면 알린다 (2026-11-14 리뷰)
    among = f'{pages.total}곳 중 ' if pages.total is not None else ''
    dropped = [null_items_note(f'다방 {subject}', pages.dropped)] if pages.dropped else []
    return dropped + more_list_notes(
        pages, limit, seen=f'{subject} {among}다방 목록 순으로 앞 {len(pages.rows)}곳입니다',
        max_limit=REGION_INFO_MAX_LIMIT, narrow=narrow,
    )


def duplicate_note(count: int, *, what: str = '매물', unit: str = '건') -> list[str]:
    """다방 목록에 두 번 나온 줄을 한 번만 넣었다는 안내."""
    if count <= 0:
        return []
    return [note('제외', f'다방 목록에 두 번 나온 {what} {count}{unit}은 한 번만 넣었습니다 (다시 채우지 않음)')]
