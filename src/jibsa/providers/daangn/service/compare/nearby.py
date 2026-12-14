"""주변 단지 목록 (nearby-complexes)."""

from jibsa.core.address import join_address
from jibsa.core.errors import (
    JibsaError,
    RegionNotFoundError,
)
from jibsa.core.notes import (
    note,
    null_items_note,
)
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.api.models.request.compare.nearby import (
    DaangnComplexesByOriginalComplexIdsRequestPayloadModel,
    DaangnComplexRegionRequestPayloadModel,
    DaangnNearbyComplexesRequestPayloadModel,
)
from jibsa.providers.daangn.api.models.response.compare.nearby import (
    DaangnComplexCardModel,
)
from jibsa.providers.daangn.service.common.complex import (
    complex_not_found,
    truncation_notes,
)
from jibsa.providers.daangn.service.common.constants import COMPLEX_TYPE_LABELS
from jibsa.providers.daangn.service.common.models import DaangnRegion
from jibsa.providers.daangn.service.common.response import (
    code_label,
    partial_failure_note,
    unwrap_graphql,
)
from jibsa.providers.daangn.service.compare.constants import (
    NEARBY_COMPLEXES_FETCH,
    NEARBY_COMPLEXES_MAX,
)
from jibsa.providers.daangn.service.compare.models.nearby import (
    DaangnNearbyComplex,
    DaangnNearbyComplexesResult,
)
from jibsa.providers.daangn.service.region.area import (
    relay_id,
    sido_of,
)


