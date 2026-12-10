"""여러 기능이 같이 쓰는 응답 모델 (중첩·봉투·기반 모델)."""

from pydantic import (
    BeforeValidator,
    Field,
    ValidatorFunctionWrapHandler,
    model_validator,
)

from jibsa.core.schema import (
    ResponseModel,
    validate_dropping_nulls,
)

from typing import (
    Annotated,
    Any,
    Generic,
    TypeVar,
)


T = TypeVar('T')


class NaverBaseResponseModel(ResponseModel):
    """네이버 응답 모델의 기반. 목록 칸의 null 은 키가 없는 것과 같게, 객체 목록 안의 null 원소는 빼고 `null_items` 로 센다 (`validate_dropping_nulls`)."""

    @model_validator(mode='wrap')
    @classmethod
    def null_lists_as_missing(cls, data: Any, handler: ValidatorFunctionWrapHandler) -> Any:
        return validate_dropping_nulls(cls, data, handler)


class NaverResponseModel(NaverBaseResponseModel, Generic[T]):
    """모든 front-api 응답의 봉투. 실제 데이터는 `result`.

    금액 필드는 모두 **원** 단위 정수다 (직방·당근은 만원).
    """

    is_success: Annotated[
        bool,
        Field(description='성공 여부', alias='isSuccess')
    ]
    detail_code: Annotated[
        str | None,
        Field(description='상세 코드 (success, TOO_MANY_REQUESTS ...)', alias='detailCode')
    ] = None
    message: Annotated[
        str | None,
        Field(description='에러 메시지')
    ] = None
    result: Annotated[
        T | None,
        Field(description='실제 데이터. 실패 응답이면 None')
    ] = None

    @model_validator(mode='before')
    @classmethod
    def drop_result_on_failure(cls, data: Any) -> Any:
        # 내려간 매물 등 실패 응답은 `{"isSuccess": false, "result": {}}` 로 와서
        # 빈 result 가 검증에 걸린다. 실패면 result 를 버리고 None 으로 둔다.
        if isinstance(data, dict) and data.get('isSuccess') is False:
            return {**data, 'result': None}
        return data


class NaverCoordinatesModel(NaverBaseResponseModel):
    """좌표. x 가 경도, y 가 위도."""

    x_coordinate: Annotated[
        float,
        Field(description='경도', alias='xCoordinate')
    ]
    y_coordinate: Annotated[
        float,
        Field(description='위도', alias='yCoordinate')
    ]


def _blank_coordinates_to_none(value: Any) -> Any:
    """경도·위도 중 하나라도 없거나 null 인 좌표 객체와 0,0 은 좌표를 모르는 것이라 None 으로 바꾼다 (`{x: null, y: null}` 등)."""
    if isinstance(value, dict):
        for names in (('xCoordinate', 'x_coordinate'), ('yCoordinate', 'y_coordinate')):
            if all(value.get(name) is None for name in names):
                return None
        # 네이버는 좌표가 없는 리에 0,0 을 준다 (세종 갈산리 3611033024, `regions 세종` 의 리 117곳, 2026-12-09). 0,0 은 한국 밖이라 모름으로 본다
        x, y = (next((value[name] for name in names if value.get(name) is not None), None) for names in (('xCoordinate', 'x_coordinate'), ('yCoordinate', 'y_coordinate')))
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and x == 0 and y == 0:
            return None
    return value


# 좌표 칸이 서버에서 비어 와도 응답 전체가 PARSE_ERROR 로 깨지지 않고 그 좌표만 모름(None)이 되게 하는 선언
OptionalCoordinates = Annotated[NaverCoordinatesModel | None, BeforeValidator(_blank_coordinates_to_none)]


class NaverComplexAddressModel(NaverBaseResponseModel):
    """단지 주소."""

    legal_division_number: Annotated[
        str | None,
        Field(description='법정동 코드', alias='legalDivisionNumber')
    ] = None
    city: Annotated[
        str | None,
        Field(description='시/도')
    ] = None
    division: Annotated[
        str | None,
        Field(description='시/군/구')
    ] = None
    sector: Annotated[
        str | None,
        Field(description='읍/면/동')
    ] = None
    jibun: Annotated[
        str | None,
        Field(description='지번')
    ] = None
    road_name: Annotated[
        str | None,
        Field(description='도로명 주소', alias='roadName')
    ] = None
    zip_code: Annotated[
        str | None,
        Field(description='우편번호', alias='zipCode')
    ] = None


class NaverParkingInfoModel(NaverBaseResponseModel):
    """주차."""

    total_parking_count: Annotated[
        int | None,
        Field(description='총 주차 대수', alias='totalParkingCount')
    ] = None
    parking_count_per_household: Annotated[
        float | None,
        Field(description='세대당 주차 대수', alias='parkingCountPerHousehold')
    ] = None


class NaverBuildingRatioInfoModel(NaverBaseResponseModel):
    """용적률·건폐율."""

    floor_area_ratio: Annotated[
        float | None,
        Field(description='용적률 (%)', alias='floorAreaRatio')
    ] = None
    building_coverage_ratio: Annotated[
        float | None,
        Field(description='건폐율 (%)', alias='buildingCoverageRatio')
    ] = None


