from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from jibsa.providers.peterpanz.api.models.response.common import (
    PeterpanzBaseResponseModel,
    PeterpanzCoordinateModel,
)

from typing import (
    Annotated,
    Any,
)


class PeterpanzHouseTypeModel(PeterpanzBaseResponseModel):
    """목록 매물의 `type`. 거래와 건물 종류 이름 (서버 묶음 표시 `trade_type` 은 쓰지 않아 선언하지 않는다)."""

    contract_type: Annotated[
        str | None,
        Field(description="거래 ('월세'·'전세'·'매매'·'단기임대')")
    ] = None
    building_type: Annotated[
        str | None,
        Field(description="건물 종류 서버 이름 ('빌라/주택'·'아파트' 등)")
    ] = None
    building_type_text: Annotated[
        str | None,
        Field(description="웹 카드가 보여 주는 건물 종류 글자 ('원룸'·'아파트' 등)")
    ] = None


class PeterpanzHousePriceModel(PeterpanzBaseResponseModel):
    """목록 매물의 `price`. 모두 원 단위 정수다."""

    deposit: Annotated[
        int | None,
        Field(description='보증금·전세금 (원). 매매는 매매가가 여기에 온다')
    ] = None
    monthly_fee: Annotated[
        int | None,
        Field(description='월세 (원). 전세·매매는 0')
    ] = None
    maintenance_cost: Annotated[
        int | None,
        Field(description='관리비 (원). 0 은 관리비 없음이고 null 은 모름')
    ] = None


class PeterpanzHouseInfoModel(PeterpanzBaseResponseModel):
    """목록 매물의 `info`. 쓰지 않는 칸(`created_at`·`bedroom_count`·`thumbnail` 등)은 선언하지 않는다."""

    subject: Annotated[
        str | None,
        Field(description='매물 한 줄 제목 (웹 카드 제목)')
    ] = None
    room_type: Annotated[
        str | None,
        Field(description="방 구조 ('원룸'·'1.5룸'·'투룸'·'쓰리룸'·'쓰리룸+' 등)")
    ] = None
    real_size: Annotated[
        float | None,
        Field(description='전용면적 (㎡). 모르면 0')
    ] = None
    supplied_size: Annotated[
        float | None,
        Field(description='공급면적 (㎡). 모르면 0')
    ] = None
    live_start_date: Annotated[
        str | None,
        Field(description="지금 노출을 시작한 시각 ('YYYY-MM-DD HH:MM:SS')")
    ] = None


class PeterpanzHouseFloorModel(PeterpanzBaseResponseModel):
    """목록 매물의 `floor`.

    실제 층 `target` 은 선언하지 않는다. `floor_type` 2(집주인이 층을 숨김)면 웹이 보여 주지 않는 값이라 꺼낼 길을 두지 않는다
    (상세 모델의 `floor` 와 같은 정책). 그래서 모르는 칸을 남기는 `ResponseModel` 의 `extra='allow'` 를 이 모델만 `ignore` 로 바꿔
    `target` 이 `model_extra` 에도 남지 않게 한다.
    """

    model_config = ConfigDict(
        validate_by_name=True,
        extra='ignore',
    )

    total: Annotated[
        int | None,
        Field(description='건물 전체 층수')
    ] = None
    floor_type: Annotated[
        int | None,
        Field(description='1 층 공개, 2 집주인이 층을 숨김')
    ] = None
    floor_text: Annotated[
        str | None,
        Field(description="웹이 보여 주는 층 글자 (공개면 '19층', 숨김이면 '저층'·'중층'·'고층')")
    ] = None


class PeterpanzHouseAddressModel(PeterpanzBaseResponseModel):
    """목록 매물의 주소 (동까지)."""

    sido: Annotated[
        str | None,
        Field(description='시·도')
    ] = None
    sigungu: Annotated[
        str | None,
        Field(description='시·군·구')
    ] = None
    dong: Annotated[
        str | None,
        Field(description='동')
    ] = None
    apt_name: Annotated[
        str | None,
        Field(description='아파트 단지 이름. 아파트 매물에만 있다', alias='aptName')
    ] = None
    text: Annotated[
        str | None,
        Field(description="웹 카드의 주소 글자 ('관악구 신림동', 아파트는 '가산동 G밸리페트라힐스(도시형)')")
    ] = None


class PeterpanzHouseLocationModel(PeterpanzBaseResponseModel):
    """목록 매물의 `location`. 좌표는 거리 계산에만 쓰고 내지 않는다."""

    address: Annotated[
        PeterpanzHouseAddressModel | None,
        Field(description='주소')
    ] = None
    coordinate: Annotated[
        PeterpanzCoordinateModel | None,
        Field(description='매물 좌표')
    ] = None


class PeterpanzHouseAttributeModel(PeterpanzBaseResponseModel):
    """목록 매물의 `attribute`. 쓰는 칸은 `userType` 하나다."""

    user_type: Annotated[
        str | None,
        Field(description="올린 사람. 'user' 는 직거래(집주인), 'agent' 는 중개. 그 밖(null 포함)은 모름", alias='userType')
    ] = None


