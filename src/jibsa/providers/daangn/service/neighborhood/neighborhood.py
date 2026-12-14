"""생활 방식에 맞는 동네 추천의 조회·변환 함수. 모델은 같은 폴더의 models 에 있다."""

from jibsa.core.address import (
    CITY_NAMES_NOT_SIDO,
    SIDO_OFFICIAL_NAMES,
)
from jibsa.core.errors import (
    JibsaError,
    RegionAmbiguousError,
    RegionNotFoundError,
)
from jibsa.core.korean import (
    quoted,
)
from jibsa.core.notes import (
    UPDATE_MAYBE_NEEDED,
    UPDATE_NEEDED,
    note,
    null_items_note,
)
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.api.models.request.neighborhood import (
    DaangnLivableRegionScopesRequestPayloadModel,
    DaangnNeighborhoodIndicatorModel,
    DaangnRecommendNeighborhoodsInputModel,
    DaangnRecommendNeighborhoodsRequestPayloadModel,
)
from jibsa.providers.daangn.api.models.response.neighborhood import (
    DaangnLivableSidoModel,
)
from jibsa.providers.daangn.service.common.response import unwrap_graphql
from jibsa.providers.daangn.service.neighborhood.constants import (
    LIFESTYLE_INDICATORS,
    NEIGHBORHOOD_BASE_YEAR,
    NEIGHBORHOOD_DEFAULT_REGION,
    NEIGHBORHOOD_LIMIT,
)
from jibsa.providers.daangn.service.neighborhood.models import (
    DaangnNeighborhood,
    DaangnNeighborhoodsResult,
)

from typing import NamedTuple


class _Sido(NamedTuple):
    """쓸 수 있는 추천 지역 시·도 (코드·이름이 있다).

    Args:
        sigungus: 쓸 수 있는 시·군·구 (코드, 이름).
        complete: 시·군·구 목록이 다 왔는지. 목록이 null 이거나 빈 항목을 뺐거나 코드·이름이 없는 시·군·구가 있었으면 False.
    """

    code: str
    name: str
    sigungus: list[tuple[str, str]]
    complete: bool


def _usable_sidos(scopes: list[DaangnLivableSidoModel], list_dropped: int) -> tuple[list[_Sido], bool]:
    """코드·이름이 있는 시·도와 시·군·구만 남긴다 (이름이 공백뿐인 것도 뺀다). 시·도 목록이 다 왔는지(False 면 빠진 시·도가 있을 수 있다)도 돌려준다.

    Args:
        list_dropped: 응답에서 빼고 읽은 시·도 목록의 빈 항목 수.
    """
    sidos: list[_Sido] = []
    list_complete = not list_dropped
    for sido in scopes:
        if not sido.code or not sido.name or not sido.name.strip():
            list_complete = False
            continue
        sigungus = [
            (sigungu.code, sigungu.name)
            for sigungu in sido.sigungus or []
            if sigungu.code and sigungu.name and sigungu.name.strip()
        ]
        complete = sido.sigungus is not None and not sido.null_items('sigungus') and len(sigungus) == len(sido.sigungus)
        sidos.append(_Sido(sido.code, sido.name, sigungus, complete))
    return sidos, list_complete


def _scope_sidos(scopes: list[_Sido], name: str) -> list[_Sido]:
    """시·도 이름 한 마디에 맞는 추천 지역 시·도. 앞부분이 같은 시·도('서울')가 없으면 정식 명칭으로 맞춘다.

    추천 지역은 통계 기준 연도의 시·도 이름이라 광주광역시·전라남도가 아직 따로다 (2026-10-10 실측: 코드 24·36).
    그래서 양쪽을 `SIDO_OFFICIAL_NAMES` 로 바꿔 비교하고, 전남광주통합특별시('전남')는 두 곳 모두 맞다.
    옛 이름('광주'·'광주광역시'·'전라남도')은 앞부분이 같은 시·도가 있어 그 한 곳만 찾는다. 추천 데이터가 둘을 나눠
    주니 사용자가 쓴 옛 지역으로 좁히는 것이다. 주소가 통합 이름뿐이라 둘을 가를 수 없는 지역 이름 해석(`place_in`)과
    다른 건 의도다 (2026-10-11 실측: '전남' → 광주광역시·전라남도, '전라남도'·'광주' → 그 한 곳. 결과 `regions` 에 찾은 곳이 나온다).
    """
    prefixed = [sido for sido in scopes if sido.name.startswith(name)]
    if prefixed:
        return prefixed
    official = SIDO_OFFICIAL_NAMES.get(name, name)
    return [sido for sido in scopes if SIDO_OFFICIAL_NAMES.get(sido.name, sido.name) == official]


