"""소스마다 모든 CLI 명령을 실제로 불러 비공식 API 가 깨졌는지 본다 (매일 새벽 `.github/workflows/api-monitor.yml`).

매일 실행은 `DAILY_GROUPS`(직방·당근·다방·피터팬)만 돈다. 네이버는 GitHub 러너에서 응답을 받지 못해 매일 실행에서 빼고, 필요할 때 로컬에서
`run naver` 로 돌린다.

명령마다 넷으로 나눈다 (docs/development/README.md '매일 API 감시'). 고장은 jibsa 가 실제로 안 될 때만 쓴다 (2026-11-23 사용자 결정).

- 정상: exit 0 이고 정한 칸(`Step.expect`, `Step.also_expect` 가 있으면 그 칸까지)에 값이 있음. 빈 목록도 사이트의 평소 답인 칸(`Step.empty_ok`)은 비어도 정상
- 고장: 응답 형식 오류·서버 거절·내부 오류 같은 에러, 정한 칸이 비어 있음, JSON 이 아닌 출력, 대체 경로로 돌았거나 덤 조회가
  깨졌다는 안내(`UPDATE_NEEDED`·`UPDATE_MAYBE_NEEDED`). 결과가 0건일 리 없는 곳(역삼동·강남역·강남구 등)만 찾아서,
  비어 있으면 사이트가 바뀐 것으로 본다
- 확인 못 함: 요청 제한·네트워크 오류·서버 5xx·첫 화면 차단(401·403·451)·방금 내려간 매물·시간 초과, 앞 명령이 넘길 번호를
  주지 않아 건너뛴 명령,
  사이트가 빈 목록을 줄 때가 있는 칸(`Step.may_be_empty`)이 빔, 덤 조회가 잠깐 실패해(업데이트 문구 없는 `[실패]`) 정한 칸이
  빔. 사이트가 바뀐 것인지 알 수 없다
- 경고: 주 1회 검사(웹 값 대조)에서 jibsa 가 웹에서 옮겨 적은 값이 지금 웹과 다르거나, 검사가 번들에서 값을 찾지 못함(번들 구조가
  바뀜·검사 코드 오류). jibsa 는 아직 동작한다. 실행은 성공으로 끝나고 `api-warning` 이슈로 알린다. 직방 위약금 표가 웹과 다른
  것은 출력이 틀린 것이라 고장이다. 매일 명령 줄에서 목록 결과의 `has_more` 와 `[일부]` 안내가 어긋나면(`_more_mismatch`)
  명령은 정상으로 보고 경고로 알린다 (웹 값과 상관없는 jibsa 판정 어긋남)

    python scripts/monitor/api_check.py run zigbang --out result-zigbang.json
    python scripts/monitor/api_check.py report result-*.json [--issues] [--dry-run]

새 CLI 명령이나 매물을 찾는 새 방식(다른 API 를 쓰는 경로)을 만들면 GROUPS 에 넣는다. tests/test_cli.py 가 CLI 명령 목록과 대조한다.

명령 말고 따로 보는 것: jibsa 가 웹 번들에서 옮겨 적은 값이 지금 웹 번들에도 있는지. 서버가 옛 값도 받으면 명령은 정상으로
돌아 명령 감시로는 알 수 없다. 직방 SDK 버전·직방 단기임대 위약금 표(상세 화면 번들 조각)·당근 GraphQL 쿼리(해시가 바뀜·사라짐·이름만
바뀜·새로 생김)·다방 API 버전을 주 1회(`WEEKLY_CHECKS`, 한국 시간 월요일 또는 `--weekly`) 본다. 다르면 경고이고 직방 위약금 표가
다른 것만 고장이다. 당근 새 쿼리의 기준 목록은 `daangn_web_queries.txt` 이고
살펴본 뒤 `daangn-queries` 로 다시 쓴다.

    python scripts/monitor/api_check.py run daangn --out result-daangn.json --weekly
    python scripts/monitor/api_check.py daangn-queries
"""

import argparse
import datetime
import json
import os
import re
import string
import subprocess
import sys
import tempfile
from collections import deque
from collections.abc import Callable
from dataclasses import (
    dataclass,
    replace,
)
from pathlib import Path

from typing import Any


@dataclass(frozen=True)
class Capture:
    """결과에서 뒤 명령에 넘길 값 하나. 목록 칸의 항목 중 조건에 맞는 첫 항목에서 꺼낸다.

    조건에 맞는 다음 항목들은 남겨 두었다가, 넘긴 매물이 내려간 매물로 나오면 한 번 더 부를 때 쓴다 (`run_group`).

    Args:
        name: 뒤 명령 인자의 `{name}` 에 채울 이름. 이미 담긴 이름이면 덮어쓰지 않는다.
        items: 결과(`result`)의 목록 칸. 점으로 이어 안쪽 목록을 가리킨다 (예: `items`, `complexes.items`). 비우면 결과 바로 아래
            칸에서 꺼낸다 (이어 받기 번호 `next`).
        field: 항목에서 꺼낼 칸 (예: `id`). 숫자면 문자열로 바꾼다.
        prefix: 이 글자로 시작하는 값만 (직방 단지 ID 의 `apt-`·`officetel-`).
        largest: 주면 이 칸이 가장 큰 항목에서 꺼낸다 (거래가 있을 평형을 고르려고 세대수가 가장 많은 평형).
        where: 주면 (칸, 값) 이 같은 항목만 본다 (단지 학교 중 중학교만).
    """

    name: str
    items: str
    field: str
    prefix: str = ''
    largest: str = ''
    where: tuple[str, str] | None = None


@dataclass(frozen=True)
class Step:
    """감시할 명령 하나.

    Args:
        label: 결과 표에 쓰는 이름.
        command: CLI 명령 경로 (예: `('zigbang', 'search', 'listings', 'room')`). 그룹 옵션으로 부르는 경로는 그룹까지
            (`('zigbang', 'search', 'listings')` + `--complex`).
        args: 인자. `{name}` 은 앞 명령의 `Capture` 값으로 채운다.
        expect: 값이 있어야 정상인 칸. 결과(`result`) 아래 경로이고 점으로 이어 안쪽 칸을 가리킨다 (목록은 `items`,
            `listing_count_trend.weeks`).
        captures: 이 결과에서 뒤 명령에 넘길 값.
        may_be_empty: 사이트가 같은 지역에도 빈 목록을 줄 때가 있는 칸이면 True. 비어 있으면 고장 대신 확인 못 함이다
            (다방 청약 일정).
        empty_ok: 빈 목록도 사이트의 평소 답인 칸이면 True. 비어 있어도 정상이다 (당근 인기 급상승 단지. 동으로 부를 때 이른
            아침에 자주 비었다).
        also_expect: expect 와 함께 값이 있어야 정상인 칸. 같은 명령 결과의 다른 덤 조회 칸을 한 번 불러 같이 본다 (네이버 빌라
            단지 주변 실거래·평당 실거래가).
    """

    label: str
    command: tuple[str, ...]
    args: tuple[str, ...]
    expect: str
    captures: tuple[Capture, ...] = ()
    may_be_empty: bool = False
    empty_ok: bool = False
    also_expect: tuple[str, ...] = ()


# 명령 하나가 요청 제한 대기(최대 60초)를 몇 번 거쳐도 끝날 시간
COMMAND_TIMEOUT_SECONDS: int = 300
# 결과·표·이슈에 쓰는 날짜의 시간대. 러너는 UTC 라 한국 04:17 실행이 전날 날짜로 찍혔다 (2026-10-18 실행이 2026-10-17).
# 정리 잡에는 jibsa 가 없어 jibsa 의 kst_today 를 가져오지 않는다
KST: datetime.timezone = datetime.timezone(datetime.timedelta(hours=9), 'KST')
# 단기임대 날짜 상세(`listing --check-in/--check-out` 의 예약 가능 여부)는 앞날 기간만 받아 실행하는 날로 정한다. 이만큼 뒤에 입주해 1주 머문다
STAY_CHECK_IN_DAYS: int = 14

ROOM: tuple[str, ...] = ('zigbang', 'search', 'listings', 'room')
APT: tuple[str, ...] = ('zigbang', 'search', 'listings', 'apt')
ZIGBANG_LISTINGS: tuple[str, ...] = ('zigbang', 'search', 'listings')
ZIGBANG_LISTING: tuple[str, ...] = ('zigbang', 'listing')
NAVER_LISTINGS: tuple[str, ...] = ('naver', 'search', 'listings')
DAANGN_LISTINGS: tuple[str, ...] = ('daangn', 'search', 'listings')
DABANG_LISTINGS: tuple[str, ...] = ('dabang', 'search', 'listings')
PETERPANZ_LISTINGS: tuple[str, ...] = ('peterpanz', 'search', 'listings')