class PeterpanzHouseModel(PeterpanzBaseResponseModel):
    """목록 매물 한 건. 사진·좌표 밖 칸(`images`·`favorite` 등)은 선언하지 않는다."""

    hidx: Annotated[
        int | None,
        Field(description='매물 번호. 웹 주소 `https://www.peterpanz.com/house/<hidx>`. 없으면(null) 목록에서 빼고 [제외] 로 알린다')
    ] = None
    type: Annotated[
        PeterpanzHouseTypeModel | None,
        Field(description='거래·건물 종류')
    ] = None
    price: Annotated[
        PeterpanzHousePriceModel | None,
        Field(description='금액 (원)')
    ] = None
    info: Annotated[
        PeterpanzHouseInfoModel | None,
        Field(description='제목·방 구조·면적·노출 시작')
    ] = None
    floor: Annotated[
        PeterpanzHouseFloorModel | None,
        Field(description='층')
    ] = None
    location: Annotated[
        PeterpanzHouseLocationModel | None,
        Field(description='주소·좌표')
    ] = None
    attribute: Annotated[
        PeterpanzHouseAttributeModel | None,
        Field(description='올린 사람')
    ] = None


class PeterpanzHouseSectionModel(PeterpanzBaseResponseModel):
    """목록의 묶음 하나. 같은 묶음 안에서는 `image` 다음 `noImage` 로 읽는다."""

    image: Annotated[
        list[PeterpanzHouseModel],
        Field(description='사진이 있는 매물')
    ] = []
    no_image: Annotated[
        list[PeterpanzHouseModel],
        Field(description='사진이 없는 매물', alias='noImage')
    ] = []


class PeterpanzHousesResponseModel(PeterpanzBaseResponseModel):
    """`GET /houses/area`·`/houses/area/apt/agency`·`/v5/apt/{id}/houses` 응답의 공통 칸. 세 엔드포인트가 같은 모양이다."""

    houses: Annotated[
        dict[str, PeterpanzHouseSectionModel | None] | None,
        Field(description="묶음 이름('recommend'·'hasOwner'·'withoutFee'·'agencyApt' 등) → 묶음. 끝을 지난 쪽은 키가 없다. 빈 목록 [] 은 빈 묶음으로 읽는다")
    ] = None
    total_count: Annotated[
        int | None,
        Field(description='묶음 합 (웹 머리글 "N개의 매물"). 아파트 광고 칸의 복사본은 세지 않는다', alias='totalCount')
    ] = None
    order_id: Annotated[
        int | str | None,
        Field(description='섞기 순서 번호. 최신순은 null', alias='orderId')
    ] = None

    @field_validator('houses', mode='before')
    @classmethod
    def empty_list_is_empty(cls, value: Any) -> Any:
        """`houses` 의 빈 목록 [] 은 빈 묶음표 {}, 묶음의 빈 목록 [] 은 None 으로 읽는다. 비어 있지 않은 목록은 형식이 바뀐 것이라 그대로 둔다."""
        if value == []:
            return {}
        if isinstance(value, dict):
            return {name: None if section == [] else section for name, section in value.items()}
        return value


class PeterpanzHousesAreaResponseModel(PeterpanzHousesResponseModel):
    """`GET /houses/area` 응답."""


class PeterpanzHousesAreaAptAgencyResponseModel(PeterpanzHousesResponseModel):
    """`GET /houses/area/apt/agency` 응답."""


class PeterpanzAptHousesV5ResponseModel(PeterpanzHousesResponseModel):
    """`GET /v5/apt/{apt_id}/houses` 응답."""