class NaverHeatingAndCoolingInfoModel(NaverBaseResponseModel):
    """단지의 난방 방식·연료 (`/complex`·`/complex/villa` 의 heatingAndCoolingInfo). 코드 뜻은 `NaverFacilityInfoModel` 과 같다."""

    heating_and_cooling_system_type: Annotated[
        str | None,
        Field(description='난방 방식 코드 (HT001 개별난방 ...)', alias='heatingAndCoolingSystemType')
    ] = None
    heating_energy_type: Annotated[
        str | None,
        Field(description='난방 연료 코드 (HF001 도시가스 ...)', alias='heatingEnergyType')
    ] = None


class NaverComplexModel(NaverBaseResponseModel):
    """단지 종합정보."""

    name: Annotated[
        str,
        Field(description='단지명')
    ]
    type: Annotated[
        str | None,
        Field(description='단지 유형 코드 (A01 아파트 ...)')
    ] = None
    address: Annotated[
        NaverComplexAddressModel | None,
        Field(description='주소')
    ] = None
    coordinates: Annotated[
        OptionalCoordinates,
        Field(description='좌표')
    ] = None
    total_household_number: Annotated[
        int | None,
        Field(description='총 세대수', alias='totalHouseholdNumber')
    ] = None
    dong_count: Annotated[
        int | None,
        Field(description='동 수', alias='dongCount')
    ] = None
    construction_company: Annotated[
        str | None,
        Field(description='시공사', alias='constructionCompany')
    ] = None
    use_approval_date: Annotated[
        str | None,
        Field(description='사용승인일 (YYYYMMDD)', alias='useApprovalDate')
    ] = None
    approval_elapsed_year: Annotated[
        int | None,
        Field(description='준공 후 경과 연수', alias='approvalElapsedYear')
    ] = None
    building_ratio_info: Annotated[
        NaverBuildingRatioInfoModel | None,
        Field(description='용적률·건폐율', alias='buildingRatioInfo')
    ] = None
    parking_info: Annotated[
        NaverParkingInfoModel | None,
        Field(description='주차', alias='parkingInfo')
    ] = None
    heating_and_cooling_info: Annotated[
        NaverHeatingAndCoolingInfoModel | None,
        Field(
            description='난방 방식·연료. 매물 상세에 난방이 없을 때 웹이 단지 값으로 채운다. 단지형 빌라(`/complex/villa`)는 값이 없으면 {} 로 온다',
            alias='heatingAndCoolingInfo'
        )
    ] = None
    highest_dong_floor: Annotated[
        int | None,
        Field(description='최고층', alias='highestDongFloor')
    ] = None
    lowest_dong_floor: Annotated[
        int | None,
        Field(description='최저층', alias='lowestDongFloor')
    ] = None
    management_office_contact: Annotated[
        str | None,
        Field(description='관리사무소 연락처', alias='managementOfficeContact')
    ] = None


class NaverComplexArticleCountModel(NaverBaseResponseModel):
    """거래 유형별 매물 수."""

    deal_count: Annotated[
        int | None,
        Field(description='매매. 주지 않으면 null (모름)', alias='dealCount')
    ] = None
    lease_deposit_count: Annotated[
        int | None,
        Field(description='전세. 주지 않으면 null (모름)', alias='leaseDepositCount')
    ] = None
    lease_monthly_count: Annotated[
        int | None,
        Field(description='월세. 주지 않으면 null (모름)', alias='leaseMonthlyCount')
    ] = None
    lease_short_term: Annotated[
        int | None,
        Field(description='단기임대. 주지 않으면 null (모름)', alias='leaseShortTerm')
    ] = None


class NaverComplexArticlePriceModel(NaverBaseResponseModel):
    """호가 범위 (원).

    월세·단기임대는 보증금과 월세가 짝이다. Min 짝은 가격 낮은 순 첫 매물의 (보증금, 월세), Max 짝은 가격 높은 순 첫 매물의
    (보증금, 월세)라 월세 Min 이 Max 보다 클 수 있다 (헬리오시티 111515, 2026-11-18: 보증금 5000만/월세 420만 ~ 보증금 70억/월세
    240만). 단기임대 매물이 없으면 단기 키는 오지 않는다.
    """

    deal_min_price: Annotated[
        int | None,
        Field(description='매매 최저 호가 (원)', alias='dealMinPrice')
    ] = None
    deal_max_price: Annotated[
        int | None,
        Field(description='매매 최고 호가 (원)', alias='dealMaxPrice')
    ] = None
    rent_min_price: Annotated[
        int | None,
        Field(description='전세 최저 호가 (원)', alias='rentMinPrice')
    ] = None
    rent_max_price: Annotated[
        int | None,
        Field(description='전세 최고 호가 (원)', alias='rentMaxPrice')
    ] = None
    rent_monthly_lease_min_price: Annotated[
        int | None,
        Field(description='월세 가격 낮은 순 첫 매물의 보증금 (원)', alias='rentMonthlyLeaseMinPrice')
    ] = None
    rent_monthly_lease_max_price: Annotated[
        int | None,
        Field(description='월세 가격 높은 순 첫 매물의 보증금 (원)', alias='rentMonthlyLeaseMaxPrice')
    ] = None
    rent_monthly_min_price: Annotated[
        int | None,
        Field(description='월세 가격 낮은 순 첫 매물의 월세 (원)', alias='rentMonthlyMinPrice')
    ] = None
    rent_monthly_max_price: Annotated[
        int | None,
        Field(description='월세 가격 높은 순 첫 매물의 월세 (원)', alias='rentMonthlyMaxPrice')
    ] = None
    rent_short_lease_min_price: Annotated[
        int | None,
        Field(description='단기임대 가격 낮은 순 첫 매물의 보증금 (원)', alias='rentShortLeaseMinPrice')
    ] = None
    rent_short_lease_max_price: Annotated[
        int | None,
        Field(description='단기임대 가격 높은 순 첫 매물의 보증금 (원)', alias='rentShortLeaseMaxPrice')
    ] = None
    rent_short_min_price: Annotated[
        int | None,
        Field(description='단기임대 가격 낮은 순 첫 매물의 월세 (원)', alias='rentShortMinPrice')
    ] = None
    rent_short_max_price: Annotated[
        int | None,
        Field(description='단기임대 가격 높은 순 첫 매물의 월세 (원)', alias='rentShortMaxPrice')
    ] = None


