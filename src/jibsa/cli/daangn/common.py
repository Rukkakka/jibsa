"""당근 CLI 의 최상위 그룹 `jibsa daangn` 과 여러 명령이 함께 쓰는 값·헬퍼."""

from collections.abc import Generator
from contextlib import contextmanager

import typer

from jibsa.cli.common.options import HintedBadParameter
from jibsa.cli.daangn.hints import COMPLEX_ID_HINT
from jibsa.core.errors import RegionNotFoundError
from jibsa.core.korean import quoted
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.daangn.service.complex.common import search_complexes
from jibsa.providers.daangn.service.region.area import SimilarAreasError
from jibsa.providers.daangn.service.region.common import LocationMissingError


SOURCE: str = 'daangn'


app = typer.Typer(
    help=(
        '당근부동산: 당근 웹 화면과 같은 동·지도 범위·역·대학 주변 매물 (직거래 포함, 로그인 불필요, 금액은 만원). '
        '조건은 당근 웹 지도 필터와 같고 당근 서버에서 건다'
    ),
    no_args_is_help=True,
)


# 지역 자리에 준 이름이 단지 이름일 때 (`complex_name_hint`): 찾은 단지 ID 로 부를 명령, 단지를 못 찾았을 때 찾는 법
COMPLEX_COMMANDS_HINT: str = (
    '단지 정보는 jibsa daangn complex <ID>, 실거래는 real-price <ID>, 매물은 search listings --complex <ID> 로 찾으세요'
)


COMPLEX_NAME_SEARCH_HINT: str = '단지 이름이면 jibsa daangn search locations <단지 이름> 으로 단지 ID 를 찾으세요'


# 동·구를 받는 명령(지역 실거래·후기·단지 목록)의 지역 인자
REGION_ARGUMENT_HELP: str = "동 이름(예: '역삼동') 또는 구 이름(예: '강남구', '수원시 장안구'). 같은 이름이 여러 곳이면 '강남구 신사동' 처럼 구·시·도를 붙인다"


def _complex_guide(query: str, found: str) -> str:
    """지역 힌트 뒤에 덧붙이는 단지 안내 (`complex_name_hint`). 이름에 `query` 가 든 단지(`found`)가 있으면 그 단지와 단지 명령을, 없으면 찾는 법을 준다.

    부분 일치한 단지(`_complexes_named`)라 단지 이름이라고 단정하지 않는다. 단정하면서 원래 힌트(리 이름 안내·행정동 안내·다른 입력)를
    통째로 바꿨다 (2026-11-19 리뷰·실측: search listings 서울숲).
    """
    if not found:
        return COMPLEX_NAME_SEARCH_HINT
    return f"단지 이름이면 이름에 {quoted(query, '이/가')} 들어간 단지: {found}. {COMPLEX_COMMANDS_HINT}"


