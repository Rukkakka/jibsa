"""명령 결과의 공통 틀: 결과 부모 `Result`·목록 결과 `Page`·`OptionalPage`와 정문 함수의 안내 포장 `with_notes`. 모든 소스의 service 와 `cli/common/output.py` 가 쓴다."""

from collections.abc import (
    Callable,
    Container,
    Sequence,
)
from functools import wraps

from pydantic import (
    BaseModel,
    Field,
    model_validator,
)

from jibsa.core.dates import (
    reset_unread_dates,
    unread_date_notes,
)
from jibsa.core.notes import (
    NULL_ITEMS_PHRASE,
    null_items_total_note,
    tagged_notes,
)
from jibsa.core.schema import (
    null_item_tally,
    reset_null_item_tally,
)

from typing import (
    Annotated,
    Generic,
    ParamSpec,
    Self,
    TypeVar,
)


P = ParamSpec('P')
ResultT = TypeVar('ResultT', bound='Result')
ItemT = TypeVar('ItemT')
# 목록 결과의 페이지 칸 (`Page`·`OptionalPage`). `emit` 이 이 여섯 칸을 맨 앞에, 목록 `items` 를 맨 끝에 세운다
PAGE_FIELDS: tuple[str, ...] = ('total', 'total_approximate', 'returned', 'limit', 'has_more', 'next')

# 소스 이름 -> 안내에 쓰는 사이트 이름. 응답에서 뺀 빈 항목의 공통 안내(`null_items_total_note`)와 못 읽은 날짜 안내(`unread_date_notes`)에 쓴다
SITE_NAMES: dict[str, str] = {
    'zigbang': '직방',
    'naver': '네이버',
    'daangn': '당근',
    'dabang': '다방',
    'peterpanz': '피터팬',
}


class Result(BaseModel):
    """명령이 돌려주는 결과의 공통 부모. `notes` 는 CLI 가 결과 맨 위 `notes` 로 붙이는 안내다 (출력 JSON 의 칸이 아니다).

    결과 모델마다 `notes` 에 어떤 안내가 들어가는지는 그 모델 docstring 의 `notes`: 문단에 적는다.
    """

    notes: Annotated[
        list[str],
        Field(exclude=True, description='CLI 가 결과 맨 위 notes 로 붙이는 안내. 출력 칸이 아니다')
    ] = []


class PageFields(Result):
    """목록 결과의 페이지 칸 여섯 개 (`Page`·`OptionalPage` 가 물려받는다).

    - `total`: 같은 조건에 맞는 전체 수. 아는 값은 실제 값이고, 소스가 전체 수를 주지 않고 끝까지 받지도 않았거나 조회에
      실패했거나 응답 목록에 빈 항목(null)이 섞여 빼고 읽어 셀 수 없으면 null. jibsa 가 받은 뒤 거른 항목(거래 불가·ID 없음
      등)은 `total` 에 센다.
    - `total_approximate`: `total` 이 대략의 수(근사값: '약 N건', 사각형 안 수, 서버가 잘라 준 수)이면 true, 정확히 센 수이거나
      `total` 이 null 이면 false. 사이트가 목록을 N개까지만 주는 경우는 그 N개가 사이트의 전부라 정확한 수(false)다.
    - `returned`: 이 출력의 `items` 수. `items` 로 정해지므로 생성자에 넘기지 않는다.
    - `limit`: 그 명령의 `--limit` 값. `--limit` 옵션이 없는 명령은 null.
    - `has_more`: true 는 같은 조건으로 소스가 더 줄 수 있는 결과를 jibsa 가 받지 않았거나 잘랐다는 뜻(`--limit`, 쪽 예산,
      jibsa 가 정한 수)이고 `notes` 에 `[일부]` 안내가 있다. false 는 소스가 더 주지 않거나(마지막 쪽, 더 달라는 인자가 없는
      API 의 한도, 웹 순위의 끝) 전부 받았다는 뜻이다. null 은 소스가 더 주는지 모른다는 뜻(조회 실패, 서버가 다음 쪽 표시를
      주지 않음).
    - `next`: 이어 받기 번호. CLI 가 `emit(..., next_token=...)` 으로 넘기고, 없으면 null.
    """

    total: Annotated[
        int | None,
        Field(description='같은 조건에 맞는 전체 수. 모르면 null')
    ]
    total_approximate: Annotated[
        bool,
        Field(description='total 이 대략의 수(근사값)인지. 정확히 센 수이거나 total 이 null 이면 false')
    ]
    returned: Annotated[
        int,
        Field(description='이 출력의 items 수')
    ] = 0
    limit: Annotated[
        int | None,
        Field(description='요청한 --limit. 옵션이 없는 명령은 null')
    ]
    has_more: Annotated[
        bool | None,
        Field(description='같은 조건으로 소스가 더 줄 결과가 있는지 (true 면 notes 에 [일부]). 모르면 null')
    ]
    next: Annotated[
        str | None,
        Field(description='이어 받기 번호 (--next 에 넘긴다). CLI 가 채우고 없으면 null')
    ] = None

    @model_validator(mode='after')
    def _no_approximate_without_total(self) -> 'PageFields':
        """`total` 을 모르면 대략의 수도 아니므로 `total_approximate` 를 false 로 맞춘다."""
        if self.total is None:
            self.total_approximate = False
        return self

    @model_validator(mode='after')
    def _returned_is_items_count(self) -> 'PageFields':
        """`returned` 를 `items` 수로 정한다 (`items` 가 null 이면 0). `Page`·`OptionalPage` 가 같은 칸 이름을 쓰므로 여기서 읽는다.

        `model_copy(update=...)` 는 검증기를 돌리지 않으므로 그렇게 `items` 를 바꾸는 곳은 `returned` 도 직접 넘긴다.
        """
        self.returned = len(getattr(self, 'items', None) or [])
        return self