# 러너 하나가 소스 하나를 돈다. 러너마다 IP 와 요청 제한 상태가 따로라 한 소스가 막혀도 다른 소스 검사는 그대로 된다.
# 매물 검색은 찾는 방식(동 이름 경계·역 반경·좌표 반경·단지)마다 쓰는 API 가 달라 방식별로 부른다. --limit 은 작게 준다
# (감시는 결과가 있는지만 보고, 네이버는 요청 제한이 가장 엄격하다). 이어 받기(--next)는 첫 결과에서 쓰지 않는 서버 커서·offset
# (직방 아파트 offset, 당근 동·지도 범위·역·대학 목록 after, 네이버 seed·lastInfo)을 보내 사이트가 바꾸면 따로 깨질 수 있어,
# 그 방식마다 앞 결과의 next 로 한 번 더 부른다. 인자는 앞 명령과 같아야 한다 (다른 지역·조건의 next 는 INVALID_ARGUMENT)
GROUPS: dict[str, tuple[Step, ...]] = {
    'zigbang': (
        Step('지역 찾기 역삼동', ('zigbang', 'search', 'locations'), ('역삼동',), 'results.items'),
        Step(
            '원룸 동 경계 역삼동', ROOM, ('역삼동', '--limit', '2'), 'items',
            (Capture('room', 'items', 'id'), Capture('room_next', '', 'next')),
        ),
        Step('원룸 이어 받기 역삼동', ROOM, ('역삼동', '--limit', '2', '--next', '{room_next}'), 'items'),
        Step('원룸 상세', ZIGBANG_LISTING, ('{room}',), 'id'),
        # 오피스텔 건물은 매물이 있는 건물이어야 해서 매물 목록에서 고른다
        Step(
            '원룸 역 반경 강남역', ROOM, ('강남역', '--limit', '5'), 'items',
            (Capture('officetel', 'items', 'complex_id', prefix='officetel-'),),
        ),
        Step(
            '아파트 동 목록 역삼동', APT, ('역삼동', '--limit', '2'), 'items',
            (Capture('apt_listing', 'items', 'id'), Capture('apt_next', '', 'next')),
        ),
        Step('아파트 이어 받기 역삼동', APT, ('역삼동', '--limit', '2', '--next', '{apt_next}'), 'items'),
        # 신규분양 빼기는 다른 서버 인자(includeOfferItem=false)를 보내는 경로다. 호 묶음은 여기서 고른다: 신규분양 호는 직방시세가
        # 없어(2026-11-20 리뷰 실측: 서패동 분양 묶음 19034254-trade 는 시세 null·[실패] 안내 없음) 아래 단계가 고장으로 잘못 알린다.
        # 묶인 매물이 가장 많은 줄의 묶음을 본다 (여러 매물을 매물마다 상세로 바꾸는 길까지 확인)
        # 단지(`{apt}`)도 여기서 고른다: 신규분양 카드도 `apt-` 단지 ID 를 갖고 그 단지는 단지 직방시세가 없다(2026-11-20 리뷰 실측:
        # 서패동 신규분양 카드의 apt-94091 은 직방시세 범위(지금 estimated_ranges.sale)가 null 이고 [실패] 안내가 없다)
        Step(
            '아파트 동 목록 신규분양 빼기 역삼동', APT, ('역삼동', '--no-presale', '--limit', '2'), 'items',
            (
                Capture('apt', 'items', 'complex_id', prefix='apt-'),
                Capture('apt_catalog', 'items', 'catalog_id', largest='realtor_count'),
            ),
        ),
        Step('아파트 상세', ZIGBANG_LISTING, ('{apt_listing}',), 'id'),
        # 호 정보(item_catalogs/ho-info)는 덤이라 실패해도 값이 null 로 남고 명령은 성공한다. 직방은 시세가 없는 호에 0 을 주기도 해
        # jibsa 가 null 로 낸다(service/apt/detail.py `_known_price`). 그래서 시세가 비면 고장 대신 확인 못 함이다. 응답 형식이 바뀌어 호
        # 정보를 읽지 못하면 [실패] 안내에 업데이트 문구가 붙어 고장으로 잡힌다
        Step(
            '아파트 같은 호 묶음', ('zigbang', 'catalog'), ('{apt_catalog}',), 'items',
            also_expect=('estimated_prices.sale.price_manwon',), may_be_empty=True,
        ),
        # 역 이름은 그 역이 속한 동을 찾아(/apt/locals/polygon) 그 동의 지역 목록을 준다
        Step('아파트 역이 속한 동 강남역', APT, ('강남역', '--limit', '2'), 'items'),
        # 역 주변 단지는 웹 '주변단지' 목록(/apt/danjis/ids, 조회수 순)에 역 주변 단지 정보(/apt/subways/{id})의 거리를 붙인다
        Step('역 주변 아파트 단지 강남역', ('zigbang', 'search', 'complexes'), ('강남역', '--limit', '3'), 'items'),
        # 학교·동·구는 같은 단지 ID 목록 API(/apt/danjis/ids)에 type 만 바꿔 보내고(school·local), 이름·주소·세대수·둘째 줄은 단지 카드
        # (/apt/danjis/details)에서 받는다. 학교는 주변 단지 정보(/apt/schools/{학교 코드}), 동·구는 지역 해석을 더 부른다
        # 학교 정보(`school`)는 배정단지를 찾으려고 먼저 받는 학교 조회(/apt/schools/{학교 코드})의 같은 응답이라 본 조회 칸이다 (실패하면 명령이 에러)
        Step(
            '학교 배정 아파트 단지 해누리중학교', ('zigbang', 'search', 'complexes'), ('해누리중학교', '--limit', '3'), 'items',
            also_expect=('school',),
        ),
        # 최근입주 목록은 곧 입주 예정이거나 최근 1년 내 입주한 단지만 담아 사이트가 정상이어도 빌 수 있다 (2026-11-20 실측: 가락동 1곳·송파구 4곳)
        Step(
            '동 최근입주 아파트 단지 가락동', ('zigbang', 'search', 'complexes'), ('가락동', '--limit', '3'), 'items',
            may_be_empty=True,
        ),
        Step(
            '구 최근입주 아파트 단지 송파구', ('zigbang', 'search', 'complexes'), ('송파구', '--limit', '3'), 'items',
            may_be_empty=True,
        ),
        # --tab 은 순서 탭(order=areaPrice 등)을 서버에 보내는 경로다
        Step('역 주변 아파트 단지 평당가 순 강남역', ('zigbang', 'search', 'complexes'), ('강남역', '--tab', '평당가', '--limit', '3'), 'items'),
        # 지역 화면(동·구)은 평형대별 시세(/apt/locals/{코드} 응답의 price 칸)를 기대 칸으로 보고, 지역 거래량·평당 추이는 덤 조회라 같이 본다.
        # 인구·세대는 구에서만 받는 덤이다 (동은 서버가 빈 목록을 주고 웹도 인구 탭이 없어 키가 없다)
        Step(
            '지역 정보 동 가락동', ('zigbang', 'region-info'), ('가락동',), 'by_pyeong_range',
            also_expect=('monthly_volumes', 'price_trend.lines'),
        ),
        Step(
            '지역 정보 구 송파구', ('zigbang', 'region-info'), ('송파구',), 'by_pyeong_range',
            also_expect=('population.people', 'population.household_months'),
        ),
        Step('지역 실거래 송파구', ('zigbang', 'region-real-price'), ('송파구', '--period', '30일', '--limit', '3'), 'items'),
        # 랭킹(거래량순)은 실거래 등록 기준이라 기본 기간(이번달)은 매달 1일 새벽(감시 시각)에 비어 고장으로 잡힐 수 있어 지난달로 부른다
        Step('지역 단지 랭킹 송파구', ('zigbang', 'region-ranking'), ('송파구', '--period', '지난달', '--limit', '3'), 'items'),
        # 평형 정보(danjis/{id}/room-types)는 덤이라 실패해도 명령은 성공한다. 그 칸(단지 직방시세 범위)은 직방이 정상 단지에도 시세를
        # 주지 않아 null 일 수 있다 (2026-11-21 실측: 아크로서초 minSalesPrice 가 null). 그래서 비면 고장 대신 확인 못 함이고,
        # 응답 형식이 바뀌어 읽지 못하면 [실패] 안내에 업데이트 문구가 붙어 고장으로 잡힌다
        Step(
            '아파트 단지', ('zigbang', 'complex'), ('{apt}',), 'name', (Capture('apt_pyeong', 'pyeongs', 'pyeong_id'),),
            also_expect=('estimated_ranges.sale',), may_be_empty=True,
        ),
        Step('아파트 실거래가', ('zigbang', 'real-price'), ('{apt}', '--limit', '3'), 'items'),
        # 전체는 서버 거래 유형 all 을 보내 매매와 전월세를 한 목록으로 받는다 (거래마다 trade_type)
        Step('아파트 실거래가 전체', ('zigbang', 'real-price'), ('{apt}', '--trade', '전체', '--limit', '3'), 'items'),
        # 평형별 실거래는 다른 API 다. 고른 평형에 거래가 없을 수 있어 거래 칸 대신 평형 칸을 본다. API 가 바뀌면 첫 응답의 평형
        # 목록 확인(`get_real_prices` 의 첫 쪽 확인)이 NOT_FOUND 를 내 고장으로 잡힌다
        Step('아파트 평형 실거래가', ('zigbang', 'real-price'), ('{apt}', '--pyeong-id', '{apt_pyeong}', '--limit', '3'), 'pyeong_id'),
        # 시세 추이는 단지 줄(`lines`)이 기대 칸이다. 비교 후보(comparable_complexes)는 비교할 만한 단지가 없는 단지도 정상이라 보지
        # 않고, `may_be_empty` 는 Step 전체에 걸려 `lines` 가 빈 고장도 가리므로 걸지 않는다. 평형 추이(--pyeong-id)는 다른 API 라
        # 따로 부르고, 고른 평형에 거래·시세가 없어 달 목록이 빌 수 있어 평형 칸을 기대 칸으로 본다
        # 리뷰 오탐 (2026-11-22): 시세가 없는 단지(apt-90913·apt-94457)도 구 줄(kind '구')은 와서 lines 가 비지 않는다. 그래서 '아파트 단지' 처럼 may_be_empty 를 걸지 않는다
        Step('아파트 시세 추이', ('zigbang', 'price-trend'), ('{apt}',), 'lines'),
        Step(
            '아파트 평형 시세 추이', ('zigbang', 'price-trend'), ('{apt}', '--pyeong-id', '{apt_pyeong}', '--period', '1년'), 'pyeong_id',
            also_expect=('months',), may_be_empty=True,
        ),
        Step('아파트 단지 매물', ZIGBANG_LISTINGS, ('--complex', '{apt}', '--limit', '2'), 'items'),
        Step('오피스텔 건물', ('zigbang', 'complex'), ('{officetel}',), 'name'),
        Step('오피스텔 건물 매물', ZIGBANG_LISTINGS, ('--complex', '{officetel}', '--limit', '2'), 'items'),
        Step(
            '상가 역 반경 강남역', ('zigbang', 'search', 'listings', 'store'), ('강남역', '--limit', '2'), 'items',
            (Capture('store', 'items', 'id'),),
        ),
        Step('상가 상세', ZIGBANG_LISTING, ('{store}',), 'id'),
        # 동 이름은 반경(상권) 대신 법정동 코드(지역)로 찾는다
        Step('상가 동 역삼동', ('zigbang', 'search', 'listings', 'store'), ('역삼동', '--limit', '2'), 'items'),
        Step(
            '단기임대 지역 강남구', ('zigbang', 'search', 'listings', 'stay'), ('강남구', '--limit', '2'), 'items',
            (Capture('stay', 'items', 'id'),),
        ),
        # 후기 수(guest/items/reviews)는 덤이라 실패해도 null 로 남고 명령은 성공한다. 후기가 없으면 0 이라 값이 있다. 임대인의 다른 방
        # 수(host_other_listing_count)는 임대인 ID 가 없거나 0 이하면 안내 없이 null 이라 정상에서도 비므로 기대 칸으로 걸지 않는다
        Step('단기임대 상세', ZIGBANG_LISTING, ('{stay}',), 'id', also_expect=('review_count',)),
        # 날짜를 주면 상세의 막힌 날짜(schedules)로 예약 가능 여부를 붙인다. 예약된 기간이면 false 라 값 대신 상세가 오는지만 본다
        Step('단기임대 날짜 상세', ZIGBANG_LISTING, ('{stay}', '--check-in', '{check_in}', '--check-out', '{check_out}'), 'id'),
        # 역 이름은 직방 단기임대 역 검색, --radius 를 주면 지도 핀이다
        Step('단기임대 역 검색 강남역', ('zigbang', 'search', 'listings', 'stay'), ('강남역', '--limit', '2'), 'items'),
        # 층 조건은 서버가 받는 floor 인자로 보낸다
        Step('단기임대 층 조건 강남역', ('zigbang', 'search', 'listings', 'stay'), ('강남역', '--floor', '2-10층', '--limit', '2'), 'items'),
        Step('단기임대 지도 반경 강남역', ('zigbang', 'search', 'listings', 'stay'), ('강남역', '--radius', '1', '--limit', '2'), 'items'),
    ),
    'naver': (
        Step('하위 지역 강남구', ('naver', 'regions'), ('강남구',), 'items'),
        # 추이 셋(매물 수·평당가·거래 수)은 엔드포인트가 따로라 하나만 고장 나도 그 칸만 null 이다. 셋 다 본다
        Step(
            '동네 추이 역삼동', ('naver', 'region-trend'), ('역삼동',), 'listing_count_trend.weeks',
            also_expect=('asking_price_per_pyeong.weeks', 'trade_count_trend.weeks'),
        ),
        # 전국은 지역 해석 없이 법정동 코드 0000000000 으로 부른다
        Step('전국 추이', ('naver', 'region-trend'), ('전국',), 'listing_count_trend.weeks'),
        # 구·군 이름은 경계 전체(legalDivisionType GUN)로 찾는다
        Step('매물 구 전체 성동구', NAVER_LISTINGS, ('성동구', '--limit', '2'), 'items'),
        # 구 없는 시는 하위 지역 목록 1회로 구가 없는지 본 뒤 시 경계 전체(GUN)로 찾는다
        # 경계를 못 정해 반경 검색으로 떨어지면 boundary 가 빠진다 (items 만 보면 반경 결과도 통과한다)
        Step('매물 시 전체 구리시', NAVER_LISTINGS, ('구리시', '--limit', '2'), 'items', also_expect=('boundary',)),
        # 시·군·구가 하나뿐인 시·도(세종)는 하위 지역 목록 1회로 확인한 뒤 그 시·군·구 경계(GUN)로 찾는다
        Step('매물 시·도 전체 세종', NAVER_LISTINGS, ('세종시', '--limit', '2'), 'items'),
        Step('단지 목록 구 전체 성동구', ('naver', 'search', 'complexes'), ('성동구', '--limit', '1'), 'items'),
        Step('재개발 구역 구 전체 성동구', ('naver', 'search', 'redevelopments'), ('성동구', '--limit', '1'), 'items'),
        Step(
            '매물 동 전체 역삼동', NAVER_LISTINGS, ('역삼동', '--limit', '2'), 'items',
            (Capture('article', 'items', 'id'), Capture('dong_next', '', 'next')),
        ),
        Step('매물 동 전체 이어 받기 역삼동', NAVER_LISTINGS, ('역삼동', '--limit', '2', '--next', '{dong_next}'), 'items'),
        # address 는 매물 법정동 코드로 법정동 이름을 받는 덤 조회(legalDivision/infoList)라, 실패해도 id 는 있고 address 만
        # null + [실패] 다. id 만 보면 그 고장을 정상으로 넘긴다 (2026-11-20 리뷰)
        Step('매물 상세', ('naver', 'listing'), ('{article}',), 'id', also_expect=('address',)),
        # 옛 형식 관리비(article/oldMaintenanceFee)는 관리비 정보(article/maintenanceFee)로 칸을 만들지 못하는 매물에서만 더 부른다.
        # 상가에 그런 매물이 많아 상가 상세로 부른다 (상가 2662726134·2662924651 모두 불렀다, 2026-11-24). 그날 첫 상가가 관리비
        # 정보로 칸을 만들면 옛 형식은 부르지 않고 지나간다. 요청이 실패하거나 응답 자료형이 바뀌면 [실패] 업데이트 안내로 고장이 된다.
        # 금액 칸 이름(amount)이 바뀌거나 isSuccess false 가 오면 안내 없이 manage_cost_manwon 만 null 이라 그 칸도 본다. 관리비가
        # 원래 없는 상가도 있어 비면 고장 대신 확인 못 함이고, 사흘 이어지면 알린다 (직방 덤 조회 단계와 같다, 2026-11-24 리뷰)
        Step(
            '상가 매물 동 전체 역삼동', NAVER_LISTINGS, ('역삼동', '-t', '상가', '--limit', '1'), 'items',
            (Capture('shop_article', 'items', 'id'),),
        ),
        Step(
            '상가 매물 상세 (옛 형식 관리비)', ('naver', 'listing'), ('{shop_article}',), 'id',
            also_expect=('manage_cost_manwon',), may_be_empty=True,
        ),
        Step('매물 역 반경 강남역', NAVER_LISTINGS, ('강남역', '--limit', '2'), 'items', (Capture('near_next', '', 'next'),)),
        # 반경 검색은 지도 범위 목록(boundedArticles)의 커서로 이어 받는다
        Step('매물 역 반경 이어 받기 강남역', NAVER_LISTINGS, ('강남역', '--limit', '2', '--next', '{near_next}'), 'items'),
        Step(
            '단지 목록 역삼동', ('naver', 'search', 'complexes'), ('역삼동', '--sort', '세대수순', '--limit', '1'), 'items',
            (Capture('complex', 'items', 'complex_id'),),
        ),
        Step(
            '단지', ('naver', 'complex'), ('{complex}',), 'pyeongs',
            (Capture('pyeong', 'pyeongs', 'pyeong_id', largest='household_count'), Capture('school', 'schools', 'school_code')),
            # 평형 묶음(complex/pyeongGroups)은 덤 조회라 실패해도 null 로 남고 명령은 성공한다
            also_expect=('pyeong_groups',),
        ),
        # 재건축 단지는 재건축 정보(사업 단계)를 더 부른다. 은마 236 은 단계 6개 (2026-12-09)
        Step('재건축 단지 은마', ('naver', 'complex'), ('236',), 'reconstruction.steps'),
        # 평형 하나를 주면 평형 관리비·시세·실거래 요약·평당가(complex/pyeongPrice/pyeongType)를 더 부른다. 그 경로의 고장을 잡는다
        # (사용자 결정 2026-11-18). 기대 칸은 세대수가 가장 많은 평형의 매매 평당가다. `price_per_pyeong` 만 보면 조회 실패
        # (`{sale: null, jeonse: null}`)도 비지 않은 dict 라 통과한다 (review-checklist convention-8)
        # 실거래 요약·시세·평형 관리비도 덤 조회라 실패하면 그 칸만 null 이다. 세대수가 가장 많은 평형이라 늘 값이 있다
        # (역삼래미안 13814 평형 1: 셋 다 있음, 2026-12-09)
        Step(
            '평형 요약', ('naver', 'complex'), ('{complex}', '--pyeong-id', '{pyeong}'), 'asking_price_per_pyeong.sale',
            also_expect=('trade_summary.sale', 'estimated_prices', 'pyeong_manage_cost'),
        ),
        Step('평형 실거래가', ('naver', 'real-price'), ('{complex}', '--pyeong-id', '{pyeong}'), 'items'),
        # 아파트 기간 조회는 쪽 목록과 다른 요청이다 (역삼래미안 평형 1 3년 50건, 2026-12-09)
        Step('평형 실거래가 기간', ('naver', 'real-price'), ('{complex}', '--pyeong-id', '{pyeong}', '--period', '3년'), 'items'),
        # 평형 묶음(complex/pyeongGroups)으로 같은 묶음 평형의 실거래를 함께 받는다 (complex/pyeong/realPrice/group)
        Step('평형 묶음 실거래가', ('naver', 'real-price'), ('{complex}', '--pyeong-id', '{pyeong}', '--group'), 'items'),
        # 빌라 단지 실거래는 평당 실거래가(complex/villa/realPricePyeongPrice)·단지 좌표(complex/villa)·주변 실거래
        # (complex/villa/realPriceAround)를 더 부른다. 아무 빌라 단지나 고르면 거래가 없어 빈 목록이 정상일 수 있어, 거래가 있는
        # 단지형 빌라를 고정한다 (네오스빌 572549 평형 4 전세: 2026-11-19 평당가 5건·주변 10건). 기대 칸은 주변 거래 목록과
        # 평당 실거래가 목록이다 (평당 실거래가가 요청 거절·형식 변경으로 실패하면 안내의 업데이트 문구로 잡히지만, 서버가 빈
        # 목록을 주면 이 칸으로만 잡힌다. 같은 명령을 두 번 부르지 않게 also_expect 로 함께 본다)
        Step(
            '빌라 단지 실거래 네오스빌', ('naver', 'real-price'), ('572549', '--pyeong-id', '4', '--trade', '전세'),
            'nearby_trades.trades', also_expect=('price_per_pyeong_trades',),
        ),
        Step('평형 시세', ('naver', 'market-price'), ('{complex}', '--pyeong-id', '{pyeong}'), 'providers'),
        # 단지형 빌라(연립·다세대·도시형) 매물 상세는 개발 예정을 단지 번호로 빌라 엔드포인트(development/villa)에 묻는다.
        # 네오스빌 572549 는 매물이 적어 없는 날이 있다 (2026-12-09 4건)
        Step(
            '단지형 빌라 매물 네오스빌', NAVER_LISTINGS, ('--complex', '572549', '--limit', '1'), 'items',
            (Capture('villa_article', 'items', 'id'),), may_be_empty=True,
        ),
        Step('단지형 빌라 매물 상세', ('naver', 'listing'), ('{villa_article}',), 'id', also_expect=('nearby_development',)),
        # 그 단지가 배정된 학교라 배정 동(education/complexSchoolAllocationDongs)이 비면 고장이다. 배정 동은 덤 조회라 실패해도
        # school_code 는 있다
        Step('학교', ('naver', 'school'), ('{school}', '--complex', '{complex}'), 'school_code', also_expect=('assigned_dongs',)),
        # 학교는 그 단지가 배정된 학교라 목록이 비면 고장이다 (dict 만 보면 키 이름이 바뀌어 빈 목록이 돼도 못 잡는다)
        Step('학교 배정 단지', ('naver', 'school'), ('{school}', '--assigned-complexes', '--limit', '1'), 'assigned_complexes.items'),
        Step('단지 매물', NAVER_LISTINGS, ('--complex', '{complex}', '--limit', '2'), 'items'),
        Step(
            '재개발 구역 한남동', ('naver', 'search', 'redevelopments'), ('한남동', '--limit', '1'), 'items',
            (Capture('redevelopment', 'items', 'redevelopment_id'),),
        ),
        Step('재개발 구역', ('naver', 'redevelopment'), ('{redevelopment}',), 'redevelopment_id'),
        Step('재개발 구역 매물', NAVER_LISTINGS, ('--redevelopment', '{redevelopment}', '--limit', '2'), 'items'),
        # 구역 이름은 재개발 자동완성(search/autocomplete/redevelopmentAreas)으로 번호를 찾는다. 이름이 하나로 정해지는 구역이어야
        # 한다 (한남제3재정비촉진구역은 한남동·보광동에 번호가 둘이라 REGION_AMBIGUOUS, 2026-11-18)
        Step('재개발 구역 이름 성수전략정비구역제3지구', ('naver', 'redevelopment'), ('성수전략정비구역제3지구',), 'redevelopment_id'),
    ),
    'daangn': (
        # 웹 지도 검색창처럼 지역(searchRegion)·역·대학·학교·단지 검색을 한꺼번에 부른다
        Step('지역 찾기 역삼동', ('daangn', 'search', 'locations'), ('역삼동',), 'regions.items'),
        # 지역은 웹 지역 검색(searchRegion)으로 찾고, 동 매물은 웹 지도에서 동을 누른 목록(articleByClusterId)과 동 거품 수
        # (articleClusters)로 받는다. 이어 받기는 그 목록의 커서다
        Step(
            '매물 동 역삼동', DAANGN_LISTINGS, ('역삼동', '--limit', '2'), 'items',
            (Capture('article', 'items', 'id'), Capture('dong_next', '', 'next')),
        ),
        Step('매물 동 이어 받기 역삼동', DAANGN_LISTINGS, ('역삼동', '--limit', '2', '--next', '{dong_next}'), 'items'),
        Step('매물 상세', ('daangn', 'listing'), ('{article}',), 'id'),
        # 조건(propertyFilter)을 건 같은 목록. 서버가 조건을 받는지 본다
        Step(
            '매물 동 조건 역삼동 월세', DAANGN_LISTINGS, ('역삼동', '--trade', '월세', '--limit', '2'), 'items',
            (Capture('dong_trade_next', '', 'next'),),
        ),
        Step(
            '매물 동 조건 이어 받기 역삼동 월세', DAANGN_LISTINGS,
            ('역삼동', '--trade', '월세', '--limit', '2', '--next', '{dong_trade_next}'), 'items',
        ),
        Step(
            '매물 역 강남역', DAANGN_LISTINGS, ('--station', '강남역', '--limit', '2'), 'items',
            (Capture('station_next', '', 'next'),),
        ),
        Step('매물 역 이어 받기 강남역', DAANGN_LISTINGS, ('--station', '강남역', '--limit', '2', '--next', '{station_next}'), 'items'),
        # 구 이름과 좌표는 웹 지도 화면 범위로 articleFeed·articlesCount 를 부른다 (구는 searchRegion 의 구 중심)
        Step('매물 구 강남구', DAANGN_LISTINGS, ('강남구', '--limit', '2'), 'items', (Capture('area_next', '', 'next'),)),
        Step('매물 구 이어 받기 강남구', DAANGN_LISTINGS, ('강남구', '--limit', '2', '--next', '{area_next}'), 'items'),
        Step('매물 좌표 역삼동', DAANGN_LISTINGS, ('--lat', '37.5004', '--lng', '127.0387', '--limit', '2'), 'items'),
        # 도로명 주소는 웹 검색창 주소 모드(searchAddress → unitByAddress)로 좌표를 받아 같은 지도 범위 목록을 부른다
        Step('매물 주소 테헤란로 152', DAANGN_LISTINGS, ('--address', '테헤란로 152', '--limit', '2'), 'items'),
        # 대학은 웹 대학 검색(searchSchoolPois)으로 찾고 대학 페이지 목록(universityArticleConnection)을 받는다. 이어 받기는 그
        # 목록의 커서다
        Step(
            '매물 대학 연세대', DAANGN_LISTINGS, ('--university', '연세대학교 신촌캠퍼스', '--limit', '2'), 'items',
            (Capture('university_next', '', 'next'),),
        ),
        Step(
            '매물 대학 이어 받기 연세대', DAANGN_LISTINGS,
            ('--university', '연세대학교 신촌캠퍼스', '--limit', '2', '--next', '{university_next}'), 'items',
        ),
        Step('출퇴근 강남역', ('daangn', 'search', 'commute'), ('--station', '강남역', '--limit', '2'), 'items'),
        Step(
            '단지 목록 역삼동', ('daangn', 'search', 'complexes'), ('역삼동', '--limit', '2'), 'items',
            (Capture('complex', 'items', 'complex_id'),),
        ),
        # 좌표는 동 클러스터 목록이 아니라 웹 지도 단지 탭의 '이 영역 단지' 쿼리(searchComplexes 지도 범위)다
        Step('단지 목록 좌표 역삼동', ('daangn', 'search', 'complexes'), ('--lat', '37.5006', '--lng', '127.0366', '--limit', '2'), 'items'),
        # 아파트형 단지는 평형이 공급 평 묶음이다. 세대수가 가장 많은 평형을 실거래 평형 거르기(ptpCds)에 넘긴다
        Step(
            '단지', ('daangn', 'complex'), ('{complex}',), 'name',
            (Capture('daangn_pyeong', 'pyeongs', 'pyeong', largest='household_count'),),
        ),
        # 단지 매물은 지도 피드가 아니라 단지 화면 쿼리(ComplexArticleListPanelQuery)로 받는다
        Step(
            '단지 매물', DAANGN_LISTINGS, ('--complex', '{complex}', '--limit', '2'), 'items',
            (Capture('complex_article', 'items', 'id'),),
        ),
        Step('단지 실거래가', ('daangn', 'real-price'), ('{complex}', '--limit', '3'), 'items'),
        # --pyeong 은 단지 비교 칸으로 평형 타입 코드를 받아 실거래를 거른다 (웹 단지 화면 실거래와 같은 ptpCds)
        Step('단지 실거래가 평형', ('daangn', 'real-price'), ('{complex}', '--pyeong', '{daangn_pyeong}', '--limit', '3'), 'items'),
        # 매물 번호로 건물 실거래를 받는 쿼리(articleByOriginalArticleId). 동 매물은 사무실·빌라라 거래가 없을 수 있어 단지 매물로 본다
        Step('매물 건물 실거래가', ('daangn', 'real-price'), ('--listing', '{complex_article}', '--limit', '3'), 'items'),
        Step('단지 시세 추이', ('daangn', 'price-trend'), ('{complex}',), 'months'),
        Step(
            '같은 동 단지', ('daangn', 'nearby-complexes'), ('{complex}', '--limit', '2'), 'items',
            (Capture('neighbor', 'items', 'complex_id'),),
        ),
        Step('단지 비교', ('daangn', 'compare'), ('{complex}', '{neighbor}'), 'items'),
        Step('학교 역삼초등학교', ('daangn', 'school'), ('역삼초등학교',), 'items'),
        Step('동 실거래 역삼동', ('daangn', 'region-real-price'), ('역삼동', '--limit', '3'), 'items'),
        # 신고가는 다른 쿼리(realsaleNewHighFeed)다. 기본(웹처럼 최근 공개일 하루치)은 구도 비는 날이 있어 이전 공개일까지 본다
        Step(
            '신고가 강남구', ('daangn', 'region-real-price'), ('강남구', '--new-high', '--previous-days', '--limit', '3'),
            'items',
        ),
        # 구 후기 페이지 한 번에 단지·동별·건물별 후기 수가 함께 온다 (2026-11-20, 같은 HTML 저장소의 세 목록)
        Step(
            '동네 후기 강남구', ('daangn', 'region-reviews'), ('강남구', '--limit', '3'), 'top_complexes',
            also_expect=('dongs', 'top_buildings'),
        ),
        # 동을 주면 구 페이지가 아니라 동 후기 페이지(`/map/{시도}/{구}/{동}/reviews`)를 읽는다
        Step(
            '동네 후기 역삼동', ('daangn', 'region-reviews'), ('역삼동', '--limit', '3'), 'top_complexes',
            also_expect=('top_buildings',),
        ),
        # empty_ok 를 붙이지 않는다. {complex}(역삼래미안 10697092)는 20곳을 준다 (2026-11-11 실측). 비면 필드 이름이 바뀌어
        # 빈 목록이 된 것일 가능성이 커 고장으로 본다
        Step(
            '단지 근처 어린이집', ('daangn', 'preschools'), ('{complex}',), 'items',
            (Capture('preschool', 'items', 'preschool_id'),),
        ),
        Step('어린이집', ('daangn', 'preschool'), ('{preschool}',), 'name'),
        Step(
            '좋은 동네 서울', ('daangn', 'good-neighborhoods'), ('--lifestyle', '직장인자취', '--region', '서울'),
            'items',
        ),
        # 인기 급상승 단지는 웹처럼 시·도·구로만 부르고 동은 받지 않는다 (`trending_region_of`). 빈 목록도 정상으로 보는 것은
        # 예전에 동으로 부를 때 같은 동도 때에 따라 비었고 감시가 도는 아침에 잦았기 때문이다 (역삼동 2026-10-20 아침 0곳·같은
        # 날 낮 12곳, 2026-10-27 실측: 아침 7번 중 5번 0곳, 낮·저녁 10~22곳). 서울로 부른 아침 감시 결과는 아직 없어 그대로
        # 둔다. 확인 못 함으로 두면 사흘 연속 막힘으로 잘못 알린다 (#142). 쿼리 거절·응답 형식 변경은 그대로 고장이다
        Step('인기 급상승 단지 서울', ('daangn', 'trending-complexes'), ('서울',), 'items', empty_ok=True),
        Step('인기 매물 역삼동', ('daangn', 'region-popular-listings'), ('역삼동', '--limit', '3'), 'items'),
    ),
    'dabang': (
        Step(
            '장소 찾기 은마', ('dabang', 'search', 'locations'), ('은마',), 'complexes.items',
            (Capture('complex', 'complexes.items', 'complex_id'),),
        ),
        # 찾는 방식마다 다른 목록 주소다: 동(region)·역(subway)·대학(univ)·좌표 반경(bbox)
        Step(
            '원룸 동 역삼동', DABANG_LISTINGS + ('room',), ('역삼동', '--limit', '2'), 'items',
            (Capture('room', 'items', 'id'), Capture('room_next', '', 'next')),
        ),
        # 이어 받기는 다방 쪽 번호와 그 쪽에서 쓴 칸으로 다시 묻는다
        Step('원룸 동 이어 받기 역삼동', DABANG_LISTINGS + ('room',), ('역삼동', '--limit', '2', '--next', '{room_next}'), 'items'),
        Step('원룸 상세', ('dabang', 'listing'), ('{room}',), 'id'),
        Step('원룸 역 강남역', DABANG_LISTINGS + ('room',), ('강남역', '--limit', '2'), 'items'),
        Step('원룸 대학 홍익대학교', DABANG_LISTINGS + ('room',), ('홍익대학교', '--limit', '2'), 'items'),
        # 반경을 덮는 사각형으로 받아 반경 밖을 빼고 다시 채우지 않아, --limit 2 는 둘 다 반경 밖인 날 0건이 되어 고장으로
        # 잡혔다 (2026-11-03·11-10, #189·#193). 다방은 24건씩 주므로 5건으로 늘려도 요청은 1회다
        Step(
            '원룸 좌표 반경 강남역', DABANG_LISTINGS + ('room',),
            ('--lat', '37.4979', '--lng', '127.0276', '--radius', '0.5', '--limit', '5'), 'items',
        ),
        # 이 매물을 아래 '매물 실거래가' 가 쓰므로 빌라 매물이 늘 있는 동으로 본다 ('○가' 로 나뉜 성수동은 후보를 알리는 에러다)
        Step(
            '빌라 동 역삼동', DABANG_LISTINGS + ('villa',), ('역삼동', '--limit', '2'), 'items',
            (Capture('villa', 'items', 'id'),),
        ),
        Step('오피스텔 역 강남역', DABANG_LISTINGS + ('officetel',), ('강남역', '--limit', '2'), 'items'),
        # 아파트는 동 검색이 없어 동 경계 파일(CDN)로 사각형을 만들어 받는다
        # --limit 은 사각형에서 받은 수라 다른 동을 빼면 줄어든다 (2026-10-25 실측: 대치동은 24건 중 12건). 3건이면 모두 다른 동인
        # 날(약 1/8)에 빈 목록이 되어 고장으로 잘못 알린다
        Step('아파트 동 경계 대치동', DABANG_LISTINGS + ('apt',), ('대치동', '--limit', '10'), 'items'),
        # 다방 단지 매물은 적어(은마 3건, 2026-10-25) 단지 목록에서 매물이 가장 많은 단지로 단지 매물을 본다. --limit 은 받은
        # 단지 수라 경계 사각형의 다른 동을 빼면 남는 곳이 적다 (5곳 중 대치동 2곳). 한 쪽이 24곳이라 10 이어도 요청은 1회다
        Step(
            '단지 목록 대치동', ('dabang', 'search', 'complexes'), ('대치동', '--limit', '10'), 'items',
            (Capture('listed_complex', 'items', 'complex_id', largest='listing_count'),),
        ),
        # 최근 실거래 요약·대출 계산 조건(투기과열지구)은 덤 조회라 실패해도 단지 정보가 나온다. 은마는 늘 거래가 있어 실패 안내
        # 없이 비면 요약이 깨진 것이다. 대출 계산 조건이 거절되거나 형식이 바뀌면 업데이트 안내로 고장이 된다
        # 단지 목록도 찾는 방식마다 다른 주소다: 아파트 동은 위의 경계 사각형(bbox), 오피스텔 동은 region, 역은 subway
        Step('오피스텔 단지 목록 역삼동', ('dabang', 'search', 'complexes'), ('역삼동', '-t', '오피스텔', '--limit', '2'), 'items'),
        Step('단지 목록 역 강남역', ('dabang', 'search', 'complexes'), ('강남역', '--limit', '2'), 'items'),
        Step(
            '단지', ('dabang', 'complex'), ('{complex}',), 'latest_trades.sale',
            # 진학 인원이 모두 비어도 초등학교 코드를 고르지 않게 중학교만 본다 (단계가 틀리면 500 이라 확인 못 함으로 묻힌다)
            (
                Capture('middle_school', 'schools', 'school_code', largest='special_high_entrants', where=('level', '중학교')),
                Capture('nursery', 'nurseries', 'school_code'),
                Capture('kinder', 'kindergartens', 'school_code'),
            ),
        ),
        # 학교 상세는 옛 방식(/api/3/education/{단계}/{코드}). 단계가 코드와 다르면 500 이라 단지의 중학교로 본다
        Step('학교 상세 중학교', ('dabang', 'school'), ('{middle_school}', '--level', '중학교'), 'advancement'),
        # 어린이집·유치원 상세는 같은 옛 방식이지만 응답 모양이 다르다 (education/nursery-school·kinder-school)
        Step('어린이집 상세', ('dabang', 'school'), ('{nursery}', '--level', '어린이집'), 'teachers'),
        Step('유치원 상세', ('dabang', 'school'), ('{kinder}', '--level', '유치원'), 'teachers'),
        # 동 안 학교 목록은 동네정보 학군 상세 목록 주소(region-info/school/regional/{단계})다. 역삼동 초등학교는 늘 있다
        Step('동 안 학교 역삼동', ('dabang', 'search', 'schools'), ('역삼동', '--level', '초등학교'), 'items'),
        # 평형대 평당가 비교(real-price/complex/price-per-py). 은마 대표 평형은 '30평대 비교' 가 있다 (2026-11-14 실측)
        Step('평형대 평당가 비교', ('dabang', 'nearby-complexes'), ('{complex}',), 'area_prices'),
        Step('단지 매물', DABANG_LISTINGS, ('--complex', '{listed_complex}', '--limit', '2'), 'items'),
        Step('단지 실거래가', ('dabang', 'real-price'), ('{complex}', '--limit', '3'), 'items'),
        # --listing 은 단지 없는 매물만 받는다. 원룸 목록에는 오피스텔이 섞여 빌라 목록의 매물을 쓴다
        Step('매물 실거래가', ('dabang', 'real-price'), ('--listing', '{villa}', '--trade', '전월세', '--limit', '3'), 'items'),
        # --trade 를 주지 않으면 매물의 거래 유형을 real-price/house/init 으로 먼저 받는다. --trade 를 준 줄은 init 을 부르지 않는다
        Step('매물 실거래가 기본', ('dabang', 'real-price'), ('--listing', '{villa}', '--limit', '3'), 'items'),
        Step('단지 시세 흐름', ('dabang', 'price-trend'), ('{complex}',), 'months'),
        # 동네정보는 탭마다 다른 주소다 (요약 3종·수 4종). 기본은 모든 주제
        Step('동네정보 역삼동', ('dabang', 'region-info'), ('역삼동',), 'safety'),
        # --ranks 는 학교·편의·교통·안전 탭의 요약 주소(region-info/{주제}/regional/summary, 종류마다 1회)를 더 부른다. 안전만
        # 고르면 요약 3회다
        Step('동네정보 순위 역삼동', ('dabang', 'region-info'), ('역삼동', '--topic', '안전', '--ranks'), 'ranks'),
        # 핫플레이스(region-info/hot-places)는 미쉐린·블루리본 식당이다. 역삼동은 블루리본 식당이 많다 (2026-11-13 캡처)
        Step('핫플레이스 역삼동', ('dabang', 'region-hot-places'), ('역삼동', '--limit', '3'), 'items'),
        Step('인기 매물 역삼동', ('dabang', 'region-popular-listings'), ('역삼동', '--limit', '3'), 'items'),
        Step('매물 주변', ('dabang', 'nearby'), ('{room}',), 'stations'),
        Step('단지 주변', ('dabang', 'nearby'), ('{complex}',), 'stations'),
        # --with 의 반려동물(pet-places, 단지만)·카셰어링(public-data/{room|complex}/car-share-zone)은 다른 주소다
        Step('단지 주변 반려동물', ('dabang', 'nearby'), ('{complex}', '--with', '반려동물'), 'pet_places.types'),
        Step('매물 주변 카셰어링', ('dabang', 'nearby'), ('{room}', '--with', '카셰어링'), 'car_share.zones'),
        # 역 둘레 평균 매물가는 원룸·투룸 지도 집계(markers)의 역 표시에 붙는다
        Step('역 평균 매물가 강남역', ('dabang', 'station-prices'), ('강남역',), 'prices'),
        # 분양은 전국·시·도·시·군·구면 웹 분양 지역 목록(3/sale-in-lots/list/search3), 동·역·대학·좌표면 지도 목록
        # (sale-list/category/bbox)이라 두 주소를 따로 본다. 분양이 적은 구는 빈 날이 있어(2026-10-27 실측: 강남구 2곳,
        # 송파구 0곳) 확인 못 함이 이어지면 막힘으로 잘못 알린다. 많은 곳(평택시)으로 본다
        Step(
            '분양 찾기 평택시', DABANG_LISTINGS[:2] + ('sales',), ('평택시', '--limit', '3'), 'items',
            (Capture('sale', 'items', 'presale_id'),),
        ),
        # 전국·시·도 이름은 장소 검색 없이 시·도 목록(region/states)에서 찾아 분양 지역 목록으로 받는다 (region-ranking 서울 도 같은
        # 시·도 목록을 쓴다). 감시가 이 주소를 보지 않으면 다방이 바꿔도 모른다
        Step('분양 찾기 시·도 서울', DABANG_LISTINGS[:2] + ('sales',), ('서울', '--limit', '3'), 'items'),
        # 지도 목록은 동 경계를 덮는 사각형에서 주소로 고른다. 분양이 많은 동(2026-11-14 실측: 평택 고덕동 사각형 27곳, 앞 24곳
        # 모두 고덕동)으로 본다. 한 쪽(24곳)이라 요청은 1회다
        Step('분양 찾기 동 고덕동', DABANG_LISTINGS[:2] + ('sales',), ('평택시 고덕동', '--limit', '5'), 'items'),
        Step('분양 상세', ('dabang', 'sale'), ('{sale}',), 'schedules'),
        # 분양 주변은 매물·단지 주변과 같은 두 주소에 대상만 sale 이다 (sale/{id}/near, transit/near/sale?saleId=). 역은 1km 안에
        # 없을 수 있어 버스·마트·편의점 같은 가까운 시설로 본다
        Step('분양 주변', ('dabang', 'nearby'), ('--presale', '{sale}'), 'nearest'),
        Step('청약 일정', ('dabang', 'sale-schedule'), ('--limit', '3'), 'items', may_be_empty=True),
        # 하루 상세는 다른 주소(3/sale-in-lots/list/schedule/search)다. 한 줄도 상세와 맞추지 못하면 업데이트 안내로 고장이 된다.
        # --limit 3 이면 앞 3줄이 든 날까지만 더 받는다 (첫 일정 날이 3건 이상이면 요청 2회, 적으면 다음 일정 날도 받아 더)
        Step('청약 일정 상세', ('dabang', 'sale-schedule'), ('--details', '--limit', '3'), 'items', may_be_empty=True),
        Step('조회 순위 단지', ('dabang', 'trending-complexes'), ('--limit', '3'), 'items'),
        Step('조회 순위 동', ('dabang', 'trending-complexes'), ('--unit', '동', '--limit', '3'), 'items'),
        # 기본 기간 '이번주' 는 월요일 아침에 아직 집계가 없어 빈 목록이다 (2026-10-26 월 실측: 이번주 0곳, 지난주·이번달은 있음).
        # 새벽 감시가 월요일마다 고장으로 잘못 알리지 않게 지난주로 본다
        Step('거래 순위', ('dabang', 'trade-ranking'), ('--period', '지난주', '--limit', '3'), 'items'),
        # 동 순위와 단지 순위는 다른 주소다. 시·군·구 범위는 시·군·구 목록(region/cities)에서 찾는다
        Step('구 안 동 순위 강남구', ('dabang', 'region-ranking'), ('강남구', '--sort', '평균가', '--limit', '3'), 'items'),
        # 증감 순위(거래증감·매물증감)는 다른 항목 주소(…/trade-volume-change)이고 값 칸(앞·지금 수)도 다르다
        Step('구 안 동 거래증감 순위 강남구', ('dabang', 'region-ranking'), ('강남구', '--sort', '거래증감', '--limit', '3'), 'items'),
        Step(
            '구 안 단지 순위 강남구', ('dabang', 'region-ranking'), ('강남구', '--sort', '전세가율', '--unit', '단지', '--limit', '3'),
            'items',
        ),
        # -t 빌라 는 동네정보 '매물정보' 탭 순위 주소(region-info/room/ranking/{항목})다
        Step(
            '구 안 동 빌라 매물수 순위 강남구', ('dabang', 'region-ranking'), ('강남구', '--sort', '매물수', '-t', '빌라', '--limit', '3'),
            'items',
        ),
        # 학교·학원·인구·시설 순위는 동네정보 순위 주소(region-info/{주제}/ranking/{항목})다
        Step('구 안 학원 순위 강남구', ('dabang', 'region-ranking'), ('강남구', '--sort', '학원수', '--limit', '3'), 'items'),
    ),
    # 피터팬은 API 가 바뀌어도 에러 없이 0건을 줄 수 있어 매물이 많은 곳만 쓰고 빈 목록을 고장으로 본다
    'peterpanz': (
        Step(
            '위치 찾기 관악드림타운', ('peterpanz', 'search', 'locations'), ('관악드림타운',), 'complexes.items',
            (Capture('complex', 'complexes.items', 'complex_id'),),
        ),
        # 찾는 방식마다 다른 요청 경로다: 역 번호·동 번호·역 반경(사각형)·대학(사각형)·좌표(사각형)·기본순(섞기 순서 번호)
        Step(
            '원룸 역 신림역 (역 번호)', PETERPANZ_LISTINGS + ('room',), ('신림역', '--limit', '2'), 'items',
            (Capture('room', 'items', 'id'), Capture('room_next', '', 'next')),
        ),
        Step('원룸 역 이어 받기 신림역', PETERPANZ_LISTINGS + ('room',), ('신림역', '--limit', '2', '--next', '{room_next}'), 'items'),
        Step('원룸 상세', ('peterpanz', 'listing'), ('{room}',), 'id'),
        Step('원룸 동 신림동 (동 번호)', PETERPANZ_LISTINGS + ('room',), ('신림동', '--limit', '2'), 'items'),
        Step('원룸 역 반경 신림역 (사각형)', PETERPANZ_LISTINGS + ('room',), ('신림역', '--radius', '0.5', '--limit', '2'), 'items'),
        Step('원룸 대학 홍익대학교 서울캠퍼스 (사각형)', PETERPANZ_LISTINGS + ('room',), ('홍익대학교 서울캠퍼스', '--limit', '2'), 'items'),
        Step('원룸 좌표 (사각형)', PETERPANZ_LISTINGS + ('room',), ('--lat', '37.4842', '--lng', '126.9297', '--limit', '2'), 'items'),
        Step(
            '원룸 기본순 신림역', PETERPANZ_LISTINGS + ('room',), ('신림역', '--sort', '기본순', '--limit', '2'), 'items',
            (Capture('room_random_next', '', 'next'),),
        ),
        Step(
            '원룸 기본순 이어 받기 신림역 (섞기 순서 번호)', PETERPANZ_LISTINGS + ('room',),
            ('신림역', '--sort', '기본순', '--limit', '2', '--next', '{room_random_next}'), 'items',
        ),
        Step('빌라 동 신림동', PETERPANZ_LISTINGS + ('villa',), ('신림동', '--limit', '2'), 'items'),
        Step('오피스텔 역 신림역', PETERPANZ_LISTINGS + ('officetel',), ('신림역', '--limit', '2'), 'items'),
        Step('상가 동 신림동', PETERPANZ_LISTINGS + ('store',), ('신림동', '--limit', '2'), 'items'),
        Step(
            '아파트 동 신림동 (아파트 지도 동 번호)', PETERPANZ_LISTINGS + ('apt',), ('신림동', '--limit', '2'), 'items',
            (Capture('apt_next', '', 'next'),),
        ),
        Step('아파트 동 이어 받기 신림동', PETERPANZ_LISTINGS + ('apt',), ('신림동', '--limit', '2', '--next', '{apt_next}'), 'items'),
        Step('아파트 역 신림역 (사각형 0.7km)', PETERPANZ_LISTINGS + ('apt',), ('신림역', '--limit', '2'), 'items'),
        Step(
            '아파트 단지', PETERPANZ_LISTINGS + ('apt',), ('--complex', '{complex}', '--limit', '2'), 'items',
            (Capture('apt', 'items', 'id'),),
        ),
        Step('아파트 상세', ('peterpanz', 'listing'), ('{apt}',), 'id'),
    ),
}