class NaverComplexArticleStatsModel(NaverBaseResponseModel):
    """단지 매물 통계: 거래 유형별 매물 수와 호가 범위."""

    count: Annotated[
        NaverComplexArticleCountModel | None,
        Field(description='거래 유형별 매물 수. 주지 않으면 null (모름)')
    ] = None
    price: Annotated[
        NaverComplexArticlePriceModel | None,
        Field(description='호가 범위 (원). 주지 않으면 null (모름)')
    ] = None


class NaverBuildingModel(NaverBaseResponseModel):
    """단지의 동 한 개. 좌표도 오지만 쓰지 않는다."""

    number: Annotated[
        int | None,
        Field(description='동 번호. 단지 매물 목록의 dongNumbers 에 넘긴다. 주지 않으면 null (모름)')
    ] = None
    name: Annotated[
        str | None,
        Field(description='동 이름 (예: 101, 가). 화면은 뒤에 동을 붙여 쓴다. 주지 않으면 null (모름)')
    ] = None
    use_approval_date: Annotated[
        str | None,
        Field(description='동의 사용승인일 (YYYYMMDD). 빌라 동 목록에만 온다', alias='useApprovalDate')
    ] = None


class NaverPriceRangeModel(NaverBaseResponseModel):
    """시세 범위 (하한 floor, 상한 ceiling)."""

    floor: Annotated[
        float | None,
        Field(description='하한')
    ] = None
    ceiling: Annotated[
        float | None,
        Field(description='상한')
    ] = None


class NaverSchoolModel(NaverBaseResponseModel):
    """배정 초등학교 한 곳. 좌표도 오지만 쓰지 않는다."""

    code: Annotated[
        str | None,
        Field(description='학교 코드 (education/school 의 schoolCode)')
    ] = None
    name: Annotated[
        str | None,
        Field(description='학교 이름')
    ] = None
    operation_type: Annotated[
        str | None,
        Field(description='설립·운영 구분 (공립, 사립, 혁신 ...)', alias='operationType')
    ] = None
    allocation_type: Annotated[
        str | None,
        Field(description='배정 방식 (사이트 ARTICLE_SCHOOL_ALLOCATION_TYPE: 01 자동, 02 선택)', alias='allocationType')
    ] = None
    students_per_classroom: Annotated[
        float | None,
        Field(description='학급당 학생 수', alias='studentsPerClassroom')
    ] = None
    students_per_teacher: Annotated[
        float | None,
        Field(description='교원 1인당 학생 수', alias='studentsPerTeacher')
    ] = None
    distance: Annotated[
        int | None,
        Field(description='거리 (m)')
    ] = None
    walking_minute: Annotated[
        int | None,
        Field(description='도보 시간 (분)', alias='walkingMinute')
    ] = None


class NaverPyeongModel(NaverBaseResponseModel):
    """평형 한 개."""

    number: Annotated[
        int | None,
        Field(description='평형 번호. 평형 단위 API 의 pyeongTypeNumber. 주지 않으면 null (모름)')
    ] = None
    name: Annotated[
        str | None,
        Field(description='평형 이름 (공급면적 ㎡, 예: 160, 201A). 주지 않으면 null (모름)')
    ] = None
    supply_area: Annotated[
        float | None,
        Field(description='공급면적 (㎡). 오피스텔은 전용+주거공용이라 평형 이름보다 작다', alias='supplyArea')
    ] = None
    contract_area: Annotated[
        float | None,
        Field(description='계약면적 (㎡). 오피스텔 평형 이름과 매물 상세의 공급면적이 이 값이다', alias='contractArea')
    ] = None
    exclusive_area: Annotated[
        float | None,
        Field(description='전용면적 (㎡)', alias='exclusiveArea')
    ] = None
    room_count: Annotated[
        int | None,
        Field(description='방 수', alias='roomCount')
    ] = None
    bath_room_count: Annotated[
        int | None,
        Field(description='욕실 수', alias='bathRoomCount')
    ] = None
    household_count: Annotated[
        int | None,
        Field(description='해당 평형 세대수', alias='householdCount')
    ] = None
    direction: Annotated[
        str | None,
        Field(description='대표 방향 코드')
    ] = None
    entrance_type: Annotated[
        str | None,
        Field(
            description="현관 구조 코드 ('10' 계단식, '20' 복도식, '30' 복합식). pyeongList·`/complex/pyeong` 둘 다 온다 "
            '(2026-11-18 pyeongList 189377 실측). 네이버 웹 상세는 `/complex/pyeong` 값을 쓴다',
            alias='entranceType'
        )
    ] = None


