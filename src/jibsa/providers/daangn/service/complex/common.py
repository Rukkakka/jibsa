"""단지 기능(complex)의 상세·검색·인기 단지가 같이 쓰는 것."""

import logging

from jibsa.core.address import normalize_address
from jibsa.core.notes import (
    note,
    null_items_note,
)
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.api.models.request.complex.common import (
    DaangnSearchComplexesInputModel,
    DaangnSearchComplexesRequestPayloadModel,
)
from jibsa.providers.daangn.service.common.constants import (
    COMPLEX_LIST_MAX_LIMIT,
    COMPLEX_TYPE_LABELS,
    OPTIONAL_LOOKUP_ERRORS,
)
from jibsa.providers.daangn.service.common.response import (
    code_label,
    cursor_stopped_note,
    known_page_info,
    next_cursor,
    partial_failure_note,
    stalled_page,
    unpaged_note,
    unwrap_graphql,
)
from jibsa.providers.daangn.service.complex.constants import (
    COMPLEX_CANDIDATE_LIMIT,
    COMPLEX_PAGE_SIZE,
)
from jibsa.providers.daangn.service.complex.models.common import (
    DaangnComplexCandidate,
    DaangnComplexCandidatesResult,
)


logger = logging.getLogger(__name__)


def search_complexes(
    client: DaangnClient,
    name: str,
    limit: int = COMPLEX_CANDIDATE_LIMIT,
    *,
    notes: list[str],
) -> list[DaangnComplexCandidate] | None:
    """단지 이름으로 단지 후보를 찾는다. 받은 후보만 돌려주고 '더 있는지' 는 `search_complex_candidates` 가 함께 준다."""
    return search_complex_candidates(client, name, limit, notes=notes, total_field=None)[0]


def search_complexes_result(
    client: DaangnClient,
    name: str,
    limit: int = COMPLEX_CANDIDATE_LIMIT,
) -> DaangnComplexCandidatesResult:
    """CLI 는 `search_complexes` 를 쓰고, 파이썬 정문은 안내를 결과 `notes` 로 받게 이 함수를 감싼다.

    Returns:
        `search_complexes` 의 후보를 `items` 에, 그 함수가 `notes` 로 알린 안내를 결과 `notes` 에 담은 결과.
    """
    notes: list[str] = []
    candidates = search_complexes(client, name, limit, notes=notes)
    return DaangnComplexCandidatesResult(items=candidates, notes=notes)