# 매일 실행(워크플로 matrix)이 도는 소스. matrix 와 같게 둔다. 네이버는 GitHub 러너에서 응답을 받지 못해 로컬에서만 돌린다
DAILY_GROUPS: tuple[str, ...] = ('zigbang', 'daangn', 'dabang', 'peterpanz')
# 직방 첫 화면이 바로 불러오는 _app 번들. 웹 SDK 설정(`requestHeaders = {"sdk-version": ...}`)이 여기 있다 (2026-11-12 실측: 9개 중
# 아파트 0.128.0 과 단기임대 zigbang-stay-sdk:0.11.0 이 든 2개. 2026-11-18 에는 0.128.0·0.13.0·zigbang-stay-sdk:0.12.0,
# 2026-12-04 에는 0.135.0·0.19.0·zigbang-stay-sdk:0.12.0)
ZIGBANG_APP_CHUNK: re.Pattern[str] = re.compile(r'src="(https://s\.zigbang\.com/[^"]*/_next/static/chunks/pages/_app-[^"]+\.js)"')
ZIGBANG_SDK_VERSION: re.Pattern[str] = re.compile(r'"sdk-version":"([^"]+)"')
# 번들 글자 안의 따옴표 (큰따옴표·작은따옴표·백틱)
_QUOTE: str = '[`"\']'
# 직방 단기임대 상세 화면(`/stay/item_detail`)의 번들 조각을 찾는 길. 첫 화면 HTML 에 webpack 런타임과 빌드 매니페스트 주소가 있고,
# 매니페스트가 화면 경로 → 화면 조각을, 화면 조각이 `n.e(<조각 번호>)` 로 부르는 조각 번호를, 런타임이 번호 → 파일 이름(해시가
# 배포마다 바뀜)을 알려 준다 (2026-11-17 실측: 화면 조각이 부르는 조각 6개 중 `RefundPolicySection` 이 든 것은 다섯째)
ZIGBANG_WEBPACK_RUNTIME: re.Pattern[str] = re.compile(r'src="(https://s\.zigbang\.com/[^"]*/_next/static/chunks/webpack-[^"]+\.js)"')
ZIGBANG_BUILD_MANIFEST: re.Pattern[str] = re.compile(r'src="(https://s\.zigbang\.com/[^"]*/_next/static/[^"/]+/_buildManifest\.js)"')
ZIGBANG_STAY_DETAIL_ROUTE: re.Pattern[str] = re.compile(r'["\']/stay/item_detail["\']:\[([^\]]*)\]')
ZIGBANG_STAY_DETAIL_PAGE_CHUNKS: re.Pattern[str] = re.compile(r'\.e\((\d+)\)')
# 런타임이 조각 번호를 파일 이름으로 바꾸는 두 모양: `6404===e?"static/chunks/6404-<해시>.c1.js"` 와 `3589:"<해시>"` 표 + `.c1.js`
ZIGBANG_CHUNK_FILE_SUFFIX: re.Pattern[str] = re.compile(r'\)\[\w+\]\+"(\.[\w.]*\.js)"')
# 위약금 표. 취소 시점 행 이름 배열(`["입주 14일전",…]`)과 정책별 이름표·위약금(`{FLEXIBLE:{label:"유연",rows:["없음",…]},…}`).
# 변수 이름은 번들마다 바뀌어 글자(따옴표 안의 값)에만 기댄다. 이름표(2번째 묶음)는 없을 수 있어 없으면 None 이다
_STRING = rf'{_QUOTE}([^`"\']*){_QUOTE}'
ZIGBANG_STAY_REFUND_WHENS: re.Pattern[str] = re.compile(rf'\[((?:{_QUOTE}입주[^`"\']*{_QUOTE},?)+)\]')
ZIGBANG_STAY_REFUND_POLICIES: re.Pattern[str] = re.compile(
    rf'{_QUOTE}?([A-Z][A-Z_]*){_QUOTE}?:\{{(?:label:{_QUOTE}([^`"\']*){_QUOTE},)?rows:\[((?:{_QUOTE}[^`"\']*{_QUOTE},?)+)\]\}}',
)
# 다방 첫 화면이 바로 받는 스크립트. 웹 API 클라이언트(axios 인스턴스)의 버전 값이 이 중 하나에 있다 (2026-11-13 실측: 31개 중
# atoms-chunk). 따옴표는 지금 번들처럼 백틱이 아니어도 맞춘다
DABANG_SCRIPT: re.Pattern[str] = re.compile(r'(?:src|href)="(/static/js/[^"]+\.js)"')
# 새 방식(v5) 인스턴스가 붙이는 헤더 (`e['D-Api-Version']='5.0.0',e['D-App-Version']='1'`)
DABANG_V5_VERSION: re.Pattern[str] = re.compile(rf'{_QUOTE}(D-Api-Version|D-App-Version){_QUOTE}\]={_QUOTE}([^`"\']+){_QUOTE}')
# 옛 방식(v3) 인스턴스가 쿼리에 붙이는 버전 (`let t='3.0.1',n='web';…e.params.api_version=t,e.params.call_type=n,
# e.params.version='1'`)
DABANG_V3_API_VERSION: re.Pattern[str] = re.compile(
    rf'(\w+)={_QUOTE}(\d+(?:\.\d+)+){_QUOTE}[^;]{{0,80}};.{{0,300}}?\.api_version=\1[,;)]', re.S,
)
DABANG_V3_VERSION: re.Pattern[str] = re.compile(rf'\.api_version=\w+,[^,]*\.call_type=\w+,[^,]*\.version={_QUOTE}([^`"\']+){_QUOTE}')
# 당근 첫 화면 HTML 이 바로 받는 번들 (2026-11-13 실측: 114개)
DAANGN_SCRIPT: re.Pattern[str] = re.compile(r'(?:src|href)="(https://[^"]+/assets/[^"/]+\.js)"')
# 번들이 부르는 다른 번들 조각 (`import('./MapShell-CWyYEj_B.js')`). 이름 뒤 8자가 빌드 해시다
DAANGN_CHUNK: re.Pattern[str] = re.compile(r'["\'`]((?:\./|/[^"\'`]*/assets/)?[A-Za-z0-9_$.-]+-[A-Za-z0-9_-]{8}\.js)["\'`]')
# Relay 가 번들에 넣는 GraphQL 연산 (`params:{id:'<해시>',metadata:{},name:'<쿼리 이름>',operationKind:'query',text:null}`)
DAANGN_QUERY_PARAMS: re.Pattern[str] = re.compile(
    rf'id:{_QUOTE}([0-9a-f]{{64}}){_QUOTE},metadata:\{{.{{0,300}}?\}},name:{_QUOTE}(\w+){_QUOTE},'
    rf'operationKind:{_QUOTE}(\w+){_QUOTE}',
    re.S,
)
# 당근 웹 GraphQL 쿼리 이름의 기준 목록. 여기 없는 웹 쿼리를 새로 생긴 쿼리로 알린다 (`check_daangn_queries`)
DAANGN_QUERY_LIST: Path = Path(__file__).with_name('daangn_web_queries.txt')
# 주 1회 검사(`WEEKLY_CHECKS`)가 도는 요일 (한국 시간, 월요일 0)
WEEKLY_CHECK_WEEKDAY: int = 0

