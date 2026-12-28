# 공통 개발 환경

[개발 규약](../../AGENTS.md) · [코드 형식](code-style.md) · [작업 절차](workflow.md)

## 설치

코드를 고치려면 저장소를 받아 편집 가능 모드로 설치한다. 고친 코드가 바로 반영된다. Python·git 설치는 [설치 문서의 준비물](../install.md#1-준비물)을 따른다.

```bash
# macOS·Linux
git clone https://github.com/Rukkakka/jibsa && cd jibsa

python3.11 -m venv .venv          # 또는 uv venv --python 3.11
.venv/bin/pip install -e ".[dev]" # 또는 uv pip install -e ".[dev]"
.venv/bin/jibsa install-browser   # 요청을 보낼 Chromium 을 받는다 (patchright 를 올린 뒤에도 다시)

.venv/bin/jibsa --help            # source .venv/bin/activate 후에는 jibsa 만 쳐도 된다
```

```powershell
# Windows (PowerShell) — bin 대신 Scripts 폴더를 쓴다
git clone https://github.com/Rukkakka/jibsa; cd jibsa

py -m venv .venv                       # 또는 uv venv --python 3.11
.venv\Scripts\pip install -e ".[dev]"  # 또는 uv pip install -e ".[dev]"
.venv\Scripts\jibsa install-browser    # 요청을 보낼 Chromium 을 받는다 (patchright 를 올린 뒤에도 다시)

.venv\Scripts\jibsa --help             # .venv\Scripts\Activate.ps1 후에는 jibsa 만 쳐도 된다
```

jibsa 는 모든 요청을 Chromium 으로 보낸다 ([브라우저 요청](architecture.md#브라우저-요청)). 리눅스에서 `install-browser` 가
시스템 라이브러리가 없다고 하면 힌트의 `sudo … -m patchright install-deps chromium` 을 한 번 실행한다.

Windows 는 [README 의 Windows 에서 쓸 때](../../README.md#windows-에서-쓸-때)(UTF-8 출력 설정)도 그대로 적용된다. `Activate.ps1` 이 실행 정책 때문에 막히면 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 를 한 번 실행한다.

## 코드 검사

[코드 형식](code-style.md) 규칙 중 도구로 잡을 수 있는 것은 ruff 와 mypy 가 검사한다. 설정은 `pyproject.toml` 에 있다. 코드를 고쳤으면 둘 다 0건이어야 한다.

```bash
.venv/bin/ruff check          # 따옴표, import 순서, 안 쓰는 import, 타입 힌트 누락
.venv/bin/ruff check --fix    # import 정렬·따옴표처럼 자동으로 고칠 수 있는 것은 고친다
.venv/bin/mypy                # src 전체 타입 검사
```

Windows 는 `.venv\Scripts\ruff`, `.venv\Scripts\mypy` 로 부른다.

- `ruff format` 은 쓰지 않는다. 여러 줄로 쓰는 필드 선언([코드 형식 §4](code-style.md#4-pydantic-선언))을 한 줄로 합친다.
- import 바로 위에 주석을 달면 ruff 가 그 앞에 빈 줄을 넣어 같은 그룹이 갈라진 것처럼 보인다. import 에 다는 주석은 줄 끝에 쓴다.
- [코드 형식 §4](code-style.md#4-pydantic-선언) 의 별칭·기본값 위치는 ruff·mypy 가 잡지 못해 `tests/test_schema.py` 가 검사한다.
- mypy 오류를 `# type: ignore` 로 덮지 않는다. 앞에서 이미 확인해 None 일 수 없는 값이면 `assert` 로 좁히고 왜 그런지 주석을 단다. 정말 필요할 때만 오류 코드를 붙여 쓴다 (`# type: ignore[assignment]`).

## 검증과 테스트

### 검증은 실제 API 로

- 코드를 바꾸면 CLI 직접 조회나 원본 응답 확인처럼 실제 API 호출로 동작을 확인하는 것이 기본이다. 가짜 응답(픽스처·`MockTransport`)으로만 확인했다고 하지 않는다. 실제 API 를 부르는 테스트(live 테스트)는 두지 않고 CLI 직접 조회로 확인한다. 매일 새벽 도는 [API 감시](#매일-api-감시)만 예외다 (pytest 가 아니라 따로 도는 워크플로다).
- 실제 API 로 재현할 수 없는 상태(커서가 멈춘 응답 등)만 가짜 응답으로 확인하고 그 이유를 적는다.
- 요청 수는 최소로 하고 요청 제한 훅을 거친다 (네이버는 차단 위험이 크다). 첫 화면을 다시 열어 보려면
  `<state_dir>/browser/<source>.json`(남긴 쿠키)을 지운다. 브라우저 준비 과정은 `-v` 로그의 `브라우저 준비` 줄에 나온다.
- 문서·문구만 바꿨으면 링크·코드 선언·출력 필드 대응만 검토하고 pytest·실제 호출은 하지 않는다.

### 테스트 추가는 두 경우만

1. 실제 API 로 재현하기 어려운 아주 드문 엣지케이스
2. 틀어지면 안 되는 핵심 동작 (출력 계약·만료 매물 제외·서버 필터 원칙 같은 공통 규칙)

기존 테스트를 넓히는 것도 같은 기준이다. 추가할 때는 둘 중 무엇인지 PR·보고에 적는다. 그 밖의 경우(일반 분기, 요청 파라미터 모양, 문구, 구현을 그대로 따라 쓰는 검증, 다른 테스트와 겹치는 검증)에는 추가하지 않는다.

### pytest 실행 범위

```bash
.venv/bin/pytest tests/test_naver.py::test_name   # 평소: 바꾼 부분 테스트 몇 개만 이름으로
.venv/bin/pytest                                  # 전체 (네트워크 없음) — 실행 전에 사용자에게 묻는다
```

Windows 는 `.venv/bin/pytest` 대신 `.venv\Scripts\pytest` 로 부른다.

- **전체 `pytest` 는 실행 전에 사용자에게 묻는다.** PR 에서는 [CI](../../.github/workflows/ci.yml) 가 전체를 돌린다.
- 평소에는 바꾼 함수를 직접 검사하는 테스트 몇 개만 `tests/test_x.py::test_name` 으로 골라 한 번 실행한다. 파일 전체, 넓은 `-k` 키워드, 바꾼 함수를 부르는 테스트를 모두 모아 돌리는 것도 하지 않는다. 실패하면 그 테스트만 다시 돌린다.
- 문구·문서·이름 변경처럼 깨질 위험이 없으면 바꾼 부분의 테스트도 돌리지 않는다.

### 픽스처와 테스트 환경

- 픽스처는 `tests/fixtures/<source>/<action_id>.json` (당근 HTML 은 `.html.gz`). 실제 응답 구조를 본뜬 **가상 데이터**다. 실제 매물·단지·중개사 정보는 커밋하지 않는다. 만드는 법은 [새 엔드포인트 추가 순서](provider-conventions.md#새-엔드포인트-추가-순서)에 있다.
- 픽스처는 테스트가 읽는 것만 둔다. 응답 형태를 보여 주는 참고 자료로 두지 않고, 테스트를 지워 아무도 읽지 않게 된 픽스처는 함께 지운다.
- `conftest.py` 가 `JIBSA_STATE_DIR` 을 임시 디렉터리로 돌려 `~/.cache/jibsa` 를 건드리지 않는다.
- 테스트 코드 형식(파일·함수 이름, `MockTransport` 끼우는 법)은 [코드 형식](code-style.md#8-테스트-코드)에 있다.

## 매일 API 감시

비공식 API 는 사이트가 응답을 바꾸면 조용히 깨진다 (당근 웹 개편으로 SSR 페이지를 못 읽은 #70 처럼). 사용자보다 먼저 알려고
[API 감시 워크플로](../../.github/workflows/api-monitor.yml)가 한국 시간 매일 04:17 에 직방·당근·다방·피터팬의 모든 CLI 명령을 실제로 부른다
([scripts/monitor/api_check.py](../../scripts/monitor/api_check.py)). 네이버는 GitHub 러너에서 응답을 받지 못해 매일 실행에서 빼고(`DAILY_GROUPS`),
감시 목록에는 남겨 필요할 때 로컬에서 돌린다. 러너 IP 차단이다: 2026-11-09 러너에서 `fin.land.naver.com` 은 curl(HTTP/1.1·2)·httpx·
브라우저 fetch·첫 화면 열기가 모두 TLS 연결 뒤 응답 없이 끝났고 `www.naver.com` 은 200 이었다. CI 는 여전히 실제 API 를 부르지 않는다.
감시 러너는 `pip install .` 뒤 Chromium 시스템 라이브러리와 Chromium 을 깐다 (`install-deps`, `jibsa install-browser`).

- **무엇을 부르나:** 사이트에 요청하는 명령 모두 (`limits`·`guide`·`install-browser` 만 뺀다). 매물 검색은 찾는 방식(동 이름 경계·역 반경·좌표 반경·단지·재개발
  구역)마다 쓰는 API 가 달라 방식별로 부르고, 상세 명령은 앞 결과의 번호(매물 ID·단지 번호·평형·학교 코드·사업·시설 번호)를 이어 받는다.
  이어 받기(`--next`)는 첫 결과에서 쓰지 않는 서버 커서·offset(직방 아파트 offset, 당근 동·지도 범위·역·대학 목록 커서, 네이버 seed·lastInfo)을
  보내 따로 깨질 수 있어, 그 방식마다 앞 결과의 `next` 로 같은 명령을 한 번 더 부른다 (`Capture` 의 `items` 를 비우면 `result` 바로 아래 칸을 꺼낸다). 감시는 stdout 의 `{"notes": [...], "result": {...}}` 에서 칸 경로와 뒤 명령에 넘길 값을 `result` 아래에서 읽고, 목록은 `items`(안쪽 목록은 `complexes.items` 처럼 점으로 이은 경로)다.
  지역은 결과가 0건일 리 없는 곳(역삼동·강남역·강남구·한남동)이고 `--limit` 은 작게 준다. 앞 결과에서 번호를 고를 때는 정한 칸이 빌 수 있는 대상을 피한다 (직방 아파트 단지·호 묶음은 직방시세가 없는 신규분양이 섞이지 않게 `--no-presale` 목록에서 고른다). 직방 `region-real-price` 는 기본 기간(오늘)이 비기 쉬워 `--period 30일` 로 부른다. 직방 `region-ranking` 은 거래량순이 실거래 등록 기준이라 기본 기간(이번달)이 매달 1일 새벽(감시 시각)에 비어 고장으로 잡힐 수 있어 `--period 지난달` 로 부른다. 소스마다 러너를 나눠, 한 소스가 막혀도 다른 소스
  검사는 그대로 된다.
- **명령 말고 주 1회 따로 보는 것 (`WEEKLY_CHECKS`):** jibsa 가 웹 번들에서 옮겨 적은 값이 지금 웹 번들에도 있는지 본다.
  서버가 옛 값도 받으면 명령은 정상으로 돌아 명령 감시로는 알 수 없기 때문이다. 값이 낡아도 서버가 받는 동안은 명령이 멈추지 않아
  매일 보지 않고, 예약 실행은 한국 시간 월요일에만 돈다 (`WEEKLY_CHECK_WEEKDAY`. 수동 실행·감시 파일을 고친 PR 과 `run --weekly` 는
  요일과 상관없이 돈다). 명령 감시 뒤에 첫 화면을 jibsa 브라우저로 열어 번들을 받아 대조하고(`check_web_values`), jibsa 값이 웹에 없거나
  값을 하나도 찾지 못하면(번들 구조가 바뀜) 경고, 번들을 받지 못하면 확인 못 함이다. 웹 값만 바뀐 것이라 jibsa 는 아직 돌 수 있어서다. 직방 위약금 표는 이름 → 값 집합이 아니라 정책·행으로 된 표라
  `check_web_values` 대신 표 전체를 견주어, 웹에만 있는 정책·행과 글자가 바뀐 행도 알린다 (표를 못 찾으면 경고, 다르면 고장(jibsa 가 틀린 위약금을 내보내고 명령 감시로는 잡히지 않는다), 번들을 받지 못하면 확인 못 함). 웹 표의 시점 이름 수와 정책 행 수가 어긋나면(번들 구조 변경) 잘라 견주지 않고 `검사 코드 오류` 경고로 보고한다. 감시 검사가 낡은 것이지 jibsa 가 깨진 것이 아니다.

  | 소스 | 보는 값 |
  | --- | --- |
  | 직방 | 아파트·단기임대 API 헤더 `sdk-version` (첫 화면 `_app` 번들, [직방 인증·헤더](providers/zigbang.md#인증헤더)). 단기임대 상세 `refund_rules` 의 위약금 표(`STAY_REFUND_RULES`)를 웹 단기임대 상세 화면(`/stay/item_detail`) 번들 조각의 표와 견준다 (`check_zigbang_stay_refund_rules`). 표는 첫 화면 번들이 아니라 그 화면 조각에 있어 첫 화면의 빌드 매니페스트 → 화면 조각 → webpack 런타임 → 그 화면이 부르는 조각을 따라가 받는다 (매물 번호는 필요 없다). 정책 코드·이름표(유연·표준·엄격)·행 이름·글자 중 하나라도 다르면 고장 ([직방 단기임대](providers/zigbang.md#단기임대-stay)) |
  | 당근 | GraphQL persisted query 해시(`*_query_id`)를 웹 번들의 같은 이름 쿼리(`DaangnClient.web_query_names`)와 견줘 해시가 바뀐 쿼리(새 해시를 알려 줌)·웹에서 사라진 쿼리·이름만 바뀐 쿼리를 알리고, 기준 목록(`scripts/monitor/daangn_web_queries.txt`)에 없는 웹 쿼리를 참고로 알린다 (`check_daangn_queries`). 쿼리는 지도·단지 화면의 번들 조각에 흩어져 있어 첫 화면 번들에서 조각이 부르는 조각을 모두 받는다 (2026-11-13 실측: 조각 534개, 요청 제한을 지켜 9분쯤). 새 쿼리를 살펴본 뒤 `api_check.py daangn-queries` 로 기준 목록을 다시 쓴다 ([당근 API 변경 시 점검](providers/daangn.md#api-변경-시-점검)) |
  | 다방 | v5 헤더 `D-Api-Version`·`D-App-Version`, v3 쿼리 `api_version`·`version` (첫 화면 스크립트, [다방 API 변경 시 점검](providers/dabang.md#api-변경-시-점검)) |
- **판정:** 명령마다 넷으로 나눈다. 고장은 jibsa 가 실제로 안 될 때만 쓰고, 웹 값만 바뀌고 jibsa 는 아직 돌면 경고다. 명령은 정상으로 돌아도 `has_more` 와 `[일부]` 가 어긋나면(웹 값과 상관없는 jibsa 판정 어긋남) 그 명령 줄도 경고다. 웹 값 경고는 고장을 놓치지
  않는다: 서버가 옛 값을 거절하는 날에는 그 값을 쓰는 명령 줄이 매일 감시에서 따로 고장으로 잡힌다.

  | 판정 | 기준 |
  | --- | --- |
  | 정상 | exit 0, 그 명령에 정한 칸(`Step.expect`, `Step.also_expect` 가 있으면 그 칸까지. 같은 명령 결과의 다른 덤 조회 칸을 한 번 불러 함께 보는 칸이다: 네이버 빌라 단지 572549 의 주변 실거래 `nearby_trades.trades` 와 평당 실거래가 `price_per_pyeong_trades`, 직방 `catalog` 의 호 직방시세 `estimated_prices`, 직방 `complex` 의 단지 직방시세 범위 `estimated_ranges`(직방이 정상 단지에도 시세를 주지 않아 비면 아래 확인 못 함), 직방 단기임대 상세의 후기 수 `review_count`, 직방 `region-info` 가락동의 지역 거래량 `monthly_volumes`·평당 추이 `price_trend.lines` 와 송파구의 인구 `population.people`·가구 `population.household_months`(구만 오는 덤), 직방 `price-trend` 평형 추이의 `months`. 덤이 아니어도 같은 응답의 다른 칸을 함께 보는 데 쓴다: 직방 `search complexes` 해누리중학교의 학교 정보 `school`(배정단지를 찾으려고 먼저 받는 학교 조회의 같은 응답이라 본 조회 칸이고, 실패하면 명령이 에러다). `result` 바로 아래 칸이나 점으로 이은 칸만 걸 수 있어 목록 안 항목의 칸(`items[].highlight` 등)과 빈 목록이 정상인 칸은 걸지 못한다)에 값이 있음. 빈 목록도 사이트의 평소 답인 칸(`Step.empty_ok`, 당근 인기 급상승 단지. 예전에 동으로 부를 때 감시가 도는 아침에 자주 비었고, 지금처럼 시·도(서울)로 부른 아침 결과는 아직 없어 그대로 둔다)은 빈 목록이어도 정상 |
  | 고장 | `PARSE_ERROR`·`INTERNAL_ERROR`·`NOT_FOUND`·`REGION_NOT_FOUND`·4xx 이거나 상태 없는 `UPSTREAM_ERROR`(웹 쿼리 해시 거절, 첫 화면의 404·다른 출처로 넘어감 등. 첫 화면의 401·403·451 차단은 확인 못 함) 같은 에러, 정한 칸이 비어 있음, JSON 이 아닌 출력, `notes` 의 "jibsa 업데이트가 필요합니다"·"jibsa 업데이트가 필요할 수 있습니다"(당근 단지 후보·매물 수·역 검색 같은 덤 조회가 깨져 그 값만 빠짐, 당근 목록이 다음이 있다면서 이어 받을 쪽을 주지 않아 멈춤, 직방 단기임대 지역 검색이 동을 못 찾아 지도로 대신 찾음, 직방 덤 조회(호 정보·후기·임대인의 다른 방·건물 학군·건물 실거래·단지 학군·평형 정보·주변 단지 정보·단지 카드·원룸 목록에 섞인 오피스텔의 건물 ID·시세 추이의 비교 후보·지역 정보의 거래량·평당 추이·인구·세대)가 응답 형식 오류로 실패함. 모든 소스 응답의 목록 안에 빈 항목(null)이 섞여 와서 빼고 읽은 `[제외]` 안내(`null_items_note`). 다방 목록·실거래에서 가격·거래 유형을 읽지 못해 뺀 줄. `core/notes.py` 의 `UPDATE_NEEDED`·`UPDATE_MAYBE_NEEDED` 를 감시가 그대로 가져다 쓴다), 결과 파일 없음(조회 잡 실패), 주 1회 검사에서 직방 위약금 표가 웹 표와 다름(jibsa 가 틀린 위약금을 내보내는 것이라 명령이 돌아도 고장) |
  | 경고 | 주 1회 검사에서 웹 값만 바뀐 것: 직방 SDK 버전·다방 API 버전이 웹 값과 다르거나 첫 화면 번들에서 값을 하나도 찾지 못함, 당근 쿼리 해시가 바뀜·웹에서 사라짐·이름만 바뀜·새로 생긴 쿼리이거나 번들에서 GraphQL 쿼리를 하나도 찾지 못함, 직방 위약금 표를 찾지 못함, 네 검사 모두 `검사 코드 오류: …` (감시 검사가 낡은 것). 위약금 표가 웹 표와 다른 것은 위 고장이다. 매일 명령 줄에서 정상으로 돌았지만 목록 결과의 `has_more` 와 `[일부]` 안내가 어긋난 것(`_more_mismatch`. 아래 bullet). 그 밖의 매일 명령 줄 판정은 경고로 내려가지 않는다 |
  | 확인 못 함 | `RATE_LIMITED`, `NETWORK_ERROR`, 5xx `UPSTREAM_ERROR`, `blocked: true` 인 에러(사이트 첫 화면이 401·403·451 로 막음, 러너 IP·봇 차단), `LISTING_UNAVAILABLE`(검색 직후 내려간 매물. 같은 목록의 다음 매물로 한 번 더 불러 그것도 `LISTING_UNAVAILABLE` 이면 고장이고, 목록에 매물이 하나뿐이면 확인 못 함. 그렇게 두 번 확인한 값을 쓰는 뒤 명령은 다시 부르지 않고 확인 못 함), 5분 안에 끝나지 않음, 주 1회 검사가 웹 번들을 받지 못함, 앞 명령이 번호를 주지 않아 건너뛴 상세, 사이트가 같은 지역에도 빈 목록을 줄 때가 있는 칸(`Step.may_be_empty`, 다방 청약 일정, 직방 동·구 최근입주 단지(가락동·송파구, 조건에 든 단지만 담아 빌 수 있다), 직방 `catalog` 의 호 직방시세(직방이 시세 없는 호에 0 을 주어 `null`), 직방 `complex` 의 단지 직방시세(직방이 정상 단지에도 시세를 주지 않아 `null`), 직방 `price-trend` 평형 시세 추이의 `pyeong_id`·`months`(고른 평형에 거래·시세가 없을 수 있다. 단지 시세 추이는 비교 후보가 비어도 정상이라 `comparable_complexes` 를 보지 않고 `may_be_empty` 도 걸지 않는다. `may_be_empty` 는 그 `Step` 의 모든 칸에 걸려 기대 칸이 비어도 확인 못 함이 되기 때문이다))이 비어 있음, 덤 조회가 요청 제한·서버 오류·연결 실패로 실패해 정한 칸이 비고 업데이트 문구 없는 `[실패]` 안내가 있음(다방 단지 최근 실거래 요약) |

  소스 전체 판정은 고장 > 확인 못 함 > 경고 > 정상 순이다. 확인 못 함을 경고보다 앞에 두는 것은 사흘 연속 확인 못 함(`api-blocked`)을 소스 판정으로 세기 때문이다.
  결과 파일의 값은 `ok`·`warn`·`unknown`·`broken` 이다.
- **알림:** 이슈는 예약·수동 실행만 건드리고 PR 실행은 건드리지 않는다. 고장이면 `api-broken` 이슈를 열고(열려 있으면 댓글) 실행이 실패로 끝나
  GitHub 이 메일로 알린다. 모든 소스가 정상 또는 경고면 그 이슈를 닫는다 (코멘트는 '고장·확인 못 함이 없다'). 경고면 `api-warning` 이슈를
  열고(열려 있으면 댓글, 본문은 경고 줄만 담은 표) 실행은 성공으로 끝나며, 실행 화면에 경고 줄마다 노란 경고 표시(`::warning`)가 붙는다.
  `api-warning` 은 경고가 없고 주 1회 검사가 있는 모든 매일 소스(직방·당근·다방. 피터팬은 이 검사가 없다)에서 그 검사가 돈 실행에서만 닫는다. 예약 실행은 월요일에만 주 1회 검사를
  돌아, 검사가 돌지 않은 날 경고가 없는 것은 해결된 것이 아니기 때문이다. 결과 파일의 `weekly_checked` 칸이 주 1회 검사가 돌았고 번들을 받지 못한 줄이
  없을 때만 참이라, 월요일이라도 번들을 받지 못한 소스가 있으면 닫지 않는다. 같은 소스가 사흘 연속 확인 못 함이면 `api-blocked` 이슈를 열고,
  확인 못 함이 없어지면 닫는다. 막힘이 이어지면 그 소스를 덜 자주 돌리는 것을 검토한다. `has_more` 와 `[일부]` 어긋남 경고도 판정을 고친 뒤 다음 주 1회 검사 실행에서 닫힌다 (같은 `api-warning` 이슈다).
- **`has_more` 와 `[일부]` 어긋남 경고:** 목록 결과에서 어느 페이지가 `has_more: true` 인데 `notes` 에 `[일부]` 가 없거나, `[일부]` 가 있는데 모든 페이지가 `has_more: false` 이면 명령은 정상으로 보고 경고(`api-warning`)로 알린다 (`_more_mismatch`. `has_more: null` 은 보지 않는다). 웹 값과 상관없는 jibsa 판정 어긋남이라 이슈 본문은 그 명령의 `has_more`·`[일부]` 판정을 맞추라고 알린다 (`/api-broken`).
- **명령을 추가·삭제하면** `api_check.py` 의 `GROUPS` 도 고친다. 매물을 찾는 새 방식(다른 API 를 쓰는 경로)을 넣었으면 그 방식도 넣는다.
  `tests/test_cli.py::test_every_source_command_is_in_api_monitor` 가 CLI 명령 목록과 대조해 명령을 빠뜨리면 실패한다.
- **수동 실행:** Actions 의 "API 감시" → Run workflow, 또는 `gh workflow run api-monitor.yml`. 로컬에서는
  `.venv/bin/python scripts/monitor/api_check.py run zigbang --out result.json` 처럼 소스 하나를 돌린다. 요청이 수십 번 나가니 필요할 때만
  돌린다. 네이버는 매일 실행에 없어 로컬 `run naver` 로만 본다. 이슈 처리는 `report result.json --issues --dry-run` 으로 보낼
  `gh` 명령만 본다.
- 감시 파일(`scripts/monitor/`, 워크플로)을 고친 PR 에서도 한 번 돌고, 이슈는 건드리지 않는다. 고장이면 그 PR 의 검사가 실패하고, 경고만 있으면 성공으로 끝나
  실행 화면에 경고 표시만 남는다 (필수 검사는 아니다).
- 공개 저장소라 실행 기록에는 요청 로그만 남기고, 결과 본문(매물 제목·주소)은 고장·확인 못 함일 때만 앞부분을 남긴다.
- 공개 저장소에 60일 동안 활동이 없으면 GitHub 이 예약 실행을 끈다. 꺼졌으면 Actions 의 "API 감시" 에서 다시 켠다.