class NaverPyeongGroupTypeModel(NaverBaseResponseModel):
    """평형 묶음에 든 평형 하나. 평형 목록(`pyeongList`, `NaverPyeongModel`)의 평형과 같은 키(면적·방 수 등)에 이름 구분·VR 여부가 더 온다.

    jibsa 는 묶음의 평형 번호만 쓴다. `NaverPyeongModel` 을 이어받지 않는다: 그 필수 칸(`number`·`name`)이 서버에서 비어 와도
    단지·`real-price --group` 전체가 `PARSE_ERROR` 로 깨지지 않게 칸을 모두 선택으로 받고, 쓰지 않는 키는 `extra='allow'` 로 남는다.
    """

    number: Annotated[
        int | None,
        Field(description='평형 번호. null 이면 이 묶음의 평형 번호 전체를 모름으로 본다 (`group_pyeong_numbers`)')
    ] = None
    name: Annotated[
        str | None,
        Field(description='평형 이름. 묶음에서는 쓰지 않는다')
    ] = None
    name_type: Annotated[
        str | None,
        Field(description='평형 이름 구분', alias='nameType')
    ] = None
    is_vr_exist: Annotated[
        bool | None,
        Field(description='VR 있는지', alias='isVRExist')
    ] = None


class NaverPyeongGroupModel(NaverBaseResponseModel):
    """평형 묶음 하나 ('33평' 묶음에 61A·61B 등). 사이트는 평형이 많은 단지를 대표 평수로 묶어 보여 준다."""

    representative_pyeong_name: Annotated[
        str | None,
        Field(description='대표 평수 이름 (예: 33평)', alias='representativePyeongName')
    ] = None
    representative_pyeong_number: Annotated[
        int | None,
        Field(description='대표 평형 번호. `pyeongTypes` 의 첫 항목이 아닐 수 있다', alias='representativePyeongNumber')
    ] = None
    household_count: Annotated[
        int | None,
        Field(description='묶음의 세대수', alias='householdCount')
    ] = None
    pyeong_types: Annotated[
        list[NaverPyeongGroupTypeModel] | None,
        Field(description='묶음에 든 평형. 서버가 null 로 줄 수 있어 모름이다 (그 묶음의 평형 번호를 모름으로 본다)', alias='pyeongTypes')
    ] = None


class NaverPropertyTaxModel(NaverBaseResponseModel):
    """재산세 (원)."""

    property_tax: Annotated[
        int | None,
        Field(description='재산세', alias='propertyTax')
    ] = None
    local_education_tax: Annotated[
        int | None,
        Field(description='지방교육세', alias='localEducationTax')
    ] = None
    urban_area_segment_tax: Annotated[
        int | None,
        Field(description='도시지역분', alias='urbanAreaSegmentTax')
    ] = None


class NaverTotalRealEstateTaxModel(NaverBaseResponseModel):
    """종합부동산세 (원)."""

    total_real_estate_tax: Annotated[
        int | None,
        Field(description='종합부동산세', alias='totalRealEstateTax')
    ] = None
    rural_special_tax: Annotated[
        int | None,
        Field(description='농어촌특별세', alias='ruralSpecialTax')
    ] = None


