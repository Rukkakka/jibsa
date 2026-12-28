import json

from jibsa.providers.peterpanz.api.models.response.listing import (
    PeterpanzHousesResponseModel,
)
from jibsa.providers.peterpanz.api.parser import parse_house_html
from jibsa.providers.peterpanz.service.common.listing import floor_label
from jibsa.providers.peterpanz.service.listing.detail import get_listing
from jibsa.providers.peterpanz.service.listing.search import search_listings
from jibsa.providers.peterpanz.service.location.models import PeterpanzPlace


def _fake_listing_html() -> str:
    """LIVE 매물 꼴의 가짜 상세 페이지. 허용 칸 몇 개와 개인정보 칸(가짜 값)을 aptInfo 에 넣는다."""
    apt_info = {
        'hidx': 12345678,
        'status': 'LIVE',
        'contract_type': '월세',
        'trade_type': '중개',
        'building_type': '빌라/주택',
        'building_type_text': '원룸',
        'subject': '가짜제목매물',
        'deposit': 10000000,
        'monthly_fee': 500000,
        'maintenance_cost': 50000,
        'real_size': 20.5,
        'sido': '서울특별시',
        'sigungu': '관악구',
        'dong': '신림동',
        # 개인정보 칸: 값은 모두 가짜다
        'naverVerification': {'owner_name': '테스트이름', 'owner_phone': '010-0000-0000', 'seller_phone': '010-1111-1111'},
        'ec_owner_name': '테스트소유자',
        'ec_owner_phone': '010-2222-2222',
        'contact_phone_num': '010-3333-3333',
        'description': '가짜설명본문',
    }
    return (
        '<html><head><title>피터팬 가짜 매물</title></head><body>'
        f'<script>var aptInfo = {json.dumps(apt_info, ensure_ascii=False)};</script>'
        '</body></html>'
    )


PRIVATE_VALUES: tuple[str, ...] = (
    '테스트이름', '010-0000-0000', '010-1111-1111', '테스트소유자', '010-2222-2222', '010-3333-3333', '가짜설명본문',
)


def test_listing_page_keeps_only_allowed_fields() -> None:
    """상세 페이지 aptInfo 의 집주인 이름·전화·설명 본문은 결과에 들어가지 않고 허용 칸 값은 남는다."""
    html = _fake_listing_html()
    dumped = parse_house_html(html, 12345678).model_dump_json()
    for value in PRIVATE_VALUES:
        assert value not in dumped
    assert '가짜제목매물' in dumped

    class FakeClient:
        def run_request_house(self, parameter):
            return parse_house_html(html, parameter.hidx)

    detail = get_listing(FakeClient(), '12345678')
    detail_json = detail.model_dump_json()
    for value in PRIVATE_VALUES:
        assert value not in detail_json
    assert detail.title == '가짜제목매물'


def _house(hidx: int) -> dict:
    return {
        'hidx': hidx,
        'type': {'contract_type': '월세', 'building_type': '아파트', 'building_type_text': '아파트'},
        'price': {'deposit': 10000000, 'monthly_fee': 500000, 'maintenance_cost': 0},
    }


def test_apartment_map_pages_skip_ad_slots() -> None:
    """아파트 지도 1쪽의 광고 칸 14건 때문에 웹이 빠뜨리는 매물을, 2쪽부터 쪽 크기를 줄여 빠짐없이 이어 받는다."""
    requests: list[tuple[int, int]] = []

    class FakeClient:
        def run_request_houses_area_apt_agency(self, parameter):
            requests.append((parameter.page_index, parameter.page_size))
            if parameter.page_index == 1:
                houses = {
                    'agencyApt': {'image': [_house(hidx) for hidx in range(1, 15)]},
                    'recommend': {'image': [_house(hidx) for hidx in range(1, 37)]},
                }
            else:
                houses = {'recommend': {'image': [_house(hidx) for hidx in range(37, 73)]}}
            return PeterpanzHousesResponseModel.model_validate({'houses': houses, 'totalCount': 200})

    place = PeterpanzPlace(kind='dong', name='가짜동', lat=37.5, lng=127.0, place_id=1)
    result = search_listings(FakeClient(), 'apt', place, limit=72)
    assert requests == [(1, 50), (2, 36)]
    assert [item.id for item in result.items or []] == [str(number) for number in range(1, 73)]
    assert result.has_more is True


