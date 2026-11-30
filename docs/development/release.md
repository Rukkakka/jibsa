# Release

버전 번호를 정하는 규칙과 릴리스 절차. 변경이 `main` 에 들어가기까지의 절차는 [workflow.md](workflow.md) 를 본다.

## 버전은 `pyproject.toml` 한 곳에

버전은 `pyproject.toml` 의 `version` 에만 적는다. `jibsa --version` 은 설치 메타데이터에서 읽으므로
(`cli/common/version.py` 의 `version_text()`) 코드나 문서에 버전 문자열을 복사하지 않는다.

사용자는 PyPI 에서 릴리스한 버전을 설치하거나(`uv tool install jibsa`, 기본), `git+https://github.com/Rukkakka/jibsa`
로 `main` 의 최신 커밋을 설치한다. git 주소 설치는 릴리스 사이의 커밋도 버전이 같아 `jibsa --version` 이 설치한
커밋을 함께 보여 준다.

| 설치 방법 | `jibsa --version` |
| --- | --- |
| PyPI (`uv tool install jibsa`, `pipx install jibsa`, `pip install jibsa`) | `jibsa 0.2.0` |
| git 주소 (`uv tool install git+...`, `pipx`, `pip`) | `jibsa 0.2.0 (커밋 a1b2c3d)` |
| 편집 가능 설치 (`pip install -e .`) | `jibsa 0.2.0 (개발 설치)` |
| 로컬 경로 (`uv tool install .`) | `jibsa 0.2.0` |
| 설치하지 않고 소스 폴더를 바로 실행 (`PYTHONPATH=src python -m jibsa`) | `jibsa (설치 정보 없음)` |
| 설치 출처 파일(`direct_url.json`)이 깨진 설치 | `jibsa 0.2.0 (설치 출처 모름)` |

## 번호 붙이는 법