class PeterpanzListingInfoModel(BaseModel):
    """상세 페이지의 `var aptInfo` 에서 정해 둔 칸만 담은 값.

    `ResponseModel` 이 아니다. aptInfo 에 집주인 이름·전화가 값으로 들어 있어, 정해 둔 칸 밖은 모델에도 남기지 않는다
    (`extra='ignore'`). 실제 층 `floor` 는 선언하지 않는다. 숨긴 층을 꺼낼 길을 아예 두지 않는다.
    """

    model_config = ConfigDict(
        validate_by_name=True,
        extra='ignore',
    )

    hidx: Annotated[
        int | None,
        Field(description='매물 번호')
    ] = None
    status: Annotated[
        str | None,
        Field(description="매물 상태 ('LIVE' 거래 중)")
    ] = None
    contract_type: Annotated[
        str | None,
        Field(description="거래 ('월세'·'전세'·'매매'·'단기임대')")
    ] = None
    trade_type: Annotated[
        str | None,
        Field(description="'중개'·'직거래'")
    ] = None
    building_type: Annotated[
        str | None,
        Field(description="건물 종류 ('빌라/주택'·'아파트' 등)")
    ] = None
    building_type_text: Annotated[
        str | None,
        Field(description="웹이 보여 주는 건물 종류 글자 ('원룸'·'아파트' 등)")
    ] = None
    room_type: Annotated[
        str | None,
        Field(description='방 구조 글자')
    ] = None
    subject: Annotated[
        str | None,
        Field(description='매물 한 줄 제목')
    ] = None
    deposit: Annotated[
        int | None,
        Field(description='보증금·전세금 (원). 매매는 매매가')
    ] = None
    monthly_fee: Annotated[
        int | None,
        Field(description='월세 (원)')
    ] = None
    maintenance_cost: Annotated[
        int | None,
        Field(description='관리비 (원). 0 은 관리비 없음')
    ] = None
    real_size: Annotated[
        float | None,
        Field(description='전용면적 (㎡). 모르면 0')
    ] = None
    supplied_size: Annotated[
        float | None,
        Field(description='공급면적 (㎡). 모르면 0')
    ] = None
    floor_type: Annotated[
        int | None,
        Field(description='1 층 공개, 2 집주인이 층을 숨김')
    ] = None
    floor_text: Annotated[
        str | None,
        Field(description='웹이 보여 주는 층 글자')
    ] = None
    floors: Annotated[
        int | None,
        Field(description='건물 전체 층수')
    ] = None
    bedroom_count: Annotated[
        int | None,
        Field(description='방 수. 모르면 0')
    ] = None
    bathroom_count: Annotated[
        int | None,
        Field(description='욕실 수. 모르면 0')
    ] = None
    direction: Annotated[
        str | None,
        Field(description="방향 ('남동' 등)")
    ] = None
    direction_base_name: Annotated[
        str | None,
        Field(description="방향 기준 ('안방'·'거실')", alias='directionBaseName')
    ] = None
    have_elevator: Annotated[
        int | None,
        Field(description='엘리베이터 (1 있음, 0 없음)')
    ] = None
    have_parking_lot: Annotated[
        int | None,
        Field(description='주차 (1 가능, 0 불가)')
    ] = None
    total_parking_space: Annotated[
        int | None,
        Field(description='전체 주차 대수')
    ] = None
    move_text: Annotated[
        str | None,
        Field(description="입주 가능일 글자 (웹 표 '입주가능일' 과 같은 글자)")
    ] = None
    live_start_date: Annotated[
        str | None,
        Field(description='지금 노출을 시작한 시각')
    ] = None
    building_date: Annotated[
        str | None,
        Field(description="건물 날짜 ('2008-01-10')")
    ] = None
    building_date_type_name: Annotated[
        str | None,
        Field(description="건물 날짜의 뜻 ('사용승인일')")
    ] = None
    law_usage_name: Annotated[
        str | None,
        Field(description="건축물용도 ('단독주택'·'공동주택' 등)", alias='lawUsageName')
    ] = None
    sido: Annotated[
        str | None,
        Field(description='시·도')
    ] = None
    sigungu: Annotated[
        str | None,
        Field(description='시·군·구')
    ] = None
    dong: Annotated[
        str | None,
        Field(description='동')
    ] = None
    apt_id: Annotated[
        int | None,
        Field(description='아파트 단지 번호. 아파트가 아니면 0')
    ] = None
    household: Annotated[
        int | None,
        Field(description='아파트 세대수. 아파트가 아니면 0 이나 null')
    ] = None
    apt_dong: Annotated[
        str | int | None,
        Field(description="아파트 동 ('110'). 아파트가 아니면 null", alias='aptDong')
    ] = None
    illegal_building: Annotated[
        int | None,
        Field(description="위반건축물 (1 위반, 0 아님, 2 모름: 웹 표가 '-' 다, 2026-12-28 실측 20280755)")
    ] = None


class PeterpanzDetailRowModel(BaseModel):
    """상세 페이지 표의 한 행 (`div.detail-table-row`)."""

    section: Annotated[
        str | None,
        Field(description="절 제목 ('거래정보'·'매물정보'·'시설정보')")
    ] = None
    label: Annotated[
        str,
        Field(description="행 이름 (th 글자. '관리비'·'입주가능일' 등)")
    ]
    texts: Annotated[
        list[str],
        Field(description='td 안 글자 조각. 데이터 노드마다 공백을 한 칸으로 모으고 빈 것은 버린 것')
    ] = []


class PeterpanzHouseResponseModel(BaseModel):
    """상세 페이지 한 장을 읽은 결과. aptInfo 는 정해 둔 칸만 `info` 에 담는다."""

    status: Annotated[
        str | None,
        Field(description="'LIVE' 거래 중, 'COMPLETED' 거래 완료, 'PRIVATE' 비공개, 그 밖은 aptInfo 의 status 값 그대로. None 은 피터팬이 상태를 주지 않음")
    ]
    info: Annotated[
        PeterpanzListingInfoModel | None,
        Field(description='정해 둔 칸. 거래 완료·비공개 페이지(aptInfo 가 없다)면 None')
    ] = None
    rows: Annotated[
        list[PeterpanzDetailRowModel],
        Field(description='상세 표의 행 (거래정보·매물정보·시설정보 세 절만)')
    ] = []