OK: str = 'ok'
BROKEN: str = 'broken'
UNKNOWN: str = 'unknown'
WARN: str = 'warn'
STATUS_LABELS: dict[str, str] = {OK: '✅ 정상', BROKEN: '❌ 고장', UNKNOWN: '⚠️ 확인 못 함', WARN: '🟡 경고'}
# 사이트가 바뀐 것인지 알 수 없는 에러. 그 밖의 에러 코드(PARSE_ERROR, INTERNAL_ERROR, NOT_FOUND, REGION_NOT_FOUND 등)는 고장이다.
# BROWSER_UNAVAILABLE 은 일부러 넣지 않는다. 조회 잡이 바로 앞 단계에서 install-browser 로 Chromium 을 받아 한 번 띄워 봤으므로,
# 그 뒤 명령에서 못 띄우면 사이트가 아니라 jibsa(브라우저 쪽) 고장이고 사용자도 같이 막힌다 (2026-11-10 재검토)
# 검색 직후 내려간 매물의 에러. 확인 못 함이지만 목록에서 받은 다른 매물로 한 번 더 불러 그것도 이 에러면 고장으로 본다
# (`run_group`). 상세 API 가 바뀌어 살아 있는 매물이 모두 내려간 매물로 나오면 날마다 확인 못 함으로만 남는다 (직방 아파트 상세)
GONE_CODE: str = 'LISTING_UNAVAILABLE'
UNKNOWN_CODES: frozenset[str] = frozenset({'RATE_LIMITED', 'NETWORK_ERROR', GONE_CODE})

