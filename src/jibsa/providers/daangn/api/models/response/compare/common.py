"""응답 모델: 단지 비교 칸(complex_compare). compare 와 다른 기능(common·real_price 의 평형·시세 칸)이 같이 쓴다."""

from pydantic import Field

from jibsa.providers.daangn.api.models.response.common import (
    DaangnBaseResponseModel,
    DaangnCompareRegionModel,
    DaangnGraphQLResponseModel,
    DaangnLiveArticleCountModel,
    LooseFloat,
)

from typing import Annotated


# ---------------------------------------------------------------------------
# POST realty.kr.karrotmarket.com/graphql — 단지 비교 (complexByOriginalId 비교 칸), 같은 동 단지
# ---------------------------------------------------------------------------

class DaangnCompareTradeModel(DaangnBaseResponseModel):
    """호가 매물의 거래 조건 (금액만)."""

    typename: Annotated[
        str | None,
        Field(description='BuyTrade / BorrowTrade / MonthTrade / ShortTrade', alias='__typename')
    ] = None
    price: Annotated[
        int | None,
        Field(description='매매가 (만원)')
    ] = None
    deposit: Annotated[
        int | None,
        Field(description='보증금·전세금 (만원)')
    ] = None
    monthly_pay: Annotated[
        int | None,
        Field(description='월세 (만원)', alias='monthlyPay')
    ] = None


class DaangnCompareArticleModel(DaangnBaseResponseModel):
    """호가 매물 하나 (거래 조건만)."""

    trades: Annotated[
        list[DaangnCompareTradeModel] | None,
        Field(description='거래 조건 (null 이면 모름)')
    ] = None


class DaangnCompareArticleEdgeModel(DaangnBaseResponseModel):
    """호가 매물 edge."""

    node: Annotated[
        DaangnCompareArticleModel | None,
        Field(description='매물')
    ] = None


class DaangnCompareArticleConnectionModel(DaangnBaseResponseModel):
    """호가 매물 연결 (아파트 매물 앞 30건)."""

    edges: Annotated[
        list[DaangnCompareArticleEdgeModel] | None,
        Field(description='매물. null 이면 모름')
    ] = None


class DaangnCompareBuildingModel(DaangnBaseResponseModel):
    """단지 건물."""

    road_address: Annotated[
        str | None,
        Field(description='도로명 주소', alias='roadAddress')
    ] = None
    jibun_address: Annotated[
        str | None,
        Field(description='지번 주소', alias='jibunAddress')
    ] = None


class DaangnCompareBuildingEdgeModel(DaangnBaseResponseModel):
    """건물 edge."""

    node: Annotated[
        DaangnCompareBuildingModel | None,
        Field(description='건물')
    ] = None


class DaangnCompareBuildingConnectionModel(DaangnBaseResponseModel):
    """건물 연결."""

    edges: Annotated[
        list[DaangnCompareBuildingEdgeModel],
        Field(description='건물')
    ] = []


class DaangnKaptCostModel(DaangnBaseResponseModel):
    """월별 ㎡당 관리비 (K-apt)."""

    year_month: Annotated[
        str | None,
        Field(description='연월 (YYYYMM)', alias='yearMonth')
    ] = None
    cost_per_square_meter: Annotated[
        LooseFloat,
        Field(description='㎡당 관리비 (원)', alias='costPerSquareMeter')
    ] = None


class DaangnKaptModel(DaangnBaseResponseModel):
    """공동주택 관리정보 (K-apt). 없는 단지면 null."""

    monthly_management_costs_per_square_meter: Annotated[
        list[DaangnKaptCostModel],
        Field(description='최근 월별 ㎡당 관리비', alias='monthlyManagementCostsPerSquareMeter')
    ] = []


class DaangnCompareSchoolModel(DaangnBaseResponseModel):
    """배정 학교."""

    sch_nm: Annotated[
        str | None,
        Field(description='학교 이름', alias='schNm')
    ] = None
    sch_type: Annotated[
        str | None,
        Field(description='ELEMENTARY ...', alias='schType')
    ] = None


class DaangnAssignedSchoolModel(DaangnBaseResponseModel):
    """배정 학교와 거리."""

    distance: Annotated[
        LooseFloat,
        Field(description='거리 (m)')
    ] = None
    working_time: Annotated[
        LooseFloat,
        Field(description='도보 (분)', alias='workingTime')
    ] = None
    school: Annotated[
        DaangnCompareSchoolModel | None,
        Field(description='학교')
    ] = None


class DaangnCompareSubwayModel(DaangnBaseResponseModel):
    """주변 역 정보 한 줄. 같은 역이 거리(DISTANCE)·도보(WALKING) 두 줄로 온다."""

    station_nm: Annotated[
        str | None,
        Field(description="역 이름 ('역' 없음)", alias='stationNm')
    ] = None
    simple_line_nm: Annotated[
        str | None,
        Field(description='노선 (예: 2호선)', alias='simpleLineNm')
    ] = None
    data_type: Annotated[
        str | None,
        Field(description='DISTANCE(m) / WALKING(분)', alias='dataType')
    ] = None
    data_value: Annotated[
        LooseFloat,
        Field(description='값 (서버는 글자로 준다. 숫자로 읽지 못하면 None)', alias='dataValue')
    ] = None