def _region_codes(client: DaangnClient, names: list[str]) -> list[tuple[str, str]]:
    """지역 이름을 추천 지역 코드로 바꾼다 ('서울' → 11, '강남구' → 11230, '서울 중구'). (코드, 이름) 목록.

    `names` 는 비지 않는다 (지역을 주지 않으면 `recommend_neighborhoods` 가 서울로 부른다).

    여러 시·도에 있는 시·군·구 이름(중구·서구 등)은 시·도를 앞에 붙여야 한다. 시·도는 줄임말·옛 이름('서울시'·'충북')과
    전남광주통합특별시도 받는다 (`_scope_sidos`).

    구가 있는 시의 구는 추천 지역에 '성남시 분당구' 처럼 두 단어로 온다 (2026-10-11 실측: 경기 20곳·충북 4곳·충남 2곳·
    전북 2곳·경북 2곳·경남 5곳). 그래서 '성남시 분당구' 전체, 구 이름('분당구'), 시 이름('성남시' → 그 시의 구 모두)으로
    맞춘다.

    시·군·구 이름을 찾는 범위(시·도를 앞에 줬으면 그 시·도, 아니면 전체)에 빈 항목·쓸 수 없는 항목(코드·이름이 없는 시·도·시·군·구)이나
    시·군·구 목록이 null 인 시·도가 있으면 같은 이름이 더 있는지 알 수 없다. 그때는 하나만 찾았어도 고르지 않고(REGION_AMBIGUOUS,
    `candidate_count` null) 못 찾았으면 그 사실을 힌트에 덧붙인다. 시·도를 앞에 줬으면 그 시·도 안 목록은 보지 않고 고른다.
    줄임말·옛 이름 갈래도 시·도 목록이 덜 왔거나(정식 이름 하나가 가리키는 시·도 중 빠진 쪽이 있을 수 있다), 시 이름이기도 한 줄임말
    ('광주시')인데 시·군·구 목록이 덜 온 시·도가 있으면 고르지 않는다.

    Raises:
        JibsaError: 이름이 여러 곳이면 REGION_AMBIGUOUS, 없으면 REGION_NOT_FOUND.
    """
    response = client.run_request_livable_region_scopes(
        DaangnLivableRegionScopesRequestPayloadModel(base_year=NEIGHBORHOOD_BASE_YEAR)
    )
    found = unwrap_graphql(response, response.data.livable_region_scopes if response.data else None, '추천 지역', conditions=False)
    if not found:
        # 기준 연도의 지역 목록이 비어 오면 어떤 이름을 줘도 찾지 못한다 (기본값 '서울' 도). 이름 문제가 아니라 jibsa 가 고정한 연도·API 문제다
        raise JibsaError(
            code='UPSTREAM_ERROR',
            message=f'당근 좋은 동네 추천의 지역 목록이 비어 왔습니다 (기준 연도 {NEIGHBORHOOD_BASE_YEAR})',
            hint=UPDATE_NEEDED,
        )
    # 응답의 빈 항목과 쓸 수 없는 항목(코드·이름이 없는 시·도·시·군·구)은 같은 이름의 지역이었을 수 있다. 이름으로 찾는 범위에 있으면
    # 같은 이름이 더 있는지 알 수 없어 하나를 고르지 않는다 (아래 `incomplete`)
    scopes, list_complete = _usable_sidos(found, response.data.null_items('livable_region_scopes') if response.data else 0)
    codes: list[tuple[str, str]] = []
    for name in names:
        words = name.split()
        # 첫 단어가 시·도면 그 안에서 나머지를 찾는다 ('서울 중구', '경기 성남시 분당구')
        in_sido = _scope_sidos(scopes, words[0]) if len(words) > 1 else []
        sidos, rest = (in_sido, ' '.join(words[1:])) if in_sido else (scopes, name)
        # 시·군·구 이름을 찾는 범위가 다 왔는지. 시·도를 앞에 줬으면 그 시·도 안 목록만 본다 (한 시·도 안에 같은 이름 시·군·구는 없다)
        incomplete = not all(sido.complete for sido in sidos) or (not in_sido and not list_complete)
        matches = [(sido.code, sido.name) for sido in sidos if len(words) == 1 and sido.name.startswith(rest)]
        # 시·도 이름으로 찾은 것은 시·군·구 목록의 빈 항목과 상관없다. 다만 시·도 목록이 덜 왔으면 빠진 시·도도 그 앞글자일 수 있다.
        # 정식 이름·줄임말(`SIDO_OFFICIAL_NAMES` 의 키·값)은 한 시·도만 가리켜, 빠진 항목이 있어도 고른다 ('서울'·'경상남도')
        sido_prefix = bool(matches) and rest not in SIDO_OFFICIAL_NAMES and rest not in SIDO_OFFICIAL_NAMES.values()
        if matches:
            incomplete = not list_complete and sido_prefix
        if not matches:
            matches = [
                (sigungu_code, f'{sido.name} {sigungu_name}')
                for sido in sidos for sigungu_code, sigungu_name in sido.sigungus
                if rest in (sigungu_name, sigungu_name.split()[0], sigungu_name.split()[-1])
            ]
        if not matches and len(words) == 1:
            # 줄임말·옛 이름은 시·군·구 이름을 본 뒤에 맞춘다 ('광주시' 는 경기도 광주시다). 통합특별시는
            # 추천 지역에서 두 시·도로 나뉘어 있어 같은 이름이 여러 곳인 게 아니라 둘 다 넣는다.
            # 다만 시·도 목록이 덜 왔으면 정식 이름 하나가 가리키는 시·도 중 빠진 쪽이 있을 수 있고, 시 이름이기도 한 줄임말은
            # 시·군·구 목록이 덜 온 시·도가 있으면 그 이름이 빠진 시·군·구였을 수 있어 고르지 않는다
            merged = [(sido.code, sido.name) for sido in _scope_sidos(scopes, rest)]
            if merged:
                maybe_sigungu = rest in CITY_NAMES_NOT_SIDO and not all(sido.complete for sido in sidos)
                if not list_complete or maybe_sigungu:
                    candidates = ', '.join(f"'{label}'" for _, label in merged)
                    # 받은 시·도 이름을 그대로 주면 위쪽 앞글자 갈래에서 고른다. 다 쓴 이름('전라남도')이 빠진 시·도였으면 '이름을 다 쓰라' 는 막다른 길이라 받은 곳을 알린다
                    if not list_complete:
                        hint = (
                            f'당근 추천 지역 목록에 빈 시·도 항목이 있어 {quoted(name, "이/가")} 가리키는 시·도를 모두 받았는지 알 수 없습니다. '
                            f'받은 곳만 찾으려면 그 이름을 그대로 주세요 (받은 곳: {candidates})'
                        )
                    else:
                        hint = (
                            f'당근 추천 지역 목록에 시·군·구 목록이 빈 시·도가 있어 {quoted(name, "이/가")} 시·군·구 이름인지 알 수 없습니다. '
                            f'시·도면 이름을 다 써서 주세요 (예: {candidates})'
                        )
                    raise RegionAmbiguousError(name, [label for _, label in merged], None, hint=hint)
                codes += merged
                continue
        if not matches:
            not_found_hint = "시·도(예: '서울'), 시·군·구(예: '강남구'·'수원시'), 구가 있는 시의 구(예: '분당구') 이름으로 다시 주세요"
            if incomplete:
                not_found_hint += '. 당근 추천 지역 목록에 빈 항목이 있어 찾지 못했을 수 있습니다'
            raise RegionNotFoundError(name, hint=not_found_hint)
        if len(matches) > 1 and all(label.split()[-2:-1] == [rest] for _, label in matches):
            # 구가 있는 시('수원시')는 같은 이름이 여러 곳인 게 아니라 그 시의 구들이라 모두 넣는다. 시·도 앞부분('경상' →
            # 경상북도·경상남도)은 label 이 한 낱말이라 [-2] 로 읽으면 IndexError 였다 (2026-10-11 실측). 그때는 아래 후보 안내로 간다.
            # 목록이 덜 왔으면 빠진 구가 있을 수 있어 남은 구만 찾지 않는다
            if incomplete:
                raise RegionAmbiguousError(
                    name, [label for _, label in matches], None,
                    hint=f"당근 추천 지역 목록에 빈 항목이 있어 '{name}' 의 구를 모두 받았는지 알 수 없습니다. 구를 시·도까지 붙여 하나씩 주세요 (예: '{matches[0][1]}')",
                )
            codes += matches
            continue
        if len(matches) > 1:
            # 입력이 틀린 게 아니라 같은 이름이 여러 곳이라, 다른 소스처럼 후보를 주는 REGION_AMBIGUOUS 로 알린다. 빈 항목이 있으면 전체 수를 모른다
            raise RegionAmbiguousError(name, [label for _, label in matches], None if incomplete else len(matches))
        if sido_prefix and incomplete and len(matches) == 1:
            # 시·도 목록이 덜 와서 앞글자가 같은 시·도가 더 있는지 알 수 없다. 이름을 다 쓰면 한 시·도만 가리켜 고른다
            raise RegionAmbiguousError(
                name, [matches[0][1]], None,
                hint=f"당근 추천 지역 목록에 빈 시·도 항목이 있어 앞글자가 '{rest}' 인 시·도가 더 있는지 알 수 없습니다. 시·도 이름을 다 써서 다시 주세요 (예: '{matches[0][1]}')",
            )
        if incomplete and not in_sido:
            # 하나만 찾았지만 빠진 항목이 같은 이름이었을 수 있어 고르지 않는다. 시·도를 앞에 줬으면 한 시·도 안에 같은 이름이 없어 고른다
            raise RegionAmbiguousError(
                name, [matches[0][1]], None,
                hint=f"당근 추천 지역 목록에 빈 항목이 있어 같은 이름이 더 있는지 알 수 없습니다. 시·도를 앞에 붙여 다시 주세요 (예: '{matches[0][1]}')",
            )
        codes.append(matches[0])
    return codes