BROKEN_LABEL: str = 'api-broken'
BLOCKED_LABEL: str = 'api-blocked'
WARNING_LABEL: str = 'api-warning'
# 같은 소스가 이만큼 연속한 날 확인 못 함이면 알린다 (오늘 포함, 날마다 그날 마지막 실행으로 본다)
BLOCKED_STREAK: int = 3
WORKFLOW_FILE: str = 'api-monitor.yml'
REPORT_ARTIFACT: str = 'report'


# --- 조회 ---

def _error(stderr: str) -> dict[str, Any] | None:
    """stderr 의 에러 JSON (`--verbose` 로그 뒤 마지막 `{` 줄)."""
    for line in reversed(stderr.splitlines()):
        if line.startswith('{'):
            try:
                body = json.loads(line).get('error')
            except ValueError:
                return None
            return body if isinstance(body, dict) else None
    return None


@dataclass(frozen=True)
class StepResult:
    """명령 하나의 판정.

    Args:
        status: `OK`·`BROKEN`·`UNKNOWN`.
        detail: 보고 표에 적을 내용 (사람이 읽는 글자라 판정에 다시 쓰지 않는다).
        data: 성공했으면 stdout JSON 의 `result`.
        code: 에러로 끝났으면 그 에러 code (예: `LISTING_UNAVAILABLE`).
    """

    status: str
    detail: str
    data: dict[str, Any] | None = None
    code: str | None = None


def _is_gone(result: StepResult) -> bool:
    """명령 결과가 내려간 매물(`GONE_CODE`)이라 확인 못 함인지."""
    return result.status == UNKNOWN and result.code == GONE_CODE


def _is_unknown(error: dict[str, Any]) -> bool:
    code = error.get('code')
    if code in UNKNOWN_CODES:
        return True
    # 사이트 첫 화면이 접속을 막은 에러(`blocked: true`, 401·403·451)는 러너 IP·봇 차단이라 확인 못 함이다. 사흘 이어지면
    # api-blocked 로 알린다. 첫 화면의 404 와 다른 출처로 넘어감은 첫 화면 주소·도메인이 바뀌었을 수 있어 고장이다
    if error.get('blocked') is True:
        return True
    status = error.get('status')
    # 서버 5xx 는 사이트가 바뀐 것이 아니다. 4xx 와 상태 없는 UPSTREAM_ERROR(웹 쿼리 해시 거절 등)는 요청이 맞지 않게 된 것이라 고장이다
    return code == 'UPSTREAM_ERROR' and isinstance(status, int) and status >= 500


def _value(data: dict[str, Any], path: str) -> Any:
    value: Any = data
    for key in path.split('.'):
        value = value.get(key) if isinstance(value, dict) else None
    return value


def _pages(value: Any) -> list[dict[str, Any]]:
    """결과 안의 목록 페이지(`has_more` 와 `items` 를 가진 객체). 통근 검색의 역마다·`search locations` 의 칸마다처럼 안쪽 페이지도."""
    if isinstance(value, dict):
        own = [value] if 'has_more' in value and 'items' in value else []
        return own + [page for item in value.values() for page in _pages(item)]
    if isinstance(value, list):
        return [page for item in value for page in _pages(item)]
    return []


def _more_mismatch(body: dict[str, Any], notes: list[Any]) -> str | None:
    """`has_more` 와 `[일부]` 안내가 어긋났으면 그 내용. 둘은 같은 판정을 써야 한다 (리뷰 체크리스트 `correctness` 2).

    페이지 하나라도 `has_more: true` 인데 `[일부]` 가 없거나, `[일부]` 가 있는데 모든 페이지가 `has_more: false` 면 어긋남이다.
    `has_more: null`(모름)은 보지 않는다. 목록 페이지가 없는 상세 결과는 보지 않는다.
    """
    pages = _pages(body)
    if not pages:
        return None
    partial = any(isinstance(note, str) and note.startswith('[일부] ') for note in notes)
    more = [page.get('has_more') for page in pages]
    if True in more and not partial:
        return 'has_more 가 true 인데 [일부] 안내가 없음 (jibsa 판정 어긋남)'
    if partial and all(value is False for value in more):
        return '[일부] 안내가 있는데 has_more 가 모두 false (jibsa 판정 어긋남)'
    return None


def _present(value: Any) -> bool:
    return value is not None and value != '' and value != [] and value != {}


def _capture(data: dict[str, Any], capture: Capture) -> list[str]:
    """조건에 맞는 값들 (앞이 뒤 명령에 넘길 값, 나머지는 그 값이 내려간 매물일 때 대신 넘길 값). 겹치는 값은 한 번만."""
    if not capture.items:
        value = data.get(capture.field)
        return [str(value)] if _present(value) else []
    items = _value(data, capture.items)
    if not isinstance(items, list):
        return []
    found = [
        item for item in items
        if isinstance(item, dict) and _present(item.get(capture.field)) and str(item[capture.field]).startswith(capture.prefix)
        and (capture.where is None or item.get(capture.where[0]) == capture.where[1])
    ]
    if capture.largest:
        found.sort(key=lambda item: item[capture.largest] if isinstance(item.get(capture.largest), int | float) else -1, reverse=True)
    return list(dict.fromkeys(str(item[capture.field]) for item in found))


def _names(step: Step) -> list[str]:
    """인자에 채워야 하는 `{name}` 들."""
    return [name for arg in step.args for _, name, _, _ in string.Formatter().parse(arg) if name]