class DaangnKbPriceModel(DaangnBaseResponseModel):
    """KB 시세 (만원)."""

    sale_std_price: Annotated[
        int | None,
        Field(description='매매 일반가', alias='saleStdPrice')
    ] = None
    sale_upper_limit: Annotated[
        int | None,
        Field(description='매매 상위가', alias='saleUpperLimit')
    ] = None
    sale_lower_limit: Annotated[
        int | None,
        Field(description='매매 하위가', alias='saleLowerLimit')
    ] = None
    lease_std_price: Annotated[
        int | None,
        Field(description='전세 일반가', alias='leaseStdPrice')
    ] = None
    lease_upper_limit: Annotated[
        int | None,
        Field(description='전세 상위가', alias='leaseUpperLimit')
    ] = None
    lease_lower_limit: Annotated[
        int | None,
        Field(description='전세 하위가', alias='leaseLowerLimit')
    ] = None
    monthly_deposit: Annotated[
        int | None,
        Field(description='월세 보증금', alias='monthlyDeposit')
    ] = None
    monthly_upper_limit: Annotated[
        int | None,
        Field(description='월세 상위', alias='monthlyUpperLimit')
    ] = None
    monthly_lower_limit: Annotated[
        int | None,
        Field(description='월세 하위', alias='monthlyLowerLimit')
    ] = None
    survey_base_date: Annotated[
        str | None,
        Field(description='조사 기준일 (YYYYMMDD)', alias='surveyBaseDate')
    ] = None


class DaangnKbPriceEdgeModel(DaangnBaseResponseModel):
    """KB 시세 edge."""

    node: Annotated[
        DaangnKbPriceModel | None,
        Field(description='시세')
    ] = None


class DaangnKbPriceConnectionModel(DaangnBaseResponseModel):
    """KB 시세 연결 (최신 1건)."""

    edges: Annotated[
        list[DaangnKbPriceEdgeModel],
        Field(description='시세')
    ] = []


class DaangnCompareRealsaleModel(DaangnBaseResponseModel):
    """평형 최근 실거래 (만원)."""

    trade_price: Annotated[
        int | None,
        Field(description='매매가', alias='tradePrice')
    ] = None
    deposit: Annotated[
        int | None,
        Field(description='보증금')
    ] = None
    month_rent_fee: Annotated[
        int | None,
        Field(description='월세 (0 이면 전세)', alias='monthRentFee')
    ] = None
    contact_date: Annotated[
        str | None,
        Field(description='계약일 (YYYYMMDD)', alias='contactDate')
    ] = None
    floor: Annotated[
        int | None,
        Field(description='층')
    ] = None


class DaangnCompareRealsaleEdgeModel(DaangnBaseResponseModel):
    """실거래 edge."""

    node: Annotated[
        DaangnCompareRealsaleModel | None,
        Field(description='실거래')
    ] = None


class DaangnCompareRealsaleConnectionModel(DaangnBaseResponseModel):
    """실거래 연결 (매매 1건·전월세 5건, 최근 순)."""

    edges: Annotated[
        list[DaangnCompareRealsaleEdgeModel] | None,
        Field(description='실거래. null 이거나 키가 없으면 실거래 목록을 모르는 것이고(0건이면 []), 빈 목록으로 바꾸지 않는다')
    ] = None


class DaangnComparePyInfoModel(DaangnBaseResponseModel):
    """평형 하나와 시세·실거래."""

    ptp_cd: Annotated[
        int | None,
        Field(description='평형 타입 코드 (실거래·시세의 ptpCds 로 보낸다)', alias='ptpCd')
    ] = None
    ptp: Annotated[
        str | None,
        Field(description="평형 타입 이름 (예: 'A')")
    ] = None
    exclusive_area: Annotated[
        LooseFloat,
        Field(description='전용면적 (㎡)', alias='exclusiveArea')
    ] = None
    supply_area: Annotated[
        LooseFloat,
        Field(description='공급면적 (㎡)', alias='supplyArea')
    ] = None
    ptp_tot_hseh_cnt: Annotated[
        int | None,
        Field(description='세대수', alias='ptpTotHsehCnt')
    ] = None
    kb_prices: Annotated[
        DaangnKbPriceConnectionModel | None,
        Field(description='KB 시세', alias='kbPrices')
    ] = None
    sale_realsale: Annotated[
        DaangnCompareRealsaleConnectionModel | None,
        Field(description='최근 매매 실거래', alias='saleRealsale')
    ] = None
    borrow_realsale: Annotated[
        DaangnCompareRealsaleConnectionModel | None,
        Field(description='최근 전월세 실거래', alias='borrowRealsale')
    ] = None