[SemVer](https://semver.org/lang/ko/) 를 따르고 `0.작은.패치` 로 시작한다. jibsa 는 출력 JSON 이 곧 API 라서,
[출력 규약](output-contract.md)과 에이전트가 읽는 출력이 어떻게 바뀌었는지로 올릴 자리를 정한다.

| 바뀐 것 | 올리는 자리 | 예 |
| --- | --- | --- |
| 버그 수정, 사이트 API 변경 대응 (출력 모양은 그대로), 문서 오류 수정, `notes` 문구·`jibsa guide` 안내 다듬기 (태그·필드는 그대로), 같은 인자·옵션이 받는 입력 형태 추가 (따옴표 없이 띄어 쓴 이름 등) | 패치 | 0.1.0 → 0.1.1 |
| 명령·옵션·출력 필드·에러 코드·`notes` 태그 추가, 기본값·조회 한도 변경 | 작은 | 0.1.1 → 0.2.0 |
| 명령·옵션·필드 이름 변경·삭제, 받던 입력 형태를 더는 받지 않음, 값의 뜻·단위 변경, 에러 코드·exit code 변경 (호환 깨짐) | 작은 + `⚠️ 호환 깨짐` 표시 | 0.2.0 → 0.3.0 |

- 한 릴리스에 여러 종류가 섞이면 가장 큰 것 하나를 기준으로 한다. 작은 자리를 올리면 패치는 0 으로 돌아간다.
- CHANGELOG 의 `변경` 분류가 곧 작은 자리는 아니다. 문구·안내만 바뀌었거나 받는 입력 형태가 늘기만 했으면 `변경` 에 적고 패치로 낸다. 받던 입력을 더는 받지 않으면 호환 깨짐이다.
- 출력 규약이 안정되면 1.0.0 을 낸다. 그 뒤로는 호환 깨짐이 앞자리를 올린다 (1.4.2 → 2.0.0).
- 의존성·도구·테스트·내부 리팩터링만 바꾼 변경은 버전을 올릴 이유가 아니다. 다른 변경과 함께 나간다.

## CHANGELOG 쓰는 법

사용자(에이전트 포함)에게 보이는 변경은 **그 PR 에서** [CHANGELOG.md](../../CHANGELOG.md) 의 `## Unreleased` 아래에
적는다. 릴리스할 때 몰아서 쓰면 왜 바꿨는지 잊는다.

- 분류는 `⚠️ 호환 깨짐` · `추가` · `변경` · `수정` 네 가지를 이 순서로 둔다. 항목이 없는 분류 제목은 쓰지 않는다.
  - `⚠️ 호환 깨짐` — 위 표의 호환 깨짐. 삭제도 여기에 적는다.
  - `추가` — 새 명령·옵션·출력 필드·에러 코드.
  - `변경` — 호환은 지키면서 동작이 달라진 것 (기본값·조회 한도·정렬 등).
  - `수정` — 버그, 사이트 API 변경 대응, 문서 오류.
- 한 줄에 하나, 사용자 입장에서 무엇이 달라졌는지와 이슈 번호를 적는다 (이슈는 PR 보다 먼저 열어 번호를 알 수 있다).
  내부 리팩터링·테스트·도구 변경은 적지 않는다.
- 호환 깨짐은 쓰는 쪽이 무엇을 고쳐야 하는지까지 적는다.

```markdown
## Unreleased

### ⚠️ 호환 깨짐

- 출력 필드 `deposit` 을 `deposit_manwon` 으로 바꿈. 읽는 쪽도 새 이름으로 고친다 (#28)

### 추가

- 당근 `preschools` 명령 (#25)

### 수정

- 네이버 `real-price` 가 응답 구조 변경으로 `PARSE_ERROR` 를 내던 문제 (#31)
```

## 새 Python 지원

jibsa 가 보장하는 Python 은 CI 가 OS 마다 돌려 확인한 버전(지금 3.11~3.14)이다. `pyproject.toml` 의 `requires-python`
에는 하한(`>=3.11`)만 두고 상한은 두지 않는다. 상한을 두면 새 Python 의 pip·pipx 는 상한이 없던 옛 버전(0.10.0)을 에러
없이 받고, uv 는 [상한을 아예 보지 않아](https://docs.astral.sh/uv/concepts/resolution/) 막지도 못한다 (2026-11-10 실측:
uv 0.13.7 은 Python 이 없는 컴퓨터에서 가장 새 3.15 를 받아 `<3.15` 인 버전을 설치). 대신 보장 범위를 문서에 적고, 한 줄 설치
스크립트가 `uv tool install --python` 으로 그 범위의 Python 을 고른다 (uv 는 이 옵션은 지킨다).

새 Python 이 나오면 한 PR 에서 함께 올려 패치로 배포한다. 출시 후보(rc)가 나오면 1번부터 시작한다.

1. `.github/workflows/ci.yml` 의 pytest 매트릭스 `python` 에 새 버전을 더해 CI 를 통과시킨다.
2. `pyproject.toml` `classifiers` 의 `Programming Language :: Python :: 3.x` 를 더한다.
3. 설치 스크립트(`scripts/install/install.sh` 의 `PYTHON_RANGE`, `install.ps1` 의 `$PythonRange`) 상한을 올린다.
4. README 배지·설치 절과 `docs/install.md` 의 보장 범위를 고치고 `CHANGELOG.md` 에 적는다. install.md 는 준비물의
   범위(`3.11~3.14`)와 그 안의 `--python 3.14` 예시, 한 줄 설치 표의 `'>=3.11,<3.15'`·`3.11~3.14`, 2절의 `--python 3.14`
   예시까지 고친다 (3번의 스크립트 범위와 같게).

3.15 는 Linux 에서 의존성 orjson 의 wheel 이 glibc 2.39 이상(`manylinux_2_39`)만 있다 (2026-11-10 PyPI 확인). 그보다 오래된
배포판(Ubuntu 22.04 등)은 소스 빌드가 필요하니, 3.15 를 올릴 때 이 점을 다시 확인한다.

## 릴리스 절차

변경이 어느 정도 모이면 릴리스한다. 정해진 주기는 없다. 다만 PyPI 로 설치한 사용자는 릴리스해야 수정을 받으므로,
사이트 API 변경 대응처럼 조회가 깨진 것을 고친 수정은 머지 뒤 바로 패치를 릴리스한다. git 주소로 설치한 사용자는
`upgrade` 할 때 `main` 을 바로 받는다.

GitHub 의 README·`docs/` 는 `main` 을 보여 주므로, 머지에서 릴리스까지는 문서에 나온 새 명령·옵션이 PyPI 판에 아직 없다
(예: 새 명령을 PyPI 판에서 부르면 `INVALID_ARGUMENT`). 이 차이는 의도된 것이라 문서에 버전을 따로 적지 않는다. PyPI
프로젝트 페이지의 README 는 릴리스 때 올린 판이라 그 버전과 맞다. 한 줄 설치 스크립트는 `main` 에서 바로 받으므로 새 명령이
없는 PyPI 판도 다룬다 (예: `install-browser` 가 없으면 건너뛴다).

1. 🧹 잡무 템플릿으로 이슈를 열고 `chore/release-0.2.0` 브랜치를 딴다 ([workflow.md](workflow.md)).
2. 한 커밋으로 아래 두 가지를 바꾼다.
   - `pyproject.toml` 의 `version` 을 올린다. 자리는 `Unreleased` 의 분류가 아니라 항목마다 [번호 붙이는 법](#번호-붙이는-법)
     표로 정한다. `⚠️ 호환 깨짐` 이나 `추가` 가 있으면 작은 자리 (1.0 이후 `⚠️ 호환 깨짐` 은 앞자리)이고, `변경` 은 항목에
     따라 다르다.
   - `## Unreleased` 를 `## 0.2.0 — 2026-11-02` 로 바꾸고, 그 위에 빈 `## Unreleased` 를 새로 둔다.
3. PR 을 열고 머지한다.
4. 머지된 `main` 커밋에 태그를 달고 push 한다.

   ```
   git switch main && git pull
   git tag -a v0.2.0 -m 'v0.2.0'
   git push origin v0.2.0
   ```

5. 태그 push 가 [Release 워크플로](../../.github/workflows/release.yml)를 돌린다. 끝까지 통과했는지 Actions 에서 본다.
   1. 태그 확인 — 태그 커밋이 `main` 에 있는지, 태그가 `pyproject.toml` 버전과 같은지, CHANGELOG 에 그 버전 절이 있는지,
      `Unreleased` 가 비어 있는지 (버전 올리기 PR 뒤에 머지된 변경이 이 버전에 섞이지 않게)
   2. CI — [ci.yml](../../.github/workflows/ci.yml) 전체. 설치본 확인이 sdist·wheel 을 빌드하고 `twine check`·설치 확인을 한다
   3. PyPI — 2 에서 빌드한 파일을 신뢰 게시(Trusted Publishing)로 올린다. API 토큰은 없다
   4. GitHub Release — 본문은 CHANGELOG 의 그 버전 절, 빌드한 파일을 첨부한다

   태그 확인이나 CI 가 실패하면 아무것도 올라가지 않는다. 고친 커밋을 머지하고 태그를 지운 뒤
   (`git push origin :refs/tags/v0.2.0 && git tag -d v0.2.0`) 새 `main` 커밋에 다시 단다. PyPI 단계만 실패했으면
   (pypi.org 게시자 설정 등) 원인을 고치고 그 실행의 실패한 잡을 다시 돌린다.

   Release 워크플로가 끝까지 통과하면 릴리스는 끝난다. PyPI 에서 다시 설치해 보지 않는다. 올라간 파일은 CI 의 설치본
   확인이 새 가상환경에 설치해 돌려 본 바로 그 파일이고, 실제 API 로 도는지는 [매일 API 감시](README.md#매일-api-감시)가
   `main` 으로 본다.

6. README 데모에 나오는 출력(`jibsa --version`·`jibsa guide`·직방 `search listings room`)이 이 버전에서 바뀌었으면, PyPI 에
   올라간 뒤 별도 PR 로 `docs/demo/demo.gif`·`claude.gif` 를 다시 녹화한다 ([README 데모 다시 만들기](#readme-데모-다시-만들기)). 녹화 대본이
   PyPI 에서 설치한 jibsa 를 써서, 올리기 전에 찍으면 이전 버전의 출력이 녹화된다.

태그는 머지 뒤 `main` 에만 단다. 브랜치 커밋에 달면 squash·rebase 머지 때 `main` 에 없는 커밋을 가리키고,
Release 워크플로가 거절한다.

PyPI 에 한 번 올린 버전은 지우거나 같은 번호로 다시 올릴 수 없다. 잘못 올렸으면 pypi.org 에서 그 버전을 yank 하고
고친 패치를 릴리스한다.

## README 데모 다시 만들기

README 의 데모 GIF 는 PyPI 에서 설치한 jibsa 로 녹화하므로, 그 버전이 PyPI 에 올라간 뒤([릴리스 절차](#릴리스-절차) 6) 다시 만든다.

| 바뀐 것 | 다시 만드는 법 |
| --- | --- |
| `jibsa --version`, 직방 `search listings room` 출력 | `docs/demo/demo.gif` — `vhs scripts/demo/demo.tape` (대본이 PyPI 설치본을 쓴다) |
| `jibsa guide`, 직방 원룸 검색 출력 (README 맨 위 Claude Code 데모) | `docs/demo/claude.gif` — `scripts/demo/claude.tape` 머리말의 깨끗한 환경(`env -i …`)으로 `vhs scripts/demo/claude.tape` 를 돌려 다시 녹화한 뒤 `python3 scripts/demo/hide_plan.py docs/demo/claude.gif` |
| README 빠른 시작의 JSON 예시 | PyPI 를 기다리지 않고 바로 같은 가상 매물로 다시 뽑는다 (`scripts/demo/fake_jibsa.py`) |
