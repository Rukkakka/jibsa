"""두 기능 이상이 쓰는 피터팬 상수·결과 모델·변환 (매물 검색과 상세가 같이 쓴다).

constants(상수·이름표·정렬), models(결과·조건 모델), filters(이름표 맞추기와 목록 조건 글자 만들기),
listing(금액·층·주소·거래 방식 변환). constants 가 가장 아래층이고, models·listing 은 constants 만, filters 는 constants·models 만 가져다 쓴다.
"""
