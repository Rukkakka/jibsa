<p align="center">
  <img src="https://raw.githubusercontent.com/Rukkakka/jibsa/main/docs/logo.svg" alt="jibsa (집사)" width="280">
</p>

<p align="center">
  <a href="https://pypi.org/project/jibsa/"><img src="https://img.shields.io/pypi/v/jibsa" alt="PyPI"></a>
  <a href="https://pypi.org/project/jibsa/"><img src="https://img.shields.io/badge/python-3.11--3.14-blue" alt="Python 3.11–3.14"></a>
  <a href="https://github.com/Rukkakka/jibsa/actions/workflows/ci.yml"><img src="https://github.com/Rukkakka/jibsa/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/Rukkakka/jibsa/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>

<p align="center">
  직방·네이버 부동산·당근부동산·다방·피터팬의 원룸·오피스텔·빌라·아파트·상가 매물과 실거래가(피터팬은 매물만)를 조회하는 LLM 에이전트용 CLI.<br>
  Korean real estate CLI for LLM agents: search current listings and real transaction prices (listings only for Peterpanz) on Zigbang, Naver Real Estate, Daangn, Dabang and Peterpanz.
</p>

<p align="center">
  <a href="https://github.com/Rukkakka/jibsa#기능">기능</a> ·
  <a href="https://github.com/Rukkakka/jibsa#빠른-시작">빠른 시작</a> ·
  <a href="https://github.com/Rukkakka/jibsa#설치">설치</a> ·
  <a href="https://github.com/Rukkakka/jibsa#llm-에이전트에-연결하기">LLM 에이전트에 연결하기</a> ·
  <a href="https://github.com/Rukkakka/jibsa#문서">문서</a>
</p>

> **집사**: 주인 곁에서 궂은일을 대신 맡아 주는 사람.
> **집 + 사(다)**: 집을 구하는 일.
>
> 집 구하는 수고를 대신 맡아 주는 집사라는 뜻으로 지은 이름이다.

Claude, ChatGPT 같은 LLM 에이전트가 집을 찾을 때 셸로 부르는 도구다. 무엇을 원하는지는 사용자와 LLM 이 정하고, 여러 사이트를 돌며 **지금 거래할 수 있는 매물**을 확인해 오는 심부름은 집사가 맡는다.