class DaangnCompareAreaGroupModel(DaangnBaseResponseModel):
    """평형 묶음. 전용면적 묶음(예: 59㎡)이나 공급 평 묶음(예: 24평)이다."""

    label: Annotated[
        int | None,
        Field(description='묶음 이름 (전용면적 묶음은 ㎡ 정수, 공급 평 묶음은 평 정수)')
    ] = None
    is_representative: Annotated[
        bool | None,
        Field(description='대표 평형', alias='isRepresentative')
    ] = None
    total_cnt: Annotated[
        int | None,
        Field(description='세대수', alias='totalCnt')
    ] = None
    py_infos: Annotated[
        list[DaangnComparePyInfoModel] | None,
        Field(description='평형. null 이면 모름', alias='pyInfos')
    ] = None


class DaangnCompareDanjiModel(DaangnBaseResponseModel):
    """단지 공공 정보 (proptier)."""

    build_date: Annotated[
        str | None,
        Field(description='사용승인일 (YYYY-MM-DD)', alias='buildDate')
    ] = None
    tot_dong_cnt: Annotated[
        int | None,
        Field(description='동 수', alias='totDongCnt')
    ] = None
    total_tot_hseh_cnt: Annotated[
        int | None,
        Field(description='세대수', alias='totalTotHsehCnt')
    ] = None
    hseh_parking_cnt: Annotated[
        LooseFloat,
        Field(description='세대당 주차 대수', alias='hsehParkingCnt')
    ] = None
    min_floor: Annotated[
        int | None,
        Field(description='최저 층', alias='minFloor')
    ] = None
    max_floor: Annotated[
        int | None,
        Field(description='최고 층', alias='maxFloor')
    ] = None
    assigned_schools: Annotated[
        list[DaangnAssignedSchoolModel] | None,
        Field(description='배정 학교. null 이면 모름', alias='assignedSchools')
    ] = None
    subway_info: Annotated[
        list[DaangnCompareSubwayModel] | None,
        Field(description='주변 역. null 이면 모름', alias='subwayInfo')
    ] = None
    exclusive_area_groups: Annotated[
        list[DaangnCompareAreaGroupModel] | None,
        Field(description='전용면적 묶음별 평형. null 이면 모름', alias='exclusiveAreaGroups')
    ] = None
    supply_pyeong_area_groups: Annotated[
        list[DaangnCompareAreaGroupModel] | None,
        Field(description='공급 평 묶음별 평형 (아파트형 단지). null 이면 모름', alias='supplyPyeongAreaGroups')
    ] = None


class DaangnCompareComplexModel(DaangnBaseResponseModel):
    """비교 칸의 단지. 후기 요약 글(`livedReviewSummary`)은 읽지 않는다."""

    id: Annotated[
        str | None,
        Field(description='Relay 노드 ID (시세 그래프 쿼리의 node(id:) 에 넣는다)')
    ] = None
    original_id: Annotated[
        str,
        Field(description='단지 ID', alias='originalId')
    ]
    name: Annotated[
        str | None,
        Field(description='단지 이름')
    ] = None
    type: Annotated[
        str | None,
        Field(description='APARTMENT / OFFICETEL / MIXED_USE ...')
    ] = None
    live_article_count: Annotated[
        DaangnLiveArticleCountModel | None,
        Field(description='현재 매물 수', alias='liveArticleCount')
    ] = None
    asking_articles: Annotated[
        DaangnCompareArticleConnectionModel | None,
        Field(description='호가 매물 (아파트 매물 앞 30건)', alias='askingArticles')
    ] = None
    lived_review_count: Annotated[
        int | None,
        Field(description='거주 후기 수', alias='livedReviewCount')
    ] = None
    buildings: Annotated[
        DaangnCompareBuildingConnectionModel | None,
        Field(description='건물')
    ] = None
    region: Annotated[
        DaangnCompareRegionModel | None,
        Field(description='지역')
    ] = None
    kapt: Annotated[
        DaangnKaptModel | None,
        Field(description='K-apt 관리비')
    ] = None
    proptier_danji: Annotated[
        DaangnCompareDanjiModel | None,
        Field(description='단지 공공 정보', alias='proptierDanji')
    ] = None


class DaangnCompareOutputModel(DaangnBaseResponseModel):
    """`complexByOriginalId` 결과."""

    complex: Annotated[
        DaangnCompareComplexModel | None,
        Field(description='단지. 없으면 null')
    ] = None


class DaangnComplexCompareDataModel(DaangnBaseResponseModel):
    """GraphQL `data`."""

    complex_by_original_id: Annotated[
        DaangnCompareOutputModel | None,
        Field(description='단지', alias='complexByOriginalId')
    ] = None


class DaangnComplexCompareResponseModel(DaangnGraphQLResponseModel):
    """GraphQL `complexByOriginalId` 비교 칸 응답 (웹의 `ComplexCompareColumnQuery`)."""

    data: Annotated[
        DaangnComplexCompareDataModel | None,
        Field(description='결과')
    ] = None
