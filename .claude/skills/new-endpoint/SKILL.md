---
name: new-endpoint
description: 한 소스에 새 엔드포인트(새 명령, 또는 기존 명령의 새 조회 경로)를 더할 때 먼저 확인할 것을 보고 계획을 세운 뒤, 허락받으면 정해진 순서대로 구현한다.
argument-hint: "<소스> <무엇을 하는 엔드포인트인지>"
effort: high
---

`docs/development/provider-conventions.md` 의 "새 엔드포인트 추가 순서" 와 AGENTS.md "꼭 지킬 것" 을 따른다. 대상: `$ARGUMENTS`. 한 소스 안에서 순서대로 하는 일이라 기본은 직접 한다.

1. **먼저 확인한다** (파일을 고치지 않는 조사).
   - 로그인 없이 호출되는가 (계정·쿠키·API 키 없이). 아니면 넣지 않는다고 보고하고 멈춘다.
   - 웹 화면이 이 기능에 쓰는 API·변수·기본값·정렬·계산 (당근은 persisted query 해시까지). `docs/development/provider-conventions.md` "웹 화면과의 대응" 의 "안 되는 것" 에 해당하면 넣지 않고, "되는 것" 에 해당하면 그 소스 가이드 "웹과 다른 점" 에 적는다. 웹 캡처가 필요하면 출력이 커서 `web-parity-investigator` 하나에 맡긴다 (`model: opus`, effort xhigh, 범위가 좁으면 high).
   - 그 소스의 `api/client.py` docstring, `api/models/response/` 모델, `docs/development/providers/<소스>.md` 를 읽어 이미 있는 기능·모듈과 겹치지 않는지, 어느 기능 모듈에 들어갈지 본다.
   - 출력에 사진·중개사 연락처·본문·매물 좌표가 섞이지 않는지, 금액을 만원으로 바꿀 곳, 만료 매물을 거를 곳.
2. **계획을 설명하고 허락받는다** (AGENTS.md 작업 절차). 고칠 파일을 순서대로 적는다:
   `api/client.py`(ClassVar + sync/async 메서드, docstring 에 엔드포인트·필드 의미) → `api/models/request/<기능>.py` → `api/models/response/<기능>.py` → `service/<기능>/constants.py`(상수)·`models.py`(모델)와 명령 이름 모듈 (명령 하나를 맡는 기능은 `<기능>/<기능>.py`, 둘 이상이면 세 곳이 `<기능>/search.py` 처럼 같은 경로이고, 폴더 안에서 둘 이상이 같이 쓰는 함수는 `<기능>/common.py`, 여러 기능이 쓰는 것은 `service/common/` 의 내용 이름 파일. `docs/development/provider-conventions.md` "service 모듈을 나누는 기준") → `cli/<소스>/` 의 명령 파일(명령 하나 = 파일 하나. 만들면 그 폴더 `__init__.py` import 에 더한다. `docs/development/architecture.md` "CLI 모듈 구성") → 문서.
   새 엔드포인트마다 "주소 → action id → 요청·응답 모델 이름" 표를 계획에 적는다 (`docs/development/provider-conventions.md` "Action id 명명". 버전 `vN` 은 끝에, 응답 모양이 같아도 모델 이름은 엔드포인트마다).
   새 명령·옵션·위치 인자의 이름은 `docs/development/output-contract.md` "입력 이름 규칙" 을, 새 출력 칸 이름은 같은 문서 "칸 이름 규칙" 을 따른다.
   함께 고칠 곳 (AGENTS.md "문서 갱신" 표):
   - `docs/<소스>.md` 의 그 명령 절
   - 명령을 더했으면 `docs/llm.md` 와 `scripts/monitor/api_check.py` 의 `GROUPS`. 매물을 찾는 새 방식이면 그 방식도 `GROUPS` 에
   - `CHANGELOG.md` 의 `Unreleased`
   - 웹과 다르게 한 곳은 소스 가이드 "웹과 다른 점"
3. **구현한다.** 위 순서대로. 헤더는 웹이 그 API 에 실제로 붙이는 것만 실측해 넣고, 요청은 브라우저 transport 와 요청 제한 훅을 거친다. 테스트는 `docs/development/README.md` "검증과 테스트" 기준에 맞을 때만 더하고, 픽스처는 실제 응답 구조에 값은 모두 가상으로 바꾼다.
4. **확인한다.** `.venv/bin/ruff check`·`.venv/bin/mypy` 0건, 바꾼 테스트만 이름으로, 새 동작을 CLI 로 실제 조회 1회. 엔드포인트 이름은 `tests/test_cli.py::test_endpoint_names_follow_action_id`, 명령을 더했으면 `tests/test_cli.py::test_every_source_command_is_in_api_monitor`. 결과를 보고하고 멈춘다 (커밋은 시킬 때만).