def list_nearby_complexes(client: DaangnClient, complex_id: int, *, limit: int = 50) -> DaangnNearbyComplexesResult:
    """기준 단지와 같은 동의 다른 단지를 세대수 많은 순으로 (요청 3회: 단지의 동 → 동 단지 → 단지 카드. 단지 카드의 시·도가 비어 오면 지역 검색이 더 든다, `sido_of`).

    당근 웹 단지 화면에서 이 칸은 '함께 본 단지' 추천(실험 기능)으로 바뀌었고, 같은 동 단지 목록(`ComplexNearbySectionQuery`)은
    단지 페이지의 검색 엔진용 본문에만 남았다 (2026-11-12 번들 대조). 그 본문(ComplexTopicPanel `to`)은 300곳을 받아 기타 유형
    (ETC)과 기준 단지를 빼고 단지 ID 순으로 세운 뒤 기준 단지 ID 앞뒤에서 번갈아 10곳만 링크로 쓴다. 사용자가 보는 화면이 없는
    자료라 jibsa 는 웹에 남은 쿼리로 같은 동 단지를 모두 주고 세대수 순으로 세운다 (2026-11-12 사용자 결정, 웹과 다른 범위·정렬.
    기타 유형 제외는 웹과 같다). 동 ID 는 단지 페이지 쿼리(`ComplexIdSeoQuery`)에서 받고, 카드는 지도 단지 목록 카드
    (`ComplexListPanelMapPinsQuery`)다. 예전에는 동을 이름으로 다시 찾고(요청 1회 더, 다른 동으로 바뀔 수 있었다) 웹에서 사라진
    카드 쿼리를 썼다 (#215). 동 단지는 페이지 정보가 없어 한 번에 받는데, `NEARBY_COMPLEXES_FETCH` 곳까지 받아 기준 단지·기타 유형을 뺀 뒤 `NEARBY_COMPLEXES_MAX` 곳을
    넘는지 본다. 넘으면 앞 `NEARBY_COMPLEXES_MAX` 곳만 쓰고 `has_more` 를 true 로, 더 있다고 `notes` 로 알린다. 끝까지 받았으면
    (빈 항목을 빼지 않았고 요청한 수만큼 꽉 차지 않았으면) 넘어도 `total` 은 기준 단지·기타 유형을 뺀 같은 동 단지 수다 (돌려주는 `items`
    는 앞 `NEARBY_COMPLEXES_MAX` 곳뿐). 요청한 수만큼 꽉 찼는데 넘지 않으면 서버에 더 있을 수 있어 더 있는지 모른다 (`has_more` null, `total` null).
    단지 카드도 ID 를 한 번에 보낸다.

    Raises:
        JibsaError: 없는 단지 (NOT_FOUND), 동을 모르는 단지 (REGION_NOT_FOUND), 기타 유형 단지 (INVALID_ARGUMENT), 그 밖의 GraphQL 에러.
        FeedQueryRejectedError: 쿼리 해시가 거절됐을 때.
    """
    region_response = client.run_request_complex_region(DaangnComplexRegionRequestPayloadModel(complex_id=str(complex_id)))
    outer = region_response.data.complex_by_original_id if region_response.data else None
    # 바깥이 null 인 것도 안의 단지가 null 인 것과 같은 없는 단지다 (`compare_column` 과 같다). GraphQL errors 가 있으면 그 에러가 먼저다
    if outer is None and not region_response.errors:
        raise complex_not_found(complex_id)
    output = unwrap_graphql(region_response, outer, '단지 지역', conditions=False)
    if output.complex is None:
        raise complex_not_found(complex_id)
    dong = output.complex.region
    # 웹도 기타 유형(ETC)이거나 동을 모르는 단지는 같은 동 단지를 부르지 않는다. 이 쿼리도 region.depth 를 준다 (2026-11-12 실측:
    # 헬리오시티 → 가락동 depth 3. 리뷰가 depth 가 늘 None 이라 모든 단지가 실패한다고 했으나 오탐)
    if dong is None or dong.original_id is None or dong.depth != 3 or not dong.name3:
        raise RegionNotFoundError(f'단지 {complex_id} 의 동', hint='jibsa daangn search complexes <동 이름> 으로 찾으세요')
    # 시·도가 비어 오면 지역 검색으로 채운다 (`sido_of`, 시·도가 있으면 요청이 늘지 않는다). 찾지 못하면 시·도 없이 이어 가고 region.sido 를 null 로 낸다.
    # 지역 검색 요청이 실패해 못 정했으면 [실패], 받았는데 못 정했으면 [참고] 로 알린다 (`sido_failures`)
    # `full_name` 과 [일부] 안내의 `search complexes '<시·구·동>'` 이 채운 시·도를 쓰도록 ETC 검사 전에 정한다
    sido_failures: list[Exception] = []
    sido = dong.name1 or sido_of(client, dong.name2 or '', dong.name3, {}, region_id=relay_id(dong), failures=sido_failures)
    full_name = join_address(sido, dong.name2, dong.name3)
    if output.complex.type == 'ETC':
        raise JibsaError(
            code='INVALID_ARGUMENT',
            message=(
                f'단지 {complex_id} 의 유형이 기타라 같은 동 단지 목록이 없습니다 (당근 웹도 기타 유형 단지에는 같은 동 단지를 보여 주지 않습니다)'
            ),
            hint=f"그 동의 단지는 jibsa daangn search complexes '{full_name}' 으로 찾으세요",
        )
    region = DaangnRegion(sido=sido or '', sigungu=dong.name2 or '', dong=dong.name3 or '', region_id=dong.original_id)
    response = client.run_request_nearby_complexes(
        DaangnNearbyComplexesRequestPayloadModel(region3_id=region.region_id, first=NEARBY_COMPLEXES_FETCH)
    )
    nodes = unwrap_graphql(response, response.data.complexes if response.data else None, '같은 동 단지', conditions=False)
    # 서버는 빈 edge(null)도 한 자리로 세어 `NEARBY_COMPLEXES_FETCH` 까지 준다. 빼고 읽은 수를 받은 자리에 더한다
    null_edges = nodes.null_items('edges')
    # edge 는 있는데 node 가 null 인 자리도 빈 항목이다 (응답 모델은 null edge 만 뺀다). 빈 edge 와 같이 세어 알린다
    filled = [edge.node for edge in nodes.edges if edge.node]
    empty_nodes = len(nodes.edges) - len(filled)
    # 웹 `to` 처럼 기준 단지와 기타 유형(ETC) 단지는 상한을 세기 전에 뺀다 (당근이 준 순서 그대로)
    usable = [node for node in filled if node.original_id != str(complex_id) and node.type != 'ETC']
    # 서버가 준 자리 수 (빈 edge 도 한 자리)
    served = len(nodes.edges) + null_edges
    # 쓸 수 있는 단지만으로 상한을 넘었다 = 확실히 더 있다. 앞 `NEARBY_COMPLEXES_MAX` 곳만 쓰고 `has_more` 는 true. `total` 은 끝까지 받았으면 `len(usable)`, 아니면 모른다 (null)
    capped = len(usable) > NEARBY_COMPLEXES_MAX
    # 요청한 수만큼 꽉 차 서버에 더 있을 수 있는데 상한은 못 넘었다 = 더 있는지 모른다 (`has_more` null). 기타 유형 단지가 1200곳 넘게 섞여야 생기는 드문 경우다
    full = served >= NEARBY_COMPLEXES_FETCH
    # 빈 자리까지 세어야 상한을 넘으면 그 빈 자리가 실제 단지였는지 몰라 더 있는지 모른다 (`has_more` null). 빈 항목 안내(`null_items_note`)가
    # 이미 나가므로 [일부] 는 붙이지 않는다
    maybe_capped = not capped and len(usable) + null_edges + empty_nodes > NEARBY_COMPLEXES_MAX
    full_notes = (
        [note(
            '참고',
            f'같은 동 단지를 {NEARBY_COMPLEXES_FETCH}자리까지 받았는데 이 단지와 기타 유형 단지를 빼면 {len(usable)}곳이라, '
            '당근에 같은 동 단지가 더 있는지 알 수 없습니다',
        )]
        if full and not capped else []
    )
    ids = [node.original_id for node in usable[:NEARBY_COMPLEXES_MAX]]
    cards: list[DaangnComplexCardModel] = []
    null_cards = 0
    # 웹(300곳)보다 많아도 한 번에 보낸다 (리뷰 오탐 2026-11-12, 근거 고침 2026-11-20. 실측(2026-11-20): 서로 다른 단지 ID 1097개를
    # 보내 카드 1097개가 모두 왔고, 중복 ID 로 채운 1250개도 모두 왔다. ID 수는 앞 `NEARBY_COMPLEXES_MAX` 곳으로 잘라 서버가 자를 일이 없다.
    # 2026-11-12 에는 화곡동 강서힐스테이트 705곳이 한 번에 모두 왔다)
    if ids:
        cards_response = client.run_request_complexes_by_original_complex_ids(
            DaangnComplexesByOriginalComplexIdsRequestPayloadModel(original_ids=ids)
        )
        cards = unwrap_graphql(
            cards_response,
            cards_response.data.complexes_by_original_complex_ids if cards_response.data else None,
            '단지 카드',
            conditions=False,
        )
        # 단지 카드 목록에서 빈 항목을 뺐으면 같은 동 단지 수를 알 수 없다 (null)
        null_cards = cards_response.data.null_items('complexes_by_original_complex_ids') if cards_response.data else 0
    # 요청에 보낸 ID 보다 받은 카드(빈 항목으로 뺀 것 포함)가 적으면 당근이 카드를 주지 않은 단지가 목록에서 빠진 것이다
    missing_cards = len(ids) - len(cards) - null_cards
    # 같은 동 단지 수를 안다 = 끝까지 받았고(`full` 아님) 빈 항목을 빼지 않았고 빠진 카드가 없다. 안내의 수와 `total` 이 늘 같도록 카드를 받은 뒤 한 번에 정한다
    total_known = not (null_cards or null_edges or empty_nodes or full or missing_cards > 0)
    # 리뷰 오탐 (2026-11-28): 유치원(서버가 늘 20곳까지 준다)·대학 후보(서버가 100곳까지 준다)는 당근이 더 주지 않는 한도라 has_more false·[참고] 지만,
    # 이 상한은 jibsa 가 정한 수라(서버는 20000 을 보내도 다 준다) 넘으면 has_more true·[일부] 다
    # 더 있다는 안내라 [일부] 다 (2026-11-10 리뷰: 태그가 없어 [참고] 로 나갈 뻔했다). 동 이름은 같은 이름의 동이 REGION_AMBIGUOUS 가 되지 않게
    # 시·구·동 전체 이름을 작은따옴표로 감싸고 조사는 '명령에' 로 고정한다. `search complexes` 도 `--limit` 최대가 같은 1200 이라
    # 나머지를 받으려면 조건으로 좁혀야 한다
    capped_notes = (
        [note(
            '일부',
            (
                f'당근에 같은 동 단지가 {len(usable)}곳이라 당근이 준 순서로 앞 {NEARBY_COMPLEXES_MAX}곳만 받아 그 안에서 세대수 순으로 세웠습니다. '
                if total_known
                else f'당근에 같은 동 단지가 {NEARBY_COMPLEXES_MAX}곳보다 많아 당근이 준 순서로 앞 {NEARBY_COMPLEXES_MAX}곳만 받아 그 안에서 세대수 순으로 세웠습니다. '
            )
            + f"나머지는 jibsa daangn search complexes '{join_address(region.sido, region.sigungu, region.dong)}' 명령에 조건"
            '(--type·--trade·가격·--area-min/--area-max·세대수 등)을 줘 좁혀 찾으세요',
        )]
        if capped else []
    )
    nearby = [
        DaangnNearbyComplex(
            complex_id=card.original_id,
            name=card.name,
            complex_type=code_label(COMPLEX_TYPE_LABELS, card.type),
            household_count=card.proptier_danji.total_tot_hseh_cnt if card.proptier_danji else None,
            listing_counts={
                'sale': card.live_article_count.buy if card.live_article_count else None,
                'jeonse': card.live_article_count.borrow if card.live_article_count else None,
                'wolse': card.live_article_count.month if card.live_article_count else None,
            },
        )
        for card in cards
    ]
    nearby.sort(key=lambda item: (item.household_count is None, -(item.household_count or 0)))
    null_notes = [
        null_items_note(what, count, unknown)
        for what, count, unknown in (('당근 같은 동 단지', null_edges + empty_nodes, ('total',)), ('당근 단지 카드', null_cards, ('total',)))
        if count
    ]
    if missing_cards > 0:
        null_notes.append(note(
            '제외',
            f'당근이 같은 동 단지 {len(ids)}곳 중 {missing_cards}곳의 카드를 주지 않아 그 단지는 목록에서 빠졌습니다. total 을 알 수 없습니다',
        ))
    if not sido and sido_failures:
        null_notes.append(note(
            '실패',
            # 단지 카드에 시·도가 없어 지역 검색으로 찾다 실패했다
            partial_failure_note(sido_failures[-1], '지역 검색', '기준 단지 동의 시·도를') + '. region.sido 는 null 입니다',
        ))
    elif not sido:
        null_notes.append(note('참고', '당근이 기준 단지 동의 시·도를 주지 않았고 지역 검색으로도 정하지 못해 region.sido 는 null 입니다'))
    return DaangnNearbyComplexesResult(
        complex_id=str(complex_id),
        region=region,
        # 빈 항목을 빼고 읽었거나(빈 자리까지 세어야 상한을 넘는 경우 포함) 요청한 수만큼 꽉 찼으면 같은 동 단지 수를 알 수 없다. 1200곳 상한을 넘었어도
        # 끝까지 받았으면 기준 단지·기타 유형을 뺀 `usable` 이 같은 동 단지 수다 (카드는 앞 1200곳만 받았다)
        total=None if not total_known else (len(usable) if capped else len(nearby)),
        total_approximate=False,
        limit=limit,
        # --limit 으로 잘랐거나 상한을 넘었으면 true. 빈 자리까지 세어야 상한을 넘거나 요청한 수만큼 꽉 찼으면 더 있는지 몰라 null
        has_more=True if capped or len(nearby) > limit else (None if maybe_capped or full else False),
        sort='세대수',
        items=nearby[:limit],
        # 리뷰 오탐 (2026-11-27): total 이 null 이어도 이 안내는 '조회된 단지 N곳 중' 이라 전체 수를 단정하지 않는다 (service/common/complex.py truncation_notes)
        notes=capped_notes + full_notes + truncation_notes(len(nearby), limit, subject='단지', unit='곳', max_limit=NEARBY_COMPLEXES_MAX) + null_notes,
    )
