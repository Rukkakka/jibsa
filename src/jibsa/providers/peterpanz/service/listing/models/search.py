"""매물 검색의 결과 모델 (docs/development/provider-conventions.md '모듈 구성')."""
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializeAsAny,
    SerializerFunctionWrapHandler,
    model_serializer,
)

from jibsa.core.result import OptionalPage
from jibsa.providers.peterpanz.service.common.constants import PAGE_SIZE
from jibsa.providers.peterpanz.service.common.models import PeterpanzListing
from jibsa.providers.peterpanz.service.location.models import PeterpanzPlace

from typing import (
    Annotated,
    Any,
)


class PeterpanzListPosition(BaseModel):
    """매물 검색을 이어 받을 위치 (`--next`). 받은 매물 수가 아니라 쪽 번호와 그 쪽에서 지나간 줄로 기억한다.

    **줄**은 한 쪽 응답을 읽는 차례(묶음 순서, 묶음 안은 사진 있는 매물 다음 없는 매물)의 매물 한 건이다. 아파트 지도의 광고 칸
    (`agencyApt`)은 줄이 아니다. 다만 광고가 첫 쪽을 다 채워 받지 못한 일반 목록 앞자리는 `rows` 에 센다. 낸 매물과 뺀 매물(반경 밖·좌표 없음·거래 유형 모름·다시 온 같은 매물·읽지 않는 묶음)이 모두 줄이다. 서버는 읽지 않는
    묶음까지 넣어 쪽을 채우므로 그 줄도 지나간 칸으로 센다.
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    page: Annotated[
        int,
        Field(ge=1, description='다음에 받을 쪽 번호')
    ] = 1
    skip: Annotated[
        int,
        Field(ge=0, description='그 쪽에서 앞 호출이 이미 지나간 줄 수 (그다음 줄부터 읽는다)')
    ] = 0
    page_size: Annotated[
        int,
        Field(ge=1, description='2쪽부터 쓰는 쪽 크기. 아파트 지도는 50 − 첫 쪽 광고 수 (광고가 50 이상이면 50), 그 밖은 50')
    ] = PAGE_SIZE
    order_id: Annotated[
        int | str | None,
        Field(description='섞기(기본순)·단지 매물의 순서 번호. 첫 쪽 응답이 준 값을 이어 받을 때마다 같이 보낸다. 최신순은 null')
    ] = None
    rows: Annotated[
        int,
        Field(ge=0, description='앞 호출까지 지나간 줄 수 (이 쪽에서 지나간 skip 줄, 광고가 첫 쪽을 채워 못 받은 앞자리 포함). short_rows 를 더한 자리 수를 서버 total 과 견주어 끝을 판정한다')
    ] = 0
    short_rows: Annotated[
        int,
        Field(ge=0, description='앞 쪽들이 쪽 크기보다 덜 준 줄 수의 합 (지금 쪽 앞까지). 자리 수(rows + 이 값)로 끝을 판정하는 데 쓴다')
    ] = 0
    total: Annotated[
        int | None,
        Field(ge=0, description='앞 호출이 마지막으로 알던 서버 매물 수. 이어 받은 쪽이 매물도 수도 주지 않았을 때 끝인지 못 받은 것인지 가르는 데만 쓴다. 모르면 null')
    ] = None
    returned: Annotated[
        int,
        Field(ge=0, description="앞 호출까지 낸 매물 수. '[일부] N번째부터' 안내에 쓴다")
    ] = 0
    uncounted: Annotated[
        bool,
        Field(description='앞 호출들에서 빈 항목·번호 없는 매물이 있었거나 같은 매물이 다시 왔거나 광고 칸이 첫 쪽을 모두 채워 지나간 줄 수가 매물 수가 아니다. 있으면 끝까지 받아도 서버가 주지 않은 total 을 모른다')
    ] = False


class PeterpanzSearchResult(OptionalPage[SerializeAsAny[PeterpanzListing]]):
    """매물 검색 결과.

    `total` 은 피터팬이 센 범위 안 매물 수 (limit·jibsa 제외 전). 마지막으로 받은 쪽의 수라 받는 사이 늘고 줄 수 있다. 피터팬이 주지 않거나
    받은 것보다 작게 주면, 끝까지 받았고 셀 수 있을 때는 지나간 줄 수이고 아니면 null 이다. 반경 사각형으로 받으면 사각형 안의 수라 `total_approximate` 가 true 다.
    `has_more` 는 같은 조건으로 더 받을 매물이 있는지다. 있고 이어 받을 수 있으면 CLI 가 이어 받기 표(`next`)를 붙인다.

    `notes`: 범위·제외·일부 안내. CLI 가 결과 위에 붙인다. 첫 쪽을 받지 못하면 `[실패]` 이고 `items`·`total`·`has_more` 가 null 이다. 2쪽부터
    받지 못하면(목록이 비었거나 요청 실패) 받은 데까지 내고 `[실패]` 이며, `has_more` 는 true 이고 `next` 는 그 쪽부터다.
    """

    model_config = ConfigDict(
        extra='forbid',
    )

    region: Annotated[
        PeterpanzPlace | None,
        Field(description='찾은 위치. 단지 매물(--complex)이면 키가 없다')
    ] = None
    complex_id: Annotated[
        int | None,
        Field(description='단지 번호. 단지 매물에만 키가 있다')
    ] = None
    scope: Annotated[
        str,
        Field(description="찾은 범위 ('신림동', '신림역 피터팬 역 범위', '홍익대학교 서울캠퍼스 반경 1km', '단지 69793')")
    ]
    radius_km: Annotated[
        float | None,
        Field(description='반경 (km). 반경 사각형으로 받았을 때만 키가 있다')
    ] = None
    sort: Annotated[
        str,
        Field(description="정렬 ('최신순'·'기본순'). 단지 매물은 웹 단지 화면이 섞은 순서라 '기본순'")
    ]
    next_position: Annotated[
        PeterpanzListPosition | None,
        Field(exclude=True, description='이어 받을 위치. 더 없거나 이어 받을 수 없으면 None')
    ] = None

    @model_serializer(mode='wrap')
    def drop_not_applicable_keys(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        for name in ('region', 'complex_id', 'radius_km'):
            if getattr(self, name) is None:
                data.pop(name, None)
        return data