def recommend_neighborhoods(
    client: DaangnClient,
    lifestyle: str,
    *,
    regions: list[str] | None = None,
) -> DaangnNeighborhoodsResult:
    """라이프스타일 지표로 살기 좋은 동을 순위대로 추천한다 (`recommendNeighborhoods`, 요청 2회).

    당근 웹의 좋은 동네 추천과 같다. 웹(useH3ZoomConfig `Ue`)은 늘 5곳(`limit: 5`)을 받고, 지역을 하나 이상 골라야 하며 첫
    화면은 '서울 · 전체' 다 (전국은 고를 수 없다). 그래서 지역을 주지 않으면 서울로 찾고 `notes` 로 알린다. 예전에는 기본 10곳
    (최대 50)·지역 없으면 전국이었다 (#215, 2026-11-12 번들 대조). 동 상세(후기 요약 글)는 jibsa 원칙대로 읽지 않는다.

    Raises:
        JibsaError: 지역 이름이 여러 곳 (REGION_AMBIGUOUS), 없음 (REGION_NOT_FOUND), GraphQL 에러·지역 목록이 빔 (UPSTREAM_ERROR).
        FeedQueryRejectedError: 쿼리 해시가 거절됐을 때.
    """
    indicators = LIFESTYLE_INDICATORS[lifestyle]
    codes = _region_codes(client, regions or [NEIGHBORHOOD_DEFAULT_REGION])
    response = client.run_request_recommend_neighborhoods(
        DaangnRecommendNeighborhoodsRequestPayloadModel(
            input=DaangnRecommendNeighborhoodsInputModel(
                indicators=[
                    DaangnNeighborhoodIndicatorModel(id=code, prefer_high=prefer_high)
                    for code, _, prefer_high in indicators
                ],
                base_year=NEIGHBORHOOD_BASE_YEAR,
                region_cd_prefixes=[code for code, _ in codes],
                limit=NEIGHBORHOOD_LIMIT,
            )
        )
    )
    found = unwrap_graphql(response, response.data.recommend_neighborhoods if response.data else None, '좋은 동네 추천', conditions=False)
    neighborhoods = [
        DaangnNeighborhood(
            rank=item.rank,
            sigungu=item.sgg_nm,
            dong=item.emd_nm,
            region_id=int(item.region_id) if item.region_id and item.region_id.isdigit() else None,
            description=item.one_line_description,
        )
        for item in found[:NEIGHBORHOOD_LIMIT]
    ]
    notes = [] if regions else [note(
        '범위',
        f'--region 을 주지 않아 당근 웹 첫 화면처럼 {NEIGHBORHOOD_DEFAULT_REGION}에서 찾았습니다. 당근 웹에는 전국 순위가 없습니다. '
        '다른 곳은 --region 으로 주세요 (여러 곳도 된다)',
    )]
    # 추천 목록에서 빈 항목을 뺐으면 순위의 전체 수를 알 수 없다 (null). 응답 모델이 null 원소를 빼고 그 수를 센다
    dropped = response.data.null_items('recommend_neighborhoods') if response.data else 0
    if dropped:
        notes.append(null_items_note('당근 좋은 동네 추천', dropped, ('total',)))
    if not neighborhoods:
        # 웹은 지역을 고르면 늘 5곳을 받는다. 지역 코드는 찾았는데 0곳이면 응답이 바뀐 것이다
        notes.append(note('실패', f'당근이 추천 동네를 주지 않았습니다. API 가 바뀌었을 수 있어 {UPDATE_MAYBE_NEEDED}'))
    return DaangnNeighborhoodsResult(
        lifestyle=lifestyle,
        indicators=[label for _, label, _ in indicators],
        regions=[label for _, label in codes],
        # 웹 순위의 끝까지 받은 것이라 그 수가 전체다. 0곳은 응답이 바뀐 것이라(`[실패]`) 전체 수도 더 있는지도 모른다.
        # 빈 항목을 뺐으면 전체 수를 모른다 (더 있는지는 그대로 끝까지 받은 것이다)
        total=len(neighborhoods) if neighborhoods and not dropped else None,
        total_approximate=False,
        limit=None,
        has_more=False if neighborhoods else None,
        items=neighborhoods,
        notes=notes + ['dong 은 행정동(예: 역삼1동)입니다. 매물은 법정동 이름(예: 역삼동)으로 search listings 에서 찾으세요'],
    )
