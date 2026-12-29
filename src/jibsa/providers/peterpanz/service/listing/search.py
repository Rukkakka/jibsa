"""매물 검색 (search listings room·villa·officetel·store·apt)."""
from jibsa.core.dates import (
    holding_unread_dates,
    keep_unread_dates,
    read_date,
)
from jibsa.core.errors import JibsaError
from jibsa.core.geo import (
    DEFAULT_RADIUS_KM,
    box_around,
    haversine_km,
    within_radius,
)
from jibsa.core.notes import (
    limit_notes,
    lookup_failure_note,
    note,
    null_items_note,
)
from jibsa.core.numbers import (
    m2_to_pyeong,
    won_to_manwon,
)
from jibsa.providers.peterpanz.api.client import PeterpanzClient
from jibsa.providers.peterpanz.api.models.request.listing import (
    PeterpanzAptHousesV5RequestParameterModel,
    PeterpanzHousesAreaAptAgencyRequestParameterModel,
    PeterpanzHousesAreaRequestParameterModel,
)
from jibsa.providers.peterpanz.api.models.response.common import (
    PeterpanzCoordinateModel,
)
from jibsa.providers.peterpanz.api.models.response.listing import (
    PeterpanzHouseAddressModel,
    PeterpanzHouseAttributeModel,
    PeterpanzHouseFloorModel,
    PeterpanzHouseInfoModel,
    PeterpanzHouseModel,
    PeterpanzHousePriceModel,
    PeterpanzHousesResponseModel,
    PeterpanzHouseTypeModel,
)
from jibsa.providers.peterpanz.service.common.constants import (
    AD_SECTION,
    COMPLEX_SECTIONS,
    DEFAULT_SORT,
    MAX_LIST_LIMIT,
    OPTIONAL_LOOKUP_ERRORS,
    PAGE_SIZE,
    SECTION_NAMES,
    SKIPPED_SECTIONS,
    SORT_ORDERS,
    SOURCE,
    STATION_RADIUS_KM,
    ListingKind,
)
from jibsa.providers.peterpanz.service.common.filters import build_filter
from jibsa.providers.peterpanz.service.common.listing import (
    address_of,
    building_floor_of,
    deal_type_of_user,
    floor_label,
    listing_url,
    positive_float,
    price_fields,
    text_or_none,
    trade_type_of,
)
from jibsa.providers.peterpanz.service.common.models import (
    PeterpanzListing,
    PeterpanzListingConditions,
)
from jibsa.providers.peterpanz.service.listing.constants import (
    AD_FILLS_PAGE_NOTE,
    COMPLEX_ORDER_TEXT,
    COMPLEX_SHUFFLED_ORDER_NOTE,
    COMPLEX_SORT,
    COUNT_TOO_SMALL_NOTE,
    EMPTY_COMPLEX_NOTE,
    FIRST_PAGE_MISSING_NOTE,
    MIDDLE_PAGE_MISSING_NOTE,
    NO_ORDER_ID_FIRST_PAGE_NOTE,
    NO_ORDER_ID_NOTE,
    NO_ORDER_ID_SORT_HINT,
    ORDER_TEXTS,
    PAGE_BUDGET,
    REPEATED_NOTE,
    RESUME_PAGE_MISSING_NOTE,
    SHORT_END_NOTE,
    SHUFFLED_ORDER_NOTE,
    SHUFFLED_RESUME_SUFFIX,
    UNNUMBERED_NOTE,
    UNREAD_SECTIONS_NOTE,
    UNREAD_SECTIONS_NOTE_COMPLEX,
)
from jibsa.providers.peterpanz.service.listing.models.search import (
    PeterpanzListPosition,
    PeterpanzSearchResult,
)
from jibsa.providers.peterpanz.service.location.models import PeterpanzPlace

from typing import NamedTuple


class _Line(NamedTuple):
    """한 쪽 응답을 읽는 차례의 줄 하나 (`PeterpanzListPosition` 의 '줄')."""

    # None 이면 응답이 빈 항목(null)으로 줘서 뺀 자리다. 그 자리도 서버가 쪽을 채운 칸이라 줄로 센다
    house: PeterpanzHouseModel | None
    # 웹 목록 묶음 이름표. 모르는 묶음이면 None
    section: str | None
    # 낼 묶음의 줄인지. 읽지 않는 묶음의 줄은 쪽을 채운 칸이라 지나가기만 한다
    readable: bool


