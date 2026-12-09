"""응답 모델: 아파트 실거래가 (real-price)."""

from pydantic import (
    Field,
    field_validator,
)

from jibsa.core.schema import add_null_item_tally
from jibsa.providers.zigbang.api.models.response.common import (
    ZigbangBaseResponseModel,
    ZigbangRoomTypeTitleModel,
)

from typing import (
    Annotated,
    Any,
)


# ---------------------------------------------------------------------------
# GET /apt/danjis/{danjiId}/rt-prices, /apt/danjis/{danjiId}/room-types/{danjiRoomTypeId}/rt-prices
# ---------------------------------------------------------------------------

class ZigbangRtPriceModel(ZigbangBaseResponseModel):
    """실거래 한 건. 금액은 **만원** 이다."""

    rt_id: Annotated[
        int | None,
        Field(description='실거래 ID', alias='rtId')
    ] = None
    deal_date: Annotated[
        str | None,
        Field(description="계약일 ('26. 9. 8' 처럼 두 자리 연도)", alias='rtDealDate')
    ] = None
    floor: Annotated[
        int | None,
        Field(description='층', alias='rtFloor')
    ] = None
    area_m2: Annotated[
        float | None,
        Field(description='전용면적 (㎡, 문자열로 온다)', alias='rtArea')
    ] = None
    deal_type: Annotated[
        str | None,
        Field(description='거래 유형 (sales 매매, charter 전세, rent 월세)', alias='rtDealType')
    ] = None
    price: Annotated[
        int | None,
        Field(description='매매가 또는 보증금·전세금 (만원)', alias='rtPrice')
    ] = None
    price_rent: Annotated[
        int | None,
        Field(description='월세 (만원, 월세만)', alias='rtPriceRent')
    ] = None
    room_type_id: Annotated[
        str | None,
        Field(description='평형 ID', alias='roomTypeId')
    ] = None
    area_infos: Annotated[
        list[ZigbangRoomTypeTitleModel],
        Field(description='평형 이름', alias='areaInfos')
    ] = []
    method: Annotated[
        str | None,
        Field(description='거래 방식 (relay 중개거래, 해제된 거래는 null)')
    ] = None
    offer_type: Annotated[
        str | None,
        Field(description='분양권·입주권 거래면 그 이름 (매매만)', alias='offerType')
    ] = None
    is_cancellation: Annotated[
        bool | None,
        Field(description='신고 뒤 해제(취소)된 거래', alias='isCancellation')
    ] = None
    dong_name: Annotated[
        str | None,
        Field(description="동 ('132' 처럼 '동' 없이 온다). 키는 늘 있고 값은 매매에만 온다 (전월세는 null)", alias='dongName')
    ] = None
    is_registration: Annotated[
        bool | None,
        Field(description='등기까지 마무리된 거래 (매매만, 2023년 1월 이후 계약부터 표시, 참일 때만 키가 온다)', alias='isRegistration')
    ] = None
    is_new_highest: Annotated[
        bool | None,
        Field(description='최근 3년 이내 가장 높은 거래가를 경신한 거래 (매매·전세, 참일 때만 키가 온다)', alias='isNewHighest')
    ] = None
    is_new_lowest: Annotated[
        bool | None,
        Field(description='최근 3년 이내 가장 낮은 거래가를 경신한 거래 (매매·전세, 참일 때만 키가 온다)', alias='isNewLowest')
    ] = None
    pyn_price: Annotated[
        int | None,
        Field(description='공급면적 3.3㎡당 가격 (만원, 직방이 계산해 반올림한 값, 매매만)', alias='pynPrice')
    ] = None
    charter_rate: Annotated[
        float | None,
        Field(description='전세가율 (0~1 비율, 자르지 않은 값). 전세이고 평형을 지정한 조회에서만 온다', alias='charterRate')
    ] = None
    offer_price_diff: Annotated[
        int | None,
        Field(description='분양가 대비 차액 (만원, 양수면 거래가가 분양가보다 높다). 분양권 매매에서만 온다', alias='offerPriceDiff')
    ] = None


class ZigbangDanjisRtPricesResponseModel(ZigbangBaseResponseModel):
    """단지 실거래가 한 쪽 (최근 계약 순)."""

    transactions: Annotated[
        list[ZigbangRtPriceModel],
        Field(description='이번 쪽의 실거래', alias='data')
    ] = []
    has_next: Annotated[
        bool | None,
        Field(description='다음 쪽이 있는지. 직방이 주지 않으면 모름(None). 2026-11-28 실측: 첫 쪽(true)·끝을 넘긴 쪽(false) 모두 준다', alias='hasNext')
    ] = None
    pyeongs: Annotated[
        dict[str, list[ZigbangRoomTypeTitleModel]] | None,
        Field(
            description='단지의 평형 ID → 평형 이름. 평형을 지정해도 단지 전체가 오고, 없는 단지면 비어 있다 (2026-12-09 실측: 없는 단지도 키는 오고 `{}`). '
            '키가 없거나 null 이면 모름(None)이다',
            alias='areaInfos',
        )
    ] = None

    @field_validator('pyeongs', mode='before')
    @classmethod
    def drop_null_pyeongs(cls, value: Any) -> Any:
        """평형 정보의 null 을 읽는다. 공통 `drop_null_items` 는 dict 안 목록을 보지 않고, 서비스는 키만 쓴다 (2026-12-08 공통 코드 리뷰).

        `areaInfos: null` 은 모름(None) 그대로 둔다 (`{}` 로 읽으면 평형이 없는 단지로 보고 평형 ID 확인을 건너뛴다, 2026-12-09 리뷰).
        키의 값이 null 이면 `[]` (이름만 모르고 키는 남겨 그 평형 ID 를 막지 않는다).
        목록 안 null 원소는 빼고 그 수를 명령 전체 합에 더한다 (null 값을 `[]` 로 읽은 것은 세지 않는다).
        """
        if not isinstance(value, dict):
            return value
        result: dict[Any, Any] = {}
        dropped = 0
        for key, names in value.items():
            if names is None:
                names = []
            elif isinstance(names, list):
                kept = [name for name in names if name is not None]
                dropped += len(names) - len(kept)
                names = kept
            result[key] = names
        if dropped:
            add_null_item_tally(dropped)
        return result


class ZigbangDanjisRoomTypesRtPricesResponseModel(ZigbangDanjisRtPricesResponseModel):
    """평형 하나의 실거래가 한 쪽."""