class Page(PageFields, Generic[ItemT]):
    """목록 결과의 공통 부모. 페이지 칸 여섯 개(`PageFields`)와 목록 `items` 를 가진다.

    하위 모델은 `Page[목록 원소 타입]` 을 물려받고 자기 클래스에서 `total`·`returned`·`has_more`·목록 칸을 다시 선언하지 않는다.
    `returned` 는 `items` 수로 정해져 생성자에 넘기지 않는다 (`model_copy(update=...)` 로 `items` 를 바꾸면 검증기가 돌지 않으므로 `returned` 도 함께 넘긴다).
    목록 칸을 `SerializeAsAny[...]` 로 선언했던 모델은 `Page[SerializeAsAny[...]]` 처럼 그대로 타입 인자로 준다.
    """

    items: Annotated[
        list[ItemT],
        Field(description='목록')
    ]

    @classmethod
    def of(cls, items: list[ItemT], *, total: int | None, has_more: bool | None, limit: int | None) -> Self:
        """결과 안쪽 목록 하나(`search locations` 의 후보 종류마다)를 작은 틀로 만든다. `total_approximate` 는 false 다.

        세 소스의 `search locations` 가 같은 틀을 따로 만들던 것을 모았다 (2026-11-28 리뷰).
        """
        return cls(total=total, total_approximate=False, limit=limit, has_more=has_more, items=items)


class OptionalPage(PageFields, Generic[ItemT]):
    """`Page` 와 같고, 소스가 목록을 주지 않아 모르면 `items` 가 null 이다 (거래가 없으면 [])."""

    items: Annotated[
        list[ItemT] | None,
        Field(description='목록. 소스가 주지 않아 모르면 null, 없으면 []')
    ]


def collected_notes(site: str, notes: Sequence[str], fields: Container[str] | None = None) -> list[str]:
    """명령(또는 정문 함수 한 번) 동안 모은 안내: 못 읽은 날짜 `[참고]`(`unread_date_notes`)와, 응답에서 빈 항목을 뺐으면 공통 `[제외]` 안내
    (`null_items_total_note`). `notes` 에 자리별 빈 항목 안내가 이미 있으면 그 옆에 합을 알리는 문구(`alongside`)로 붙인다. `cli.common.output.emit` 과 정문 함수를 감싸는 `with_notes` 가 쓴다.

    Args:
        site: 사이트 이름 ('직방', '네이버', '당근', '다방', '피터팬').
        notes: 이 안내 앞에 이미 있는 안내. 자리별 빈 항목 안내가 이미 있는지 본다.
        fields: `--fields` 로 고른 칸. 고르지 않은 날짜 칸의 안내는 뺀다.
    """
    collected = unread_date_notes(site, fields)
    count = null_item_tally()
    if count > 0:
        alongside = any(NULL_ITEMS_PHRASE in text for text in [*notes, *collected])
        collected.append(null_items_total_note(site, count, alongside=alongside))
    return collected


def with_notes(source: str) -> Callable[[Callable[P, ResultT]], Callable[P, ResultT]]:
    """정문(`jibsa.providers.<source>`) 함수를 감싼다. 부르기 전에 못 읽은 날짜·뺀 빈 항목 모음을 비우고,
    `collected_notes` 를 결과 `notes` 끝에 붙인다. 감싸는 함수는 `Result` 를 돌려준다. 결과 `notes` 를 CLI 출력의 `notes` 와 같게(태그·중복 제거) 맞춘다. 파이썬에서 바로 불러도 CLI 출력과 같은 안내를 받고, 앞 호출의 안내가 섞이지 않는다.

    service 함수 정의에는 쓰지 않는다: CLI 는 감싸지 않은 service 함수를 쓰고 명령 하나가 여러 함수를 부르므로, 감싸면 뒤 호출이 앞의 안내를
    지우고 `emit` 이 같은 안내를 또 붙인다. 모음이 전역이라 여러 스레드에서 동시에 부르면 안내가 섞일 수 있다.

    Args:
        source: 소스 이름 ('zigbang', 'naver', 'daangn', 'dabang', 'peterpanz'). `SITE_NAMES` 로 안내의 사이트 이름을 정한다.
    """
    site = SITE_NAMES[source]

    def wrap(func: Callable[P, ResultT]) -> Callable[P, ResultT]:
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> ResultT:
            reset_unread_dates()
            reset_null_item_tally()
            result = func(*args, **kwargs)
            result.notes = tagged_notes([*result.notes, *collected_notes(site, result.notes)])
            return result

        return wrapper

    return wrap