def search_complex_candidates(
    client: DaangnClient,
    name: str,
    limit: int = COMPLEX_CANDIDATE_LIMIT,
    *,
    notes: list[str],
    total_field: str | None,
) -> tuple[list[DaangnComplexCandidate] | None, bool | None, int | None]:
    """단지 이름으로 단지 후보를 찾는다 (전국, 이름이 비슷한 순). 50개씩 페이지를 넘겨 받는다.

    단지 후보는 지역 검색(search locations)에 덤으로 붙는 결과라, 어느 페이지에서 실패하든(쿼리 변경·요청
    제한·서버 오류) 그때까지 받은 후보를 돌려주고 이유를 `notes` 로 알린다 (`partial_failure_note`). 첫 쪽부터 실패해
    받은 후보가 없으면 '후보 없음' 이 아니라 모름이라 None 이다 (search locations 의 다른 칸과 같다, 2026-11-12 리뷰).

    Args:
        total_field: 빈 항목을 빼고 읽었을 때 안내가 '값은 알 수 없어 null' 이라고 가리킬 결과의 전체 수 칸 이름 (`complexes.total`).
            결과에 전체 수 칸이 없으면(`search_complexes`) None 이라 그 문장을 쓰지 않는다. 틀린 칸 이름이 나가지 않게 기본값이 없다.

    Returns:
        (후보, 더 있는지, 전체 후보 수). 더 있는지는 `[일부]` 안내(`--limit` 에 닿음·멈춤)와 같은 판정이고, 중간에 실패하거나 첫 쪽
        페이지 정보가 없었으면 모른다(None).
        전체 후보 수는 끝까지 받았을 때 서로 다른 후보 수다. 끝까지 받지 못했거나(더 있음·멈춤·실패) 빈 항목을 빼고 읽었거나
        첫 쪽 페이지 정보가 없었으면 모른다(None).
    """
    candidates: list[DaangnComplexCandidate] = []
    seen: set[str] = set()
    after = None
    inspected = 0
    # None 은 첫 쪽의 페이지 정보가 null 이라 더 있는지 모르는 것이다 (2026-11-28 리뷰)
    has_more: bool | None = False
    stopped = False
    # 응답에서 빼고 읽은 빈 항목 수 (빈 edge 와 node 가 null 인 edge)
    dropped = 0
    # 마지막으로 받은 쪽의 페이지 정보가 없었는지 (이어 받은 쪽은 stalled_page 가 먼저 잡아 멈추므로 첫 쪽만 해당)
    unpaged = False
    while inspected < limit:
        try:
            response = client.run_request_search_complexes(
                DaangnSearchComplexesRequestPayloadModel(
                    input=DaangnSearchComplexesInputModel(name=name),
                    first=min(COMPLEX_PAGE_SIZE, limit - inspected),
                    after=after,
                )
            )
            result = unwrap_graphql(response, response.data.search_complexes if response.data else None, '단지 검색', conditions=False)
        except OPTIONAL_LOOKUP_ERRORS as exc:
            logger.warning('daangn complex search failed after %d candidates (%s)', len(candidates), exc)
            received = f'단지 후보는 {len(candidates)}곳까지만 받았습니다. ' if candidates else ''
            notes.append(note('실패', received + partial_failure_note(exc, '단지 검색', '나머지 단지 후보를' if candidates else '단지 후보를')))
            # 더 있는지는 모르므로 아래의 '--limit 을 늘리라' 안내는 붙이지 않는다
            return (candidates[:limit] if candidates else None), None, None
        if stalled_page(result.page_info, after):
            stopped = True
            break
        # ID 없는 후보는 빈 항목으로 센다 (찾을 수 없어 이어서 쓸 수 없다)
        nodes = [edge.node for edge in result.edges if edge.node and edge.node.original_id]
        # 서버가 준 자리로 센다. 응답 모델이 뺀 빈 edge 도 한 자리다 (빼고 세면 --limit 까지 받지 못한 채 계속 요청한다)
        served = len(result.edges) + result.null_items('edges')
        dropped += served - len(nodes)
        inspected += served
        for node in nodes:
            # 위에서 ID 없는 노드를 뺐다 (mypy 가 알도록 다시 검사한다)
            if node.original_id and node.original_id not in seen:
                buildings = [edge.node for edge in (node.buildings.edges if node.buildings else []) if edge.node]
                # 건물의 지번 주소를 먼저, 없으면 도로명 주소를 쓴다
                address = next((building.jibun_address for building in buildings if building.jibun_address), None)
                address = address or next((building.road_address for building in buildings if building.road_address), None)
                candidates.append(DaangnComplexCandidate(
                    complex_id=node.original_id,
                    complex_type=code_label(COMPLEX_TYPE_LABELS, node.type),
                    name=node.name,
                    address=normalize_address(address),
                ))
                seen.add(node.original_id)
        page = known_page_info(result.page_info)
        unpaged = page is None
        # 서버가 first 보다 많이 주면 자른 만큼을 '더 있음' 으로 센다 (COMPLEX_PAGE_SIZE 주석)
        if len(candidates) > limit:
            has_more = True
        elif page is None:
            has_more = None
        else:
            has_more = bool(page.has_next_page)
        if not has_more or inspected >= limit:
            break
        # 다음 페이지가 있다면서 빈 쪽을 주거나 커서가 없거나 되풀이되면 멈춘다 (next_cursor). --limit 에 닿은 것이 아니라
        # --limit 을 늘려도 더 받지 못하니, 아래의 '--limit 을 늘리면' 안내 대신 멈췄다고 알린다
        cursor = next_cursor(page, after, received=len(nodes))
        if cursor is None:
            stopped = True
            break
        after = cursor
    if stopped:
        notes.append(note('일부', cursor_stopped_note('단지 후보', f'{len(candidates)}곳') + '. 더 구체적인 단지 이름으로 검색하세요'))
    elif has_more:
        if limit >= COMPLEX_LIST_MAX_LIMIT:
            notes.append(note('일부', f'단지 후보는 최대 {COMPLEX_LIST_MAX_LIMIT}곳까지 조회할 수 있습니다. 더 구체적인 단지 이름으로 검색하세요'))
        else:
            notes.append(note(
                '일부',
                f'단지 후보가 더 있습니다. --limit 을 늘리면 최대 {COMPLEX_LIST_MAX_LIMIT}곳까지 조회할 수 있습니다 (현재 {limit}곳 한도)',
            ))
    elif has_more is None:
        notes.append(unpaged_note('단지 후보', f'{len(candidates)}곳'))
    if dropped:
        notes.append(null_items_note('당근 단지 검색', dropped, (total_field,) if total_field else ()))
    # 끝까지 받았을 때만 전체 수를 안다 (더 있거나 멈췄거나 빈 항목을 뺐거나 마지막 쪽 페이지 정보가 없으면 모름.
    # 이어 받은 쪽은 stalled_page 가 먼저 잡으므로 페이지 정보가 없는 쪽은 첫 쪽이다)
    total = len(seen) if not has_more and not stopped and not dropped and not unpaged else None
    return candidates[:limit], has_more, total
