"""당근 주변 매물 연결(edges) 이어 받기·가려진 위치 안내·도보 분."""

from collections.abc import (
    Callable,
    Iterable,
    Sequence,
)

from jibsa.core.notes import note
from jibsa.providers.daangn.api.models.response.common import (
    DaangnArticleModel,
    DaangnPageInfoModel,
)
from jibsa.providers.daangn.service.common.response import (
    known_page_info,
    next_cursor,
    stalled_page,
)

from typing import (
    Generic,
    NamedTuple,
    Protocol,
    TypeVar,
)


# `connection_edges` 가 한 번에 받는 쪽 수 상한. 동·지도 범위 목록의 최대 120건(20건씩)을 받는 쪽 수와 같다. limit 으로 정하면 서버가 요청한
# 수보다 적게 줄 때(출퇴근 역별 매물 limit 2·100건씩이면 1쪽) 다음 쪽을 받지 못해 매물을 놓친다 (2026-12-11 리뷰 수정)
CONNECTION_MAX_PAGES = 6


_EdgeT_co = TypeVar('_EdgeT_co', covariant=True)


class DaangnListingNode(Protocol):
    """매물 목록 edge 의 node (`connection_edges`). 매물은 `article` 에 든다."""

    @property
    def article(self) -> object | None: ...


class DaangnListingEdge(Protocol):
    """매물 목록의 edge (`connection_edges`). node 가 null 이거나 node 의 `article` 이 null 이거나 매물 ID 가 없는 edge 는 받은 항목으로 세지 않는다 (`edge_article`)."""

    @property
    def node(self) -> DaangnListingNode | None: ...


EdgeT = TypeVar('EdgeT', bound=DaangnListingEdge)


class DaangnListingConnection(Protocol[_EdgeT_co]):
    """쪽마다 `edges`·`pageInfo` 를 주는 매물 목록 (`connection_edges`). 동·지도 범위 피드와 역·대학 주변 매물이 이 꼴이다."""

    @property
    def edges(self) -> Sequence[_EdgeT_co] | None: ...

    @property
    def page_info(self) -> DaangnPageInfoModel | None: ...

    def null_items(self, *names: str) -> int: ...


def edge_article(edge: DaangnListingEdge) -> DaangnArticleModel | None:
    """edge 가 가리키는 매물 카드. 내용이 빈 항목이면 None 이다.

    node 가 null 이거나, `node.article` 이 null 이거나, 매물 ID(`originalId`)가 null·빈 글자인 edge 를 한 기준으로 가른다 (내용이
    빈 edge 자체는 모델이 미리 빼 `null_items` 로 센다). 매물 ID 가 없는 카드는 가리킬 수 없어 받은 매물로 세지 않고 `[제외]` 로 알린다.
    """
    node = edge.node
    article = node.article if node is not None else None
    if isinstance(article, DaangnArticleModel) and article.original_id:
        return article
    return None


class ConnectionEdges(NamedTuple, Generic[EdgeT]):
    """`connection_edges` 가 이어 받은 매물 목록."""

    edges: list[EdgeT]
    # 서버에 더 있는지. 멈췄을 때(`stopped`)도 서버가 더 있다고 했으니 True 다. 첫 쪽의 페이지 정보가 null 이면(`unpaged`) None(모름)이다
    has_more: bool | None
    # 다음 쪽 커서. 더 없거나 멈췄으면 None 이라 이어 받기(`--next`)를 내지 않는다
    cursor: str | None
    # 다음이 있다면서 빈 쪽·커서 없음·같은 커서 되풀이·페이지 정보 없음을 줘 멈췄는지 (`next_cursor`·`stalled_page`). 호출부가 `cursor_stopped_note` 로 알린다
    stopped: bool
    # 빼고 읽은 빈 edge(null) 수. 예산(`limit`)에는 받은 자리로 세었으므로, 받은 수를 예산과 견주는 호출부(출퇴근 역별 매물)는
    # `len(edges)` 에 더한다
    dropped: int
    # 첫 쪽의 페이지 정보가 null 이라 더 없다고 보고 끝냈는지. 서버가 끝이라고 한 것이 아니라 알 수 없어 끝낸 것이므로, 호출부는 받은 수를
    # 전체 수(`total`)로 내지 않는다
    unpaged: bool