def _run_step(step: Step, values: dict[str, str]) -> StepResult:
    command = [*step.command, *(arg.format(**values) for arg in step.args)]
    print(f"::group::jibsa {' '.join(command)}", flush=True)
    try:
        done = subprocess.run(
            [sys.executable, '-m', 'jibsa', '--verbose', *command],
            capture_output=True, text=True, encoding='utf-8', timeout=COMMAND_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        print('::endgroup::', flush=True)
        return StepResult(UNKNOWN, f'{COMMAND_TIMEOUT_SECONDS}초 안에 끝나지 않음')
    # 요청 로그만 남긴다. 결과(매물 제목·주소)는 공개 실행 기록에 남기지 않고, 고장·확인 못 함일 때만 앞부분을 남긴다. 경고(WARN,
    # `_more_mismatch`)는 jibsa 판정이 어긋난 것이라 고칠 때까지 매일 결과가 남지 않게 뺀다 (2026-11-28 리뷰)
    print(done.stderr.strip())
    result = _judge(step, done)
    if result.status in (BROKEN, UNKNOWN):
        print(done.stdout.strip()[:1000])
    print('::endgroup::', flush=True)
    return result


def _judge(step: Step, done: subprocess.CompletedProcess[str]) -> StepResult:
    # 결과는 나오지만 고쳐야 한다는 안내. 지역 검색이 바뀌었을 수 있어 대체 경로로 찾았거나(직방 단기임대가 지역 대신 지도로),
    # 덤 조회(단지 후보·매물 수·역 검색 등)의 쿼리가 거절되거나 응답 형식이 바뀌어 그 값만 받지 못했거나(당근
    # partial_failure_note, 다방 단지 최근 실거래 요약, 직방 덤 조회의 거절·응답 형식 오류), 가격·거래 유형을 읽지 못한 줄을 뺐다(다방 목록·실거래).
    # 문구를 베끼면 jibsa 쪽 문구가 바뀔 때 감시만 조용히 멈춰 상수를 가져온다. jibsa 는 조회 잡에만 설치돼(정리 잡은 표만
    # 만든다) 여기서 가져온다
    from jibsa.core.notes import (
        UPDATE_MAYBE_NEEDED,
        UPDATE_NEEDED,
    )

    if done.returncode == 0:
        try:
            data = json.loads(done.stdout)
        except ValueError:
            return StepResult(BROKEN, 'stdout 이 JSON 이 아님')
        if not isinstance(data, dict):
            return StepResult(BROKEN, 'stdout 이 JSON 객체가 아님')
        degraded = [
            note for note in data.get('notes') or []
            if isinstance(note, str) and (UPDATE_NEEDED in note or UPDATE_MAYBE_NEEDED in note)
        ]
        # 결과는 `result` 아래에 있다 (`{"notes": [...], "result": {...}}`). 칸 경로와 뒤 명령에 넘길 값은 그 아래에서 읽는다
        body = data.get('result')
        if not isinstance(body, dict):
            return StepResult(BROKEN, 'stdout 에 result 객체가 없음')
        if degraded:
            return StepResult(BROKEN, f'대체 경로로 돌았거나 일부를 받지 못함: {degraded[0][:200]}', body)
        for field in (step.expect, *step.also_expect):
            field_value = _value(body, field)
            if not _present(field_value):
                # 칸이 아예 없거나 목록이 아니면 응답 형식이 바뀐 것이라 empty_ok 여도 아래에서 고장으로 본다
                if step.empty_ok and field_value == []:
                    return StepResult(OK, '0건 (빈 목록도 정상인 칸)', body)
                # 하루 비었다고 고장으로 보지 않는다. 계속 비면 사흘 연속 확인 못 함(api-blocked)으로 알린다
                if step.may_be_empty:
                    return StepResult(UNKNOWN, f'{field} 칸이 비어 있음 (사이트가 빈 목록을 줄 때가 있음)', body)
                # 덤 조회가 요청 제한·서버 오류·연결 실패로 그 칸만 못 받았다. 응답 형식이 바뀌었거나 요청이 거절된 실패는 안내에
                # 업데이트 문구가 있어 위에서 고장으로 본다 (당근 partial_failure_note, 다방 단지 최근 실거래 요약, 직방 덤 조회의 거절·응답 형식 오류)
                failed = next((note for note in data.get('notes') or [] if isinstance(note, str) and note.startswith('[실패] ')), None)
                if failed is not None:
                    return StepResult(UNKNOWN, f'{field} 칸이 비어 있음 (덤 조회 실패: {failed[:200]})', body)
                return StepResult(BROKEN, f'{field} 칸이 비어 있음', body)
        value = _value(body, step.expect)
        detail = f'{len(value)}건' if isinstance(value, list) else f'{step.expect} 있음'
        # 사이트가 아니라 jibsa 판정이 어긋난 것이라 명령은 돈다. 고장 대신 경고로 알린다
        if (mismatch := _more_mismatch(body, data.get('notes') or [])) is not None:
            return StepResult(WARN, f'{detail}. {mismatch}', body)
        return StepResult(OK, detail, body)
    error = _error(done.stderr)
    if error is None:
        return StepResult(BROKEN, f'exit {done.returncode}, 에러 JSON 없음')
    code = error.get('code')
    detail = ' '.join(str(part) for part in (code, error.get('status')) if part)
    message = str(error.get('message') or '').replace('\n', ' ')
    return StepResult(
        UNKNOWN if _is_unknown(error) else BROKEN, f'{detail}: {message[:200]}',
        code=code if isinstance(code, str) else None,
    )


def _today() -> datetime.date:
    """한국 날짜 (`KST`)."""
    return datetime.datetime.now(KST).date()


def _read_web(step: dict[str, str], source: Any, collect: Callable[[Any, Any], Any]) -> tuple[Any, dict[str, str] | None]:
    """소스 첫 화면 HTML 을 jibsa 브라우저로 받고 `collect(client, 첫 화면 응답)` 로 같은 탭에서 웹 번들을 받아 값을 모은다.

    첫 화면 HTML 은 페이지 요청이라 크롬이 페이지를 열 때 붙이는 헤더로 받는다 (`NAVIGATION_EXTENSION`). 요청은 모두 그 소스의
    요청 제한 훅을 거친다. 소스 명령 뒤에 돌아(`WEEKLY_CHECKS`) 브라우저는 그 명령들이 남긴 쿠키로 빈 페이지를 띄우고 첫 화면을
    다시 열지 않아, 첫 화면 HTML 은 여기서 받는 1건뿐이다 (2026-11-12 리뷰 오탐에 실측: `zigbang search locations` 바로 뒤 이
    검사의 브라우저 준비가 '남긴 쿠키' 였고 www.zigbang.com 요청은 1건). 남긴 쿠키를 쓸 수 없을 때(첫 화면을 연 지 30분이 넘음
    등)만 브라우저가 첫 화면을 연 뒤 한 번 더 받는다.

    Returns:
        (`collect` 결과, None). 번들을 받지 못했으면 (None, 확인 못 함 줄), 검사 코드가 틀렸으면 (None, 경고 줄).
    """
    import httpx

    from jibsa.core.browser import NAVIGATION_EXTENSION
    from jibsa.core.errors import JibsaError

    print(f"::group::{step['label']}", flush=True)
    try:
        with httpx.Client(
            transport=source.browser_transport(), event_hooks=source.rate_limit_hooks(), timeout=source.timeout,
        ) as client:
            home = client.get(source.browser_entry_url, extensions={NAVIGATION_EXTENSION: True})
            home.raise_for_status()
            return collect(client, home), None
    # 요청 제한·네트워크·첫 화면 차단 등(httpx·jibsa 에러)은 사이트가 바뀐 것인지 알 수 없다
    except (httpx.HTTPError, JibsaError) as exc:
        print(f'{type(exc).__name__}: {exc}')
        return None, {**step, 'status': UNKNOWN, 'detail': f'번들을 받지 못함: {type(exc).__name__}: {str(exc)[:150]}'}
    # 그 밖의 예외는 이 검사 코드가 틀린 것이다. jibsa 가 아니라 감시 검사가 낡은 것이라 고장이 아니라 경고로 알린다 (확인 못 함은
    # 사흘 연속일 때만 알려 묻힌다). 올리지 않는 것은 올리면 결과 파일을 못 써 앞 명령 결과까지 잃기 때문이다
    except Exception as exc:
        print(f'{type(exc).__name__}: {exc}')
        return None, {**step, 'status': WARN, 'detail': f'검사 코드 오류: {type(exc).__name__}: {str(exc)[:150]}'}
    finally:
        print('::endgroup::', flush=True)


def check_web_values(
    step: dict[str, str], source: Any, collect: Callable[[Any, Any], dict[str, set[str]]],
    ours: list[tuple[str, str, str]], fix: str,
) -> dict[str, str]:
    """jibsa 가 웹 번들에서 옮겨 적은 값(직방 `sdk-version`, 다방 버전)이 지금 웹 번들의 값과 같은지 본다.

    서버가 옛 값도 받아 값이 낡아도 명령 감시는 정상인 것들이다. 그래도 요청은 사이트 웹이 지금 보내는 값이어야 해서, 웹이 새로
    배포해 값이 바뀌면 경고로 알려 jibsa 값을 갱신하게 한다. 번들은 `_read_web` 이 받는다.

    Args:
        step: 결과 줄의 `label`·`command`.
        source: 그 소스의 provider 클라이언트 (브라우저 transport·요청 제한 훅·첫 화면 주소).
        collect: 번들을 받아 이름 → 찾은 값들을 돌려준다. 받지 못하면 httpx 에러를 올린다.
        ours: (알림에 쓸 이름, `collect` 결과의 이름, jibsa 값). 같은 이름에 jibsa 값이 여럿일 수 있다 (직방 sdk-version 둘).
        fix: 값이 다를 때 알림 끝에 붙일 고칠 곳.

    Returns:
        번들을 받지 못하면 확인 못 함, 어떤 이름의 값을 하나도 찾지 못했으면(번들 구조가 바뀜) 경고, jibsa 값이 웹 값에 없으면 경고.
    """
    web, failed = _read_web(step, source, collect)
    if failed is not None:
        return failed
    unseen = [name for name in dict.fromkeys(key for _, key, _ in ours) if not web.get(name)]
    if unseen:
        return {
            **step, 'status': WARN,
            'detail': f"첫 화면 번들에서 찾지 못함: {', '.join(unseen)} (번들 구조가 바뀌었을 수 있음)",
        }
    stale = [f"{label} {value} → 웹 {', '.join(sorted(web[key]))}" for label, key, value in ours if value not in web[key]]
    if stale:
        return {**step, 'status': WARN, 'detail': f"웹 번들에 jibsa 값이 없음 ({'; '.join(stale)}). {fix}"}
    return {**step, 'status': OK, 'detail': f"웹과 같음 ({', '.join(value for _, _, value in ours)})"}


def check_zigbang_sdk_versions() -> dict[str, str]:
    """직방 웹이 아파트·단기임대 API 에 붙이는 `sdk-version` 이 jibsa 값(`APT_HEADERS`·`STAY_HEADERS`)과 같은지 본다.

    서버는 이 값을 보지 않는다 (2026-11-12 실측: 지금 값·옛 값·헤더 없음이 같은 결과). 첫 화면 HTML 은 브라우저가 아닌 요청을
    403 으로 막아(같은 날 실측) jibsa 브라우저로 받는다. 번들(s.zigbang.com)은 CORS 를 모두 허용해 같은 탭에서 받는다. 첫 화면
    1건과 `_app` 번들 9건쯤이 나간다.
    """
    from jibsa.providers.zigbang.api.client import (
        APT_HEADERS,
        STAY_HEADERS,
        ZigbangClient,
    )

    def collect(client: Any, home: Any) -> dict[str, set[str]]:
        found: set[str] = set()
        for url in sorted(set(ZIGBANG_APP_CHUNK.findall(home.text))):
            chunk = client.get(url)
            chunk.raise_for_status()
            found |= set(ZIGBANG_SDK_VERSION.findall(chunk.text))
        print(f'sdk-version {sorted(found)}')
        return {'sdk-version': found}

    return check_web_values(
        {'label': '직방 웹 SDK 버전 (아파트·단기임대 헤더)', 'command': 'sdk-version'}, ZigbangClient(), collect,
        [
            ('아파트 sdk-version', 'sdk-version', APT_HEADERS['sdk-version']),
            ('단기임대 sdk-version', 'sdk-version', STAY_HEADERS['sdk-version']),
        ],
        'zigbang api/client.py 의 APT_HEADERS·STAY_HEADERS 를 갱신',
    )


def _zigbang_chunk_url(base: str, runtime: str, chunk_id: str) -> str | None:
    """webpack 런타임에서 조각 번호의 파일 주소를 찾는다. 런타임에 없으면 None."""
    direct = re.search(rf'(?<![\w$]){chunk_id}===\w+\?"(static/chunks/[^"]+)"', runtime)
    if direct:
        return f'{base}/{direct.group(1)}'
    # 리뷰 오탐 (2026-11-17): 런타임에는 {번호:"해시"} 표가 JS·CSS 둘인데 JS 표가 앞이고, CSS 번호는 단기임대 화면 조각 번호와 겹치지 않아 CSS 표를 잡지 않는다
    hashed = re.search(rf'(?<![\w$]){chunk_id}:"([0-9a-f]+)"', runtime)
    suffix = ZIGBANG_CHUNK_FILE_SUFFIX.search(runtime)
    if hashed and suffix:
        return f'{base}/static/chunks/{chunk_id}.{hashed.group(1)}{suffix.group(1)}'
    return None


def _zigbang_stay_refund_table(
    text: str,
) -> tuple[dict[str, tuple[tuple[str, str], ...]], dict[str, str | None]]:
    """번들 조각 글에서 단기임대 위약금 표를 읽는다.

    Returns:
        (정책 코드 → (취소 시점, 위약금) 쌍들, 정책 코드 → 웹 이름표). 웹에 이름표가 없는 정책은 None. 표가 없으면 둘 다 빈 표.
    """
    whens = ZIGBANG_STAY_REFUND_WHENS.search(text)
    if not whens:
        return {}, {}
    names = re.findall(_STRING, whens.group(1))
    table: dict[str, tuple[tuple[str, str], ...]] = {}
    labels: dict[str, str | None] = {}
    for match in ZIGBANG_STAY_REFUND_POLICIES.finditer(text):
        policy = match.group(1)
        table[policy] = tuple(zip(names, re.findall(_STRING, match.group(3)), strict=True))
        labels[policy] = match.group(2)
    return table, labels


def _zigbang_stay_refund_diff(
    ours: dict[str, tuple[tuple[str, str], ...]], web: dict[str, tuple[tuple[str, str], ...]],
    our_labels: dict[str, str], web_labels: dict[str, str | None],
) -> list[str]:
    """jibsa 표·이름표와 웹 표·이름표가 다른 곳을 글로 (정책·행·jibsa 값·웹 값). 같으면 빈 목록.

    이름표는 jibsa 가 상세 `refund_policy` 로 내보내는 정책 이름(`STAY_REFUND_POLICY_LABELS`)이고, 두 쪽에 다 있는 정책만 견준다.
    웹에 이름표가 없으면(`None`) jibsa 이름을 웹에서 확인할 수 없는 것이라 '웹에 이름 없음' 으로 알린다.
    """
    diffs: list[str] = []
    for policy in dict.fromkeys([*ours, *web]):
        if policy not in web:
            diffs.append(f'{policy} 는 jibsa 에만 있음')
        elif policy not in ours:
            diffs.append(f'{policy} 는 웹에만 있음 ({", ".join(f"{when} {penalty}" for when, penalty in web[policy])})')
        else:
            web_label = web_labels.get(policy)
            if policy in our_labels and our_labels[policy] != web_label:
                diffs.append(f'{policy} 이름: jibsa {our_labels[policy]} → ' + ('웹에 이름 없음' if web_label is None else f'웹 {web_label}'))
            mine, theirs = ours[policy], web[policy]
            for index in range(max(len(mine), len(theirs))):
                ours_row = ' '.join(mine[index]) if index < len(mine) else '없음'
                web_row = ' '.join(theirs[index]) if index < len(theirs) else '없음'
                if ours_row != web_row:
                    diffs.append(f'{policy} {index + 1}번째 행: jibsa {ours_row} → 웹 {web_row}')
    return diffs


def check_zigbang_stay_refund_rules() -> dict[str, str]:
    """직방 웹 단기임대 상세 화면의 위약금 표·정책 이름표가 jibsa 표(`STAY_REFUND_RULES`)·이름표(`STAY_REFUND_POLICY_LABELS`)와 같은지 본다.

    직방 단기임대 상세 응답은 위약금 정책 이름(`refundPolicy`)만 주고, '입주 7일전 → 임대료의 30%' 같은 표는 웹 번들에 고정돼
    있어 jibsa 가 옮겨 적었다. 직방이 표를 바꿔도 명령은 그대로 돌아 명령 감시로는 알 수 없다. 표는 첫 화면 번들이 아니라 단기임대
    상세 화면의 번들 조각에 있어, 매물 번호 없이 첫 화면의 빌드 매니페스트에서 그 화면(`/stay/item_detail`)의 조각을 찾아 따라간다
    (`ZIGBANG_BUILD_MANIFEST` 주석). 요청은 첫 화면 1건과 매니페스트·화면 조각·webpack 런타임 3건, 표가 든 조각을 찾을 때까지
    그 화면이 부르는 조각들이다 (2026-11-17 실측: 조각 5건).

    Returns:
        번들을 받지 못하면 확인 못 함, 표를 못 찾았으면(번들 구조가 바뀜) 경고, 웹 표·이름표(유연·표준·엄격)가 jibsa 와
        다르면 고장 (jibsa 가 틀린 위약금을 내보낸다).
    """
    from jibsa.providers.zigbang.api.client import ZigbangClient
    from jibsa.providers.zigbang.service.stay.constants import (
        STAY_REFUND_POLICY_LABELS,
        STAY_REFUND_RULES,
    )

    def collect(client: Any, home: Any) -> tuple[dict[str, tuple[tuple[str, str], ...]], dict[str, str | None]]:
        runtime_url = ZIGBANG_WEBPACK_RUNTIME.search(home.text)
        manifest_url = ZIGBANG_BUILD_MANIFEST.search(home.text)
        if not runtime_url or not manifest_url:
            print('첫 화면에서 webpack 런타임·빌드 매니페스트 주소를 찾지 못함')
            return {}, {}
        base = manifest_url.group(1).split('/static/')[0]
        manifest = client.get(manifest_url.group(1))
        manifest.raise_for_status()
        route = ZIGBANG_STAY_DETAIL_ROUTE.search(manifest.text)
        pages = re.findall(_STRING, route.group(1)) if route else []
        # 배열 앞에 공유 조각이 올 수 있어(`/_error` 는 `[공유 조각, 화면 조각]`) 첫 항목이 아니라 이름으로 화면 조각을 고른다
        page_path = next((path for path in pages if 'pages/stay/item_detail' in path), None)
        if page_path is None:
            print('빌드 매니페스트에 /stay/item_detail 화면이 없음')
            return {}, {}
        page = client.get(f'{base}/{page_path}')
        page.raise_for_status()
        runtime = client.get(runtime_url.group(1))
        runtime.raise_for_status()
        for chunk_id in dict.fromkeys(ZIGBANG_STAY_DETAIL_PAGE_CHUNKS.findall(page.text)):
            url = _zigbang_chunk_url(base, runtime.text, chunk_id)
            if url is None:
                continue
            chunk = client.get(url)
            chunk.raise_for_status()
            table, labels = _zigbang_stay_refund_table(chunk.text)
            if table:
                print(f'위약금 표 {url.rsplit("/", 1)[-1]}: {sorted(table)} 이름표 {labels}')
                return table, labels
        print('단기임대 상세 화면 조각에서 위약금 표를 찾지 못함')
        return {}, {}

    step = {'label': '직방 단기임대 위약금 표 (상세 `refund_rules`)', 'command': 'stay-refund-rules'}
    web, failed = _read_web(step, ZigbangClient(), collect)
    if failed is not None:
        return failed
    web_table, web_labels = web
    if not web_table:
        return {
            **step, 'status': WARN,
            'detail': '단기임대 상세 화면 번들에서 위약금 표를 찾지 못함 (번들 구조가 바뀌었을 수 있음)',
        }
    diffs = _zigbang_stay_refund_diff(STAY_REFUND_RULES, web_table, STAY_REFUND_POLICY_LABELS, web_labels)
    if diffs:
        return {
            **step, 'status': BROKEN,
            'detail': (
                f"웹 위약금 표가 jibsa 와 다름 ({'; '.join(diffs)}). "
                'zigbang service/stay/constants.py 의 STAY_REFUND_RULES·STAY_REFUND_POLICY_LABELS 를 갱신'
            ),
        }
    return {**step, 'status': OK, 'detail': f"웹과 같음 ({', '.join(STAY_REFUND_RULES)} 정책 {sum(len(rows) for rows in STAY_REFUND_RULES.values())}행)"}


def check_dabang_versions() -> dict[str, str]:
    """다방 웹이 새 방식(v5) 헤더와 옛 방식(v3) 쿼리에 붙이는 버전이 jibsa 값(`V5_HEADERS`·`DabangV3RequestParameterModel`)과 같은지 본다.

    첫 화면이 바로 받는 스크립트를 HTML 순서대로 받다가 네 값을 모두 찾으면 멈춘다 (2026-11-13 실측: 31개 중 atoms-chunk 하나에
    모두 있다). 요청 제한(0.5초 간격·분당 60회) 안에서 첫 화면 1건과 스크립트 수십 건 이하다.
    """
    from jibsa.providers.dabang.api.client import V5_HEADERS, DabangClient
    from jibsa.providers.dabang.api.models.request.common import (
        DabangV3RequestParameterModel,
    )

    def collect(client: Any, home: Any) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {'D-Api-Version': set(), 'D-App-Version': set(), 'api_version': set(), 'version': set()}
        for path in dict.fromkeys(DABANG_SCRIPT.findall(home.text)):
            script = client.get(home.url.join(path))
            script.raise_for_status()
            for name, value in DABANG_V5_VERSION.findall(script.text):
                found[name].add(value)
            found['api_version'] |= {match.group(2) for match in DABANG_V3_API_VERSION.finditer(script.text)}
            found['version'] |= set(DABANG_V3_VERSION.findall(script.text))
            if all(found.values()):
                break
        print({name: sorted(values) for name, values in found.items()})
        return found

    v3 = DabangV3RequestParameterModel()
    return check_web_values(
        {'label': '다방 웹 API 버전 (v5 헤더·v3 쿼리)', 'command': 'api-version'}, DabangClient(), collect,
        [
            ('v5 D-Api-Version', 'D-Api-Version', V5_HEADERS['D-Api-Version']),
            ('v5 D-App-Version', 'D-App-Version', V5_HEADERS['D-App-Version']),
            ('v3 api_version', 'api_version', v3.api_version),
            ('v3 version', 'version', v3.version),
        ],
        'dabang api/client.py 의 V5_HEADERS·api/models/request/common.py 의 DabangV3RequestParameterModel 을 갱신',
    )


def _collect_daangn_queries(client: Any, home: Any) -> dict[str, set[str]]:
    """당근 웹 GraphQL 쿼리 이름마다 번들에 든 해시를 모은다 (mutation 은 뺀다).

    쿼리는 지도·단지 화면을 열 때 받는 번들 조각에 흩어져 있어, 첫 화면 HTML 이 받는 번들에서 시작해 조각이 부르는 조각을 모두
    받는다 (2026-11-13 실측: 조각 534개. 요청 제한(초당 1건쯤)을 지켜 9분쯤). 새로 생긴 쿼리까지 보려고 jibsa 해시를 다 찾아도
    멈추지 않는다.
    """
    queries: dict[str, set[str]] = {}
    queue = deque(dict.fromkeys(DAANGN_SCRIPT.findall(home.text)))
    seen = set(queue)
    fetched = 0
    while queue:
        chunk = client.get(queue.popleft())
        fetched += 1
        # 조각 이름처럼 생긴 다른 글자를 따라갔으면 없는 파일이다. 건너뛰고, 요청 제한(429)·서버 오류는 올려 확인 못 함으로 둔다
        if 400 <= chunk.status_code < 500 and chunk.status_code != 429:
            print(f'건너뜀 {chunk.status_code} {chunk.url}')
            continue
        chunk.raise_for_status()
        for query_id, name, kind in DAANGN_QUERY_PARAMS.findall(chunk.text):
            if kind == 'query':
                queries.setdefault(name, set()).add(query_id)
        for ref in DAANGN_CHUNK.findall(chunk.text):
            url = str(chunk.url.join(ref))
            if url not in seen:
                seen.add(url)
                queue.append(url)
    print(f'번들 조각 {fetched}개 받음, 웹 쿼리 {len(queries)}개')
    return queries


def _daangn_query_list() -> set[str]:
    """기준 목록(`DAANGN_QUERY_LIST`)의 웹 쿼리 이름. 파일이 없으면 빈 집합이라 웹 쿼리가 모두 새로 생긴 것으로 나온다."""
    if not DAANGN_QUERY_LIST.exists():
        return set()
    lines = DAANGN_QUERY_LIST.read_text(encoding='utf-8').splitlines()
    return {line.strip() for line in lines if line.strip() and not line.startswith('#')}


def check_daangn_queries() -> dict[str, str]:
    """당근 GraphQL 해시(`DaangnClient` 의 `*_query_id`)를 웹 번들의 같은 이름 쿼리와 견주고, 웹에 새로 생긴 쿼리를 알린다 (#214).

    웹이 쿼리를 바꿔도 서버가 옛 해시를 한동안 받아 명령 감시로는 알 수 없다 (2026-11-11 손 대조: 해시가 바뀐 쿼리 3개와 번들에서
    사라진 쿼리 3개 모두 서버가 옛 해시를 받았다). 짝은 `DaangnClient.web_query_names` 다.

    - 해시가 바뀐 쿼리: 같은 이름 쿼리의 웹 해시가 jibsa 해시와 다르다. 새 해시를 알려 준다.
    - 웹에서 사라진 쿼리: 이름도 jibsa 해시도 번들에 없다.
    - 이름만 바뀐 쿼리: 이름은 없지만 jibsa 해시가 다른 이름으로 있다. 요청은 그대로 맞고 짝만 고친다.
    - 참고, 새로 생긴 쿼리: 기준 목록(`DAANGN_QUERY_LIST`)에 없는 웹 쿼리. jibsa 가 쓰는 기능이 새 쿼리로 옮겨 갔는지 살펴보는
      데 쓴다 (예: 어린이집이 `EducationPoiLayerQuery` 에서 `ComplexSchoolListPanelQuery` 로 옮겨 감). 웹에만 있는 기능은 jibsa 에
      넣지 않아도 된다. 살펴본 뒤 `daangn-queries` 로 기준 목록을 다시 쓴다.

    하나라도 있으면 경고로 알려 `api-warning` 이슈를 연다 (열려 있으면 댓글). 서버가 옛 해시를 받는 동안
    명령은 돌기 때문이다.
    """
    from jibsa.providers.daangn.api.client import DaangnClient

    step = {'label': '당근 웹 GraphQL 쿼리 (해시·새 쿼리)', 'command': 'persisted-query'}
    web, failed = _read_web(step, DaangnClient(), _collect_daangn_queries)
    if failed is not None:
        return failed
    if not web:
        return {**step, 'status': WARN, 'detail': '번들에서 GraphQL 쿼리를 찾지 못함 (번들 구조가 바뀌었을 수 있음)'}
    names_by_hash = {query_id: name for name, query_ids in web.items() for query_id in query_ids}
    changed: list[str] = []
    gone: list[str] = []
    renamed: list[str] = []
    for attribute, name in DaangnClient.web_query_names.items():
        ours = getattr(DaangnClient, attribute)
        if ours in web.get(name, set()):
            continue
        if name in web:
            changed.append(f"{attribute}({name}) 새 해시 {', '.join(sorted(web[name]))}")
        elif ours in names_by_hash:
            renamed.append(f'{attribute}: {name} → {names_by_hash[ours]}')
        else:
            gone.append(f'{attribute}({name})')
    new = sorted(set(web) - _daangn_query_list())
    problems = []
    if changed:
        problems.append(f"해시가 바뀐 쿼리: {'; '.join(changed)}. daangn api/client.py 의 해시를 바꾸고 응답 필드가 바뀌었는지 본다")
    if gone:
        problems.append(f"웹에서 사라진 쿼리: {', '.join(gone)}. 그 명령의 대안을 정한다 (기능이 없어졌으면 명령을 뺀다)")
    if renamed:
        problems.append(f"이름만 바뀐 쿼리 (해시는 같음): {'; '.join(renamed)}. daangn api/client.py 의 web_query_names 를 고친다")
    if new:
        problems.append(
            f"참고, 웹에 새로 생긴 쿼리 {len(new)}개: {', '.join(new)}. jibsa 가 쓰는 기능이 옮겨 갔는지 본 뒤 "
            '`api_check.py daangn-queries` 로 기준 목록을 다시 쓴다',
        )
    if problems:
        return {**step, 'status': WARN, 'detail': ' / '.join(problems)}
    return {
        **step, 'status': OK,
        'detail': f'웹과 같음 (jibsa 쿼리 {len(DaangnClient.web_query_names)}개, 웹 쿼리 {len(web)}개)',
    }


def write_daangn_query_list() -> int:
    """당근 웹 번들의 GraphQL 쿼리 이름을 모아 기준 목록(`DAANGN_QUERY_LIST`)을 다시 쓴다. 새로 생긴 쿼리를 살펴본 뒤 돌린다."""
    from jibsa.providers.daangn.api.client import DaangnClient

    step = {'label': '당근 웹 GraphQL 쿼리 목록', 'command': 'daangn-queries'}
    web, failed = _read_web(step, DaangnClient(), _collect_daangn_queries)
    if failed is not None or not web:
        print(failed['detail'] if failed is not None else '번들에서 GraphQL 쿼리를 찾지 못함', file=sys.stderr)
        return 1
    old = _daangn_query_list()
    lines = [
        '# 당근 웹 번들의 GraphQL 쿼리 이름. 주간 API 감시(check_daangn_queries)가 여기 없는 웹 쿼리를 새로 생긴 쿼리로 알린다.',
        f'# `python scripts/monitor/api_check.py daangn-queries` 가 다시 쓴다 ({_today().isoformat()} 웹 번들)',
        *sorted(web),
    ]
    DAANGN_QUERY_LIST.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'웹 쿼리 {len(web)}개를 씀. 새로 생김 {sorted(set(web) - old)}, 사라짐 {sorted(old - set(web))}')
    return 0