def test_apartment_map_budget_stop_keeps_partial_note() -> None:
    """광고가 26건 이상이라 8쪽 예산으로 limit 에 못 닿아도 has_more 와 [일부] 가 함께 나간다."""
    requests: list[tuple[int, int]] = []

    class FakeClient:
        def run_request_houses_area_apt_agency(self, parameter):
            requests.append((parameter.page_index, parameter.page_size))
            page = parameter.page_index
            if page == 1:
                houses = {
                    'agencyApt': {'image': [_house(hidx) for hidx in range(1, 31)]},
                    'recommend': {'image': [_house(hidx) for hidx in range(1001, 1021)]},
                }
            else:
                houses = {'recommend': {'image': [_house(hidx) for hidx in range(1000 * page + 1, 1000 * page + 21)]}}
            return PeterpanzHousesResponseModel.model_validate({'houses': houses, 'totalCount': 1000})

    place = PeterpanzPlace(kind='dong', name='가짜동', lat=37.5, lng=127.0, place_id=1)
    result = search_listings(FakeClient(), 'apt', place, limit=200)
    assert requests == [(1, 50)] + [(page, 20) for page in range(2, 9)]
    assert len(result.items or []) == 160
    assert result.has_more is True
    assert result.next_position is not None
    assert any(text.startswith('[일부]') for text in result.notes)


def test_shuffled_list_stops_without_order_id() -> None:
    """섞는 목록(기본순)은 1쪽에 순서 번호(orderId)가 없으면 번호 없이 2쪽을 받지 않고 멈춘다 (받으면 1쪽과 겹친다)."""
    requests: list[int] = []

    class FakeClient:
        def run_request_houses_area(self, parameter):
            requests.append(parameter.page_index)
            houses = {'recommend': {'image': [_house(hidx) for hidx in range(1, 51)]}}
            return PeterpanzHousesResponseModel.model_validate({'houses': houses, 'totalCount': 200})

    place = PeterpanzPlace(kind='dong', name='가짜동', lat=37.5, lng=127.0, place_id=1)
    result = search_listings(FakeClient(), 'room', place, sort='기본순', limit=100)
    assert requests == [1]
    assert result.has_more is True
    assert result.next_position is None
    assert any('1쪽 뒤를 받을 수 없습니다' in text for text in result.notes)
    assert not any(text.startswith('[일부]') for text in result.notes)


def test_missing_middle_page_is_failure() -> None:
    """이 호출이 받은 2쪽에 houses 가 없는데 서버 totalCount 가 남았으면 끝이 아니라 실패로 알리고, 그 쪽부터 이어 받게 한다."""

    class FakeClient:
        def run_request_houses_area(self, parameter):
            if parameter.page_index == 1:
                houses = {'recommend': {'image': [_house(hidx) for hidx in range(1, 51)]}}
                return PeterpanzHousesResponseModel.model_validate({'houses': houses, 'totalCount': 200})
            return PeterpanzHousesResponseModel.model_validate({'totalCount': 200})

    place = PeterpanzPlace(kind='dong', name='가짜동', lat=37.5, lng=127.0, place_id=1)
    result = search_listings(FakeClient(), 'room', place, sort='최신순', limit=100)
    assert len(result.items or []) == 50
    assert result.total == 200
    assert result.has_more is True
    assert result.next_position is not None
    assert (result.next_position.page, result.next_position.skip) == (2, 0)
    assert any(text.startswith('[실패]') and '2쪽 매물 목록을 주지 않아' in text for text in result.notes)


def test_total_count_change_between_pages_is_not_failure() -> None:
    """받는 사이 totalCount 가 줄거나 늘면 마지막으로 받은 수를 total 로 쓰고, 실패·[참고] 없이 끝까지 받는다."""
    place = PeterpanzPlace(kind='dong', name='가짜동', lat=37.5, lng=127.0, place_id=1)
    # (1쪽의 totalCount, 2쪽부터의 totalCount = 실제 매물 수)
    for first, latest in ((101, 100), (100, 103)):
        class FakeClient:
            def run_request_houses_area(self, parameter):
                start = (parameter.page_index - 1) * 50 + 1
                data: dict = {'totalCount': first if parameter.page_index == 1 else latest}
                if start <= latest:
                    data['houses'] = {'recommend': {'image': [_house(hidx) for hidx in range(start, min(start + 49, latest) + 1)]}}
                return PeterpanzHousesResponseModel.model_validate(data)

        result = search_listings(FakeClient(), 'room', place, sort='최신순', limit=200)
        assert (result.total, len(result.items or []), result.has_more) == (latest, latest, False)
        assert not any(text.startswith(('[실패]', '[참고]')) for text in result.notes)


def test_hyphenated_basement_floor_is_read() -> None:
    """목록이 'B-1층' 처럼 하이픈을 넣어 주는 지하 층도 '지하1' 로 읽는다."""
    assert floor_label(1, 'B-1층') == '지하1'
    assert floor_label(1, '지하2층') == '지하2'