def _listing(
    house: PeterpanzHouseModel, hidx: int, section: str | None, center: tuple[float, float] | None, has_center: bool,
) -> PeterpanzListing | None:
    """목록 매물 한 건을 `PeterpanzListing` 으로. 거래 유형을 알 수 없으면 None.

    중첩 모델이 없으면 그 아래 칸은 모두 모름(None)으로 본다. 층 `target` 은 모델에 없어 읽을 길이 없다
    (집주인이 층을 숨긴 매물은 웹처럼 저층·중층·고층으로만 낸다).
    """
    house_type = house.type or PeterpanzHouseTypeModel()
    trade_type = trade_type_of(house_type.contract_type)
    if trade_type is None:
        return None
    price = house.price or PeterpanzHousePriceModel()
    info = house.info or PeterpanzHouseInfoModel()
    floor = house.floor or PeterpanzHouseFloorModel()
    address = (house.location.address if house.location else None) or PeterpanzHouseAddressModel()
    coordinate = (house.location.coordinate if house.location else None) or PeterpanzCoordinateModel()
    attribute = house.attribute or PeterpanzHouseAttributeModel()
    area_m2 = positive_float(info.real_size)
    distance_km = None
    if has_center and center is not None and coordinate.latitude is not None and coordinate.longitude is not None:
        distance_km = round(haversine_km(center[0], center[1], coordinate.latitude, coordinate.longitude), 2)
    building_type = text_or_none(house_type.building_type)
    apartment = None if building_type is None else building_type == '아파트'
    return PeterpanzListing(
        source=SOURCE,
        id=str(hidx),
        url=listing_url(hidx),
        trade_type=trade_type,
        property_type=text_or_none(house_type.building_type_text) or text_or_none(house_type.building_type),
        room_type=text_or_none(info.room_type),
        title=text_or_none(info.subject),
        **price_fields(trade_type, price.deposit, price.monthly_fee),
        manage_cost_manwon=won_to_manwon(price.maintenance_cost),
        area_m2=area_m2,
        area_pyeong=m2_to_pyeong(area_m2),
        supply_area_m2=positive_float(info.supplied_size),
        floor=floor_label(floor.floor_type, floor.floor_text),
        building_floor=building_floor_of(floor.total),
        address=address_of(address.sido, address.sigungu, address.dong),
        lat=coordinate.latitude,
        lng=coordinate.longitude,
        has_center=has_center,
        distance_km=distance_km,
        # 노출 시작 시각이다. created_at 은 2년 전 첫 등록일 수 있어 쓰지 않는다 (2026-12-23 실측)
        registered_date=read_date(info.live_start_date, '등록일'),
        section=section,
        deal_type=deal_type_of_user(attribute.user_type),
        apartment=apartment,
        complex_name=text_or_none(address.apt_name) if apartment else None,
    )