# 소스마다 명령 뒤에 주 1회 돌리는 따로 보는 것 (웹 값 대조). 값이 낡아도 서버가 받는 동안은 명령이 멈추지 않아 매일 볼
# 까닭이 없다 (2026-11-13 사용자 결정). `WEEKLY_CHECK_WEEKDAY` 에만 돌고, `run --weekly` 는 요일과 상관없이 돈다 (워크플로는
# 예약 실행이 아닐 때 붙인다). 명령 뒤라 이 요청이 막혀도 명령 감시에는 영향이 없다
WEEKLY_CHECKS: dict[str, tuple[Callable[[], dict[str, str]], ...]] = {
    'zigbang': (check_zigbang_sdk_versions, check_zigbang_stay_refund_rules),
    'daangn': (check_daangn_queries,),
    'dabang': (check_dabang_versions,),
}


def run_group(name: str, *, weekly: bool = False) -> dict[str, Any]:
    """소스 하나의 명령을 차례로 부른다. 앞 명령이 넘길 번호를 주지 않은 명령은 건너뛴다 (확인 못 함).

    넘긴 매물이 내려간 매물(`GONE_CODE`)로 나오면 같은 목록의 다음 매물로 한 번 더 부르고, 그것도 내려간 매물이면 고장이다.
    목록에 매물이 하나뿐이면 다시 부르지 못해 확인 못 함으로 둔다. 두 번 확인해 내려간 값은 기억해 두고, 뒤 명령이
    그 값을 쓰면 부르지 않고 확인 못 함으로 건너뛴다 (같은 값과 같은 예비 매물로 요청이 또 늘지 않게).

    `weekly` 이거나 오늘이 `WEEKLY_CHECK_WEEKDAY` 면 명령 뒤에 `WEEKLY_CHECKS` 도 돈다. 결과의 `weekly_checked` 는 이번에 그 소스의
    주 1회 검사를 돌렸고 번들을 받지 못한(확인 못 함) 줄이 없어 웹 값을 모두 확인했을 때만 True 다.
    """
    check_in = _today() + datetime.timedelta(days=STAY_CHECK_IN_DAYS)
    values: dict[str, str] = {'check_in': check_in.isoformat(), 'check_out': (check_in + datetime.timedelta(days=6)).isoformat()}
    # 이름마다 목록의 다음 값들. 넘긴 매물이 내려간 매물로 나오면 이 값으로 한 번 더 부른다
    spares: dict[str, list[str]] = {}
    # 이름마다 (그 값, 두 번 확인한 앞 명령 이름). 값과 예비 매물이 모두 내려간 매물로 나온 것
    gone_twice: dict[str, tuple[str, str]] = {}
    steps: list[dict[str, str]] = []
    for step in GROUPS[name]:
        line = ' '.join(step.command)
        missing = [field for field in _names(step) if field not in values]
        known_gone = [field for field in _names(step) if field not in missing and gone_twice.get(field, ('', ''))[0] == values[field]]
        if not missing and known_gone:
            steps.append({
                'label': step.label, 'command': line, 'status': UNKNOWN,
                'detail': f"앞 명령 '{gone_twice[known_gone[0]][1]}' 에서 이 값의 매물 2건이 모두 내려간 매물로 나와 다시 부르지 않음",
            })
            continue
        if missing:
            steps.append({
                'label': step.label, 'command': line, 'status': UNKNOWN,
                'detail': f"앞 명령 결과에 {', '.join(missing)} 값이 없어 건너뜀",
            })
            continue
        result = _run_step(step, values)
        if _is_gone(result):
            # 방금 목록에서 받은 매물이 내려간 매물이라고 나왔다. 목록의 다음 매물로 한 번 더 부른다
            retry = {field: spares[field][0] for field in _names(step) if spares.get(field)}
            if retry:
                result = _run_step(step, values | retry)
                if _is_gone(result):
                    for field in retry:
                        gone_twice[field] = (values[field], step.label)
                    result = replace(result, status=BROKEN, detail=(
                        f'방금 목록에서 받은 매물 2건이 모두 내려간 매물로 나옴 (상세 조회가 바뀌었을 수 있음). {result.detail}'
                    ))
                else:
                    # 뒤 명령도 살아 있는 매물로 부른다
                    values |= retry
                    for field in retry:
                        spares[field] = spares[field][1:]
        for capture in step.captures:
            found = _capture(result.data, capture) if result.data else []
            if found and capture.name not in values:
                values[capture.name] = found[0]
                spares[capture.name] = found[1:]
        steps.append({'label': step.label, 'command': line, 'status': result.status, 'detail': result.detail})
    weekly_checked = False
    if weekly or _today().weekday() == WEEKLY_CHECK_WEEKDAY:
        checks = [check() for check in WEEKLY_CHECKS.get(name, ())]
        steps += checks
        weekly_checked = bool(checks) and all(step['status'] != UNKNOWN for step in checks)
    return {
        'group': name, 'date': _today().isoformat(), 'status': _overall([step['status'] for step in steps]), 'steps': steps,
        'weekly_checked': weekly_checked,
    }