class NaverFacilityInfoModel(NaverBaseResponseModel):
    """시설.

    생활·보안·기타·냉방 시설 목록은 고른 것이 없으면 null 이 아니라 빈 목록으로 온다 (2026-10-14 실측: 신림동 원룸 상세
    `"security": []`). 그래서 목록 필드는 None 을 받지 않고, 혹시 null 이 와도 기반 모델이 키가 없는 것과 같게 읽는다.
    """

    life: Annotated[
        list[str],
        Field(description='생활시설')
    ] = []
    security: Annotated[
        list[str],
        Field(description='보안시설')
    ] = []
    etc: Annotated[
        list[str],
        Field(description='기타시설')
    ] = []
    aircon: Annotated[
        list[str],
        Field(description='냉방시설')
    ] = []
    total_parking_count: Annotated[
        int | None,
        Field(
            description='총 주차 대수. 단지가 없는 원룸·빌라·단독(C01·C02·C03)에도 온다. 단지 매물은 매물마다 값이 달라 '
            '단지 정보와 다를 수 있다 (강남역센트럴푸르지오시티 단지 398대, 같은 단지 매물 343대·398대, 2026-10-10)',
            alias='totalParkingCount'
        )
    ] = None
    parking_count_per_household: Annotated[
        float | None,
        Field(description='세대당 주차 대수', alias='parkingCountPerHousehold')
    ] = None
    is_parking_possible: Annotated[
        bool | None,
        Field(description='이 매물의 주차 가능 여부. 주차 대수가 있어도 불가일 수 있다. 단지 매물은 빠지기도 한다', alias='isParkingPossible')
    ] = None
    building_conjunction_date: Annotated[
        str | None,
        Field(description="건물 날짜 (YYYYMMDD). 종류 코드가 'CDY01' 이면 사용승인일. 목록의 buildingInfo 와 같은 값", alias='buildingConjunctionDate')
    ] = None
    building_conjunction_date_type: Annotated[
        str | None,
        Field(description="날짜 종류 코드. 'CDY01' 만 확인됨 (사용승인일)", alias='buildingConjunctionDateType')
    ] = None
    heating_and_cooling_system_type: Annotated[
        str | None,
        Field(
            description='난방 방식 코드 (2026-11-17 웹 번들 대조): HT001 개별난방, HT002 중앙난방, HT003 개별냉난방, HT004 중앙냉난방, '
            'HT005 지역난방, HT006 지역냉난방, HT000 미노출(알리지 않음). 입력하지 않은 매물은 키가 없다',
            alias='heatingAndCoolingSystemType'
        )
    ] = None
    heating_energy_type: Annotated[
        str | None,
        Field(
            description='난방 연료 코드 (2026-11-17 웹 번들 대조): HF001 도시가스, HF002 열병합, HF003 기름, HF004 전기, HF005 심야전기, '
            'HF006 태양열, HF007 LPG, HF008 지열, HF000 미노출(알리지 않음). 입력하지 않은 매물은 키가 없다',
            alias='heatingEnergyType'
        )
    ] = None
    entrance_type: Annotated[
        str | None,
        Field(
            description="현관 구조 코드 (2026-11-17 웹 번들 대조): '10' 계단식, '20' 복도식, '30' 복합식. 입력하지 않은 매물은 키가 없다",
            alias='entranceType'
        )
    ] = None


class NaverListSpaceInfoModel(NaverBaseResponseModel):
    """목록의 면적."""

    supply_space: Annotated[
        float | None,
        Field(description='공급면적 (㎡)', alias='supplySpace')
    ] = None
    exclusive_space: Annotated[
        float | None,
        Field(description='전용면적 (㎡)', alias='exclusiveSpace')
    ] = None
    supply_space_name: Annotated[
        str | None,
        Field(description='평형 이름', alias='supplySpaceName')
    ] = None


class NaverListFloorDetailModel(NaverBaseResponseModel):
    """목록의 층."""

    target_floor: Annotated[
        str | None,
        Field(description='해당 층', alias='targetFloor')
    ] = None
    total_floor: Annotated[
        str | None,
        Field(description='전체 층', alias='totalFloor')
    ] = None


class NaverListArticleDetailModel(NaverBaseResponseModel):
    """목록의 매물 설명."""

    direction: Annotated[
        str | None,
        Field(description='방향 코드')
    ] = None
    article_feature_description: Annotated[
        str | None,
        Field(description='한 줄 특징', alias='articleFeatureDescription')
    ] = None
    floor_info: Annotated[
        str | None,
        Field(description='층/전체층 (예: 18/21)', alias='floorInfo')
    ] = None
    floor_detail_info: Annotated[
        NaverListFloorDetailModel | None,
        Field(description='층 상세', alias='floorDetailInfo')
    ] = None
    is_safe_lessor_of_hug: Annotated[
        bool | None,
        Field(description='HUG(주택도시보증공사) 안심임대인 여부', alias='isSafeLessorOfHug')
    ] = None


class NaverListAddressModel(NaverBaseResponseModel):
    """목록의 주소."""

    city: Annotated[
        str | None,
        Field(description='시/도')
    ] = None
    division: Annotated[
        str | None,
        Field(description='시/군/구')
    ] = None
    sector: Annotated[
        str | None,
        Field(description='읍/면/동')
    ] = None
    coordinates: Annotated[
        OptionalCoordinates,
        Field(description='좌표')
    ] = None


class NaverListPriceInfoModel(NaverBaseResponseModel):
    """목록의 가격 (원)."""

    deal_price: Annotated[
        int | None,
        Field(description='매매가 (원)', alias='dealPrice')
    ] = None
    warranty_price: Annotated[
        int | None,
        Field(description='보증금 또는 전세금 (원)', alias='warrantyPrice')
    ] = None
    rent_price: Annotated[
        int | None,
        Field(description='월세 (원)', alias='rentPrice')
    ] = None
    management_fee_amount: Annotated[
        int | None,
        Field(description='월 관리비 (원)', alias='managementFeeAmount')
    ] = None
    price_change_status: Annotated[
        int | None,
        Field(description='가격 변동 (-1 인하, 0 없음, 1 인상)', alias='priceChangeStatus')
    ] = None


class NaverListBrokerInfoModel(NaverBaseResponseModel):
    """목록의 중개 정보."""

    brokerage_name: Annotated[
        str | None,
        Field(description='중개사무소명', alias='brokerageName')
    ] = None
    cp_id: Annotated[
        str | None,
        Field(description='매물 제공 CP', alias='cpId')
    ] = None