def connection_edges(
    fetch: Callable[[int, str | None], DaangnListingConnection[EdgeT]],
    limit: int,
    page_size: int,
    *,
    after: str | None = None,
    full_page_more: Callable[[list[EdgeT]], bool] | None = None,
) -> ConnectionEdges[EdgeT]:
    """매물 목록을 `page_size` 건씩 `limit` 건까지 이어 받는다. 동·지도 범위·역·대학 주변 목록과 출퇴근 역별 매물이 함께 쓴다.

    받은 edge 수(빼고 읽은 빈 edge 포함)로 예산을 세고 뺄 매물을 채우지 않는다. 다음이 있다면서 빈 쪽·커서 없음은 센 뒤
    (`next_cursor`), 페이지 정보 없음·같은 커서 되풀이는 세기 전에(`stalled_page`) 다른 목록처럼 멈추고 `stopped` 로 알린다. 받을 쪽
    수는 `CONNECTION_MAX_PAGES`(6) 까지다 (동·지도 범위 목록은 120건·20건씩이라 6쪽이면 다 받는다). 서버가 요청한 수보다 적게 주면서
    다음이 있다고 해 쪽이 늘어도 그 쪽 수에서 끝내고, 더 있으면 `has_more` 와 커서를 돌려줘 호출부가 이어 받기(`--next`)를 낸다 (이어 받기가 없는 출퇴근 역별 매물은 커서가 있는데 받은 자리가 limit 보다 적은 것으로 쪽 수 상한을 알아보고 `[일부]` 로 알린다). 앞 쪽이 다음이 있다고 해서 이어 받은 쪽(`--next` 로 받은 첫 쪽도 포함)이
    페이지 정보(`hasNextPage` 가 null 인 것 포함)나 edges 없이(null) 오면 그 쪽을 세지 않고 멈춘다. 서버가 `hasNextPage` 를 false 로 줬는데
    jibsa 가 쪽이 꽉 찼다고 짐작해(`full_page_more`) 받은 쪽 뒤에도 같게 멈춘다 (짐작했다는 표시는 이어 받기 표에 남지 않아, 한 호출 안에서만 끝으로 보면 `--next` 로 나눠 받을 때와 결과가 갈린다. 2026-12-14 리뷰). 목록 끝은 늘 hasNextPage=False 로 오므로(`next_cursor`) 응답이 바뀐
    것이고, 다른 목록의 `stalled_page` 와 같은 기준이다 (2026-11-19 리뷰·재현: 동 목록 둘째 쪽만 pageInfo null 로 바꾸니 40건·
    has_more false 로 '이 40건이 전부' 라고 했다. 그 동은 6584건). 첫 쪽(`after` 없음)의 페이지 정보가 null 이면 서버가 더 있다고
    한 적이 없어 끝내고 has_more 는 모름(None)으로 둔다. 예전에는 그 커서를 그대로 돌려줘, 빈 쪽 뒤에도 같은 자리의 `next` 가 나와
    `--next` 로 따라가면 같은 빈 쪽·같은 `next` 가 되풀이됐다 (2026-11-12 리뷰. 실측 응답의 끝 쪽은 늘 hasNextPage=False 였다:
    역삼동 토지 매매 1만원 이하 0건은 edges 0·커서 없음·False). 예전에는 동·지도 범위 목록과 역·대학 주변 목록이 같은 반복문을
    따로 두었다 (2026-11-12 리뷰).

    Args:
        fetch: (받을 수, 커서) → 한 쪽.
        limit: 최대 매물 수.
        page_size: 한 번에 받을 수 (웹과 같은 크기나 서버가 한 번에 주는 최대).
        after: 이어 받기(`--next`)에서 시작할 커서. 없으면 처음부터.
        full_page_more: 쪽이 요청한 수만큼 찼는데 서버 `hasNextPage` 가 false 일 때 다음 쪽이 있는지 (지금까지 받은 edge 를
            받는다). 동 목록이 매물이 남았는데 false 를 줘서 쓴다 (`search_dong`). 없으면 서버 값을 따른다. 다음 쪽을 받기 전에
            물어, 더 없다는 것을 아는 호출부가 빈 쪽을 받지 않게 한다 (2026-11-12 리뷰: 예전에는 쪽이 꽉 차면 늘 다음 쪽을 받고
            끝난 뒤에 '더 있음' 을 바로잡아, 매물이 딱 20건인 동의 --limit 40 이 빈 쪽을 한 번 더 받았다). 첫 쪽의 페이지 정보가
            null 이면 이것을 묻지 않고 모름(None)으로 끝낸다 (2026-11-29 리뷰·재현: 역삼동 첫 쪽 pageInfo 만 null 로 바꾸니 거품
            6151건 동에 has_more false·'이 20건이 전부').

    Returns:
        받은 edge, 서버에 더 있는지(첫 쪽 페이지 정보가 없으면 None), 다음 쪽 커서, 멈췄는지, 빈 edge 수, 첫 쪽 페이지 정보 없이 끝냈는지 (`ConnectionEdges`).
    """
    edges: list[EdgeT] = []
    cursor, has_more = after, False
    null_edges = 0
    pages_left = CONNECTION_MAX_PAGES

    def finish(more: bool | None, next_after: str | None, stopped: bool, unpaged: bool = False) -> ConnectionEdges[EdgeT]:
        return ConnectionEdges(edges, more, next_after, stopped, null_edges, unpaged)

    # 예산은 받은 자리로 센다. 서버가 준 빈 edge(null)도 한 자리라, 빼고 읽은 자리를 다시 받아 채우지 않는다 (받은 수로 세고 버린
    # 것은 채우지 않는 limit 원칙. 단지 목록·단지 매물도 같다). 뺀 수는 호출부가 [제외] 로 알린다
    while len(edges) + null_edges < limit and pages_left > 0:
        pages_left -= 1
        size = min(page_size, limit - len(edges) - null_edges)
        page = fetch(size, cursor)
        page_info = known_page_info(page.page_info)
        page_edges = page.edges
        # 이어 받은 쪽(`--next` 로 받은 첫 쪽 포함)이 pageInfo·hasNextPage 나 edges 없이 오거나 앞 쪽의 커서를 되풀이하면 앞 쪽이 다음이
        # 있다고 했는데 이 쪽을 주지 않은 것이라 세기 전에 같은 기준으로 멈춘다. 되풀이된 쪽을 더하면 앞 명령이 낸 매물이 다시 나온다.
        if cursor is not None and (stalled_page(page_info, cursor) or page_edges is None):
            return finish(True, None, True)
        if page_edges is None:
            # 첫 쪽의 edges 가 null 이면 목록이 비었는지 모른다. 빈 목록으로 바꾸지 않고 응답이 바뀐 것으로 본다 (PARSE_ERROR).
            # 출퇴근 역별 매물은 이 전에 `_station_articles` 가 역 하나의 모름으로 받아 이곳에 오지 않는다
            raise ValueError('매물 목록의 첫 쪽에 edges 가 없습니다 (null)')
        edges += page_edges
        # 서버는 빈 edge(null)도 한 자리로 세어 `size` 만큼 준다. 빼고 읽은 수를 더해야 꽉 찬 쪽을 알아본다
        page_null_edges = page.null_items('edges')
        null_edges += page_null_edges
        # 이 반복문에서 page_info 가 없는 쪽(null 이거나 hasNextPage 가 null)은 첫 쪽(`after` 없음)뿐이다 (이어 받은 쪽은 위에서
        # 멈췄다). 서버가 더 있다고 한 적이 없어 모름으로 끝낸다. 꽉 찬 쪽 짐작(`full_page_more`)보다 먼저 가려야 짐작이 모름을 덮어 '전부' 라고 하지 않는다
        if page_info is None:
            return finish(None, None, False, True)
        server_more = bool(page_info.has_next_page)
        has_more = server_more or (
            full_page_more is not None and len(page_edges) + page_null_edges >= size and full_page_more(edges)
        )
        if not has_more:
            return finish(False, None, False)
        # 매물이 든 edge(`node.article` 이 있는 것)만 센다 (`next_cursor`). edge 수나 node 수를 넘기면 매물이 모두 null 인 쪽도 받은
        # 쪽으로 보아 멈추지 않고, 결과 0건에 이어 받기(next)가 나왔다 (2026-11-12 검증: 역삼역 역 주변 목록의 node 를 모두 null
        # 로 바꾼 실측 응답. 2026-11-19 리뷰·재현: node 는 있고 article 만 null 인 쪽도 같았다)
        received = sum(1 for edge in page_edges if edge_article(edge) is not None)
        cursor = next_cursor(page_info, cursor, received=received)
        if cursor is None:
            # 서버는 더 없다고 했는데 꽉 찬 쪽으로 짐작한 것(`full_page_more`)이면 커서가 없어도 멈춤이 아니라 끝이다
            return finish(server_more, None, server_more)
    return finish(has_more, cursor, False)


