# 피터팬 CLI 사용법 (`jibsa peterpanz`)

[설치](https://github.com/Rukkakka/jibsa/blob/main/README.md) · [공통 사용 규칙](https://github.com/Rukkakka/jibsa/blob/main/docs/common.md) · [개발 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/development/providers/peterpanz.md)

> 금액은 **만원**, 면적은 **㎡**다 (피터팬은 원 단위로 줘서 만원으로 바꾼다). 출력 형식·누락값·에러 대응·요청 제한 같은 공통 규칙은 [공통 사용 규칙](https://github.com/Rukkakka/jibsa/blob/main/docs/common.md)에 있고, 이 문서는 피터팬에만 있는 내용을 적는다. 피터팬 명령은 매물 검색·상세와 위치·단지 후보 찾기뿐이다 (시세·실거래·건물 리뷰는 없다).

## 한눈에 보기

| 명령 | 하는 일 | 무엇을 넣나 | 다음에 쓰는 곳 |
| --- | --- | --- | --- |
| `search locations` | 동·역·대학·단지 후보 찾기 | 이름 | `search listings apt --complex` |
| `search listings room` | 원룸·투룸 매물 찾기 | 동·역·대학 이름 또는 좌표 | `listing` |
| `search listings villa` | 빌라·주택 매물 찾기 | 동·역·대학 이름 또는 좌표 | `listing` |
| `search listings officetel` | 오피스텔 매물 찾기 | 동·역·대학 이름 또는 좌표 | `listing` |
| `search listings store` | 상가·사무실·건물·토지 매물 찾기 | 동·역·대학 이름 또는 좌표 | `listing` |
| `search listings apt` | 아파트 매물 찾기 | 동·역·대학 이름 또는 좌표 | `listing` |
| `search listings apt --complex` | 단지 안 매물 (피터팬 단지 화면 순서) | 단지 번호 | `listing` |
| `listing` | 매물 하나 상세 | 매물 번호 (검색 결과의 `id`) | — |

### 보통 이렇게 이어서 쓴다

```text
지역에서 집 찾기   search listings room / villa / officetel / store / apt → listing
단지 골라 집 찾기  search locations → search listings apt --complex → listing
```

## 옵션 읽는 법

각 표는 현재 CLI 의 인자·옵션·기본값을 기준으로 한다. `미지정`은 그 조건을 걸지 않는다는 뜻이다. 범위는 양 끝을 포함한다. 목록형 옵션은 반복하거나 쉼표로 지정한다. 매물 검색 조건은 모두 피터팬 서버가 거른다. 금액은 만원 단위 정수이고 피터팬 웹 슬라이더에 없는 값(보증금 1,234만원 등)도 그대로 거른다. 상한(`--*-max`)은 1 이상만 받는다 (0 은 피터팬이 상한 없음으로 읽어 걸리지 않으니 막는다).

```bash
jibsa peterpanz search listings room 신림역 --trade 월세 --deposit-max 1000 --rent-max 50
jibsa peterpanz search listings apt 신림동 --trade 매매 --household 500세대이상
```

좌표는 `--lat`·`--lng` 를 함께 주고 대한민국 좌표를 쓴다. 이름과 좌표는 둘 중 하나만 준다 (함께 주면 `INVALID_ARGUMENT`).

## 1. `search locations` — 동·역·대학·단지 후보 찾기

이름 하나로 동·역·대학·단지 후보를 한꺼번에 받는다 (요청 1회). 후보는 피터팬 순서 그대로다.

| 인자·옵션 | 설명·허용값 | 기본값 |
| --- | --- | --- |
| `QUERY` | 동·역·대학·단지 이름 (예: 신림동, 신림역, 홍익대학교, 관악드림타운) | 필수 |
| `--limit` | 종류마다 최대 후보 수 범위: 1~100. | 10 |

**사용 예시**

```bash
jibsa peterpanz search locations 신림
jibsa peterpanz search locations 관악드림타운
```

**반환값**

`query` 와 `regions`(동: 이름·주소·중심 좌표), `stations`(역: 이름·노선 `lines`·좌표. 피터팬이 노선을 주지 않으면 `lines` 는 `null` 이다), `universities`(대학: 이름·좌표), `complexes`(단지: `complex_id`·이름·주소)를 준다. 종류마다 페이지 칸(`total` 피터팬이 준 그 종류의 후보 수, `total_approximate` 늘 `false`, `returned`, `limit` `--limit` 값, `has_more` 후보가 `--limit` 보다 많으면 `true`, `next` 늘 `null`)과 `items[]` 를 가진 작은 틀이다.

**주의사항**

`complexes.items[].complex_id`(숫자)를 `search listings apt --complex` 에 넘긴다. 이름이 비슷한 다른 지역 단지도 섞이니 주소로 고른다. 동은 **법정동**만 찾는다. 구·시·도(`관악구`)나 행정동(`역삼1동`)·도로명·지번(`테헤란로 152`·`역삼동 737`)은 찾지 못한다 (피터팬 검색창도 같다). 후보가 `--limit` 보다 많은 종류는 `notes` 에 `[일부]` 로 알린다 (`역 940곳 중 100곳` 꼴. 후보 수를 모르는 종류와 100곳이 찬 단지는 `동 앞 100곳`·`단지 앞 100곳` 처럼 `<종류> 앞 N곳` 꼴이다. 더 보려면 `--limit` 을 늘린다, 최대 100이고 `--limit` 이 이미 100이면 이름을 더 자세히 주어 다시 찾는다). 피터팬은 **단지** 후보만 100곳까지 줘서, 100곳이 찬 단지는 `total` 이 받은 수(100)이고 `[참고]` 가 더 있을 수 있다고 알린다 (이름을 더 자세히 주어 다시 찾는다). 동·역·대학은 자르지 않아 `total` 이 피터팬이 준 그 종류의 후보 수 그대로다. 이름이나 번호가 없는 후보는 빼고 `[제외]` 로 알리며 뺀 종류의 `total` 은 `null` 이다. 검색어가 비면 `INVALID_ARGUMENT` 다.

## 2. `search listings room` — 원룸·투룸 매물 찾기

피터팬 '원/투룸' 목록이다. 방 구조로 가르는 목록이라 피터팬이 섞어 주는 원룸형 오피스텔·아파트도 그대로 두니 `property_type` 으로 구분한다.

| 인자·옵션 | 설명·허용값 | 기본값 |
| --- | --- | --- |
| `QUERY` | 동(법정동)·역·대학 이름 (예: 신림동, '강남구 신사동', 신림역, '홍익대학교 서울캠퍼스'). --lat/--lng 를 주면 생략 | 미지정 |
| `--lat` / `--lng` | 중심 좌표 (이름 대신) | 미지정 |
| `--radius` | 반경 (km). 주면 이름의 중심에서 반경을 덮는 사각형으로 받고 반경 밖은 뺀다 범위: 0.1~5.0. | 미지정 |
| `--trade` | 거래 유형: 월세, 전세, 매매, 단기임대. 반복하거나 쉼표로 구분 | 전체 |
| `--deposit-min` / `--deposit-max` | 보증금·전세금 (만원) | 미지정 |
| `--rent-min` / `--rent-max` | 월세 (만원) | 미지정 |
| `--price-min` / `--price-max` | 매매가 (만원) | 미지정 |
| `--rent-includes-manage-cost` | 월세 범위를 월세 + 관리비로 본다 (피터팬 서버 필터). `--rent-min`/`--rent-max` 와 함께 줘야 한다 (없으면 `INVALID_ARGUMENT`) | 꺼짐 |
| `--area-min` / `--area-max` | 전용면적 (㎡, 정수. 하한 0~998, 상한 1~998. 999 는 피터팬이 제한 없음으로 읽어 받지 않는다) | 미지정 |
| `--floor` | 층: 1층, 2층~5층, 6층~9층, 10층이상, 반지층/지하, 옥탑. 반복하거나 쉼표로 구분 (OR) | 전체 |
| `--room` | 방 구조: 원룸, 1.5룸, 투룸, 쓰리룸이상. 반복하거나 쉼표로 구분 (OR) | 전체 |
| `--condition` | 세부 조건: 주차가능, 풀옵션, 남향, 반려동물, 전세자금대출, 엘리베이터, 직거래, 즉시입주가능, 베란다/테라스, 네이버확인, 집주인인증, 분양권, 전입신고가능, 복층. 반복하거나 쉼표로 구분 (AND) | 미지정 |
| `--sort` | 정렬: 최신순, 기본순 | 최신순 |
| `--limit` | 받을 매물 수 범위: 1~200. | 50 |
| `--next` | 앞 결과의 `next`. 같은 지역·조건에 주면 받은 매물 다음부터 이어 받는다 (`--limit`·`--fields` 는 바꿀 수 있다) | 미지정 |
| `--fields` | 매물마다 낼 필드만 고른다 | 전체 |

**사용 예시**

```bash
jibsa peterpanz search listings room 신림역 --trade 월세 --deposit-max 1000 --rent-max 50
jibsa peterpanz search listings room 신림역 --sort 기본순
jibsa peterpanz search listings room 신림동 --trade 월세 --next <앞 결과의 next>
```

**반환값**

페이지 칸(`total`·`total_approximate`·`returned`·`limit`·`has_more`·`next`, `next` 는 이어 받을 수 있을 때만 값이 있고 아니면 `null`), `region`(찾은 위치: `kind` `"dong"`·`"station"`·`"university"`·`"point"`, 이름·주소·중심 좌표), `scope`(찾은 범위), `radius_km`(반경 사각형으로 받았을 때만), `sort`(`"최신순"`·`"기본순"`), `items` 를 준다. `total` 은 피터팬이 준 매물 수다. 받는 사이 매물이 올라오거나 내려가면 마지막에 받은 수다. 피터팬이 수를 주지 않거나 받은 것보다 작은 수를 주면(목록과 어긋나는 수면 `[참고]` 가 알린다) 목록을 끝까지 받은 경우 지나간 매물 수(jibsa 가 뺀 매물 포함)이고 아니면 `null` 이다. 끝까지 받았어도 빈 항목이나 번호 없는 매물이 섞였거나, 같은 매물이 다시 왔거나, 광고 칸이 첫 쪽을 모두 채워 셀 수 없으면 `null` 이다. 받는 사이 새 매물이 올라와 목록이 밀려 같은 매물이 다시 오면 한 번만 내고 `[제외]` 로 알린다 (피터팬이 `total` 을 바르게 준 경우 그 값은 그대로다). `--next` 로 나눠 받은 결과끼리는 겹칠 수 있다. 좌표 검색은 `region` 이 입력한 좌표다. 피터팬이 첫 쪽 목록이나 `--next` 로 이어 받는 쪽 목록을 주지 않으면 `items`·`total`·`has_more` 가 `null`, `returned` 가 0 이고 `[실패]` 가 알린다 (매물이 없다는 뜻이 아니다). 한 호출 안에서 2쪽부터 목록을 주지 않거나 요청이 실패하면(시간 초과·요청 제한 등) 앞 쪽에서 받은 매물은 그대로 내고 `has_more` 가 `true`, `next` 가 그 쪽을 처음부터 다시 받을 위치이며 `[실패]` 와 `[일부]` 가 알린다.

매물마다 `id`(숫자 글자), `url`, `trade_type`, `property_type`(`"원룸"`·`"오피스텔"`·`"아파트"`·`"다가구"`·`"단독"` 등 피터팬 건물 종류 이름), `room_type`(`"원룸"`·`"1.5룸"`·`"투룸"`·`"쓰리룸"` 등 방 구조), `title`, 금액(`deposit_manwon`·`rent_manwon`, 매매는 `price_manwon`), `manage_cost_manwon`, `area_m2`(전용)·`area_pyeong`, `supply_area_m2`(공급, 모르면 `null`), `floor`·`floor_number`·`building_floor`, `address`(시·구·동까지), `distance_km`(검색 중심이 있을 때만: 역·대학·좌표·`--radius`), `registered_date`(피터팬이 이 매물의 노출을 시작한 날), `approved_date`(목록에는 늘 `null`, 상세에 있다), `section`, `deal_type` 이 있다. 아파트는 `complex_name` 이 더 붙는다 (피터팬이 건물 종류를 주지 않아 아파트인지 모르면 키를 두고 `null`, 아파트가 아니면 키가 없다). `section` 은 피터팬 웹 목록 묶음 이름(`"추천매물"`·`"THE 클린매물"`·`"이 지역 좋은 방"`), `deal_type` 은 `"직거래"`(집주인이 직접 올림)·`"중개거래"` 다. 모르는 묶음·거래 방식이면 `null` 이다.

**주의사항**

결과는 **피터팬 최신순**이 기본이고(피터팬 정렬 메뉴 '최신순') 거리순이 아니다. 가까운 매물은 `distance_km` 로 고른다. 묶음(`section`)은 피터팬이 정한 차례(추천매물 → THE 클린매물 → 이 지역 좋은 방)로 이어 붙이고 묶음 안에서 최신순이다. 피터팬이 함께 주지만 웹 일반 목록에 없는 묶음의 매물은 넣지 않고 `[제외]` 로 알린다. `--sort 기본순` 은 피터팬 웹의 기본값으로 매물을 섞은 순서라 **같은 검색을 다시 하면 순서가 바뀐다**. 이때 `--next` 로 이어 받으면 앞 쪽과 겹치지 않고 같은 순서를 이어 간다 (2026-12-23 실측: 120건에서 겹침 0. 받는 사이 새 매물이 올라오면 겹칠 수 있다). 피터팬이 1쪽에 섞기 순서 번호를 주지 않으면 2쪽을 받지 않고 1쪽에서 멈춰 `has_more` 가 `true`, `next` 가 `null` 이고 `[참고]` 가 알린다 (`--sort 최신순` 으로 찾으면 이어 받을 수 있다. 단지 매물은 정렬을 고를 수 없다). 첫 쪽 중간에서 `--limit` 이 찼으면 `[참고]` 와 `[일부]` 가 `--limit` 을 50까지 늘려 첫 쪽의 매물까지 받으라고 알린다. 중간 쪽이 짧게 와도 피터팬이 센 매물 수(`total`)만큼의 쪽을 다 볼 때까지 이어 받는다. 쪽을 다 봤는데도 받은 수가 `total` 보다 적으면 `has_more` 는 `false` 이고 `[참고]` 가 알린다. 피터팬이 매물 번호를 주지 않은 매물은 목록에서 빼고 `[제외]` 로 알린다 (피터팬이 수를 바르게 준 경우 `total` 은 그 값 그대로다). 집주인이 층을 숨긴 매물은 웹처럼 `floor` 가 `"저층"`·`"중층"`·`"고층"` 이고 `floor_number` 는 `null` 이다 (실제 층은 내지 않는다). `--trade` 를 주지 않고 금액 조건만 주면 그 금액이 걸리는 거래로 좁히고 `notes` 로 알린다 ([공통 규칙](https://github.com/Rukkakka/jibsa/blob/main/docs/common.md#출력-규칙)). `--trade 전세 --rent-max 50` 처럼 가격 조건이 걸릴 거래가 하나도 없는 조합은 `INVALID_ARGUMENT` 다. 다른 소스의 옵션을 옮겨 쓰면(`--room 쓰리룸`, `--floor 반지하`, `--trade 연세`) 에러 `hint` 가 피터팬이 고르는 이름을 알린다.

## 3. `search listings villa` — 빌라·주택 매물 찾기

피터팬 '빌라/주택' 목록이다. 옵션·반환값은 `room` 과 같다.

```bash
jibsa peterpanz search listings villa 신림역 --trade 월세 --deposit-max 1000 --rent-max 50
```

## 4. `search listings officetel` — 오피스텔 매물 찾기

피터팬 '오피스텔' 목록이다. 옵션·반환값은 `room` 과 같다.

```bash
jibsa peterpanz search listings officetel 신림역 --trade 월세 --deposit-max 1000 --rent-max 50
```

## 5. `search listings store` — 상가·사무실 매물 찾기

피터팬 '상가/사무실·건물/공장/창고·토지/임야' 목록이다. 옵션은 `room` 에서 `--area-min/max`(면적)·`--room`(방 구조)이 없고 `--condition` 은 직거래, 네이버확인, 집주인인증, 위반건축물제외 넷이다 (피터팬 웹 상가 필터에 방·면적 조건이 없다). 층(`--floor`)은 `room` 과 같다.

```bash
jibsa peterpanz search listings store 신림역 --trade 월세 --rent-max 100
```

## 6. `search listings apt` — 아파트 매물 찾기

피터팬 아파트 지도 목록이다. 옵션은 `room` 과 같고 다음이 다르다.

| 옵션 | 설명·허용값 | 기본값 |
| --- | --- | --- |
| `--floor` | 층: 1층, 저층, 중층, 고층, 탑층. 반복하거나 쉼표로 구분 (OR) | 전체 |
| `--room` | 방 수: 원룸, 투룸, 쓰리룸이상. 반복하거나 쉼표로 구분 (OR) | 전체 |
| `--condition` | `room` 의 세부 조건에서 복층만 없다 | 미지정 |
| `--household` | 단지 세대수 하나: 200세대이하, 200세대이상, 500세대이상, 1000세대이상 | 미지정 |
| `--building-age` | 사용승인 연차 하나: 5년이내, 10년이내, 15년이내, 20년이내, 20년이상 | 미지정 |

```bash
jibsa peterpanz search listings apt 신림동 --trade 매매
jibsa peterpanz search listings apt 신림역
```

피터팬 아파트 지도는 역 번호로 거르지 않아 **역도 반경 0.7km 사각형**으로 찾는다 ([검색 범위](#검색-범위)). 피터팬이 첫 쪽에 먼저 주는 광고 칸(전문 중개사무소 매물)은 같은 매물이 일반 목록에도 있어 한 번만 넣고 `notes` 의 `[제외]` 로 알린다. 광고가 첫 쪽을 모두 채우면 `[참고]` 가 일반 매물 앞부분을 받지 못했을 수 있다고 알리고, `[제외]` 는 광고 칸 매물을 넣지 않았다고 알린다 (그중 일반 목록에서도 받은 매물만 결과에 있다).

## 7. `search listings apt --complex` — 단지 안 매물

| 옵션 | 설명·허용값 | 기본값 |
| --- | --- | --- |
| `--complex` | 단지 번호 (`search locations` 의 `complexes.items[].complex_id`) | 필수 |
| `--limit` | 받을 매물 수 범위: 1~200. | 50 |
| `--next` · `--fields` | `room` 과 같다 | 미지정 |

```bash
jibsa peterpanz search listings apt --complex 69793
```

그 단지의 매물 전체를 피터팬 단지 화면 순서로 받는다. 이 화면에는 거르기·정렬이 없어 `--complex` 는 이름·`--lat`·`--lng`·`--radius`·`--sort` 와 `--trade`·금액·면적·`--floor`·`--room`·`--condition`·`--household`·`--building-age`·`--rent-includes-manage-cost` 를 함께 줄 수 없다 (주면 `INVALID_ARGUMENT`). 순서는 피터팬이 섞은 순서(`sort` 가 `"기본순"`)라 다시 부르면 바뀌지만 `--next` 로 이어 받으면 이어진다. 결과는 `complex_id`·`scope`(`"단지 69793"`)·`sort` 와 `items` 이고 `region` 은 없다. 단지 화면이 그리는 묶음(`추천매물`·`이 지역 좋은 방`)만 읽고, 그 밖의 묶음(THE 클린매물 등)으로 온 매물은 `[제외]` 로 알린다. 피터팬은 없는 단지 번호에도 빈 목록을 줘서 매물 0건인 단지와 구별할 수 없다. `total` 이 0 이면 `[참고]` 가 번호가 맞는지 `search locations` 로 확인하라고 알린다 (피터팬이 수를 주지 않아도 빈 목록을 끝까지 받았으면 `total` 이 0 이라 낸다).

## 8. `listing` — 매물 하나 상세

| 인자 | 설명 | 기본값 |
| --- | --- | --- |
| `LISTING_ID` | 매물 번호 (숫자, 검색 결과의 `id`) | 필수 |

```bash
jibsa peterpanz listing 20324788
```

요청 1회로 피터팬 상세 페이지의 표를 읽는다. 목록의 칸(가격·관리비·면적·층·주소·등록일·`title`·`deal_type`·`supply_area_m2`)에 더해 `approved_date`(사용승인일), `room_count`·`bathroom_count`, `direction`(`"남향"`)과 `direction_criterion`(방향 기준: 안방·거실), `move_in`(입주 가능일), `parking`, `has_elevator`, `options`, `manage_cost_includes`(관리비에 든 항목), `residence_type`(건축물 용도), `heating`(난방), `loan`(융자), `non_compliant_building`(위반건축물 여부), `safety`(보안 시설)를 준다. `nearby_stations` 는 피터팬 상세에 없어 늘 `null` 이다. 아파트 매물만 `complex_id`·`complex_name`·`building_dong`·`household_count` 가 더 있다 (다른 유형은 키가 없고, 건물 종류를 몰라 아파트인지 모르면 키를 두고 `null`). 표에 값이 없으면 해당 칸이 `null` 이다. `options` 는 표의 `냉방시설`·`생활시설`·`기타시설` 중 있는 줄을 합친 것이고(상가 표에는 `생활시설` 줄이 없다) 세 줄이 모두 없을 때만 `null`(모름)이다. `safety` 는 `보안시설` 줄이 없으면 `null` 이다. 줄이 있는데 모두 없다고(`-`) 나오면 `[]` 다. `manage_cost_includes` 는 항목별 금액표가 있는 매물(정액 10만원 이상에서 세부를 적은 매물)이면 금액이 적힌 항목만 들고(예: `["공용관리비", "수도", "인터넷"]`) "사용량에 따라 별도 부과" 항목은 빠진다. 관리비가 없는 매물(`관리비 없음`)이면 `[]` 이고, 피터팬이 항목을 보여 주지 않으면 `null` 이다. 항목 표시 없이 금액(0원 아님)도 없는 관리비 글자는 메모일 수 있어 항목으로 읽지 않고 `null` 이다. 관리비 없는 매물에 붙은 메모(`공과금 등 별도` 등)는 내지 않으니 공과금은 `url` 에서 확인한다.

`move_in` 은 `"즉시입주"`·`"2026-12-01"` 처럼 오고, 달 단위로 적은 매물은 `"2027-01 중순"`(초순·하순도)이며, 협의할 수 있으면 `" (협의 가능)"` 이 붙는다 ([공통 필드 표](https://github.com/Rukkakka/jibsa/blob/main/docs/common.md#공통-매물-필드)). 피터팬이 날짜나 초순·중순·하순으로 읽을 수 없는 글자를 주면 `move_in` 이 `null` 이고 `[참고]` 가 원래 글자를 알린다. `residence_type` 이 근린생활시설이면 전입신고·전세대출이 막힐 수 있다. 거래가 끝났거나 비공개이거나 없는 번호는 `LISTING_UNAVAILABLE` 이다 (거래 완료·비공개면 `details` 의 `listing_status` 가 `COMPLETED`·`PRIVATE`). 피터팬이 매물 상태를 주지 않으면 거래 가능한지 확인하지 못했다는 `[참고]` 를 붙이고 상세를 낸다. 상세 표를 읽지 못해도 상세를 내고 `[참고]` 를 붙이며, 표에서 읽는 칸(`options`·`safety` 등)은 `null` 이다. 숫자가 아닌 번호는 요청 전에 `INVALID_ARGUMENT` 다. 사진·중개사 연락처·매물 설명·좌표·호수는 주지 않는다.

## 검색 범위

| 입력 | `room` · `villa` · `officetel` · `store` | `apt` |
| --- | --- | --- |
| 동 이름 | 그 동 전체 (`scope: "신림동"`) | 같음 |
| 역 이름 | 피터팬이 정한 역 범위 (신림역 약 700m, `scope: "신림역 피터팬 역 범위"`) | 역 중심 반경 0.7km |
| 대학 이름 | 대학 중심 반경 1km | 같음 |
| `--lat/--lng` | 반경 1km | 같음 |
| `--radius` | 이름의 중심에서 그 반경 | 같음 |

역 범위는 피터팬 모바일 웹 지도에서 역 마커를 누른 결과와 같다 (신림역 953건, 2026-12-23). 동은 그 동 전체다 (신림동 약 2,000건). 같은 이름의 동이나 이름이 맞지 않는 후보가 여럿이면 `REGION_AMBIGUOUS` 로 후보를 보이니 하나를 골라 다시 부른다. 그 후보 중 이름이 같은 역(`양평` 의 `양평역` 둘)은 노선이 붙고, 이름 대신 `hint` 대로 좌표로 찾는다 (노선이 붙은 이름은 받지 않는다). 동은 `'강남구 신사동'` 처럼 구 이름을 앞에 붙이면 그 구의 동으로 찾고, 시·도는 `서울시`·`경북` 같은 줄임말을 앞에 붙여도 된다. `candidates` 는 앞의 10곳만 싣고 `candidate_count` 는 자르기 전 수다 (수를 모르면 `null`). 잘렸으면 `hint` 끝이 더 긴 이름으로 찾거나 `search locations '<이름>' --limit 100` 으로 더 보라고 알린다 (시·도·구를 붙여 마지막 낱말로 찾은 후보면 그 낱말이다. 번호 없는 후보뿐이면 이 덧말이 없다). 피터팬이 주소를 모르는 동처럼 후보 이름이 검색어와 똑같아 이름으로는 고를 수 없으면 `hint` 가 `search locations` 결과의 좌표를 `--lat/--lng` 로 주라고 알린다. 이름이 같은 곳(대표로 같은 이름 역 `양평역`)은 `candidates` 에 노선이 붙고(`"양평역 (5호선)"`) `hint` 대로 `search locations` 결과의 좌표를 `--lat/--lng` 로 준다 (역 범위에 맞추려면 `--radius 0.7`). 피터팬이 같은 이름의 곳을 번호 없이 함께 주면 jibsa 는 그곳으로 찾을 수 없어 `REGION_AMBIGUOUS` 로 알리니, `hint` 대로 찾던 곳이 아니면 `--lat/--lng` 로 찾는다. 같은 이름이 번호 없이만 오면 `candidates` 는 그 이름들이고 `candidate_count` 는 `null` 이며, `search locations` 결과에도 없으니 `--lat/--lng` 로 찾는다. 구·시·도(`관악구`·`서울`)는 `REGION_NOT_SUPPORTED` 다 (`청구`·`동대구` 처럼 '역' 을 붙이면 역 이름인 것은 막지 않고 그 역 이름을 `hint` 로 알린다. `단구`(단구동)처럼 그 글자로 시작하는 동이 있어도 막지 않고 그 동 이름을 알린다). 앞에 시·도·구를 붙인 이름을 못 찾고 그 이름 전체로는 후보가 없을 때, 마지막 낱말과 같은 이름의 동이 있으면 그 동을 보인다 (`마포구 신사동` → 은평구·강남구 신사동). 역·대학은 시·구 없이 이름만 넣고 매물 주소를 확인한다 (`hint` 가 알린다. `관악구 신림역` → `신림역`, `서울 청구` → `청구역`). 그런 역·대학도 없으면 그 낱말로 시작하는 동을 보인다 (`강원도 단구` → 원주시 단구동). 법정동이 아닌 이름(`역삼1동`)은 `REGION_NOT_FOUND`(위에서 말한 대로 이름이 다른 후보가 여럿이면 `REGION_AMBIGUOUS`) 와 법정동 힌트다 (후보가 하나면 그 이름도 함께 알린다). 아파트가 이름을 못 찾아 `REGION_NOT_FOUND` 이면 `hint` 끝에 `search locations` 의 `complexes.items[].complex_id` 를 `--complex` 로 주라고 알린다. 이름과 `--lat/--lng` 를 함께 주면 `INVALID_ARGUMENT` 다.

반경은 반경을 덮는 사각형으로 받아 반경 밖을 빼고 뺀 수를 `notes` 의 `[제외]` 로 알린다. 이때(대학·좌표·`--radius`, 아파트 역) `total` 은 사각형 안의 수라 어림값이고 `total_approximate` 가 `true` 다. 동·역 범위 검색은 피터팬이 센 수 그대로이고 `false` 다 (피터팬이 수를 주지 않거나 틀리게 준 경우는 [매물 검색 반환값](#2-search-listings-room--원룸투룸-매물-찾기)). 반경 안인지 가르려면 좌표가 필요해 좌표를 주지 않은 매물은 빼고 알린다. `[범위]` 는 반경을 정하지 않은 동(모든 유형)과 역(`apt` 를 뺀 유형의 피터팬 역 범위, `apt` 의 역 반경 0.7km)에만 붙는다. 대학·좌표(기본 반경 1km)와 `--radius` 를 준 검색은 `scope`(`"37.4842, 126.9297 반경 1km"`)가 범위를 알린다.

## 조회 한도

매물 검색의 `--limit` 은 기본 50·최대 200이다. 피터팬은 한 쪽에 50건씩 주고 요청은 쪽마다 1회다. 더 있으면 `[일부]` 가 알리고 `next` 로 이어 받는다 (같은 컴퓨터·같은 jibsa 버전에서 하루 동안). 받은 뒤 뺀 매물(반경 밖·광고·다시 온 같은 매물 등)은 다음 쪽을 받아 채우지만, 한 번 부를 때 받는 쪽 수 상한(8쪽)을 다 쓰면 `returned` 가 `--limit` 보다 적을 수 있다 (아파트 지도에서 광고가 26건 이상이면 8쪽으로 `--limit 200` 에 못 닿는다. 그때도 더 있으면 `[일부]` 가 알리고 `next` 로 이어 받는다). `search locations` 는 종류마다 기본 10·최대 100이다. 요청 간격은 0.5초, 분당 60회다 ([요청 제한](https://github.com/Rukkakka/jibsa/blob/main/docs/common.md#요청-제한과-limits)).

## 출력 읽기

| 필드 | 용도 |
| --- | --- |
| 매물 `id` | `listing` 에 그대로 전달 (숫자) |
| `complexes.items[].complex_id` | `search listings apt --complex` |
| `total`·`total_approximate`·`returned`·`limit`·`has_more`·`next` | 목록 결과의 페이지 칸. 목록은 `items` ([공통 사용 규칙](https://github.com/Rukkakka/jibsa/blob/main/docs/common.md#결과-틀)) |
| `region` · `scope` · `radius_km` | 찾은 위치와 범위 |
| `notes` | 범위·제외·일부 안내 |
| `url` | 원 사이트(피터팬 매물 페이지)에서 확인·문의 |

## 소스별 반환 필드와 해석

| 조회 | 필드 | 뜻 |
| --- | --- | --- |
| 매물 목록·상세 | `price_manwon` · `deposit_manwon` | 매매는 `price_manwon` 이고 보증금·월세 키는 없다. 전세는 `deposit_manwon` 만, 월세·단기임대는 `deposit_manwon` + `rent_manwon` 이다 |
| 매물 목록·상세 | `manage_cost_manwon` | `0` 은 관리비 없음, `null` 은 모름이다. 월세에 더하기 전에 `null` 인지 본다. `0` 이어도 전기·가스 같은 공과금이나 사용량만큼 내는 관리비는 따로 낼 수 있다 |
| 매물 목록·상세 | `area_m2` · `supply_area_m2` | 전용·공급(㎡). 피터팬이 공급면적을 모르면 `supply_area_m2` 가 `null` 이다 |
| 매물 목록·상세 | `floor` | `"5"`, `"지하1"`, `"반지하"`, `"저층"`·`"중층"`·`"고층"` (집주인이 층을 숨긴 매물). 이 표기로 바꿀 수 없는 글자는 피터팬이 준 그대로 |
| 매물 목록 | `section` | 피터팬 웹 목록 묶음 이름. 묶음 순서가 곧 결과 순서다 |
| 매물 목록·상세 | `deal_type` | `"직거래"`(집주인이 직접 올린 매물)·`"중개거래"` |
| 매물 목록·상세 | `complex_name` | 아파트에만 있는 단지 이름 (다른 유형은 키가 없고, 아파트인지 모르면 `null`) |
| 상세 | `residence_type` | 건축물 용도 (`"단독주택"`, `"공동주택"`, `"제2종 근린생활시설"` ...) |

## 매물 해석 시 주의사항

원룸·투룸 목록에는 원룸형 오피스텔·아파트가 섞이고, 아파트 지도 목록에는 방 수가 1~3개 이상인 매물이 다 나온다. 피터팬의 분류를 다시 거르지 않으니 `property_type`·`room_type`·상세의 `residence_type` 으로 본다. 한 번 받은 결과 안에서는 같은 매물이 `section` 이 다른 묶음에 다시 나오지 않는다 (`--next` 로 나눠 받은 결과끼리는 겹칠 수 있다).

`registered_date` 는 피터팬이 지금 노출을 시작한 날이라 처음 올린 날이 아니다 (오래전에 올린 매물을 다시 노출한 것일 수 있다). 계약 전에는 `url` 의 피터팬 매물 페이지에서 거래 상태·조건을 확인한다.