class NaverListVerificationInfoModel(NaverBaseResponseModel):
    """목록의 확인 정보."""

    verification_type: Annotated[
        str | None,
        Field(description='확인 방식 (OWNER, S_VR ...)', alias='verificationType')
    ] = None
    exposure_start_date: Annotated[
        str | None,
        Field(description='노출 시작일', alias='exposureStartDate')
    ] = None
    article_confirm_date: Annotated[
        str | None,
        Field(description='확인일', alias='articleConfirmDate')
    ] = None


class NaverListMediaModel(NaverBaseResponseModel):
    """목록의 대표 사진."""

    image_url: Annotated[
        str | None,
        Field(description='대표 이미지 URL', alias='imageUrl')
    ] = None
    image_count: Annotated[
        int | None,
        Field(description='사진 수', alias='imageCount')
    ] = None


class NaverListBuildingInfoModel(NaverBaseResponseModel):
    """건물 정보. 날짜는 `naver complex` 의 사용승인일(useApprovalDate)과 같다."""

    building_conjunction_date: Annotated[
        str | None,
        Field(description="건물 날짜 (YYYYMMDD). 종류 코드가 'CDY01' 이면 사용승인일", alias='buildingConjunctionDate')
    ] = None
    building_conjunction_date_type: Annotated[
        str | None,
        Field(description="날짜 종류 코드. 'CDY01' 만 확인됨 (사용승인일)", alias='buildingConjunctionDateType')
    ] = None
    approval_elapsed_year: Annotated[
        int | None,
        Field(description='사용승인 후 경과 연수', alias='approvalElapsedYear')
    ] = None


class NaverArticleInfoModel(NaverBaseResponseModel):
    """목록의 매물 한 건."""

    article_number: Annotated[
        str,
        Field(description='매물 번호', alias='articleNumber')
    ]
    article_name: Annotated[
        str | None,
        Field(description='매물 이름 (단지명)', alias='articleName')
    ] = None
    complex_name: Annotated[
        str | None,
        Field(description='단지명', alias='complexName')
    ] = None
    complex_number: Annotated[
        int | None,
        Field(description='단지 번호', alias='complexNumber')
    ] = None
    dong_name: Annotated[
        str | None,
        Field(description='동', alias='dongName')
    ] = None
    trade_type: Annotated[
        str,
        Field(description='거래 유형 코드 (A1 매매, B1 전세, B2 월세, B3 단기)', alias='tradeType')
    ]
    real_estate_type: Annotated[
        str,
        Field(description='매물 유형 코드 (A01 아파트, A02 오피스텔, C02 빌라 ...)', alias='realEstateType')
    ]
    space_info: Annotated[
        NaverListSpaceInfoModel | None,
        Field(description='면적', alias='spaceInfo')
    ] = None
    article_detail: Annotated[
        NaverListArticleDetailModel | None,
        Field(description='층·방향·특징', alias='articleDetail')
    ] = None
    address: Annotated[
        NaverListAddressModel | None,
        Field(description='주소')
    ] = None
    price_info: Annotated[
        NaverListPriceInfoModel | None,
        Field(description='가격 (원)', alias='priceInfo')
    ] = None
    broker_info: Annotated[
        NaverListBrokerInfoModel | None,
        Field(description='중개 정보', alias='brokerInfo')
    ] = None
    verification_info: Annotated[
        NaverListVerificationInfoModel | None,
        Field(description='확인 정보', alias='verificationInfo')
    ] = None
    article_media: Annotated[
        NaverListMediaModel | None,
        Field(description='사진', alias='articleMedia')
    ] = None
    building_info: Annotated[
        NaverListBuildingInfoModel | None,
        Field(description='건물 정보 (사용승인일)', alias='buildingInfo')
    ] = None


class NaverMinMaxPriceModel(NaverBaseResponseModel):
    """최저·최고 가격 (원)."""

    min_price: Annotated[
        float | None,
        Field(description='최저 (원)', alias='minPrice')
    ] = None
    max_price: Annotated[
        float | None,
        Field(description='최고 (원)', alias='maxPrice')
    ] = None


class NaverRepresentativePriceInfoModel(NaverBaseResponseModel):
    """중복 묶음의 거래별 호가 범위 (원). 그 묶음의 거래가 아닌 가격은 0~0 으로 온다."""

    deal_price: Annotated[
        NaverMinMaxPriceModel | None,
        Field(description='매매가 범위', alias='dealPrice')
    ] = None
    warranty_price: Annotated[
        NaverMinMaxPriceModel | None,
        Field(description='보증금·전세금 범위', alias='warrantyPrice')
    ] = None
    rent_price: Annotated[
        NaverMinMaxPriceModel | None,
        Field(description='월세 범위', alias='rentPrice')
    ] = None


class NaverDuplicatedArticleInfoModel(NaverBaseResponseModel):
    """같은 매물을 여러 중개사가 올린 묶음. 원본은 매우 커서(묶인 매물 전부) 수와 호가 범위만 남긴다."""

    realtor_count: Annotated[
        int | None,
        Field(description='같은 매물을 올린 중개사 수', alias='realtorCount')
    ] = None
    direct_trade_count: Annotated[
        int | None,
        Field(description='직거래 수', alias='directTradeCount')
    ] = None
    representative_price_info: Annotated[
        NaverRepresentativePriceInfoModel | None,
        Field(description='묶음의 거래별 호가 범위. 네이버 가격순은 이 범위로 정렬한다', alias='representativePriceInfo')
    ] = None