def hidden_location_notes(articles: list[DaangnArticleModel]) -> list[str]:
    """주소를 숨긴 매물의 `distance_km` 가 null 인 이유를 알린다 (`article_to_listing`). 매물은 빼지 않는다."""
    count = sum(1 for article in articles if article.is_hide_address)
    if not count:
        return []
    return [note(
        '참고',
        f'distance_km 가 null 인 {count}건은 작성자가 주소를 숨긴 매물이라 당근이 실제 위치가 아닌 좌표를 주어 거리를 모릅니다 '
        '(주소도 동까지만 공개)',
    )]


def walk_minutes_to(article: DaangnArticleModel, name: str) -> int | None:
    """매물 카드의 인근 역(`subwayStations`) 중 이름이 `name` 인 역까지 도보 (분). 그 역이 없으면 None.

    역 주변 매물(`search_station`, 찾은 역 이름)과 출퇴근 매물(`_commute_listings`, 출퇴근 경로의 역 이름)이 같이 쓴다. 예전에는
    두 곳이 같은 식을 따로 두었다 (2026-11-12 리뷰).

    리뷰 오탐 (2026-11-19, 근거 고침 2026-11-20): 인근 역은 이름으로 첫 일치만 쓴다 (`next(...)`). 서버는 같은 역을 이름 하나에
    노선 여럿으로 묶어 주므로 (인근 역 모델의 `line_number` 가 목록이다. 신촌역 사례) 한 역이 이름이 겹쳐 둘로 오지 않는다.
    이름이 같은 다른 역(양평역 5호선·경의중앙선)은 서로 멀어 한 매물 카드의 인근 역에 함께 오지 않을 것이라는 건 추론이다.
    덧붙임 근거: 2026-11-20 양평역 매물 171장에서 같은 이름이 두 번 나온 카드는 0장이었다.
    """
    return next(
        (item.duration_minutes for item in article.subway_stations if item.station and item.station.station_name == name),
        None,
    )


def needs_center_region(articles: Iterable[DaangnArticleModel]) -> bool:
    """매물 중에 검색 중심의 동(좌표 → 동)이 있어야 시·도를 채울 수 있는 것이 있는지. 세종의 동 매물이다.

    시·도(`name1`)가 비고 구 이름(`name2`)이 빈 글자('')이고 동 이름(`name3`)이 있는 매물이다. `with_center_sido` 가 중심의 시·도를 바로
    쓰는 조건(세종의 동)과 같아야 한다. 하나라도 바꾸면 다른 쪽도 바꾼다. 이런 매물이 없으면 좌표로 동을 묻는 요청(`region_or_none`)이
    쓰이지 않으므로 부르지 않는다.
    """
    return any(
        article.region is not None and not article.region.name1 and article.region.name2 == '' and bool(article.region.name3)
        for article in articles
    )