![Claude Code 가 jibsa guide 를 읽고 직방에서 강남역 근처 월세 원룸을 조회해 표로 정리하는 터미널 데모. 매물은 데모용 가상 데이터다](https://raw.githubusercontent.com/Rukkakka/jibsa/main/docs/demo/claude.gif)

Claude Code 에 "직방에서 강남역 근처 월세 70만원 이하 원룸 찾아줘" 라고 시킨 실제 화면이다. Claude 가 `jibsa guide` 를 읽고 명령을 골라 조회한 뒤 결과를 표로 정리한다. **매물은 데모용 가상 데이터다.** 에이전트에 연결하는 방법은 [LLM 에이전트에 연결하기](https://github.com/Rukkakka/jibsa#llm-에이전트에-연결하기)에 있다.

> 비공식 API 를 쓴다. 스펙이 예고 없이 바뀔 수 있고, 자동수집은 각 서비스 약관과 상충할 소지가 있으니 개인 조회 용도로만 쓴다.

## 기능

- **매물 찾기** — 원룸·오피스텔·빌라·아파트·상가를 동·역 이름이나 좌표로 찾는다 (직방·네이버·당근·다방·피터팬). 주 단위 단기임대도 찾는다 (직방)
- **매물 상세** — 관리비·옵션·입주일·주차·건물 용도처럼 계약 전에 볼 정보를 준다. 사진·연락처는 원 사이트 링크로 안내한다
- **단지와 가격** — 단지 정보, 실거래가, 기관 시세, 월별·주별 가격 흐름, 동·단지 순위와 분양·청약 일정 (다방)
- **동네 고르기** — 회사까지 지하철 통근 기준으로 매물 찾기, 학교 배정, 동네 후기·단지 근처 어린이집 (당근), 동네 인구·시설 수, 진학률·학원 수로 본 학군과 역 주변 평균 시세 (다방)

다섯 사이트를 한 번에 찾는 통합 검색은 두지 않고(소스끼리 결과를 합치지 않는다) 사이트마다 따로 부른다 (`jibsa zigbang …`, `jibsa naver …`, `jibsa daangn …`, `jibsa dabang …`, `jibsa peterpanz …`). 하려는 일별 명령 표는 [LLM 사용 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/llm.md#무엇을-하려면)에 있다.

- **로그인·API 키·설정 파일이 없다.** 로그인하지 않은 사람이 사이트에서 볼 수 있는 정보만 조회한다 ([원칙](https://github.com/Rukkakka/jibsa#원칙-로그인-없는-기능만))
- **금액은 전부 만원**(`*_manwon`)이다. 원 단위로 주는 네이버도 만원으로 바꿔 준다
  <!-- 리뷰 오탐 (2026-12-24): 네이버는 예시다. 직방 등도 원 단위 값을 환산한다 -->
- 거래가 끝난 매물은 내보내지 않는다
- 사이트 웹에서도 같은 조건으로 볼 수 있는 매물·가격·순서·수만 돌려준다. 사진·중개사 연락처·매물 설명·매물 좌표는 내보내지 않고, 확인·문의는 결과의 `url` 에서 한다 ([원칙](https://github.com/Rukkakka/jibsa#원칙-사이트가-보여-주는-대로))
- 조회 범위·제한·조건 해석은 결과의 `notes` 로 알린다
- 모든 요청이 사이트별 요청 제한을 지나고, 그 상태를 모든 jibsa 프로세스가 함께 쓴다

## 빠른 시작

```bash
uv tool install jibsa        # 또는 pipx install jibsa
jibsa install-browser        # 요청을 보낼 Chromium 을 받는다 (처음 한 번)
jibsa zigbang search listings room 강남역 --trade 월세 --rent-max 70 --limit 1
```

![uv 로 jibsa 를 설치하고 직방에서 강남역 근처 월세 원룸을 직접 조회하는 터미널 데모. 조회 결과의 매물은 데모용 가상 데이터다](https://raw.githubusercontent.com/Rukkakka/jibsa/main/docs/demo/demo.gif)

uv 로 설치하고 직접 조회해 본 장면이다. 설치는 실제 PyPI 설치 화면이고, **조회 결과의 매물은 데모용 가상 데이터다.**

결과는 stdout 에 JSON 하나로 나온다 (에러는 stderr 에 JSON). 아래는 위 명령의 출력 모양이다. 데모 영상과 같은 **가상 매물**(`[가상] 예시 원룸 1`)을 넣어 돌린 것이라 값은 모두 지어낸 것이고, 실제로 조회하면 지금 직방에 올라온 매물이 나온다.

```json
{
  "notes": [
    "[일부] 조건에 맞는 매물이 약 12건 있고, 그중 직방 목록 순으로 1건만 보여 줍니다. 이어 보려면 같은 명령에 --next <결과의 next 값> 을 붙이세요",
    "[참고] 직방은 매물 종류마다 목록이 따로라 --limit 을 종류별로 나눠 각 목록 순서대로 받았습니다: 원룸 약 6건 중 1건 (1번째), 오피스텔 약 3건 중 0건, 빌라 약 3건 중 0건"
  ],
  "result": {
    "total": 12,
    "total_approximate": true,
    "returned": 1,
    "limit": 1,
    "has_more": true,
    "next": "517ade72f5",
    "region": {
      "name": "강남역",
      "address": "서울특별시 강남구 역삼동",
      "lat": 37.497942,
      "lng": 127.027621,
      "legal_division_code": null
    },
    "radius_km": 1,
    "items": [
      {
        "source": "zigbang",
        "id": "99990001",
        "url": "https://www.zigbang.com/home/oneroom/items/99990001",
        "trade_type": "월세",
        "property_type": "원룸",
        "room_type": "분리형원룸",
        "title": "[가상] 예시 원룸 1",
        "deposit_manwon": 1,
        "rent_manwon": 1,
        "manage_cost_manwon": 1,
        "area_m2": 1,
        "area_pyeong": 0.3,
        "floor": "1",
        "floor_number": 1,
        "building_floor": "1",
        "address": "서울특별시 강남구 역삼동 000-1",
        "distance_km": 0.15,
        "registered_date": "2026-10-09",
        "approved_date": null,
        "hug_lessor": null,
        "actual_listing_checked": null
      }
    ]
  }
}
```

더 보려면 같은 명령에 `--next <next 값>` 을 붙여 다음 매물을 이어 받고, `jibsa zigbang listing <id>` 로 관리비·옵션·입주일 같은 상세를 본다. 명령별 옵션과 반환 필드는 [직방](https://github.com/Rukkakka/jibsa/blob/main/docs/zigbang.md)·[네이버](https://github.com/Rukkakka/jibsa/blob/main/docs/naver.md)·[당근](https://github.com/Rukkakka/jibsa/blob/main/docs/daangn.md)·[다방](https://github.com/Rukkakka/jibsa/blob/main/docs/dabang.md)·[피터팬](https://github.com/Rukkakka/jibsa/blob/main/docs/peterpanz.md) 사용법에 있다.

## 설치

**처음이면 설치 스크립트 한 줄로 끝난다.** uv(설치 도구)·jibsa 설치, PATH 등록, Windows 한글 출력 설정, jibsa 가 요청을 보낼 브라우저(Chromium) 받기, Codex·Claude Code 지침 한 줄까지 한 번에 한다. 다시 실행하면 jibsa 를 최신 버전으로 올린다.

```powershell
# Windows: 시작 메뉴에서 PowerShell 을 열어 (cmd 아님) 붙여 넣는다. 끝나면 그 창에서 바로 쓸 수 있다
irm https://raw.githubusercontent.com/Rukkakka/jibsa/main/scripts/install/install.ps1 | iex
```

```bash
# macOS·Linux: 터미널에 붙여 넣는다
curl -LsSf https://raw.githubusercontent.com/Rukkakka/jibsa/main/scripts/install/install.sh | sh
```

스크립트가 하는 일과 설치 뒤 에이전트에서 쓸 때 주의할 점은 [설치 문서의 한 줄 설치](https://github.com/Rukkakka/jibsa/blob/main/docs/install.md#한-줄-설치)에 있다.

jibsa 는 현재 Python 3.11~3.14 만 보장한다 (CI 가 macOS·Linux·Windows 에서 확인한 버전, 3.15 는 확인 전). 직접 설치하려면 이 범위의 Python 이 필요하고 (uv 로 설치하면 없어도 된다. 다만 uv 는 Python 이 없으면 가장 새 버전을 받으니 `uv tool install --python 3.14 jibsa` 처럼 고른다), 셋 중 하나만 하면 된다.

| 방법 | 설치 | 업데이트 |
| --- | --- | --- |
| **uv** (권장) | `uv tool install jibsa` | `uv tool upgrade jibsa` |
| pipx | `pipx install jibsa` | `pipx upgrade jibsa` |
| pip + 가상환경 | `python3 -m venv ~/.venvs/jibsa && ~/.venvs/jibsa/bin/pip install jibsa` | `~/.venvs/jibsa/bin/pip install -U jibsa` |

```bash
jibsa install-browser   # 요청을 보낼 Chromium 을 받는다. 처음과 업데이트 뒤에 한 번 (설치 스크립트는 대신 한다)
jibsa --help            # 명령 목록이 나오면 성공
jibsa limits            # 요청 제한 상태 JSON. 네트워크 요청은 보내지 않는다
```

jibsa 는 사이트 화면을 실제로 연 Chromium 으로 요청해, 헤더·쿠키·TLS 가 일반 브라우저와 같다. Chromium 은 Windows·macOS·Ubuntu·Debian 계열 리눅스에서 돈다.

설치하지 않고 한 번 써 보려면 `uvx jibsa --help` 로 부른다. 실제 조회는 Chromium 이 있어야 해서 먼저 `uvx jibsa install-browser` 를 한 번 실행한다. 아직 릴리스하지 않은 최신 수정은 `uv tool install git+https://github.com/Rukkakka/jibsa` 로 받는다.

**준비물(Python·git) 설치, Windows·PowerShell 명령, `command not found` 일 때 PATH 설정, 특정 버전 설치, 삭제**는 [설치 문서](https://github.com/Rukkakka/jibsa/blob/main/docs/install.md)에 있다. 버전마다 바뀐 점은 [변경 기록](https://github.com/Rukkakka/jibsa/blob/main/CHANGELOG.md)에 있다.

## LLM 에이전트에 연결하기

에이전트에게는 사용 문서 전체 대신 [LLM 사용 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/llm.md) 하나만 먼저 읽게 한다. 명령 고르는 법, 출력 읽는 법, 에러 대응을 짧게 모은 문서로, 설치본에 들어 있어 `jibsa guide` 로 바로 출력된다 (설치한 버전과 내용이 같고 네트워크를 쓰지 않는다). 더 자세한 설명이 필요하면 에이전트가 `jibsa guide zigbang listing` 처럼 사이트별 문서에서 필요한 절만 골라 읽는다. 에이전트 지침 파일(`CLAUDE.md`, `AGENTS.md` 등)에 이렇게 적어 두면 된다.

```text
집을 찾을 때는 jibsa CLI 를 쓴다. 처음 쓰기 전에 `jibsa guide` 를 실행해 읽고 그 규칙을 따른다.
```

[설치 스크립트](https://github.com/Rukkakka/jibsa#설치)는 Codex(`~/.codex/AGENTS.md`)·Claude Code(`~/.claude/CLAUDE.md`)를 쓰고 있으면 이 줄을 넣어 준다. [맨 위 영상](https://github.com/Rukkakka/jibsa#readme)이 이 한 줄을 적어 둔 폴더에서 Claude Code 에 매물을 찾게 한 장면이다. 지침 파일의 두 번째 줄("이 폴더의 jibsa 는 데모용 가상 매물을 돌려준다")은 데모용이다.

## 설정

로그인·API 키·설정 파일은 없다. 환경 변수는 아래만 쓴다.

| 환경 변수 | 하는 일 |
| --- | --- |
| `JIBSA_STATE_DIR` | 요청 제한 상태, 매물 검색 이어 받기 표, 사이트가 브라우저에 심은 쿠키를 둘 디렉터리. 기본은 `~/.cache/jibsa`. 기본 위치에 쓸 수 없는 환경(샌드박스 등)이면 쓸 수 있는 폴더로 바꾼다 |
| `XDG_CACHE_HOME` | 설정해 두었으면 그 아래 `jibsa` 를 쓴다 (`JIBSA_STATE_DIR` 이 우선) |
| `PYTHONUTF8` | Windows 에서 `1` 로 설정한다 (아래) |
| `HTTPS_PROXY`·`ALL_PROXY`·`NO_PROXY` (소문자도) | 프록시를 거쳐야 하는 환경에서 jibsa 가 띄우는 브라우저가 쓸 프록시. `HTTPS_PROXY` 가 없으면 `ALL_PROXY` 를 쓰고, `NO_PROXY` 는 프록시를 거치지 않을 호스트(쉼표로 구분, `example.com` 은 하위 도메인까지, `*` 면 프록시를 쓰지 않음)다. `HTTPS_PROXY`·`ALL_PROXY` 가 없으면 브라우저가 OS 프록시 설정을 따른다. http·https·socks4·socks5 를 받고, 아이디·비밀번호가 있는 SOCKS 프록시는 받지 않는다 |

### Windows 에서 쓸 때

Windows 의 Python 은 출력 인코딩이 기본으로 UTF-8 이 아니다 (한국어 Windows 는 cp949). LLM 에이전트가 jibsa 를 부르면 출력이 파이프로 넘어가는데, 이때 한글이 깨지거나 cp949 에 없는 문자(이모지 등)에서 오류가 날 수 있다. 아래처럼 사용자 환경 변수를 설정하고 새 터미널을 연다 ([설치 스크립트](https://github.com/Rukkakka/jibsa#설치)로 설치했으면 이미 되어 있다). macOS·Linux 는 따로 할 것이 없다.

```powershell
setx PYTHONUTF8 1
```

## 왜 만들었나

LLM이 검색 결과만으로 집을 찾으면 이미 내려간 매물을 소개하거나, API를 추측해서 호출하다 차단되거나, 원과 만원을 혼동할 수 있다. 집사는 소스별 조회 절차와 요청 제한을 지키고, 현재 거래 가능한 매물을 공통 JSON 형식과 만원 단위로 돌려준다. 확인·사진·문의·계약은 결과의 `url`에서 한다.

## 원칙: 사이트가 보여 주는 대로

집사는 부동산 사이트를 대체하는 도구가 아니라, 사이트가 로그인 없이 보여 주는 것을 LLM 에이전트가 JSON 으로 그대로 받게 하는 창이다. 맡는 일은 매물을 고르는 단계까지다. 사진·매물 설명·중개사 연락처·매물 좌표는 내보내지 않고, 확인·문의·계약은 결과의 `url` 로 원 사이트에서 한다.

그래서 **사이트가 보여 주는 사실과 어긋나지 않게 한다.** 결과의 매물·가격·순서·수는 그 사이트 웹에서도 같은 조건으로 볼 수 있는 것이어야 한다. 웹에 없는 결과를 만드는 일(다른 API 로 대신 찾기, 받은 결과를 다시 거르거나 합치거나 다시 세우기, 후보 중 하나를 임의로 고르기)은 하지 않는다. 그 안에서는 웹보다 편하게 만들어도 된다. 한 번에 더 받기, 탭을 한 번에 보기, 웹에 없는 조건으로 좁히기, 웹 UI 에 없지만 서버가 받는 조합을 쓰기는 모두 된다. 웹의 화면 구조·페이지 크기·클릭 순서를 그대로 따를 필요는 없다.

판정 기준은 "웹과 같은가" 가 아니라 **"이 결과를 사이트에서도 얻을 수 있는가"** 다. 웹에 있는데 집사에 없는 기능은 괜찮다 (넣을지는 따로 고른다). 집사가 사이트에서 얻을 수 없는 결과를 내는 것은 안 된다. 같은 API 로 더 편하게 하는 것은 되고, 어디가 어떻게 다른지는 그 소스의 개발 가이드에 적는다 ([웹 화면과의 대응](https://github.com/Rukkakka/jibsa/blob/main/docs/development/provider-conventions.md#웹-화면과의-대응)).

## 원칙: 로그인 없는 기능만

집사는 **로그인하지 않은 사람도 사이트에서 볼 수 있는 정보만** 제공한다. 계정·쿠키·API 키를 받지 않고, 로그인이 필요한 API는 쓰지 않는다.

그래서 각 사이트에 있더라도 다음 기능은 넣지 않는다.

- 관심 단지·관심 매물, 최근 본 단지, 내 집 인증처럼 로그인해야 쓰는 기능
- 문의·예약·신고처럼 사용자를 대신해 무언가를 보내는 기능

새 API를 추가할 때도 로그인 없이 호출되는지 먼저 확인하고, 로그인이 필요하면 추가하지 않는다.

## 문서

사용 문서

- [LLM 사용 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/llm.md): 에이전트용 요약. 처음 읽을 문서
- [설치](https://github.com/Rukkakka/jibsa/blob/main/docs/install.md): 준비물, 설치 방법 세 가지, PATH, 업데이트·삭제
- [공통 사용 규칙](https://github.com/Rukkakka/jibsa/blob/main/docs/common.md): JSON 출력, 금액·누락값, 오류 대응, 요청 제한과 `limits`
- [당근 CLI 사용법](https://github.com/Rukkakka/jibsa/blob/main/docs/daangn.md)
- [다방 CLI 사용법](https://github.com/Rukkakka/jibsa/blob/main/docs/dabang.md)
- [피터팬 CLI 사용법](https://github.com/Rukkakka/jibsa/blob/main/docs/peterpanz.md)
- [네이버 CLI 사용법](https://github.com/Rukkakka/jibsa/blob/main/docs/naver.md)
- [직방 CLI 사용법](https://github.com/Rukkakka/jibsa/blob/main/docs/zigbang.md)
- [변경 기록](https://github.com/Rukkakka/jibsa/blob/main/CHANGELOG.md): 버전별로 바뀐 점

개발 문서

- [공통 개발 규약](https://github.com/Rukkakka/jibsa/blob/main/AGENTS.md) · [개발 환경](https://github.com/Rukkakka/jibsa/blob/main/docs/development/README.md) · [버전·릴리스](https://github.com/Rukkakka/jibsa/blob/main/docs/development/release.md)
- [당근 개발 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/development/providers/daangn.md)
- [다방 개발 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/development/providers/dabang.md)
- [네이버 개발 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/development/providers/naver.md)
- [직방 개발 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/development/providers/zigbang.md)
- [피터팬 개발 가이드](https://github.com/Rukkakka/jibsa/blob/main/docs/development/providers/peterpanz.md)

## 기여

버그·기능 제안은 [이슈](https://github.com/Rukkakka/jibsa/issues/new/choose)로 연다.
코드를 고치려면 [기여 안내](https://github.com/Rukkakka/jibsa/blob/main/CONTRIBUTING.md)를 먼저 읽는다.

## 라이선스

[MIT](https://github.com/Rukkakka/jibsa/blob/main/LICENSE)
