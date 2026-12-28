"""`detail.py` 의 결과 모델 (docs/development/provider-conventions.md '모듈 구성')."""
from pydantic import Field

from jibsa.core.listing import ListingDetail

from typing import Annotated


class PeterpanzListingDetail(ListingDetail):
    """피터팬 매물 상세. 금액은 원 단위 응답을 만원으로 바꾼 값이다.

    집주인이 층을 숨긴 매물은 웹처럼 저층·중층·고층으로만 낸다 (실제 층은 받지도 않는다).

    `notes`: 피터팬이 매물 상태를 주지 않아 거래 가능한지 확인하지 못했다는 `[참고]`, 상세 표를 읽지 못해 표에서 읽는 칸이 null 이라는
    `[참고]`. 읽지 못한 날짜(입주일·등록일·사용승인일)의 `[참고]` 는 CLI(정문 함수는 `with_notes`)가 덧붙인다. CLI 가 결과 위에 붙인다.
    """

    deal_type: Annotated[
        str | None,
        Field(description="'직거래'(집주인이 직접 올린 매물)·'중개거래'. 모르면 null")
    ] = None
    supply_area_m2: Annotated[
        float | None,
        Field(description='공급면적 (㎡). 피터팬이 주지 않으면 null')
    ] = None
    residence_type: Annotated[
        str | None,
        Field(description='건축물 용도 (단독주택, 공동주택, 제2종 근린생활시설 ...). 근린생활시설이면 전입신고·전세대출이 막힐 수 있다. 모르면 null')
    ] = None
    heating: Annotated[
        str | None,
        Field(description="난방 방식 (피터팬 '난방방식', 예 '중앙난방'). 모르면 null")
    ] = None
    direction_criterion: Annotated[
        str | None,
        Field(description='방향 기준 (안방·거실). 모르면 null')
    ] = None
    loan: Annotated[
        str | None,
        Field(description="융자 (피터팬 '융자금', 예 '시세 대비 30% 미만'). 모르면 null")
    ] = None
    non_compliant_building: Annotated[
        bool | None,
        Field(description='위반건축물 여부. 모르면 null')
    ] = None
    safety: Annotated[
        list[str] | None,
        Field(description='보안 시설 (현관보안, CCTV ...). 피터팬 상세 표에 그 줄이 없으면 null, 줄에 없다고(-) 나오면 []')
    ] = None
    complex_id: Annotated[
        int | None,
        Field(description='아파트 단지 번호. `jibsa peterpanz search listings apt --complex` 에 넘긴다. 아파트 매물에만 키가 있다 (건물 종류를 모르면 null)')
    ] = None
    complex_name: Annotated[
        str | None,
        Field(description='아파트 단지 이름. 아파트 매물에만 키가 있다 (건물 종류를 모르면 null)')
    ] = None
    building_dong: Annotated[
        str | None,
        Field(description="아파트 동 (예 '110동'). 아파트 매물에만 키가 있다 (건물 종류를 모르면 null)")
    ] = None
    household_count: Annotated[
        int | None,
        Field(description='단지 세대수. 아파트 매물에만 키가 있다 (건물 종류를 모르면 null)')
    ] = None
    apartment: Annotated[
        bool | None,
        Field(exclude=True, description="아파트 매물인지. 건물 종류를 모르면(없음·빈 값·'-') None. 출력하지 않는다. 거짓이면 단지 칸 넷의 키를 빼고, 모르면 키를 두고 null 이다")
    ] = False

    def not_applicable_fields(self) -> frozenset[str]:
        fields = super().not_applicable_fields()
        if self.apartment is False:
            fields = fields | {'complex_id', 'complex_name', 'building_dong', 'household_count'}
        return fields
