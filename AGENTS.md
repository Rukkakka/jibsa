# AGENTS.md

직방·네이버 부동산·당근부동산·다방·피터팬의 **현재 거래 가능한 매물**을 조회하는 CLI (`jibsa`).
LLM 에이전트가 셸로 호출하는 도구라, 출력 형식과 에러 형식이 곧 API 다.
CLI 코드는 모두 `src/jibsa/` 아래에 있다.
사용자 문서(CLI 사용법)는 `docs/` 바로 아래, 개발 문서(구현 규약·소스별 개발 가이드)는 `docs/development/`에 있다.
처음 기여하는 사람용 안내는 `CONTRIBUTING.md` 다.
매일 새벽 직방·당근·다방·피터팬의 모든 CLI 명령을 실제로 불러 보는 감시(네이버는 로컬에서)는 `scripts/monitor/` 와 `.github/workflows/api-monitor.yml` 이다 ([매일 API 감시](docs/development/README.md#매일-api-감시)).

## 구조

| 경로 | 내용 |
| --- | --- |
| `cli/` | Typer 명령 (`limits`, `guide`, `install-browser`, `zigbang`/`naver`/`daangn`/`dabang`/`peterpanz` 하위 명령. 소스마다 `<소스>/` 폴더에 명령 하나 = 파일 하나, [CLI 모듈 구성](docs/development/architecture.md#cli-모듈-구성)), 사용법 오류 전처리와 힌트 (`usage.py`), 여러 소스 CLI 가 함께 쓰는 모듈 `common/` (JSON·에러 출력 `output.py`, 공용 옵션 별칭과 옵션 값 검사·사용법 힌트 표 형식 `options.py`, 설치 버전 줄 `version.py`, 매물 검색 이어 받기 표 `paging.py`) |
| `core/http/` | `BaseHTTPClient` (`client.py`) — httpx 클라이언트 수명주기, `create_base_url`. HTTP 에러 응답을 에러 문구로 바꾸기 `errors.py` (`raise_for_status`, `describe_failed_attempt`, 본문의 민감 정보 가리기, 주소의 userinfo 제거 `strip_userinfo`, 덤 조회가 잡는 실패 `OPTIONAL_LOOKUP_BASE_ERRORS`), 재시도 판정과 `Retry-After` 읽기 `retry.py` (`should_retry_idempotent`, `retry_after_too_long`, `wait_retry_after`). `__init__.py` 는 순환 import 를 막으려고 아무것도 다시 내보내지 않는다 |
| `core/browser/` | `BrowserTransport` (`transport.py`) — httpx 요청을 사이트 첫 화면을 연 Chromium(scrapling) 안의 fetch 로 보낸다. 한 명령의 기록 `session.py`, 남긴 쿠키 `cookies.py`, 프록시 설정 `proxy.py`, 브라우저 안 fetch `fetch.py`, 브라우저 에러 `errors.py`, `jibsa install-browser` (`install.py`) |
| `core/state.py` | 상태 폴더(요청 제한 기록·브라우저 쿠키·이어 받기 표)의 위치와 안전한 쓰기 (`state_dir`, `write_text_atomic`, `StateDirError`) |
| `core/ratelimit.py` | 프로세스 간 공유 요청 제한 (`RateLimiter`, `RateLimitedError`) |
| `core/notes.py` | 결과 `notes` 안내 문구: 종류 태그 `note`, 빈 항목을 뺐다는 `[제외]` 안내 `null_items_note`, 덤 조회 실패 `[실패]` 안내 `lookup_failure_note`, 더 보는 법 `more_hint`, 업데이트 필요 끝말 `UPDATE_NEEDED` |
| `core/dates.py` | 날짜 읽기. 출력 날짜 칸을 읽고 못 읽은 글자를 모아 `emit` 이 `[참고]` 로 알리게 하는 `read_date`·`read_month`, 거르기용 `iso_date` |
| `core/result.py` | 명령 결과의 공통 부모 `Result` (`emit` 이 결과 맨 위에 붙이는 `notes`), 목록 결과의 공통 부모 `Page`·`OptionalPage` (페이지 칸 `total`·`total_approximate`·`returned`·`limit`·`has_more`·`next` 와 `items`. `emit` 이 `{notes, result}` 틀과 칸 순서를 맞춘다), 정문 함수(`providers/<source>/__init__.py`)를 파이썬에서 불러도 `[참고]`·`[제외]` 가 결과 `notes` 에 들어가게 하는 포장 `with_notes`, 안내에 쓰는 사이트 이름 `SITE_NAMES` |
| `core/listing.py` | 공통 `Listing` / `ListingDetail` 모델, 거래 유형 (`TradeType`·`SHARED_TRADE_TYPES`), 매물 칸 다듬기 (층·입주·주차) |
| `core/numbers.py` | 금액·숫자 값 (만원 환산 `won_to_manwon`, `js_round`), 모든 소스가 함께 쓰는 범위·금액 묶음 모델 (`AmountRange`·`AmountSet`·`NumberRange`)과 한국어 거래 이름 → 거래별 묶음 출력 키 짝 `TRADE_KEY_BY_NAME` (`매매` → `sale`) |
| `core/address.py` | 주소 다듬기 (`normalize_address`·`join_address`), 시·도 정식 이름 `SIDO_OFFICIAL_NAMES` |
| `core/errors.py` | `JibsaError` 계열 — CLI 가 `{"error": {...}}` 로 내보내는 에러 |
| `core/schema.py` | `RequestModel` (`extra='forbid'`) / `ResponseModel` (`extra='allow'`), 목록 칸 null 을 키 없음으로 읽는 `drop_null_lists` 와 객체 목록 안 null 원소를 빼고 칸마다 세는 `drop_null_items`·`null_items` (소스 기반 응답 모델이 wrap 검증기 `validate_dropping_nulls` 로 부른다. `| None` 칸의 null 은 모름으로 둔다) |
| `core/geo.py` | geohash·거리 계산, 한국 좌표 범위, 기본 검색 반경 |
| `core/korean.py` | 한글 이름 뒤 조사 고르기 (`particle`, `quoted`), 행정동 검색어에 법정동 힌트 (`legal_dong_hint`), 시·군·구 이름 모양 판정 (`is_district_word`), 법정동 코드 단위 (`is_province_code`, `is_district_code`, `is_dong_code`, `is_ri_code`)와 10자리로 채우기 (`full_legal_division_code`) |
| `providers/<source>/` | `api/` 아래층 (`client.py` · `models/`(`request/` · `response/` 요청·응답 모델), 당근은 `relay.py` · `parser.py`, 피터팬은 `parser.py` 도) → `service/` 윗층. service 는 기능별 폴더(`constants.py` 상수 · `models.py` 모델(명령마다 갈리면 `models/` 폴더) · 폴더 안 공용 `common.py` · 명령·주제 이름 모듈, 소스 전체가 쓰는 것은 `service/common/` 의 내용 이름 파일), request·response 는 같은 기능 이름의 모듈(명령별로 나뉜 기능은 같은 경로의 폴더) ([모듈 구성](docs/development/provider-conventions.md#모듈-구성)) |

소스별 비공식 API 의 엔드포인트·필드 의미는 각 provider 의 `api/client.py` docstring 과
`api/models/response/` 모델 설명에 있다. 엔드포인트를 추가·수정하기 전에 먼저 읽고, 응답 형태는
CLI 직접 조회나 원본 응답으로 확인한다.

## 자주 쓰는 명령

```bash
.venv/bin/ruff check && .venv/bin/mypy       # 코드를 고쳤으면 둘 다 0건
.venv/bin/pytest tests/test_x.py::test_name  # 바꾼 부분 테스트만 이름으로 (전체 pytest 는 먼저 묻는다)
.venv/bin/jibsa <소스> <명령> ...             # 바뀐 동작은 실제 API 로 한 번 불러 확인
```

설치와 Windows 명령은 [개발 환경](docs/development/README.md)에 있다.

## 꼭 지킬 것

- **로그인 없는 기능만.** 계정·쿠키·API 키를 받지 않고, 로그인이 필요한 API(관심 단지·매물, 내 집 인증 등)나 사용자 대신 보내는 기능(문의·예약·신고)은 넣지 않는다. 새 엔드포인트는 로그인 없이 호출되는지 먼저 확인한다. ([README 원칙](README.md#원칙-로그인-없는-기능만))
- **금액은 전부 만원, 원 단위까지.** 필드 이름에 단위를 붙인다 (`deposit_manwon`). 원 단위 원본은 `won_to_manwon` 으로 환산하고 반올림·버림 없이 원까지 남긴다 (375,700원 → `37.57`). jibsa 가 계산한 평균도 같고, 글자로 쓸 때는 `:g`·`round` 대신 `format_manwon` ([금액·단위](docs/development/output-contract.md#금액단위))
- **조회 결과는 stdout JSON, 에러는 stderr JSON.** 도움말·자동완성·`guide`·`--version` 은 CLI 텍스트이며 `--verbose` 진행 로그는 stderr 로 나간다. 새 에러는 `JibsaError` 로 코드·힌트를 붙여 던진다. 예외는 transport 안에서 나는 전송 오류(`CorsBlockedError`·`ProxyError`·`CertificateError`)로, 덤 조회가 삼키도록 httpx 예외로 두고 `handle_errors` 가 코드·힌트를 붙인다 ([출력 규약](docs/development/output-contract.md)).
- **값이 없을 때:** 해당 없음 → 키 삭제, 모름 → `null`, 비어 있음 → `[]`.
- **만료 매물은 내보내지 않는다.** 목록에서는 거르고, 상세에서는 `ListingUnavailableError`.
- **사이트가 보여 주는 사실과 어긋나지 않게 한다.** jibsa 는 사이트를 대체하는 도구가 아니라 사이트가 로그인 없이 보여 주는 것을 JSON 으로 그대로 받게 하는 창이라, 결과의 매물·가격·순서·수는 그 사이트 웹에서도 같은 조건으로 볼 수 있는 것이어야 한다. 기능을 고치거나 새로 짤 때 그 화면이 쓰는 API·변수·기본값·정렬·계산을 먼저 확인하고(당근은 persisted query 해시까지), 웹에 없는 결과를 만들지 않는다 (다른 API 로 대신 찾기, 받은 결과를 다시 거르기·합치기·다시 세우기, 후보 중 임의로 고르기, 웹에서 고를 수 없는 기본값·계산식). 웹에 있는데 jibsa 에 없는 기능은 괜찮다. 같은 API 로 더 편하게 다듬는 것(한 번에 더 받기, 탭을 한 번에 보기, 웹에 없는 조건으로 좁히기, 웹 UI 에 없지만 서버가 받는 조합)은 되지만, 웹과 다른 점은 그 소스 개발 가이드의 "웹과 다른 점" 절에 무엇이 다르고 왜 사실이 어긋나지 않는지 적는다. 아래 "서버가 거른 결과를 다시 거르지 않는다"·"소스끼리 부르지 않는다" 는 이 원칙의 하위 규칙이다. ([README 원칙](README.md#원칙-사이트가-보여-주는-대로) · [웹 화면과의 대응](docs/development/provider-conventions.md#웹-화면과의-대응))
- **서버가 거른 결과를 같은 조건으로 다시 거르지 않는다.** 소스의 카테고리를 건물 용도나 방 개수로 다시 해석하지 않는다. 직접 거르는 건 서버가 받지 않는 조건과 서버 필터 없는 대체 조회뿐이고, 거래 조건을 못 골라 뺀 매물은 사유를 `notes`로 알린다. ([서버 필터와 클라이언트 후처리](docs/development/provider-conventions.md#서버-필터와-클라이언트-후처리))
- **사진·중개사 연락처·본문(매물 설명)·매물 좌표는 출력하지 않는다.** 위치 검색의 지역 후보 좌표는 제공할 수 있다. 확인·문의는 `url` 의 원 사이트에서.
- **소스끼리 부르지 않는다.** `providers/<source>/` 와 `cli/<source>/` 는 다른 소스의 provider·CLI 코드를 import 하지 않는다. 한 소스가 못 찾거나 실패한 것을 다른 소스로 대신 찾지 않고, 다른 소스가 필요하면 에러 `hint` 에 그 명령을 글로만 알린다. `test_sources_do_not_import_each_other` 가 막는다. ([계층](docs/development/architecture.md#계층))
- **모든 HTTP 요청은 브라우저로 보내고 요청 제한 훅을 거친다.** 새 클라이언트도 `transport=self.browser_transport()` 와 `rate_limit_hooks()` 를 `event_hooks` 로 넘기고, `base_header` 에 UA·Origin·Referer 를 넣지 않는다. 헤더는 사이트 웹이 그 API 에 실제로 붙이는 것만 실측해 넣는다. 첫 화면이 스스로 부르는 요청은 transport 가 `RateLimiter.record` 로 센다. ([브라우저 요청](docs/development/architecture.md#브라우저-요청))
- **검증은 실제 API 로, 테스트는 최소로.** 코드를 바꾸면 CLI 직접 조회 같은 실제 API 호출로 확인한다 (요청은 최소로). 테스트는 아주 드문 엣지케이스나 틀어지면 안 되는 핵심 동작일 때만 추가한다. 전체 `pytest` 는 먼저 묻고, 평소에는 바꾼 부분 테스트 몇 개만 이름으로 골라 한 번 돌린다. ([검증과 테스트](docs/development/README.md#검증과-테스트))
- **코드 형식은 [code-style.md](docs/development/code-style.md) 를 따른다.** 주석·docstring·에러 message·hint·도움말은 한국어, 문자열은 작은따옴표. `ruff format` 은 쓰지 않고(여러 줄 필드 선언을 합친다), mypy 오류를 오류 코드 없는 `# type: ignore` 로 덮지 않는다 (정말 필요하면 `# type: ignore[arg-type]` 처럼 코드를 붙이고 이유를 주석으로 단다, [코드 검사](docs/development/README.md#코드-검사)).
- **요청받은 만큼만 고친다.** 요청에 없는 기능·옵션·설정을 넣지 않고, 함수·추상화는 [함수와 추상화](docs/development/code-style.md#9-함수와-추상화) 기준대로 꼭 필요할 때만 만든다. 고치는 파일 안에서도 요청과 상관없는 코드·주석·형식은 손보지 않고 주변 스타일을 따른다. 내 변경 때문에 안 쓰게 된 import·함수·갈래는 지우고, 원래 있던 죽은 코드는 지우지 않고 알린다. 바뀐 줄은 모두 요청이나, 그 변경 때문에 맞춰야 하는 문서·주석으로 설명할 수 있어야 한다.
- **명령을 추가·삭제하면 매일 API 감시 목록도 고친다.** `scripts/monitor/api_check.py` 의 `GROUPS` 에 넣고, 매물을 찾는 새 방식(동 이름·역·반경·단지처럼 다른 API 를 쓰는 경로)을 넣었으면 그 방식도 넣는다. 명령을 빠뜨리면 `test_every_source_command_is_in_api_monitor` 가 실패한다. ([매일 API 감시](docs/development/README.md#매일-api-감시))

## 문서 지도

공통 개발 규약 (`docs/development/`)

- [README.md](docs/development/README.md) — 개발 환경 설치, 검증과 테스트 원칙, 매일 API 감시
- [architecture.md](docs/development/architecture.md) — 계층 구조, 요청 흐름, 요청 제한
- [provider-conventions.md](docs/development/provider-conventions.md) — provider 모듈 작성 규칙 (action id 명명, 재시도, 모델 배치, 웹 화면과의 대응, 서버 필터와 클라이언트 후처리)
- [output-contract.md](docs/development/output-contract.md) — CLI 출력·에러·exit code 규약, `Listing` 필드 규칙, 칸 이름 규칙 (용어집, 새 칸을 만들 때 따른다), 입력 이름 규칙 (새 명령·옵션·위치 인자의 이름을 지을 때 따른다)
- [code-style.md](docs/development/code-style.md) — 문자열, import 순서, pydantic 선언, 타입 힌트, docstring, 테스트 코드 형식
- [workflow.md](docs/development/workflow.md) — 이슈 → 브랜치 → 커밋 → PR 절차
- [release.md](docs/development/release.md) — 버전 번호 규칙, CHANGELOG 쓰는 법, 릴리스·태그·GitHub Release 절차
- [agents.md](docs/development/agents.md) — 서브에이전트에 일을 나눠 맡기는 방식 (나눌지 정하기, 역할, 지시서, 띄우기 전 지시서 검사, 검증 분담, 동시 실행, 코드 리뷰 절차)
- [review-checklist.md](docs/development/review-checklist.md) — 코드 리뷰 관점별로 지난 리뷰에서 나온 버그 패턴과 지적하지 말 것 (고친 사람도 끝내기 전에 대 본다)

소스별 개발 가이드 (`docs/development/providers/`) — 그 소스에만 있는 구현·예외

- [당근](docs/development/providers/daangn.md) · [네이버](docs/development/providers/naver.md) · [직방](docs/development/providers/zigbang.md) · [다방](docs/development/providers/dabang.md) · [피터팬](docs/development/providers/peterpanz.md)

## 문서 갱신

README는 로고·배지·기능 요약·빠른 시작(가상 매물 출력 예시 하나)·설치 요약·LLM 연결 방법·설정(환경 변수)·제작 목적과 원칙·문서 링크·기여 안내를 담는다.
자세한 설치(준비물·PATH·운영체제별 명령·업데이트·삭제)는 `docs/install.md` 에 두고 README 에서 링크한다. README 는 PyPI 프로젝트
페이지로도 쓰여 상대 링크와 heading 앵커가 깨지므로, README 안의 링크는 같은 문서를 가리키는 것까지 GitHub 전체 주소로 적는다.
사용자 문서는 `docs/` 바로 아래, 개발 문서는 `docs/development/`에 둔다. CLI 문서는 LLM 에이전트에게 주는 사용 규칙이기도 하다.

`docs/llm.md` 는 에이전트가 가장 먼저 읽는 요약이고 `jibsa guide` 가 그대로 출력한다. 소스 문서(`docs/common.md`·`zigbang.md`·`naver.md`·`daangn.md`·`dabang.md`·`peterpanz.md`)는 `jibsa guide <소스> <절 이름>` 으로 그 절을 출력한다 (절 이름이 없으면 절 목록, `--all` 이면 통째로) (모두 설치본에는 패키지 안으로 복사된다). 그래서 절 제목에 명령 이름을 백틱으로 쓴다 (`jibsa guide zigbang listing` 이 그 절을 고른다). 짧게 유지하고 (200줄 이하), 링크는 설치본에서도 열리게 GitHub 전체 주소로 쓴다. 옵션 표·실측 근거는 넣지 않고 명령 고르기·출력 읽기·틀리기 쉬운 점·에러 대응만 적은 뒤 자세한 절로 링크한다 (같은 조건의 소스별 옵션 대조 표는 틀리기 쉬운 점이라 둔다). `docs/common.md`·소스 문서도 설치본에 들어가 `jibsa guide` 로 출력되므로, 다른 파일로 가는 링크는 GitHub 전체 주소로 쓴다 (같은 문서 안의 앵커 링크는 그대로 둔다).

| 바뀐 것 | 고칠 문서 |
| --- | --- |
| 한 소스의 명령·옵션·반환 필드·조회 한도 | `docs/<source>.md` |
| 명령 추가·삭제, 에이전트가 틀리기 쉬운 해석 규칙(단위·누락값·ID·원룸의 뜻 등)·에러 대응 | `docs/llm.md` |
| 명령 추가·삭제, 매물을 찾는 새 방식(다른 API 를 쓰는 경로) | `scripts/monitor/api_check.py` 의 `GROUPS` (매일 API 감시 목록) |
| 공통 사용법(출력·에러 대응)·요청 제한 정책 | `docs/common.md` |
| 설치·업데이트·삭제 방법, 준비물·PATH | `docs/install.md` (README 설치 절의 요약 표도 맞춘다) |
| 설치 스크립트(`scripts/install/`)가 하는 일 | `docs/install.md` 의 한 줄 설치 절. 사용자가 main 의 파일을 바로 받아 실행하므로 머지하는 즉시 적용된다. 머지 전에 CI 의 `브라우저 확인`이 세 운영체제에서 실제로 돌려 본다 |
| 한 소스의 구현·예외 | `docs/development/providers/<source>.md` |
| 여러 소스에 공통인 개발 규약 | `docs/development/` 바로 아래 문서 |
| 사용자(에이전트 포함)에게 보이는 변경 | `CHANGELOG.md` 의 `Unreleased` ([쓰는 법](docs/development/release.md#changelog-쓰는-법)) |
| README 데모 GIF·빠른 시작 예시에 나오는 명령·출력 (`jibsa --version`, `jibsa guide`, 직방 원룸 검색) | GIF 는 그 변경이 PyPI 에 올라간 뒤 다시 녹화하고, 빠른 시작 JSON 은 바로 다시 뽑는다 ([README 데모 다시 만들기](docs/development/release.md#readme-데모-다시-만들기)) |
| README 맨 위 로고 (이름·색·모양) | `docs/logo.svg` — 글자를 외곽선으로 바꾼 파일이라 직접 고치지 않고 `scripts/logo/build_logo.py` 를 고쳐 다시 만든다 |

한 소스에만 해당하는 규칙·예외는 공통 문서에 적지 않고 그 소스 문서에 적는다. 명령의 인자·기본값·조회 한도·반환값·오류·주의사항은 해당 명령 절에서 설명한다. 요약 표는 해당 절과 일치시키고 다른 명령 절에 설명을 복사하지 않는다. 공통 규칙은 복사하지 않고 링크로 연결한다. 규칙 문장을 바꾸면 그 주제의 낱말로 `AGENTS.md`·`CLAUDE.md`·`docs/`·`.claude/` 를 검색해, 같은 규칙을 적은 다른 문장도 함께 고친다 (서브에이전트는 맡은 파일 밖에서 찾은 곳을 고치지 않고 보고한다).

## 작업 절차

**파일을 고치기 전에 계획을 설명하고 허락을 받는다.** 코드·문서·설정을 고치기 전에 아래를 쉬운 말로 자세히 설명하고,
사용자가 허락한 뒤 시작한다. 코드 읽기·실제 조회·테스트처럼 파일을 바꾸지 않는 조사는 먼저 해도 된다.

- 무엇을 왜 바꾸는지, 고칠 파일과 바뀌는 내용
- 내가 가정한 것, 요청을 달리 읽을 수 있으면 그 해석들 (몰래 하나를 고르지 않는다), 더 간단한 방법이 있으면 그것,
  요청대로 하는 것이 맞지 않아 보이면 반대 의견과 이유
- 직접 할지 서브에이전트에 나눌지 (나누면 역할과 모델, [나눌지 정하기](docs/development/agents.md#나눌지-정하기))
- 어떻게 확인할지 (고치기 전에 문제를 재현할 조회와 끝났다고 볼 기준), 하지 않을 것

허락은 그때 설명한 범위에만 해당한다. 하다가 범위 밖 수정이 필요해지거나, 고치기 직전에 다시 확인한 내용이 계획과 다르면
멈추고 다시 묻는다. 허락은 파일 수정까지이고 커밋·PR 은 아래 규칙대로 따로 시킬 때만 한다.

**에이전트는 사용자가 시킬 때만 이슈·브랜치·커밋·PR 을 만든다.** 시키지 않았으면 지금 브랜치에서 파일만 고치고 멈춘다.
[workflow.md](docs/development/workflow.md) 의 "파일을 고치기 전에 브랜치부터 딴다" 보다 이 규칙이 먼저다. 시켰을 때는 아래 절차를 따른다.
일을 서브에이전트에 나눌지 정하거나 나눠 맡길 때(역할·검증 분담·코드 리뷰 절차)는 [agents.md](docs/development/agents.md) 를 따른다. 서브에이전트에는 git 쓰기를 맡기지 않는다.

커밋 전에 **[docs/development/workflow.md](docs/development/workflow.md)** 를 읽는다. 요약:
**커밋 전에 `.github/ISSUE_TEMPLATE/` 템플릿으로 이슈를 연다.** `main` 에 직접 커밋하지 않고
`<type>/<slug>` 브랜치를 따서 **커밋하기 전에 빈 채로 push 한 뒤** (브랜치를 처음 push 할 때 함께 올라간 커밋은 이슈에
보이지 않는다) `Refs #12` 로 이슈를 달아 커밋한다. 모든 변경은 PR 템플릿을 채운 PR 로
들어가고, 이슈는 PR 본문(`Closes #12`)에서 닫는다. 커밋 하나에 관심사 하나, `git add -A` 금지.
사용자에게 보이는 변경은 그 PR 에서 `CHANGELOG.md` 에 적는다. 버전 올리기·태그·GitHub Release 는
[docs/development/release.md](docs/development/release.md) 를 따른다.