def search_listings(
    client: PeterpanzClient,
    kind: ListingKind,
    place: PeterpanzPlace | None,
    *,
    conditions: PeterpanzListingConditions | None = None,
    sort: str = DEFAULT_SORT,
    limit: int,
    radius_km: float | None = None,
    complex_id: int | None = None,
    resume: PeterpanzListPosition | None = None,
) -> PeterpanzSearchResult:
    """한 유형의 매물을 피터팬 목록 순서대로 받는다. 조건은 모두 피터팬 서버가 거른다.

    찾는 방식은 위치로 정한다 (위에서부터 처음 맞는 것):
    - `complex_id` 가 있으면 단지 매물 (`/v5/apt/{id}/houses`). 웹 단지 화면이 그리는 묶음만 내고 조건·정렬은 없다.
    - `radius_km` 가 없고 원룸·빌라·오피스텔·상가의 역·동, 또는 아파트의 동이면 번호로 (`sidx`·`dong_idx`). 범위는 보내지 않는다.
      번호를 주면 서버가 위도·경도 범위를 완전히 무시한다 (2026-12-23 실측).
    - 그 밖(대학·좌표, `radius_km`, 아파트의 역)은 반경을 덮는 사각형으로 받아 반경 밖을 뺀다. 아파트 지도 목록은 `sidx` 를
      무시해 (2026-12-23 실측) 아파트의 역은 피터팬 역 범위와 같은 반경(`STATION_RADIUS_KM`)을 쓴다.

    요청은 쪽마다 1회이고 한 번 부를 때 `PAGE_BUDGET` 쪽까지 받는다 (위치 해석 `resolve_place` 의 요청은 따로다). 쪽 크기는 50이다.
    아파트 지도 목록은 첫 쪽에 광고 칸(`agencyApt`) A건이 일반 매물 50−A건과 함께 오고, 2쪽부터 쪽 크기를 50−A 로 보내야 일반 목록이
    끊김 없이 이어진다 (2026-12-23 실측: A=14 일 때 36+36+36 건이 전체 목록 앞 108건과 같았다). 쪽 크기 50 으로 넘기는 웹 스크롤은 일반
    매물 51−A~50번째를 빠뜨린다. 광고 매물은 모두 일반 목록에도 있어(14/14) 광고 칸은 읽지 않는다.

    서버는 목록을 쪽 크기로 자르므로 덜 온 쪽도 자리는 쪽 크기만큼 지난 것으로 세고, 그 자리 수가 서버 totalCount 에 닿아야 끝이다
    (totalCount 를 모르면 덜 온 쪽이 끝이다). 첫 요청이 매물 줄 없이 왔는데 받을 것이 남았으면 (수를 모르는데 있어야 할 houses 가 없을 때도)
    [실패] 다. 2번째 요청부터는 받을 것이 남았는데 매물 줄이 없거나 요청이 실패하면(`OPTIONAL_LOOKUP_ERRORS`) 받은 데까지 내고 [실패] 로
    알리며 `next_position` 은 그 쪽을 처음부터 가리킨다. 첫 요청의 예외는 그대로 올린다.

    Args:
        place: 찾은 위치 (`resolve_place`·`point_place`). 단지 매물이면 None.
        sort: 정렬 이름 ('최신순'·'기본순'). 단지 매물은 정렬을 고를 수 없어 쓰지 않는다.
        limit: 낼 매물 수. 반경 밖·거래 유형 모름으로 뺀 매물과 다시 온 같은 매물은 세지 않고 다음 줄로 채운다.
        radius_km: 반경 검색이면 반경 (km).
        complex_id: 단지 번호 (아파트 단지 매물).
        resume: 이어 받기(`--next`)면 앞 결과의 `next_position`. 그 쪽의 남은 줄부터 받는다.

    Raises:
        JibsaError: 반경 사각형이 필요한데 위치 좌표를 피터팬이 주지 않았을 때 (REGION_NOT_FOUND, 요청 전).
    """
    conditions = conditions or PeterpanzListingConditions()
    resumed = resume is not None
    resume = resume or PeterpanzListPosition()
    notes: list[str] = []
    sidx: int | None = None
    dong_idx: int | None = None
    box: tuple[float, float, float, float] | None = None
    center: tuple[float, float] | None = None
    box_radius: float | None = None
    if complex_id is not None:
        scope, sort_name, order_text = f'단지 {complex_id}', COMPLEX_SORT, COMPLEX_ORDER_TEXT
        narrow, approximate, has_center = None, False, False
    else:
        assert place is not None  # 단지 매물이 아니면 CLI 가 늘 위치를 준다
        sort_name, order_text = sort, ORDER_TEXTS[sort]
        # 동과 아파트가 아닌 유형의 역은 번호로 찾을 수 있다. 대학·좌표와 아파트의 역은 늘 사각형이 필요하다
        by_number = place.kind == 'dong' or (place.kind == 'station' and kind != 'apt')
        if radius_km is None and by_number:
            approximate = False
            if place.kind == 'station':
                sidx = place.place_id
                has_center = True
                center = (place.lat, place.lng) if place.lat is not None and place.lng is not None else None
                scope, narrow = f'{place.name} 피터팬 역 범위', '조건·반경'
                notes.append(note(
                    '범위',
                    f'{place.name}에서 피터팬이 정한 역 범위(약 {STATION_RADIUS_KM * 1000:g}m) 안을 찾았습니다 '
                    '(피터팬 모바일 웹에서 역을 누른 결과와 같습니다. 반경을 정하려면 --radius)',
                ))
            else:
                dong_idx = place.place_id
                has_center = False
                scope, narrow = place.name, '조건'
                notes.append(note('범위', f'{place.name} 안을 찾았습니다 (반경을 정하려면 --radius)'))
        else:
            # 사각형이 필요한데 위치 좌표가 없으면 거리를 잴 수 없다
            if place.lat is None or place.lng is None:
                raise JibsaError(
                    code='REGION_NOT_FOUND',
                    message=f"피터팬이 '{place.name}' 의 좌표를 주지 않아 반경으로 찾을 수 없습니다",
                    hint='--radius 없이 찾거나 --lat/--lng 를 주세요' if by_number else '이름 대신 --lat/--lng 를 주세요',
                )
            if radius_km is not None:
                box_radius = radius_km
            elif kind == 'apt' and place.kind == 'station':
                box_radius = STATION_RADIUS_KM
                notes.append(note(
                    '범위',
                    f'피터팬 아파트 지도는 역 번호로 거르지 않아 {place.name}에서 반경 {STATION_RADIUS_KM:g}km(피터팬 역 범위) 안을 '
                    '찾았습니다 (반경을 정하려면 --radius)',
                ))
            else:
                box_radius = DEFAULT_RADIUS_KM
            box = box_around(place.lat, place.lng, box_radius)
            center = (place.lat, place.lng)
            # 사각형 안 수라 반경 안 수보다 크다
            approximate, has_center = True, True
            scope, narrow = f'{place.name} 반경 {box_radius:g}km', '조건·반경'
    apt_map = kind == 'apt' and complex_id is None
    order_by = SORT_ORDERS[sort]
    # 단지 매물은 정렬을 고를 수 없고 서버가 섞는다 (order_by=latest 를 보내도 같다, 2026-12-23 실측). 섞는 목록은 1쪽 응답의 순서 번호를
    # 2쪽부터 보내야 쪽끼리 겹치지 않는다 (번호 없이 2쪽을 받으면 1쪽과 22/50건이 겹친다, 2026-12-23 실측)
    shuffled = complex_id is not None or order_by == 'random'
    filter_text = '' if complex_id is not None else build_filter(kind, conditions, box)

    def fetch(page_number: int, size: int, order_id: int | str | None) -> PeterpanzHousesResponseModel:
        if complex_id is not None:
            return client.run_request_apt_houses_v5(PeterpanzAptHousesV5RequestParameterModel(
                apt_id=complex_id, page=page_number, per_page=size, order_id=0 if order_id is None else order_id,
            ))
        if apt_map:
            return client.run_request_houses_area_apt_agency(PeterpanzHousesAreaAptAgencyRequestParameterModel(
                filter=filter_text, page_size=size, page_index=page_number, order_by=order_by, order_id=order_id,
                sidx=sidx, dong_idx=dong_idx,
            ))
        return client.run_request_houses_area(PeterpanzHousesAreaRequestParameterModel(
            filter=filter_text, page_size=size, page_index=page_number, order_by=order_by, order_id=order_id,
            sidx=sidx, dong_idx=dong_idx,
        ))

    page_number, page_size, order_id = resume.page, resume.page_size, resume.order_id
    # 지금 쪽 앞까지 지나간 줄 수
    rows_before = resume.rows - resume.skip
    # 지금 쪽 앞까지, 지나간 쪽들이 쪽 크기보다 덜 준 줄 수의 합. 줄 수에 더하면 서버 목록의 자리 수가 된다
    short_rows = resume.short_rows
    total: int | None = None
    ads: int | None = None
    failed = missing_page = budget_spent = False
    has_more: bool | None = False
    # 2번째 요청부터 받은 쪽이 실패한 예외 (예외 없이 목록만 빠졌으면 None)
    page_error: Exception | None = None
    # 이어 받을 (쪽, 건너뛸 줄, 지나간 줄 수, 모자란 줄 수)
    next_at: tuple[int, int, int, int] | None = None
    # 낸 매물과 그 매물을 바꾸며 모은 못 읽은 날짜. 반경 밖 빼기와 limit 자르기가 끝난 뒤 낸 매물의 것만 센다
    collected: list[tuple[PeterpanzListing, list[tuple[str, str]]]] = []
    passed = outside = unlocated = unknown_trade = duplicated = dropped = unread = unnumbered = 0
    # 끝까지 넘겼는데 지나간 줄이 서버 total 보다 적을 때의 줄 수
    short_end: int | None = None
    # 한 응답 안에서 서버 total 이 받은 줄 수와 어긋나 버렸을 때의 (서버 수, 그때까지의 줄 수)
    too_small: tuple[int, int] | None = None
    # 마지막으로 읽은 쪽 끝까지의 줄 수 (광고가 첫 쪽을 채워 못 받은 앞자리 포함)
    rows_end = rows_before
    # 이 호출이 지나간 매물 번호. 같은 번호가 다시 왔으면(`repeated`) 줄 수가 매물 수가 아니다
    seen: set[int] = set()
    repeated = False
    # 이 호출이 낼 묶음의 줄로 읽은 매물 번호 (낸 것과 뺀 것 모두). 받는 사이 새 매물이 올라와 목록이 밀리면 다시 오므로 한 번만 읽는다.
    # `seen` 은 읽지 않는 묶음까지 세어 줄 수가 매물 수인지를 정하는 것이라, 그것으로 빼면 읽지 않는 묶음에 먼저 온 매물이 사라진다.
    # --next 로 나눠 부른 호출 사이의 겹침은 지우지 않는다: 낸 번호를 모두 이어 받기 표에 싣지 않는다
    read_ids: set[int] = set()
    for fetched in range(PAGE_BUDGET):
        size = PAGE_SIZE if page_number == 1 else page_size
        try:
            response = fetch(page_number, size, order_id)
        except OPTIONAL_LOOKUP_ERRORS as exc:
            if fetched == 0:
                raise
            # 앞 쪽에서 받은 매물은 내고, 이 쪽을 처음부터 다시 받게 한다
            missing_page, page_error = True, exc
            has_more, next_at = True, (page_number, 0, rows_before, short_rows)
            break
        houses = response.houses
        lines: list[_Line] = []
        page_ads = 0
        for name, section in (houses or {}).items():
            if section is None:
                continue
            gap = section.null_items('image', 'no_image')
            if name == AD_SECTION:
                # 일반 목록의 복사본이고 totalCount 도 세지 않는 묶음이라 줄로 세지 않는다
                ad_count = len(section.image) + len(section.no_image)
                page_ads += ad_count + gap
                if apt_map:
                    # 광고 묶음의 빈 항목은 광고 수에 들고, 광고 안내처럼 처음 받는 1쪽에서만 센다 (이어 받기가 다시 세지 않는다)
                    if not resumed and page_number == 1:
                        dropped += gap
                elif not (fetched == 0 and resume.skip > 0):
                    # 광고 안내는 아파트 지도에만 있어 그 밖의 목록은 읽지 않는 묶음으로 알린다. 중간부터 이어 받아 다시 받는 쪽은 앞 호출이 알렸다
                    unread += ad_count
                    dropped += gap
                continue
            readable = name in COMPLEX_SECTIONS if complex_id is not None else name not in SKIPPED_SECTIONS
            # 모르는 이름의 묶음도 읽는다. 서버가 이어 붙여 totalCount 에 든 매물이라 빼면 수가 어긋난다
            lines += [_Line(house, SECTION_NAMES.get(name), readable) for house in (*section.image, *section.no_image)]
            lines += [_Line(None, None, False)] * gap
        if page_number == 1:
            if apt_map:
                ads = page_ads
                page_size = PAGE_SIZE - ads if ads < PAGE_SIZE else PAGE_SIZE
            if shuffled and order_id is None:
                # 빈 글자·0 은 번호를 받지 못한 것이다 (단지 매물 요청의 orderId=0 은 '아직 번호 없음' 이다)
                # 리뷰 오탐 (2026-12-28): 글자 '0' 은 오지 않는다. orderId 는 JSON 정수다 (/houses/area·/houses/area/apt/agency·
                # /v5/apt/{id}/houses 실측). 정수 0 은 `or None` 이 거른다
                order_id = response.order_id or None
        expected = max(PAGE_SIZE - page_ads, 0) if apt_map and page_number == 1 else size
        # 받을 것이 있는 쪽인데 줄이 하나도 없다 (houses 키가 없거나 묶음이 비었다). 빈 항목(null)도 줄이고, 광고가 아파트 1쪽을 다 채워
        # 받을 일반 매물이 없으면(expected 0) 빈 쪽이 아니다
        empty = not lines and expected > 0
        # total 은 쪽마다 그 응답의 totalCount 로 바꾼다. 받는 사이 매물이 올라오고 내려가 늘고 준다 (2026-12-24 실측: 같은 아파트 검색이 몇 분
        # 사이 147 → 146). null 이면 앞 값을 쓴다. 앞에서 0보다 큰 수를 받았는데 빈 쪽이 0 이면 못 받은 쪽이라 바꾸지 않는다
        # 리뷰 오탐 (2026-12-24): totalCount 가 null 이어도 끝 판정은 (total 을 모르면) 짧은 쪽·끝을 지난 쪽으로 해서 has_more 는 total 없이
        # 정해진다. total 은 끝까지 받았고 셀 수 있으면 지나간 줄 수, 아니면 null 이다 (루프 뒤 `uncounted`). 업데이트 [참고] 를 함께 내야
        # 하는 것은 has_more 가 null 일 때다 (review-checklist correctness-3)
        count = response.total_count
        if count is not None and not (empty and count == 0 and total):
            total = count
        # 이 쪽이 매물도 수도 주지 않았고 이 호출이 아직 수를 모르면, 끝인지 못 받은 것인지를 앞 호출의 수로 가른다. 매물이 있는 쪽에는 옛 수를
        # 쓰지 않는다 (이어 받기는 하루 뒤에도 해 그 사이 늘고 주는 것이 정상인데, 옛 수로 견주면 거짓 [참고] 가 나가거나 남은 매물을 두고 끝낸다).
        # totalCount 0 에도 쓰지 않는다 (이어 받는 사이 모두 내려간 것이다). 자리 수가 이미 그만큼이면 옛 수로는 가를 수 없어 모름으로 둔다
        if empty and count is None and total is None and too_small is None and rows_before + short_rows < (resume.total or 0):
            total = resume.total
        # 끝을 지난 쪽은 houses 키가 없고, 그 쪽도 totalCount 는 실제 총수를 준다 (2026-12-24 실측: 세 엔드포인트 모두). 그 수만큼 자리가
        # 지나가지 않았는데 빈 쪽이면 못 받은 쪽이다. 지금 쪽의 모자람은 여기서 세지 않는다 (세면 빈 쪽이 늘 끝이 된다). 앞 호출의 수까지
        # 써도 total 을 모르면 끝으로 본다.
        # 매물이 있던 쪽(첫 쪽, 앞 호출이 중간까지 내고 이어 받는 쪽)에 houses 가 없으면 total 을 모를 때도 못 받은 것이다. total 만큼 자리가
        # 이미 지나갔으면 (첫 쪽은 0건) 매물이 없거나 내려간 것이라 끝이다
        had_houses = (not resumed and page_number == 1) or (fetched == 0 and resume.skip > 0)
        if empty:
            unreceived = total is not None and rows_before + short_rows < total
            if fetched == 0 and ((houses is None and had_houses and total is None) or unreceived):
                failed, has_more = True, None
                break
            if fetched > 0 and unreceived:
                # 앞 쪽에서 받은 매물은 내고, 이 쪽을 처음부터 다시 받게 한다
                missing_page = True
                has_more, next_at = True, (page_number, 0, rows_before, short_rows)
                break
        # 서버 total 이 이 쪽까지 온 줄보다 작으면 total 과 끝 판정에 쓰지 않는다. 줄이 있는 쪽은 한 응답 안에서 수가 어긋난 것이라
        # [참고] 로 알리고, 줄이 없는 쪽(끝을 지난 쪽)의 수는 0 이어도 받는 사이 매물이 내려간 것이라 알리지 않는다
        rows_here = rows_before + len(lines)
        if total is not None and rows_here > total:
            if lines:
                too_small = (total, rows_here)
            total = None
        index = start = resume.skip if fetched == 0 else 0
        while index < len(lines) and len(collected) < limit:
            line = lines[index]
            index += 1
            if line.house is None:
                dropped += 1
                continue
            if line.house.hidx is None:
                unnumbered += 1
                continue
            if not line.readable:
                unread += 1
                continue
            if line.house.hidx in read_ids:
                duplicated += 1
                continue
            read_ids.add(line.house.hidx)
            with holding_unread_dates() as held:
                listing = _listing(line.house, line.house.hidx, line.section, center, has_center)
            if listing is None:
                unknown_trade += 1
                continue
            if box_radius is not None:
                if listing.distance_km is None:
                    unlocated += 1
                    continue
                if not within_radius(listing.distance_km, box_radius):
                    outside += 1
                    continue
            collected.append((listing, held))
        if index < len(lines) and not any(
            line.house is not None and line.house.hidx is not None and line.readable and line.house.hidx not in read_ids
            for line in lines[index:]
        ):
            # limit 에 닿았지만 남은 줄이 모두 빈 항목·번호 없는 매물·읽지 않는 묶음·이 호출이 이미 읽은 매물이라 이 쪽은 다 지난 것이다
            # (반경 밖·거래 모름은 읽어 봐야 알아 미리 보지 않는다)
            for line in lines[index:]:
                if line.house is None:
                    dropped += 1
                elif line.house.hidx is None:
                    unnumbered += 1
                elif not line.readable:
                    unread += 1
                else:
                    duplicated += 1
            index = len(lines)
        passed += index - start
        for line in lines[start:index]:
            if line.house is not None and line.house.hidx is not None:
                repeated = repeated or line.house.hidx in seen
                seen.add(line.house.hidx)
        # 광고가 첫 쪽을 다 채우면 2쪽을 쪽 크기 50 으로 받아 일반 목록 51번째부터 온다. 1쪽에서 못 받은 앞자리도 줄 수에 넣어야 다음 쪽의
        # 끝 판정과 next 의 rows 가 서버 목록의 자리와 맞는다
        front_missing = 0
        if apt_map and page_number == 1 and page_ads >= PAGE_SIZE:
            front_missing = max((PAGE_SIZE if total is None else min(PAGE_SIZE, total)) - len(lines), 0)
        rows_end = rows_before + len(lines) + front_missing
        # 마지막 쪽: total 을 알면 자리 수(줄 수 + 모자란 줄)가 total 에 닿은 쪽이다 (마지막 쪽이 꼭 50건일 때 빈 쪽을 더 묻지 않고, 중간에
        # 덜 온 쪽을 끝으로 보지 않는다). 모르면 기대 수보다 짧은 쪽이다 (끝을 지난 쪽도 여기에 든다)
        short_through = short_rows + max(expected - len(lines), 0)
        last = len(lines) < expected if total is None else rows_end + short_through >= total
        if index < len(lines):
            has_more, next_at = True, (page_number, index, rows_before + index, short_rows)
            break
        if last:
            has_more = False
            if total is not None and rows_end < total:
                short_end = rows_end
            break
        if len(collected) >= limit or fetched + 1 >= PAGE_BUDGET or (shuffled and order_id is None):
            # 섞는 목록은 순서 번호 없이 2쪽부터 받으면 1쪽과 겹치므로 번호를 못 받았으면 여기서 멈춘다 (아래 `no_order_id`)
            budget_spent = len(collected) < limit and fetched + 1 >= PAGE_BUDGET
            has_more, next_at = True, (page_number + 1, 0, rows_end, short_through)
            break
        page_number += 1
        rows_before, short_rows = rows_end, short_through
    # 섞는 목록은 순서 번호 없이 이어 받으면 앞 쪽과 겹친다 (이 쪽을 다시 받는 같은 쪽 이어 받기도 같다)
    no_order_id = bool(has_more) and next_at is not None and shuffled and order_id is None
    # 순서 번호 없이는 2쪽을 받지 않아, 남은 줄은 1쪽 안(next_at 의 쪽이 1)에 있거나 1쪽을 다 지난 뒤(2)다
    first_page_left = no_order_id and next_at is not None and next_at[0] == 1
    if no_order_id:
        next_at = None
    # 지나간 줄 수가 매물 수가 아니게 하는 것이 앞 호출이나 이 호출에 있었는지
    uncounted = resume.uncounted or bool(dropped or unnumbered or repeated) or (ads is not None and ads >= PAGE_SIZE)
    # 서버가 total 을 주지 않았거나 쓰지 못할 수를 줬어도 끝까지 받았으면 지나간 줄 수가 전체 수다. 이어 받을 쪽이 통째로 없어졌으면
    # rows_end 가 앞 호출까지 지나간 줄 수보다 작다
    if total is None and has_more is False and not failed and not uncounted:
        total = max(rows_end, resume.rows)
    next_position = None if next_at is None else PeterpanzListPosition(
        page=next_at[0], skip=next_at[1], page_size=page_size, order_id=order_id, rows=next_at[2],
        returned=resume.returned + len(collected), uncounted=uncounted, short_rows=next_at[3],
        # 이 호출이 수를 한 번도 받지 못했으면 앞 호출의 수를 이어 싣는다. 받은 수가 어긋나 버렸으면 싣지 않는다
        total=total if total is not None or too_small is not None else resume.total,
    )
    for _, held in collected:
        keep_unread_dates(held)
    listings = [listing for listing, _ in collected]

    if shuffled and not resumed and not failed:
        shuffled_text = COMPLEX_SHUFFLED_ORDER_NOTE if complex_id is not None else SHUFFLED_ORDER_NOTE
        notes.append(note('참고', shuffled_text if next_position is None else shuffled_text + SHUFFLED_RESUME_SUFFIX))
    if outside:
        notes.append(note('제외', f'반경을 덮는 사각형에서 받은 매물 중 반경 {box_radius:g}km 밖 {outside}건을 뺐습니다'))
    if unlocated:
        notes.append(note('제외', f'좌표가 없어 반경 안인지 모르는 매물 {unlocated}건을 뺐습니다'))
    if unknown_trade:
        notes.append(note('제외', f'거래 유형을 알 수 없는 매물 {unknown_trade}건을 뺐습니다'))
    if duplicated:
        notes.append(note('제외', REPEATED_NOTE.format(count=duplicated)))
    if unread:
        notes.append(note('제외', (UNREAD_SECTIONS_NOTE if complex_id is None else UNREAD_SECTIONS_NOTE_COMPLEX).format(count=unread)))
    if ads and not resumed and not failed:
        # 광고가 첫 쪽을 다 채우면 같은 매물이 든 일반 목록 앞부분을 받지 못해 한 번도 들어가지 않을 수 있다
        ads_text = (
            '같은 매물이 일반 목록에도 있어 한 번만 넣었습니다' if ads < PAGE_SIZE
            else '넣지 않았습니다 (그중 일반 목록에서도 받은 매물만 결과에 있습니다)'
        )
        notes.append(note('제외', f'피터팬 광고 칸(전문 중개사무소 매물) {ads}건은 {ads_text}'))
    if dropped and not failed:
        notes.append(null_items_note('피터팬 매물', dropped))
    if unnumbered:
        notes.append(note('제외', UNNUMBERED_NOTE.format(count=unnumbered)))
    # 리뷰 오탐 (2026-12-23): ads 는 1쪽을 받을 때만 정한다 (위 `page_number == 1`). 이어 받기가 1쪽 중간부터 다시 받아 이 안내가
    # 또 붙어도, 광고가 첫 쪽을 채워 일반 매물 앞부분을 못 받았다는 것은 이 검색 전체의 사실이라 틀리지 않는다
    if ads is not None and ads >= PAGE_SIZE:
        notes.append(note('참고', AD_FILLS_PAGE_NOTE))
    if missing_page:
        notes.append(
            note('실패', MIDDLE_PAGE_MISSING_NOTE.format(page=page_number)) if page_error is None
            else lookup_failure_note(page_error, '피터팬', f'매물 목록 {page_number}쪽', '받은 데까지만 냈습니다. --next 로 그 쪽부터 다시 받으세요')
        )
    if failed:
        notes.append(note('실패', RESUME_PAGE_MISSING_NOTE if resumed else FIRST_PAGE_MISSING_NOTE))
    else:
        if too_small is not None:
            notes.append(note('참고', COUNT_TOO_SMALL_NOTE.format(total=too_small[0], rows=too_small[1])))
        if short_end is not None:
            notes.append(note('참고', SHORT_END_NOTE.format(total=total, rows=short_end)))
        if complex_id is not None and total == 0 and not listings:
            notes.append(note('참고', EMPTY_COMPLEX_NOTE))
        if no_order_id:
            no_order_text = NO_ORDER_ID_FIRST_PAGE_NOTE if first_page_left else NO_ORDER_ID_NOTE
            notes.append(note('참고', no_order_text if complex_id is not None else f'{no_order_text}. {NO_ORDER_ID_SORT_HINT}'))
        # 순서 번호 없이 1쪽을 다 지났으면 [일부] 를 내지 않는다. --limit 을 늘리라고 해 위 [참고] 와 어긋난다. 1쪽 안에 남았으면 1쪽
        # (PAGE_SIZE)까지는 --limit 을 늘려 받을 수 있어 낸다
        if not no_order_id or first_page_left:
            # 쪽 예산(PAGE_BUDGET)을 다 써 멈췄으면 limit 까지 보지 못했어도 limit 에 닿은 것으로 센다. has_more 와 [일부] 는 같은 판정이다
            # (아파트 지도는 광고가 26건 이상이면 2쪽부터 쪽이 24줄 이하라 8쪽으로 200줄에 못 닿는다, 2026-12-23 리뷰)
            # 2쪽부터 목록을 못 받아 멈췄을 때(missing_page)도 has_more 가 참이라 같게 센다
            notes += limit_notes(
                total, len(listings), limit, max_limit=PAGE_SIZE if first_page_left else MAX_LIST_LIMIT, narrow=narrow, order=order_text,
                approximate=approximate, inspected=limit if budget_spent or missing_page else passed, offset=resume.returned,
                resumable=next_position is not None, has_more=has_more,
            )
    return PeterpanzSearchResult(
        region=place,
        complex_id=complex_id,
        scope=scope,
        radius_km=box_radius,
        sort=sort_name,
        total=None if failed else total,
        total_approximate=approximate,
        limit=limit,
        has_more=has_more,
        next_position=next_position,
        items=None if failed else listings,
        notes=notes,
    )