class NaverArticleListItemModel(NaverBaseResponseModel):
    """목록 항목: 대표 매물 + 중복 묶음."""

    representative_article_info: Annotated[
        NaverArticleInfoModel,
        Field(description='대표 매물', alias='representativeArticleInfo')
    ]
    duplicated_article_info: Annotated[
        NaverDuplicatedArticleInfoModel | None,
        Field(description='중복 묶음 요약', alias='duplicatedArticleInfo')
    ] = None


class NaverArticlePageModel(NaverBaseResponseModel):
    """커서 페이지."""

    total_count: Annotated[
        int | None,
        Field(description='전체 매물 수. 주지 않으면 null (모름)', alias='totalCount')
    ] = None
    has_next_page: Annotated[
        bool | None,
        Field(description='다음 페이지 존재 여부. 주지 않으면 null (모름)', alias='hasNextPage')
    ] = None
    seed: Annotated[
        str | None,
        Field(description='정렬 seed. 다음 요청에 그대로 넘긴다')
    ] = None
    last_info: Annotated[
        Any,
        Field(description='커서. 다음 요청에 그대로 넘긴다 (리스트 또는 정수)', alias='lastInfo')
    ] = None
    items: Annotated[
        list[NaverArticleListItemModel] | None,
        Field(description='매물. 주지 않으면 null (그 쪽을 받지 못한 것)', alias='list')
    ] = None


class NaverComplexListAddressModel(NaverComplexAddressModel):
    """단지 목록의 주소. 거리를 재려고 좌표도 받는다 (출력하지 않는다)."""

    coordinates: Annotated[
        OptionalCoordinates,
        Field(description='단지 좌표')
    ] = None


class NaverComplexListInfoModel(NaverBaseResponseModel):
    """단지 목록의 단지 정보 (아파트·오피스텔은 complexInfo, 빌라 단지는 villaInfo 로 같은 모양)."""

    complex_number: Annotated[
        int,
        Field(description='단지 번호', alias='complexNumber')
    ]
    name: Annotated[
        str | None,
        Field(description='단지명. 주지 않으면 null (모름)')
    ] = None
    type: Annotated[
        str | None,
        Field(description='단지 유형 코드')
    ] = None
    building_count: Annotated[
        int | None,
        Field(description='동 수', alias='buildingCount')
    ] = None
    total_household_number: Annotated[
        int | None,
        Field(description='총 세대수', alias='totalHouseholdNumber')
    ] = None
    address: Annotated[
        NaverComplexListAddressModel | None,
        Field(description='주소')
    ] = None
    use_approval_date: Annotated[
        str | None,
        Field(description='사용승인일 (YYYYMMDD)', alias='useApprovalDate')
    ] = None


class NaverComplexListEntryModel(NaverBaseResponseModel):
    """단지 목록 한 곳의 본문. 대표 사진·주민 댓글(mostRecentComment)도 오지만 쓰지 않는다."""

    complex_info: Annotated[
        NaverComplexListInfoModel | None,
        Field(description='아파트·오피스텔 단지 정보', alias='complexInfo')
    ] = None
    villa_info: Annotated[
        NaverComplexListInfoModel | None,
        Field(description='빌라 단지 정보', alias='villaInfo')
    ] = None
    article_price_info: Annotated[
        NaverComplexArticlePriceModel | None,
        Field(description='호가 범위 (원). 매물이 없으면 빈 객체', alias='articlePriceInfoDto')
    ] = None
    article_count_info: Annotated[
        NaverComplexArticleCountModel | None,
        Field(description='거래 유형별 매물 수', alias='articleCountInfoDto')
    ] = None


class NaverComplexListItemModel(NaverBaseResponseModel):
    """단지 목록 항목. type 이 COMPLEX 면 complex, VILLA 면 villa 에 본문이 있다."""

    type: Annotated[
        str | None,
        Field(description='COMPLEX / VILLA')
    ] = None
    complex: Annotated[
        NaverComplexListEntryModel | None,
        Field(description='아파트·오피스텔 단지')
    ] = None
    villa: Annotated[
        NaverComplexListEntryModel | None,
        Field(description='빌라 단지')
    ] = None


class NaverComplexListPageModel(NaverBaseResponseModel):
    """단지 목록 커서 페이지."""

    total_count: Annotated[
        int | None,
        Field(description='전체 단지 수. 주지 않으면 null (모름)', alias='totalCount')
    ] = None
    has_next_page: Annotated[
        bool | None,
        Field(description='다음 페이지 존재 여부. 주지 않으면 null (모름)', alias='hasNextPage')
    ] = None
    seed: Annotated[
        str | None,
        Field(description='정렬 seed. 다음 요청에 그대로 넘긴다')
    ] = None
    last_info: Annotated[
        list[Any] | None,
        Field(description='커서. 다음 요청에 그대로 넘긴다', alias='lastInfo')
    ] = None
    items: Annotated[
        list[NaverComplexListItemModel] | None,
        Field(description='단지. 주지 않으면 null (그 쪽을 받지 못한 것)', alias='list')
    ] = None


