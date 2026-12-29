# 공통 CLI 사용 규칙

[설치](https://github.com/Rukkakka/jibsa/blob/main/README.md) · [LLM 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/llm.md) · [당근](https://github.com/Rukkakka/jibsa/blob/main/docs/daangn.md) · [네이버](https://github.com/Rukkakka/jibsa/blob/main/docs/naver.md) · [직방](https://github.com/Rukkakka/jibsa/blob/main/docs/zigbang.md) · [다방](https://github.com/Rukkakka/jibsa/blob/main/docs/dabang.md) · [피터팬](https://github.com/Rukkakka/jibsa/blob/main/docs/peterpanz.md)

## 출력 규칙

- 결과는 stdout 에 JSON 하나이고 맨 위는 늘 `notes` 와 `result` 둘이다 ([결과 틀](#결과-틀)). 터미널이면 들여쓰기, 파이프면 한 줄 (`--pretty` / `--compact` 로 강제)
- 소수점 아래가 없는 숫자는 정수로 쓴다 (`1000.0` 이 아니라 `1000`). 같은 필드도 값에 따라 `1000` 과 `24.2` 처럼 섞여 나온다
- 매물 목록 명령(직방 `room`·`apt`·`store`·`stay`·`--complex` 와 `catalog`, 네이버 `search listings`, 당근 `search listings`·`search commute`·`region-popular-listings`, 다방 `search listings` 의 `room`·`villa`·`officetel`·`apt`·`--complex` 와 `region-popular-listings`, 피터팬 `search listings` 의 `room`·`villa`·`officetel`·`store`·`apt`·`--complex`)은 `--fields id,deposit_manwon,rent_manwon` 처럼 매물마다 낼 필드만 고를 수 있다. 결과의 매물 키 이름을 쉼표로 주고, `id` 와 묶음 필드(네이버 중복 묶음의 `realtor_count`·`asking_range`, 직방 아파트 묶음의 `mixed_prices`·`catalog_id`·`listing_ids`·`realtor_count`·`listing_kind`, 직방 상가의 공실 표시 `vacant_section`)는 늘 나온다. 고르지 않은 필드는 키가 없으니 이때는 키 없음을 해당 없음으로 읽지 않는다. `result.items` 의 매물(통근 검색은 역마다의 `items`)만 거르고 페이지 칸(`total`·`total_approximate`·`returned`·`limit`·`has_more`·`next`)과 `notes` 는 그대로이며, 어느 명령에도 없는 필드 이름은 요청 전에 `INVALID_ARGUMENT` 로 막는다. 다른 명령에만 있는 필드(직방 상가에만 있는 `key_money_manwon`(권리금)을 `search listings room` 에)는 결과에서 빠지고 `notes` 에 이 명령의 매물 필드를 알린다
- 같은 뜻의 칸은 소스가 달라도 같은 이름이다. 거래별로 묶은 값은 영어 거래 키 객체(`{"sale": …, "jeonse": …, "wolse": …}`, 키는 `sale`=매매·`jeonse`=전세·`wolse`=월세·`short_term`=단기임대·`yeonse`=연세, 직방 평형 추이 탭만 `jeonse_wolse`=전월세이고 `trade_type`·`--trade` 값은 한국어 그대로, 그 거래에 해당 없으면 키가 없고 모두 없으면 `{}`), 범위는 `{"lowest": …, "highest": …}` 객체, 날짜 칸은 `_date`(`YYYY-MM-DD`)·`_month`(`YYYY-MM`)·`_year`(숫자). `_date`·`_month` 칸과 입주일은 소스가 준 값을 날짜로 읽지 못하면 `null` 이고 `notes` 의 `[참고]` 가 칸과 원래 글자를 알린다 (`_year` 는 들지 않는다. 같은 칸은 한 줄로 모여 출력에 남은 항목의 건수와 예를 보이고, `--fields` 로 고르지 않은 날짜 칸은 안내가 없다), 퍼센트는 `_percent`(0~100)다. 옛 이름으로 칸을 읽던 곳은 [옛 이름 → 새 이름 표](https://github.com/Rukkakka/jibsa/blob/main/docs/field-renames.md)로 고친다
- 매물 필드에 값이 없을 때는 의미에 따라 다르게 나타낸다

  | 상태 | 표현 | 예 |
  |---|---|---|
  | 해당 없음 (그 거래·조회에 원래 없는 항목) | **키를 뺀다** | 월세의 `price_manwon`, 매매의 `deposit_manwon`·`rent_manwon`, 당근 연세의 `rent_manwon`, 검색 중심이 없는 조회와 상세 조회의 `distance_km` (중심이 있는 검색에서 거리를 모르면 `null`) |
  | 모름 (해당은 되지만 소스가 알려 주지 않음) | **`null`** | 당근 목록의 `manage_cost_manwon`·투룸 이상 `room_type`, 네이버 목록의 `room_type`, 네이버 상세에서 교통 정보가 없는 매물의 `nearby_stations`·`bus_routes`, 단지가 없는 매물의 `schools` |
  | 알려 줬는데 비어 있음 | `[]` | 옵션이 하나도 없는 매물의 `options` |
- 지역이 모호하거나(같은 이름이 여러 곳) 너무 넓으면(시·도·구 단위), 또는 가격 조건으로 거래 유형을 좁혔으면 `notes` 로 안내한다. 안내할 게 없으면 `notes` 는 `[]` 이다
- 결과에 1억(`10000` 만원) 이상 금액이 있으면 `notes` 끝에 그 결과의 값으로 억 환산 예시를 붙인다 (`[참고] 금액은 만원 단위입니다: 440000 = 44억 원, 119700 = 11억 9,700만 원`). 1억 이상 정수 금액이 없고 소수 금액뿐이면(원 단위 평균을 만원으로 바꾼 값 등) 가장 큰 소수 값 하나를 원까지 풀어 쓴다 (`123456.78 = 12억 3,456만 7,800 원`). 사용자에게 억으로 옮길 때 이 예시대로 자리를 맞춘다
- `notes` 의 안내는 앞에 종류가 붙는다: `[일부]` 더 받을 결과가 있다, `[범위]` 찾은 범위가 요청과 다르다(동 경계·반경 밖·주변 동·다른 지역), `[제외]` 받은 것 중 뺀 매물·후보가 있다, `[모호]` 같은 이름이 여러 곳이라 하나를 골랐다, `[거래]` 거래 유형을 짐작해 좁혔다, `[실패]` 덤 조회가 실패했거나 대체 경로로 찾았다 (응답 형식이 바뀌어 읽지 못했거나 사이트가 요청을 거절(4xx)했거나 응답을 브라우저에서 읽지 못하게 막은(CORS) 덤은 안내에 'jibsa 업데이트가 필요할 수 있습니다' 가 들어가고, 요청 제한·서버 오류·연결 실패에는 붙지 않는다. 프록시 오류·인증서 확인 실패로 실패한 덤은 '잠시 뒤 다시' 대신 프록시 설정·인증서 설치 안내가 붙고 업데이트 안내는 붙지 않는다 (주된 조회의 같은 에러 `hint` 를 줄인 문구). 덤 조회가 있는 소스 모두 같다 (피터팬은 덤 조회가 없고, 피터팬의 `[실패]` 는 매물 목록을 다 받지 못했다는 뜻이다)), `[참고]` 그 밖에 읽을 때 알 것
- 사이트가 보낸 객체 목록(매물·단지·거래·평형 등) 안에 빈 항목(null)이 섞여 오면 jibsa 는 그 항목을 빼고 읽고 빼면 언제나 `[제외]` 로 알린다 (`… 목록에 빈 항목 N개가 와서 빼고 읽었습니다`). 빼서 알 수 없게 된 값은 `null`(모름)이다: 그 목록으로 계산한 합계·수·순위·예약 가능 여부처럼 0 이나 없음으로 읽으면 안 된다. 계산한 값이 있으면 그 값이 `null` 이라고 밝히는 자세한 안내가 붙는다. 어느 목록인지 말하지 않는 공통 안내 한 줄은 명령 전체에서 뺀 항목이 있으면 늘 붙는다: 자리별 안내가 없으면 `[제외] 직방 응답의 목록에 빈 항목 N개가 와서 빼고 읽었습니다. jibsa 업데이트가 필요할 수 있습니다`, 있으면 `[제외] 직방 응답 전체에서 뺀 빈 항목은 모두 N개입니다 (위 안내의 것과 겹칠 수 있습니다). jibsa 업데이트가 필요할 수 있습니다` 다 (N 은 명령 전체에서 뺀 수의 합이라 자리별 안내의 수와 세는 기준이 다르다). 안내 끝의 'jibsa 업데이트가 필요할 수 있습니다' 는 사이트 응답이 바뀌었다는 신호다
- 목록 결과의 `has_more` 가 `true` 이면 `notes` 의 `[일부]` 가 더 받는 법을 알린다 ([결과 틀](#결과-틀)). 이어 받을 수 있는 검색은 `next` 에 번호가 있다 (없으면 `null`). 같은 명령·지역·조건에 `--next <next>` 를 붙이면 받은 매물 다음부터 이어 받는다 (`--limit`·`--fields` 와, 그 명령에 있으면 `--details` 는 바꿀 수 있다). `next` 는 10자 번호이고, 어디까지 받았는지는 상태 폴더(`~/.cache/jibsa/next/`, `JIBSA_STATE_DIR` 로 변경)에 하루 동안 남는다. 하루가 지났거나 다른 컴퓨터·다른 jibsa 버전(업데이트 전)에서 받은 번호, 지역·조건이 다른 검색에 준 번호는 `INVALID_ARGUMENT` 로 막고, 조건이 다르면 `message` 에 어느 옵션이 다른지 적는다. `has_more` 가 `true` 인데 `next` 가 `null` 이면 이어 받을 수 없는 검색이라 `notes` 대로 `--limit` 을 늘리거나 조건을 좁혀 찾는다
- 가격 조건은 그 금액이 있는 거래에만 걸린다: 월세(`--rent-*`)는 월세·단기임대, 매매가(`--price-*`)는 매매, 보증금(`--deposit-*`)은 전세·월세·단기임대 (당근은 연세도. 연세 금액은 당근만 있는 `--yearly-rent-*`, [당근 연세](https://github.com/Rukkakka/jibsa/blob/main/docs/daangn.md#2-search-listings--현재-매물-찾기)). `--trade` 를 줬는데 가격 조건이 걸릴 거래 유형이 하나도 없으면(전세 + `--rent-max`, 매매 + `--deposit-max`) 서버가 조건을 무시해 조건 없는 결과가 나오므로 `INVALID_ARGUMENT` 로 막는다. 일부만 겹치면(`--trade 전세,월세 --rent-max 50`) 해당 거래에만 걸고 나머지는 그대로 둔다
- `--lat/--lng` 가 한국 밖이거나 둘 중 하나만 주면 `INVALID_ARGUMENT` 로 막는다
- 인자 하나에 공백과 옵션이 함께 들면(`'--complex 111515 --pyeong-id 8,9'`, `'대치동 --limit 5'`) 셸이 옵션을 나누지 않은 것이라 요청 전에 `INVALID_ARGUMENT` 로 막는다. 셸 변수에 옵션을 담아 넘길 때 생기며, zsh 는 따옴표 없는 `$VAR` 도 나누지 않는다. 옵션을 명령에 바로 쓰거나 zsh 는 `${=VAR}` 로 넘긴다. `guide` 의 절 이름(`'search listings --complex'`)은 막지 않는다
- 지역·장소·학교·단지 이름을 받는 명령은 따옴표 없이 띄어 쓴 이름(`송파구 신천동`, `역삼동 719-28`)을 한 이름으로 잇는다. 붙어 있는 낱말만 잇고, 옵션을 사이에 두고 떨어진 낱말은 잇지 않고 요청 전에 사용법 오류다 (`-t 원룸 오피스텔` 처럼 목록 옵션에 값을 띄어 쓴 실수를 지역 이름으로 읽지 않는다). 목록 옵션 값 바로 뒤에 그 옵션의 값을 띄어 쓰면(`-t 원룸 오피스텔 역삼동`) 지역 이름으로 읽혀 조건이 빠지므로 요청 전에 막고 쉼표로 이으라고 알린다. 남는 낱말은 `INVALID_ARGUMENT` 이고 hint 가 붙여 쓰기·따옴표·쉼표를 알린다. 옵션 값은 잇지 않는다 (당근 `--station`·`--university`·`--address` 만 예외, [당근 옵션 읽는 법](https://github.com/Rukkakka/jibsa/blob/main/docs/daangn.md#옵션-읽는-법)). ID 만 받는 명령(`listing` 등)은 잇지 않아 인자가 남으면 `INVALID_ARGUMENT` 다
- 숫자 범위(`--area-min/max` 등)의 하한이 상한보다 크거나, 숫자 옵션(범위·`--radius`)에 `inf`·`nan` 을 주면 모든 소스가 요청 전에 `INVALID_ARGUMENT` 로 막는다
- 에러는 **항상** stderr 에 `{"error": {"code", "message", "hint", ...}}` JSON 으로 쓴다. 사용법 오류(없는 옵션·잘못된 값·인자 누락)도 마찬가지
- **금액은 소스와 무관하게 전부 만원 단위**로 정규화 (`price_manwon`, `deposit_manwon`, `rent_manwon`, `manage_cost_manwon`, 당근 연세 `yearly_rent_manwon`). 네이버 원본은 원 단위라 환산한다
- 금액은 반올림 없이 원 단위까지 정확한 값이다 (375,700원 → `37.57`. 웹은 줄여 보여 줄 수 있다). jibsa 가 계산하는 평균·변동액도 원 단위까지 낸다

| exit code | 뜻 | 출력 |
|---|---|---|
| 0 | 성공 (`--help`, 인자 없이 실행 포함) | stdout 에 결과 JSON (도움말·`jibsa guide`·`jibsa --version` 은 텍스트) |
| 1 | 실행 중 에러 (`LISTING_UNAVAILABLE`, `NOT_FOUND`, `RATE_LIMITED`, `REGION_NOT_FOUND`, `REGION_AMBIGUOUS`, `REGION_NOT_SUPPORTED`, `UPSTREAM_ERROR`, `NETWORK_ERROR`, `PARSE_ERROR`, `BROWSER_UNAVAILABLE`, `BROWSER_INSTALL_FAILED`, `INTERNAL_ERROR`) | stderr 에 에러 JSON |
| 2 | 입력 오류 (`INVALID_ARGUMENT`) | stderr 에 에러 JSON |
| 130 | 인터럽트로 중단 (`INTERRUPTED`, Ctrl+C·SIGINT) | stderr 에 에러 JSON |

## 결과 틀

모든 명령의 stdout JSON 은 맨 위가 `notes`(안내 목록, 없으면 `[]`)와 `result` 둘이다. 에러는 이 틀이 아니라 stderr 의 `{"error": {...}}` 다. 한 건을 돌려주는 상세(`listing`·`complex` 등)는 `result` 안이 그 한 건의 칸이고, 목록을 돌려주는 명령은 `result` 안에 페이지 칸 여섯과 목록 `items` 를 가진다. `result` 안 순서는 페이지 칸 여섯 → 그 명령의 다른 칸(`region` 등) → `items` 맨 끝이다. 목록 칸 이름은 소스·명령과 상관없이 `items` 하나다.

| 칸 | 뜻 |
| --- | --- |
| `total` | 같은 조건에 맞는 전체 수. 아는 값은 실제 값이고, 모르면 `null` 이다 (소스가 전체 수를 주지 않고 끝까지 받지도 않았을 때, 조회 실패, 응답 목록에 빈 항목이 섞여 빼고 읽어 셀 수 없을 때). jibsa 가 받은 뒤 거른 항목(거래 불가·ID 없음 등)은 `total` 에 센다 |
| `total_approximate` | `true` 면 `total` 이 대략의 수다 (`notes` 의 '약 N건' 과 같은 경우. 지도 사각형 안 수, 서버가 자른 수). 정확히 센 수이거나 `total` 이 `null` 이면 `false` |
| `returned` | 이 출력의 `items` 수 |
| `limit` | 그 명령의 `--limit` 값. `--limit` 옵션이 없는 명령은 `null` |
| `has_more` | `true` 는 같은 조건으로 소스가 더 줄 수 있는 결과를 받지 않았거나 잘랐다는 뜻이고 `notes` 에 `[일부]` 안내가 있다. `false` 는 소스가 더 주지 않거나(마지막 쪽, 더 달라는 인자가 없는 API 의 한도, 웹 순위의 끝) 전부 받았다는 뜻이다. `null` 은 소스가 더 주는지 모른다는 뜻이다 |
| `next` | 이어 받기 번호 (`--next` 에 넣는다). 이어 받을 수 없으면 `null` |

`has_more` 가 `false` 여도 사이트에 더 있을 수 있다. 사이트가 한 번에 주는 수에 한도가 있는 목록(당근 대학 후보 100곳·역 후보 50곳·유치원 20곳, 다방 `search locations` 종류마다 50곳 등)은 한도까지 받으면 `total` 이 받은 수라 `returned` 와 같고(`--limit` 으로 자르지 않았다면) `has_more` 는 `false` 이며, `notes` 의 `[참고]` 가 그 이상 주지 않는다고 알린다. `total` 이 `returned` 보다 큰데 `has_more` 가 `false` 인 것은 jibsa 가 받은 뒤 뺀 항목(위치 없는 캠퍼스·역·후보, 거래할 수 없는 매물 등. `total` 에는 세고 `[제외]` 가 이유를 알린다)이 있거나, 네이버·직방·피터팬이 센 수보다 적게 줘 `[참고]`(예: '네이버가 센 수는 N건이지만 더 주지 않아 받은 M건까지입니다')가 알릴 때다. `has_more` 가 `true` 면 `notes` 에 `[일부]` 안내가 붙고, 문구는 명령마다 다르다 (예: 다방 단지 매물·인기 매물·매물 검색, 직방 단지 매물·단기임대·상가는 `total` 이 `null` 이어도 `[일부]` 가 '전체 수는 셀 수 없었고 …' 로 나온다). `null` 은 0 이나 없음이 아니라 모름이다. 결과 안에 목록이 또 있는 명령(당근 통근 검색의 역마다 매물, 네이버 `school --assigned-complexes` 의 `assigned_complexes`, 직방·다방·당근·피터팬 `search locations` 의 칸마다)은 그 자리에도 같은 작은 틀(페이지 칸 여섯 + `items`)이 있다. 보조 목록(직방 `catalog` 의 `public_prices`, 네이버 `real-price` 의 `price_per_pyeong_trades`·`nearby_trades`, 상세의 `pyeongs`·`schools` 등)은 이름과 모양이 그대로다. 명령마다 달라지는 값(전체 수를 주지 않는 목록의 `total`, `limit` 이 `null` 인 명령, 한도 때문에 `false` 인 곳)은 그 명령의 절에 있다.

## 반환값을 읽을 때

`id`는 해당 소스의 `listing`에 그대로 넘긴다. 금액은 모두 만원, 면적은 기본 전용면적 ㎡다. `notes`는 조회 범위·제한·조건 해석을 설명하므로 결과와 함께 읽는다. `null`을 0이나 “없음”으로 해석하지 않는다. 관리비가 모르면 월세와 합산하지 말고 상세에서 확인한다.

목록은 매물을 고르는 데 필요한 가격·면적·층·주소·거래 유형·거리 등을, 상세는 방·욕실·관리비·입주·주차·옵션 등 구조화 정보를 제공한다. 사진·매물 설명 본문·중개사 연락처·매물 좌표는 제공하지 않는다. 위치 검색의 지역 후보 좌표는 매물 좌표와 다르다. 매물 확인·사진·문의·계약은 `url`의 원 사이트에서 한다.

현재 매물과 실거래가·시세·단지 정보를 구분한다. `cancelled: true`인 실거래는 취소된 거래이므로 시세·평균에서 제외한다. `renewal: true`는 갱신 계약이라 새 계약과 가격 차이가 날 수 있다. 학교 배정은 교육청 자료 기준이므로 실제 배정은 교육청 학구도 안내에서 확인한다. 후기 본문은 제공하지 않으며 후기 수로 내용을 추측하지 않는다.

### 공통 매물 필드

| 필드 | 의미 |
| --- | --- |
| `source`, `id`, `url` | 소스·매물 ID·원 사이트 확인 링크 |
| `trade_type`, `property_type`, `room_type`, `title` | 거래·매물 유형·방 구조·제목. `property_type` 은 소스가 유형을 주지 않으면 `null` 이다 (지금은 당근만) |
| `price_manwon`, `deposit_manwon`, `rent_manwon`, `manage_cost_manwon` | 거래에 해당하는 매매가·보증금·월세·관리비(만원) |
| `yearly_rent_manwon` | 당근 제주 연세(`trade_type: 연세`)의 1년치 금액(만원). 월세가 아니고, 연세 매물에는 `rent_manwon` 이 없다. 다른 거래·소스에는 키가 없다 |
| `area_m2`, `area_pyeong` | 전용면적 ㎡·평 |
| `floor`, `floor_number`, `building_floor` | 해당 층·그 층의 숫자·전체 층수. `floor` 는 `"3"`·`"지하1"`·`"반지하"`·`"저층"`·`"중층"`·`"고층"`·`"옥탑"` 처럼 오고, `floor_number` 는 지상 양수·지하 음수다 (`"지하1"` → `-1`). 반지하·저층처럼 몇 층인지 모르면 `floor_number` 는 `null` |
| `address`, `distance_km` | 지번 주소·검색 중심까지 거리. 주소 상세도와 거리 제공 여부는 조회 모드별로 다름. 결과가 거리순이 아닌 검색도 있어 가까운 매물은 이 값으로 고른다. 반경으로 거르는 검색은 대개 출력한 `distance_km`(km, 소수 둘째 자리)로 반경 안·밖을 가르고 `total`·반경 밖 안내도 같은 기준이다 (다른 기준과 반경 밖 매물을 주는지는 소스 문서). 거리를 모르는 매물(`null`)은 반경 안으로 세지 않는다 |
| `registered_date`, `approved_date` | 등록일·사용승인일 (`YYYY-MM-DD`). 소스가 알려 주지 않으면 `null` |
| 상세 방·시설 | `room_count`, `bathroom_count`, `direction`, `move_in`, `parking`, `has_elevator`, `options` 등 |
| `move_in`, `parking` | 입주 가능일은 모든 소스가 `"2026-10-24"`·`"즉시입주"`, 협의할 수 있으면 뒤에 `" (협의 가능)"`. 직방은 중개사가 쓴 다른 덧붙임을 직방 웹처럼 그대로 괄호로 붙인다 (`"즉시입주 (입주협의)"`·`"즉시입주 (현세입자 빠른협의)"`·`"즉시입주 (계약일로부터 일주일)"`). 네이버 `listing` 만 이내입주·이후입주에 날짜 뒤 `이내`·`이후`(`"2026-12-01 이내"`·`"2026-12-01 이후"`, 연월만 오면 `"2026-12 이내"`)를 쓰고, 날짜 지정 매물에 연월만 오면 `"2026-12"` 로 낸다. 달 단위로 정한 매물은 네이버와 피터팬이 `"2026-11 초순"`(중순·하순도)으로 낸다. 다른 소스는 같은 뜻의 문구에서 날짜만 남긴다. 날짜로 읽을 수 없는 글자는 직방·다방·당근·피터팬이 받은 글자를 내지 않고 `null` 로 내며(협의할 수 있다고 따로 줘도 `null`) `notes` 의 `[참고]` 가 `입주일` 로 원래 글자를 알린다. 네이버 `listing` 은 읽지 못한 날짜를 넣지 않고(협의할 수 있으면 `"협의 가능"`, 아니면 `null`) `[참고]` 가 입주 유형과 원래 글자를 알린다. 당근은 입주일이 오늘이거나 지난 날이면 `"즉시입주"` 이고 그때는 협의를 붙이지 않는다. 날짜 없이 협의만 있으면 네이버는 `"협의 가능"`, 당근은 `null` 이다 (당근 웹은 그 줄을 그리지 않는다). 주차는 모든 소스가 `"가능"`·`"불가"`, 대수가 있으면 `"가능 (총 4대)"` 처럼 괄호로 붙는다. 다만 네이버 `listing` 의 아파트·오피스텔·재건축·분양권은 가능·불가 없이 단지 대수 `"단지 전체 12602대 (세대당 1.32대)"` 를 낸다 ([네이버 `parking`](https://github.com/Rukkakka/jibsa/blob/main/docs/naver.md#소스별-반환-필드와-해석)) |
| 상세 관리비·교통 | `manage_cost_includes`, `nearby_stations` 등. 소스별 추가 필드는 해당 문서 참고 |

입주·주차·역 설명에 작성자가 입력한 문구가 포함될 수 있다. 목록과 상세에서 제공하는 주소·필드는 다르며 상세에 거리처럼 해당하지 않는 키는 없다.

## JSON 응답 예시

아래는 가상 ID·값으로 만든 **필드 발췌 예시**다. 전체 스키마가 아니며 실제 응답의 다른 필드는 생략했다. 숫자 ID·`next` 값은 실제 조회에 사용하지 않는다.

### 매물 목록

```json
{
  "notes": ["[일부] 조건에 맞는 매물이 40건 있고, 그중 검색 중심에서 가까운 순으로 1건만 보여 줍니다. 이어 보려면 같은 명령에 --next <결과의 next 값> 을 붙이세요"],
  "result": {
    "total": 40,
    "total_approximate": false,
    "returned": 1,
    "limit": 1,
    "has_more": true,
    "next": "0000000001",
    "items": [
      {
        "source": "daangn",
        "id": "9000001",
        "trade_type": "월세",
        "deposit_manwon": 1000,
        "rent_manwon": 70,
        "manage_cost_manwon": null,
        "floor": "반지하",
        "floor_number": null,
        "building_floor": "5"
      }
    ]
  }
}
```

관리비 `null`은 0이 아니다. 월세에 해당하지 않는 `price_manwon`은 키가 없다. 다음 매물은 같은 명령에 `--next 0000000001` 을 붙여 받는다.

### 매물 상세

```json
{
  "notes": [],
  "result": {
    "source": "daangn",
    "id": "9000001",
    "trade_type": "월세",
    "room_count": 1,
    "manage_cost_manwon": 5,
    "options": []
  }
}
```

상세는 목록과 달리 `result` 가 매물 객체 자체이고 페이지 칸이 없다. 위의 `options: []`는 알려진 옵션 목록이 비어 있다는 뜻이다.

### 실거래 목록

```json
{
  "notes": [],
  "result": {
    "total": 1,
    "total_approximate": false,
    "returned": 1,
    "limit": 120,
    "has_more": false,
    "next": null,
    "complex_id": "9000002",
    "trade_type": "매매",
    "items": [
      {
        "trade_date": "2026-09-01",
        "price_manwon": 50000,
        "cancelled": true
      }
    ]
  }
}
```

당근 실거래 형식의 발췌다. `cancelled: true`인 거래는 현재 계약 가능한 매물이 아니며 시세 계산에서 제외한다. 네이버 등 소스별 `result` 안 필드는 해당 문서를 따른다.

### 에러

```json
{
  "error": {
    "code": "INVALID_ARGUMENT",
    "message": "지원하지 않는 옵션 값입니다",
    "hint": "해당 명령의 --help로 허용값을 확인하세요"
  }
}
```

에러는 stderr에 출력한다. 실제 `message`·`hint`는 상황에 따라 달라지며, `source`·`retry_after_seconds` 등 추가 키도 오류 종류에 따라 달라진다.

## 에러 대응

에러의 `code`와 `source`, `hint`를 읽는다. 소스 명령은 그 소스 요청만 써서, 에러도 늘 그 명령의 소스에서 난다.

| 코드 | 발생 조건 | 대응 |
| --- | --- | --- |
| `INVALID_ARGUMENT` | 필수 인자 누락, 범위·허용값 위반, 지원하지 않는 옵션 조합, 값 하나만 받는 옵션을 두 번 줌 (`한 번만 받는 옵션이 두 번 왔습니다: --trade`, 요청 전에 막는다) | 해당 명령의 `--help`와 옵션 표 확인. 두 번 준 옵션은 한 번만, 값을 하나로 해서 다시 부른다 (여러 값을 받는 옵션은 `--help` 에 '반복' 이나 '쉼표' 로 적혀 있다) |
| `REGION_NOT_FOUND` | 이름이나 좌표에 해당하는 지역을 찾지 못함 | 구체적인 주소 또는 좌표 사용 |
| `REGION_AMBIGUOUS` | 같은 이름의 지역·주소, 단지 이름, `○가` 로 나뉜 동의 앞 이름(`성수동` → `성수동1가`·`성수동2가`), 같은 이름의 역, 이름이 맞지 않는 역·동의 후보가 여러 곳 | `candidates`·`hint` 를 확인한다. 같은 이름의 지역은 시·구를 붙이고, `○가` 동이면 그 동 하나로, 단지 이름이면 후보의 단지 번호로, 후보에 `--lat/--lng` 가 붙은 역이면 그 좌표로 다시 부른다 |
| `REGION_NOT_SUPPORTED` | 소스가 해당 지역을 다루지 않음 | 다른 소스 또는 주변 지역 조회 |
| `NOT_FOUND` | 단지·학교·평형·동 등 조회 대상 없음 | 이전 검색 결과의 ID와 후보 확인 |
| `LISTING_UNAVAILABLE` | 삭제·만료·거래 완료·숨김 등 현재 거래 불가 | 다른 소스에서 받은 ID 면 그 소스의 명령으로 부르고, 아니면 해당 매물 제외 후 다시 검색 |
| `RATE_LIMITED` | 로컬 요청 예산 초과 또는 429 이후 쿨다운. 사이트가 429 와 60초 넘는 `Retry-After` 를 주면 재시도하지 않고 이 에러로 멈춘다 | `retry_after_seconds`가 있으면 해당 시간만큼 대기. 없으면 `hint`와 `jibsa limits` 확인 |
| `NETWORK_ERROR` | 연결·타임아웃 등 전송 실패. 사이트 첫 화면 문서가 40초 안에 오지 않은 경우, 프록시 설정 문제(`hint` 가 프록시 설정을 가리킨다), 브라우저가 사이트 인증서를 믿지 못한 경우(`hint` 가 인증서를 OS 에 설치하라고 안내한다)도 포함 | 네트워크 상태 확인 후 재시도. 프록시·인증서 문제면 다시 불러도 같으니 설정을 고친다 |
| `UPSTREAM_ERROR`, `PARSE_ERROR` | API 거절·응답 구조 변경·파싱 실패. 사이트 첫 화면의 차단 응답(401·403·451 이면 `blocked: true`)이나 보안 확인 화면 같은 다른 주소로 넘어간 경우, 사이트가 응답을 브라우저에서 읽지 못하게 막은 경우(CORS), 첫 화면이 재시도 뒤에도 서버 오류(5xx)인 경우(`hint` 가 사이트 장애를 가리킨다)도 포함. 첫 화면이 아닌 사이트 API 가 재시도 뒤에도 502·503·504 를 주면(긴 `Retry-After` 없이) `hint` 가 `사이트 API 가 서버 오류(HTTP 503)를 줬습니다. 사이트 장애일 수 있으니 잠시 뒤 한 번만 다시 부르고, 같으면 다른 소스를 쓰세요` 다 (500 은 요청 모양이 틀려도 나서 스펙 변경 `hint` 다). 첫 화면이나 API 가 서버 오류(5xx)와 함께 60초 넘게 기다리라고 하면 다시 보내지 않고 바로 이 에러이고, `retry_after_seconds` 가 기다릴 초다. 그 시간 동안은 같은 소스의 다음 명령도 요청 없이 `details.reason: "server_wait"` 로 이 에러가 나고 `retry_after_seconds` 는 남은 초다. 명령 도중이면 대기를 건 덤 조회와 남은 덤 조회를 `[실패]` 로 알리고(남은 것은 요청하지 않는다. 안내가 기다릴 초를 말한다) 받은 결과는 돌려준다 | 힌트 확인, 다른 소스 사용 또는 버전 갱신. 사이트 장애면 버전 갱신 대신 잠시 뒤 다시, `blocked: true` 면 버전 갱신 대신 다른 소스. `retry_after_seconds` 가 있으면 그 초가 지난 뒤 다시 부르고 그사이 다른 소스를 쓴다 |
| `BROWSER_UNAVAILABLE` | 요청을 보낼 Chromium 이 없거나(설치·업데이트 뒤 미설치), 리눅스에서 시스템 라이브러리가 없거나, jibsa 설치가 깨져 브라우저 드라이버를 실행하지 못하거나, 그 밖의 이유로 띄우지 못함(`message` 에 원인). 모든 소스가 같은 이유로 실패한다 | 다른 소스로 돌지 말고 `hint` 대로 `jibsa install-browser` (리눅스 라이브러리는 안내된 `sudo` 명령, 드라이버 실행 실패는 jibsa 재설치)를 사용자에게 안내 |
| `BROWSER_INSTALL_FAILED` | `jibsa install-browser` 가 Chromium 을 내려받지 못함. 원인(네트워크·권한 등)은 에러의 `output` | 네트워크(회사망·프록시 차단 등)면 확인 후 다시 실행, 권한 오류(`PermissionError` 등)면 보안 프로그램 차단이나 깨진 설치라 jibsa 재설치를 사용자에게 안내 |
| `INTERNAL_ERROR` | 처리하지 못한 실행 오류 | 에러 내용을 보존해 원인 확인 |
| `INTERRUPTED` | Ctrl+C 등 호출 중단 | 필요하면 같은 명령을 다시 실행 |

## 요청 제한과 `limits`

모든 jibsa 프로세스가 소스별 상태 파일(`~/.cache/jibsa/ratelimit/<source>.json`, `JIBSA_STATE_DIR` 로 변경)을 공유한다. 그래서 LLM 이 명령을 연달아 실행해도 간격이 지켜진다.

| 소스 | 요청 간격 | 분당 상한 | 429 후 쿨다운 |
|---|---|---|---|
| 직방 | 0.2초 | 120 | 2분 |
| 당근 | 0.5초 | 60 | 5분 |
| 네이버 | 1초 | 60 | 5분 |
| 다방 | 0.5초 | 60 | 5분 |
| 피터팬 | 0.5초 | 60 | 5분 |

- 슬롯이 날 때까지 기다리되, 60초 넘게 기다려야 하면 기다리지 않고 `RATE_LIMITED` (`reason: budget`) 를 낸다
- 429 를 받으면 쿨다운 동안 그 소스로 요청을 아예 보내지 않고 `RATE_LIMITED` (`reason: cooldown`, `retry_after_seconds`) 를 낸다. `Retry-After` 가 더 길면 그 값을 따른다
- 서버 오류(5xx)가 60초를 넘는 `Retry-After` 를 주면 재시도하지 않고 그 시간 동안 같은 소스로 요청을 보내지 않으며, 다음 명령은 `UPSTREAM_ERROR` (`reason: server_wait`, `status`, `retry_after_seconds`) 로 멈춘다 (명령 도중이면 대기를 건 덤 조회와 남은 덤 조회를 `[실패]` 로 알리고 안내가 기다릴 초를 말하며, 받은 결과는 돌려준다). `limits --reset` 이 지운다
- jibsa 는 사이트 화면을 연 Chromium 으로 요청한다. 화면을 처음 열 때(30분에 한 번) 그 화면이 스스로 부르는 사이트 API 와, 브라우저가 다른 출처 API 에 보내는 CORS 사전 요청(OPTIONS, 직방·당근·피터팬)도 요청 수에 든다. 사이트가 심은 쿠키는 `<상태 폴더>/browser/<source>.json` 에 남겨 다음 명령이 이어 쓴다 (로그인 쿠키가 아니다)
- `jibsa limits` 로 상태를 보고, `jibsa limits --reset naver` 로 초기화한다

```bash
jibsa limits
jibsa limits --compact
jibsa limits --reset daangn
```

`limits`는 네트워크 호출 없이 상태를 확인한다. `--reset`은 `zigbang`, `naver`, `daangn`, `dabang`, `peterpanz`를 반복 또는 쉼표로 받으며 선택한 소스의 로컬 상태를 초기화한다. 서버 차단을 해제하는 명령은 아니다.

| `result` 의 반환 필드 | 의미 |
| --- | --- |
| `state_dir` | 상태 파일 디렉터리 |
| `sources[].source` | 소스 이름 |
| `sources[].requests_last_minute` | 최근 60초 요청 슬롯 수 |
| `sources[].cooldown_remaining_seconds` | 남은 쿨다운 시간 |
| `sources[].server_wait_remaining_seconds` | 사이트가 정한 대기(서버 오류의 `Retry-After`)의 남은 시간 |
| `sources[].policy` | 간격·분당 상한·쿨다운·최대 대기·활성화 정책 |

상태 파일 권한·디스크 오류도 stderr 에러 JSON으로 반환한다. 상태 폴더에 쓸 수 없으면(권한, 쓰기를 막은 샌드박스) 모든 소스가 `INTERNAL_ERROR` 로 실패하므로 다른 소스로 돌지 말고 `JIBSA_STATE_DIR` 로 쓸 수 있는 폴더를 지정한다. `--pretty` / `--compact`는 소스별 명령과 `limits`·`install-browser`에서 동일하게 사용할 수 있다. 전역 `--verbose`는 진행 로그를 stderr에 추가하므로 에러 JSON만 파싱하는 호출에서는 사용하지 않는다.