def _overall(statuses: list[str]) -> str:
    # 확인 못 함을 경고보다 앞에 둔다. 사흘 연속 확인 못 함 셈(`_update_issues`)이 소스 판정 UNKNOWN 으로 세기 때문이다
    for status in (BROKEN, UNKNOWN, WARN):
        if status in statuses:
            return status
    return OK


# --- 결과 정리 ---

def _table(results: list[dict[str, Any]]) -> str:
    rows = ['| 소스 | 명령 | 결과 | 내용 |', '| --- | --- | --- | --- |']
    for result in results:
        for step in result['steps']:
            detail = step['detail'].replace('|', '\\|')
            rows.append(f"| {result['group']} | {step['label']} (`{step['command']}`) | {STATUS_LABELS[step['status']]} | {detail} |")
    return '\n'.join(rows)


def _run_link(text: str = '실행 기록') -> str:
    server, repository, run_id = (os.environ.get(key) for key in ('GITHUB_SERVER_URL', 'GITHUB_REPOSITORY', 'GITHUB_RUN_ID'))
    return f' ([{text}]({server}/{repository}/actions/runs/{run_id}))' if server and repository and run_id else ''


def _gh(*args: str, write: bool = False, dry_run: bool = False) -> str:
    """gh CLI. `dry_run` 이면 이슈·라벨을 바꾸는 명령은 보내지 않고 출력만 한다."""
    if write and dry_run:
        print('[dry-run] gh', ' '.join(args))
        return ''
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True, encoding='utf-8').stdout


def _open_issue(label: str) -> int | None:
    issues = json.loads(_gh('issue', 'list', '--label', label, '--state', 'open', '--json', 'number', '--limit', '1'))
    return issues[0]['number'] if issues else None


def _previous_reports(days: int) -> list[dict[str, Any]]:
    """어제부터 하루씩 거꾸로 `days` 일의 소스별 판정 (날마다 그날 마지막 예약·수동 실행 하나, 가까운 날부터).

    실행 수로 세면 막힌 날 손으로 두 번 다시 돌려도 같은 날에 '사흘 연속' 이 되고, PR 실행이 많으면 목록에서 앞날이 밀려났다.
    실행이 없거나 결과 파일이 없는 날(만료·실패)을 만나면 거기서 멈춘다.
    """
    try:
        runs = json.loads(_gh(
            'run', 'list', '--workflow', WORKFLOW_FILE, '--status', 'completed', '--limit', '50',
            '--json', 'databaseId,event,conclusion,createdAt',
        ))
    except subprocess.CalledProcessError:
        # 워크플로가 아직 기본 브랜치에 없으면(첫 실행 전) 실행 목록을 묻지 못한다
        return []
    current = os.environ.get('GITHUB_RUN_ID')
    latest: dict[datetime.date, int] = {}
    for run in runs:
        # 취소한 실행은 정리 잡이 돌지 않아 결과 파일이 없다
        if run['event'] not in ('schedule', 'workflow_dispatch') or run['conclusion'] == 'cancelled' or str(run['databaseId']) == current:
            continue
        # 목록은 최근 실행부터라 그날 처음 만난 실행이 그날 마지막 실행이다
        latest.setdefault(datetime.datetime.fromisoformat(run['createdAt']).astimezone(KST).date(), run['databaseId'])
    reports: list[dict[str, Any]] = []
    for back in range(1, days + 1):
        run_id = latest.get(_today() - datetime.timedelta(days=back))
        if run_id is None:
            break
        with tempfile.TemporaryDirectory() as folder:
            try:
                _gh('run', 'download', str(run_id), '--name', REPORT_ARTIFACT, '--dir', folder)
            except subprocess.CalledProcessError:
                break
            reports.append(json.loads((Path(folder) / 'report.json').read_text(encoding='utf-8')))
    return reports


def _update_issues(results: list[dict[str, Any]], dry_run: bool) -> None:
    """고장은 api-broken, 경고는 api-warning, 사흘 연속 확인 못 함은 api-blocked 이슈로 알린다.

    api-broken 은 모든 소스 판정이 정상이거나 경고일 때, api-blocked 는 확인 못 함이 없을 때 닫는다. api-warning 은 경고 줄이 없고
    주 1회 검사가 있는 모든 매일 소스가 그 검사로 웹 값을 모두 확인했을 때(`weekly_checked`)만 닫는다. 예약 실행은 월요일에만 그 검사를 돌아, 검사가
    돌지 않았거나 번들을 받지 못한 날 경고가 없는 것은 해결된 것이 아니다.
    """
    table, link = _table(results), _run_link()
    statuses = {result['group']: result['status'] for result in results}
    broken = [group for group, status in statuses.items() if status == BROKEN]
    _gh('label', 'create', BROKEN_LABEL, '--color', 'd73a4a', '--description', '매일 API 감시가 찾은 고장', '--force', write=True, dry_run=dry_run)
    _gh('label', 'create', BLOCKED_LABEL, '--color', 'fbca04', '--description', '매일 API 감시가 며칠째 확인하지 못함', '--force', write=True, dry_run=dry_run)
    _gh('label', 'create', WARNING_LABEL, '--color', 'fef2c0', '--description', '매일 API 감시의 경고 (웹 값이 바뀌었거나 has_more·[일부] 가 어긋나지만 아직 동작)', '--force',
        write=True, dry_run=dry_run)

    number = _open_issue(BROKEN_LABEL)
    if broken:
        body = f"{_today()} 감시에서 고장: {', '.join(broken)}{link}\n\n{table}"
        if number is None:
            _gh('issue', 'create', '--label', BROKEN_LABEL, '--title', f"API 감시: 고장 ({', '.join(broken)})", '--body', body,
                write=True, dry_run=dry_run)
        else:
            _gh('issue', 'comment', str(number), '--body', body, write=True, dry_run=dry_run)
    elif number is not None and all(status in (OK, WARN) for status in statuses.values()):
        _gh('issue', 'close', str(number), '--comment', f'{_today()} 감시에서 고장·확인 못 함이 없다{link}', write=True, dry_run=dry_run)

    warn_results = [{**result, 'steps': [step for step in result['steps'] if step['status'] == WARN]} for result in results]
    warn_results = [result for result in warn_results if result['steps']]
    warned = [result['group'] for result in warn_results]
    number = _open_issue(WARNING_LABEL)
    if warned:
        body = (f"{_today()} 감시에서 경고: {', '.join(warned)}{link}\n\n{_table(warn_results)}\n\n"
                '웹 값이 바뀐 경고(주 1회 검사 줄)는 jibsa 가 아직 동작하지만, 서버가 옛 값을 거절하면 그 값을 쓰는 명령이 고장으로 잡힌다. '
                '알려 준 웹 값으로 jibsa 를 맞춘다. '
                '`has_more` 와 `[일부]` 가 어긋난 경고(명령 줄)는 웹 값과 상관없는 jibsa 판정 어긋남이라, '
                '그 명령의 `has_more`·`[일부]` 판정을 맞춘다 (`/api-broken`).')
        if number is None:
            _gh('issue', 'create', '--label', WARNING_LABEL, '--title', f"API 감시: 경고 ({', '.join(warned)})", '--body', body,
                write=True, dry_run=dry_run)
        else:
            _gh('issue', 'comment', str(number), '--body', body, write=True, dry_run=dry_run)
    # 옛 결과 파일에는 weekly_checked 가 없어 False 로 본다. 주 1회 검사가 없는 소스(피터팬)는 weekly_checked 가 늘 False 라 보지 않는다
    elif number is not None and all(
        result.get('weekly_checked', False) for result in results if result['group'] in DAILY_GROUPS and result['group'] in WEEKLY_CHECKS
    ):
        _gh('issue', 'close', str(number), '--comment', f'{_today()} 주 1회 검사에서 경고가 없다{link}', write=True, dry_run=dry_run)

    previous = [{result['group']: result['status'] for result in report['results']} for report in _previous_reports(BLOCKED_STREAK - 1)]
    streak = [
        group for group, status in statuses.items()
        if status == UNKNOWN and len(previous) == BLOCKED_STREAK - 1 and all(report.get(group) == UNKNOWN for report in previous)
    ]
    number = _open_issue(BLOCKED_LABEL)
    if streak and number is None:
        body = (f"{BLOCKED_STREAK}일 연속 확인 못 함: {', '.join(streak)}{_run_link('오늘 실행 기록')}. 요청 제한·서버 오류 등으로 "
                f'고장인지 알 수 없는 상태가 이어진다. 막힘이 계속되면 그 소스를 덜 자주 돌리는 것을 검토한다.\n\n{table}')
        _gh('issue', 'create', '--label', BLOCKED_LABEL, '--title', f"API 감시: {BLOCKED_STREAK}일째 확인 못 함 ({', '.join(streak)})",
            '--body', body, write=True, dry_run=dry_run)
    elif number is not None and UNKNOWN not in statuses.values():
        _gh('issue', 'close', str(number), '--comment', f'{_today()} 감시에서 확인 못 함이 없다{link}', write=True, dry_run=dry_run)


def _clip(text: str, limit: int = 1000) -> str:
    """실행 화면 경고 표시가 너무 길지 않게 `limit` 자까지만 남긴다 (넘으면 앞 `limit - 1` 자 + `…`)."""
    return text if len(text) <= limit else f'{text[:limit - 1]}…'


def _escape_annotation(text: str) -> str:
    """GitHub 워크플로 명령의 message 에서 쓰는 이스케이프 (`%` 를 맨 먼저 바꾼다)."""
    return text.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')


def report(paths: list[str], *, issues: bool, dry_run: bool) -> int:
    """소스별 결과 파일을 모아 표를 남기고, 고장이 있으면 1 을 돌려준다 (실행이 실패로 끝나 GitHub 이 메일로 알린다).

    경고(🟡)만 있으면 0 이고 실행 화면에 경고 표시(`::warning::`)를 단다.
    """
    found = {}
    for path in paths:
        # 결과 파일이 하나도 없으면 셸이 글롭(result-*.json)을 그대로 넘긴다
        if not Path(path).is_file():
            continue
        result = json.loads(Path(path).read_text(encoding='utf-8'))
        found[result['group']] = result
    # 매일 도는 소스 중 결과 파일이 없는 것은 조회 잡이 감시 코드나 설치에서 실패한 것이다. 로컬에서 돌린 다른 소스 결과도 함께 싣는다.
    # 설치 단계(pip install·install-deps·install-browser)의 실패도 일부러 고장으로 둔다. 사용자도 같은 단계에서 막히므로 알아야
    # 하고, 하루짜리 일시 실패면 다음 날 실행이 모두 정상일 때 고장 이슈를 스스로 닫는다 (2026-11-10 재검토)
    results = [
        found.get(group) or {
            'group': group, 'status': BROKEN, 'weekly_checked': False,
            'steps': [{'label': '조회 잡', 'command': '-', 'status': BROKEN, 'detail': '결과 파일 없음 (조회 잡 실패)'}],
        }
        for group in [*DAILY_GROUPS, *(group for group in found if group not in DAILY_GROUPS)]
    ]
    text = f'## API 감시 {_today()}\n\n{_table(results)}\n'
    print(text)
    for result in results:
        for step in result['steps']:
            if step['status'] == WARN:
                message = _escape_annotation(_clip(f"{step['label']}: {step['detail']}"))
                print(f"::warning title=API 감시 경고 ({result['group']})::{message}")
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as file:
            file.write(text)
    Path('report.json').write_text(json.dumps({'results': results}, ensure_ascii=False), encoding='utf-8')
    if issues:
        _update_issues(results, dry_run)
    return 1 if any(result['status'] == BROKEN for result in results) else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='action', required=True)
    run = commands.add_parser('run', help='소스 하나의 명령을 부르고 결과를 JSON 파일로 쓴다')
    run.add_argument('group', choices=list(GROUPS))
    run.add_argument('--out', required=True)
    run.add_argument('--weekly', action='store_true', help='주 1회 검사(WEEKLY_CHECKS)도 요일과 상관없이 돌린다')
    commands.add_parser(
        'daangn-queries', help='당근 웹 번들의 GraphQL 쿼리 이름으로 기준 목록(daangn_web_queries.txt)을 다시 쓴다 (9분쯤)',
    )
    collect = commands.add_parser('report', help='결과 파일을 모아 표를 남기고 이슈를 고친다')
    collect.add_argument('paths', nargs='*')
    collect.add_argument('--issues', action='store_true', help='고장·경고·연속 확인 못 함을 이슈로 알린다 (예약·수동 실행만)')
    collect.add_argument('--dry-run', action='store_true', help='이슈·라벨을 바꾸지 않고 보낼 gh 명령만 출력한다')
    options = parser.parse_args()
    if options.action == 'run':
        result = run_group(options.group, weekly=options.weekly)
        Path(options.out).write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
        print(_table([result]))
        return 0
    if options.action == 'daangn-queries':
        return write_daangn_query_list()
    return report(options.paths, issues=options.issues, dry_run=options.dry_run)


if __name__ == '__main__':
    sys.exit(main())