@contextmanager
def complex_name_hint(
    client: DaangnClient, query: str, *, station_alternative: str = '', station_hint: str = '',
) -> Generator[None, None, None]:
    """동·구를 받는 명령(search listings·search commute·region-real-price·region-reviews·search complexes)에 단지 이름을 주어
    지역을 못 찾았으면, 단지 ID 와 단지 명령을 힌트로 알린다.

    전에는 '동·구 이름으로 다시 찾으라' 만 알려 에이전트가 단지 ID 를 찾는 데 호출을 한 번 더 썼다 (2026-10-31 재검증:
    search complexes 헬리오시티 → REGION_NOT_FOUND → search locations 헬리오시티). 지역을 못 찾았거나 비슷한 지역만 있을
    때만 단지 후보를 3곳 묻는다 (요청 1회). 단지 검색이 실패하면 `search_complexes` 가 None(모름)을 주고, `_complexes_named` 가
    빈 목록처럼 받아(`or []`) 원래 힌트에 찾는 법만 붙인다. 이름이 같은 지역이 있지만 모두 쓸 수 없을 때(`LocationMissingError`)는 단지 이름이
    아니라 지역 이름이므로 단지 후보를 찾지 않고 그 에러를 그대로 내보낸다.

    역 이름은 단지 이름이라고 하지 않고 역이라고 알린다. 이름에 역 이름이 들어간 단지(강남역우정에쉐르)가 있어 '강남역' 을
    '단지 이름입니다' 라고 했다 (2026-11-11 LLM 사용 시험: search complexes 강남역). 그런 단지는 뒤에 덧붙인다.

    비슷한 지역만 있을 때(`SimilarAreasError`)도 단지 후보를 묻는다. 지역 검색이 단지 이름에 엉뚱한 지역을 비슷하다고 주어
    단지 힌트가 빠졌다 (2026-11-12 리뷰·실측: search complexes 은마 → 충청남도 홍성군 은하면만 권했다). 이때는 '역삼' → 역삼동
    처럼 지역을 찾던 이름일 수도 있어 단지 이름이라고 하지 않고, 지역 후보는 두고 단지 후보를 뒤에 덧붙인다. 비슷한 지역도 없을 때도
    같다 (`_complex_guide`). 이름에 든 단지가 있다고 단지 이름이라고 단정하면 원래 힌트(리 이름·행정동 안내)를 잃는다.

    Args:
        station_alternative: 역 이름일 때 덧붙일 다른 방법 (단지 목록은 다방·네이버의 역 반경 단지 목록). 마침표 없이 준다.
        station_hint: 역 이름을 받는 다른 입력이 있는 명령(search listings 의 --station)에서 역 이름일 때의 안내. 주면
            '동·구로만 찾는다' 대신 이것을 쓴다. 마침표 없이 준다.
    """
    try:
        yield
    except SimilarAreasError as exc:
        found = _complexes_named(client, query)
        exc.hint = f"{(exc.hint or '').rstrip('.')}. {_complex_guide(query, found)}"
        raise
    except LocationMissingError:
        # 이름이 같은 지역이 있지만 고를 수 없는 것이라 단지 이름이 아니다. 바꾼 message·hint 를 그대로 내보낸다
        raise
    except RegionNotFoundError as exc:
        found = _complexes_named(client, query)
        if query.replace(' ', '').endswith('역'):
            hint = f"{quoted(query, '은/는')} 역 이름입니다. " + (
                station_hint or '이 명령은 동·구로만 찾으니 역이 있는 동 이름(예: 역삼동)으로 찾으세요'
            )
            if station_alternative:
                hint += f'. {station_alternative}'
            if found:
                hint += f". 이름에 {quoted(query, '이/가')} 들어간 단지: {found}. {COMPLEX_COMMANDS_HINT}"
            raise RegionNotFoundError(query, hint=hint) from None
        raise RegionNotFoundError(query, hint=f"{(exc.hint or '').rstrip('.')}. {_complex_guide(query, found)}") from None


def _complexes_named(client: DaangnClient, query: str) -> str:
    """이름에 `query` 가 들어간 단지 후보(3곳까지)를 'ID(주소)' 로 잇는다 (요청 1회). 없거나 단지 검색이 실패하면 ''."""
    key = query.replace(' ', '')
    candidates = search_complexes(client, query, limit=3, notes=[]) or []
    return ', '.join(
        f'{candidate.complex_id}({candidate.address or candidate.name})'
        for candidate in candidates if candidate.name and key in candidate.name.replace(' ', '')
    )


def complex_id_value(value: str) -> int:
    """단지 ID 인자·옵션의 값 검사 (`parser`). 숫자가 아니면(단지·지역 이름) 단지 ID 를 찾는 법을 힌트로 붙인다.

    Click 정수 검사는 'not a valid int range' 와 --help 안내만 줘, 단지 이름을 준 에이전트가 단지 ID 를 찾는 법을 알 수
    없었다 (2026-11-11 리뷰: complex·real-price 등 6곳). 다른 ID 인자의 Click 정수 검사처럼 int() 로 읽어 받는 꼴이 같다
    (앞뒤 공백·CR 도 받는다). 자릿수는 막지 않는다. 당근은 단지 ID 를 문자열로 받아 19자리에도 단지를 찾지 못했다고
    답하고 (2026-11-11 실측), 4300자가 넘는 숫자는 int() 가 ValueError 를 내 여기서 같은 힌트로 막힌다.

    인자 이름은 Click 이 채운다 ('complex_id', '--complex'). 함수 이름은 터미널(Rich) --help 에 인자 형식
    `<complex_id_value>` 로 보여 앞에 `_` 를 붙이지 않는다. 에이전트가 받는 파이프 --help 에는 인자 형식이 나오지 않아
    `<int>` 로 보이게 할 ParamType 은 따로 두지 않는다.
    """
    try:
        complex_id = int(value)
    except ValueError:
        complex_id = 0
    if complex_id < 1:
        # 값 뒤에 조사를 붙이지 않는다 (숫자·ID 도 온다, code-style 1절)
        raise HintedBadParameter(f"단지 ID 가 아닙니다: '{value}'. 1 이상의 숫자 단지 ID 를 받습니다", None, COMPLEX_ID_HINT)
    return complex_id