class NaverRedevelopmentAreaInfoModel(NaverBaseResponseModel):
    """재개발 구역 기본 정보."""

    redevelopment_area_number: Annotated[
        int,
        Field(description='구역 번호. 구역 매물 목록의 redevelopmentAreaNumber', alias='redevelopmentAreaNumber')
    ]
    name: Annotated[
        str | None,
        Field(description='구역 이름 (예: 한남4재정비촉진구역)')
    ] = None
    total_household_number: Annotated[
        int | None,
        Field(description='계획 세대수', alias='totalHouseholdNumber')
    ] = None
    business_step: Annotated[
        str | None,
        Field(description='사업 단계 (예: 조합설립인가, 사업시행인가)', alias='businessStep')
    ] = None


class NaverRedevelopmentAreaPriceModel(NaverBaseResponseModel):
    """구역 매물의 호가 범위 (원). 그 거래 유형 매물이 없으면 키가 오지 않는다."""

    deal_min_price: Annotated[
        int | None,
        Field(description='매매 최저가', alias='dealMinPrice')
    ] = None
    deal_max_price: Annotated[
        int | None,
        Field(description='매매 최고가', alias='dealMaxPrice')
    ] = None


class NaverRedevelopmentAreaCountModel(NaverBaseResponseModel):
    """구역 매물 수 (거래 유형별)."""

    deal_count: Annotated[
        int | None,
        Field(description='매매. 주지 않으면 null (모름)', alias='dealCount')
    ] = None
    lease_deposit_count: Annotated[
        int | None,
        Field(description='전세. 주지 않으면 null (모름)', alias='leaseDepositCount')
    ] = None
    lease_monthly_count: Annotated[
        int | None,
        Field(description='월세. 주지 않으면 null (모름)', alias='leaseMonthlyCount')
    ] = None
    lease_short_term: Annotated[
        int | None,
        Field(description='단기임대. 주지 않으면 null (모름)', alias='leaseShortTerm')
    ] = None


class NaverRedevelopmentAreaItemModel(NaverBaseResponseModel):
    """재개발 구역 목록의 구역 한 곳. 좌표는 오지 않아 마커(redevelopmentArea/markers)로 받는다."""

    info: Annotated[
        NaverRedevelopmentAreaInfoModel,
        Field(description='구역 정보', alias='redevelopmentAreaInfoDto')
    ]
    price: Annotated[
        NaverRedevelopmentAreaPriceModel | None,
        Field(description='호가 범위', alias='articlePriceInfoDto')
    ] = None
    count: Annotated[
        NaverRedevelopmentAreaCountModel | None,
        Field(description='매물 수', alias='articleCountInfoDto')
    ] = None


class NaverRedevelopmentAreaPageModel(NaverBaseResponseModel):
    """재개발 구역 목록 커서 페이지."""

    total_count: Annotated[
        int | None,
        Field(description='전체 구역 수. 주지 않으면 null (모름)', alias='totalCount')
    ] = None
    has_next_page: Annotated[
        bool | None,
        Field(description='다음 페이지 존재 여부. 주지 않으면 null (모름)', alias='hasNextPage')
    ] = None
    seed: Annotated[
        str | None,
        Field(description='정렬 seed. 다음 요청에 그대로 넘긴다')
    ] = None
    last_info: Annotated[
        list[Any] | None,
        Field(description='커서. 다음 요청에 그대로 넘긴다', alias='lastInfo')
    ] = None
    items: Annotated[
        list[NaverRedevelopmentAreaItemModel] | None,
        Field(description='구역. 주지 않으면 null (그 쪽을 받지 못한 것)', alias='list')
    ] = None


class NaverComplexV1ResponseModel(NaverResponseModel[NaverComplexModel]):
    """`GET /front-api/v1/complex` 응답."""


class NaverComplexVillaV1ResponseModel(NaverResponseModel[NaverComplexModel]):
    """`GET /front-api/v1/complex/villa` 응답. 아파트 단지와 같은 모양이고 동 수·건설사가 없다."""


class NaverComplexVillaPyeongListV1ResponseModel(NaverResponseModel[list[NaverPyeongModel]]):
    """`GET /front-api/v1/complex/villa/pyeongList` 응답. 방 수가 없다."""


class NaverComplexPyeongListV1ResponseModel(NaverResponseModel[list[NaverPyeongModel]]):
    """`GET /front-api/v1/complex/pyeongList` 응답."""


class NaverComplexPyeongGroupsV1ResponseModel(NaverResponseModel[list[NaverPyeongGroupModel]]):
    """`GET /front-api/v1/complex/pyeongGroups` 응답."""


class NaverComplexBuildingListV1ResponseModel(NaverResponseModel[list[NaverBuildingModel]]):
    """`GET /front-api/v1/complex/buildingList` 응답."""


class NaverComplexVillaBuildingListV1ResponseModel(NaverResponseModel[list[NaverBuildingModel]]):
    """`GET /front-api/v1/complex/villa/buildingList` 응답."""
