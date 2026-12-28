import ast
import importlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import httpx
import pytest
import typer

from jibsa.cli.app import (
    app,
    run,
)
from jibsa.cli.usage import (
    joined_name_args,
    joined_options_arg,
    repeated_option,
)
from jibsa.core.browser import BrowserTransport

from typing import (
    Any,
    get_type_hints,
)


def stderr_error(capsys: pytest.CaptureFixture[str]) -> dict:
    captured = capsys.readouterr()
    assert captured.out == ''
    return json.loads(captured.err)['error']


@pytest.mark.parametrize(
    'argv',
    [
        ['zigbang', 'search', 'listings', 'room', '역삼동', '-t', '공장'],  # split_csv 의 BadParameter (힌트 표에 없는 값)
        ['naver', 'search', 'listings', '역삼동', '--foo'],  # 없는 옵션
        ['nope'],                                         # 없는 명령
        ['zigbang', 'listing'],                              # 필수 인자 누락
        ['naver', 'search', 'listings', '--lat', '37.5', '--lng', '127.0', '--sort', '거리순'],  # 없는 정렬
        ['naver', 'real-price', 'abc', '--pyeong-id', '1'],                   # 타입 오류 (complex·items 는 단지 이름도 받는다)
        ['naver', 'search', 'listings', '역삼동', '--limit', '121'],  # 조회 한도 초과
        ['naver', 'search', 'complexes', '역삼동', '--limit', '121'],
        ['naver', 'real-price', '100001'],                 # 필수 평형 번호 누락
        ['naver', 'complex', '100001', '--pyeong-id', '0'],   # 평형 ID 는 1부터
        ['zigbang', 'search', 'listings', 'room', '역삼동', '--radius', '9'],  # 범위 오류
        ['naver', 'real-price', '100001', '--pyeong-id', '1', '--trade', '매매,전세'],  # 하나만 받는 옵션에 여러 값
        ['naver', 'real-price', '100001', '--pyeong-id', '1', '--period', '2년'],         # 없는 기간
        ['naver', 'real-price', '100001', '--pyeong-id', '1', '--period', '1년', '--limit', '20'],  # 기간과 거래 수를 함께
        ['naver', 'real-price', '100001', '--pyeong-id', '1', '--group', '--radius', '0.5'],  # 아파트 묶음과 빌라 주변 실거래를 함께
        ['naver', 'market-price', '100001', '--pyeong-id', '1', '--period', '10년'],
        ['daangn', 'search', 'listings'],                                        # 동 이름도 좌표도 없음
        ['daangn', 'search', 'listings', '역삼동', '--lat', '37.5', '--lng', '127.0'],  # 동 이름과 좌표를 함께
        ['daangn', 'search', 'listings', '역삼동', '--station', '역삼역'],  # 위치 입력은 하나만
        ['daangn', 'search', 'listings', '--station', '역삼역', '--zoom', '14'],  # 줌은 지도 범위 검색만
        ['daangn', 'search', 'locations'],                                        # 동 이름도 좌표도 없음
        ['daangn', 'real-price'],                                    # 단지 ID 도 --listing 도 없음
        ['daangn', 'real-price', '100', '--listing', '200'],         # 단지 ID 와 --listing 을 함께
        ['daangn', 'real-price', '--listing', '200', '--area-group', '84'],  # --area-group 은 단지로 볼 때만
        ['daangn', 'region-real-price', '강남구', '--new-high', '--trade', '전세'],  # 신고가는 매매만
        ['daangn', 'region-real-price', '강남구', '--trade', '월세', '--sort', '가격'],  # 없앤 --sort 는 바뀐 사용법 안내 (CHANGED_USAGE)
        ['daangn', 'search', 'commute'],                                       # 회사 위치도 좌표도 없음
        ['daangn', 'search', 'listings', '역삼동', '--deposit-min', '2000', '--deposit-max', '1000'],
        ['daangn', 'search', 'listings', '--complex', '100', '--rent-min', '80', '--rent-max', '60'],
        ['daangn', 'search', 'commute', '역삼동', '--area-min', '30', '--area-max', '20'],
        ['daangn', 'search', 'complexes', '역삼동', '--household-min', '500', '--household-max', '100'],
        ['daangn', 'search', 'listings', '역삼동', '--area-min', 'nan'],
        ['daangn', 'search', 'listings', '--address', '테헤란로 152', '--station', '역삼역'],  # 주소도 위치 입력 하나
        ['daangn', 'search', 'complexes', '역삼동', '--lat', '37.5', '--lng', '127.0'],  # 지역 이름과 좌표를 함께
        ['daangn', 'search', 'complexes', '역삼동', '--zoom', '14'],                     # 줌은 좌표 범위만
        ['daangn', 'real-price', '100', '--month', '2026-8'],                       # 계약 연월은 YYYY-MM
        ['daangn', 'real-price', '100', '--month', '2026-08', '--period', '1년'],    # 한 달과 기간을 함께
        ['daangn', 'real-price', '--listing', '200', '--month', '2026-08'],              # 매물 건물 실거래는 달을 받지 않는다
        ['naver', 'region-trend', '역삼동', '--trade', '월세'],                        # 네이버가 월세 추이를 주지 않는다
        ['naver', 'region-trend', '역삼동', '--pyeong-range', '35'],                   # 평형대는 10평 단위
        ['naver', 'search', 'listings', '한남동', '--redevelopment', '9000001'],  # 구역과 지역을 함께
        ['naver', 'search', 'listings', '--redevelopment', '9000001', '--room', '원룸'],  # 구역 매물에 없는 조건
        ['zigbang', 'search', 'listings', 'room', '역삼동', '--trade', '전세', '--rent-max', '50'],  # 서버가 무시하는 가격 조건
        ['zigbang', 'search', 'listings', '--complex', 'apt-100', '--trade', '단기임대'],   # 아파트 단지에 없는 거래
    ],
)
def test_usage_errors_are_json_with_exit_2(
    argv: list[str],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_request(*args, **kwargs) -> None:
        raise AssertionError('입력 오류 검증에서 HTTP 요청을 보내면 안 됩니다')

    monkeypatch.setattr(httpx.Client, 'send', unexpected_request)
    assert run(argv) == 2
    error = stderr_error(capsys)
    assert error['code'] == 'INVALID_ARGUMENT'
    assert error['hint'].endswith("--help' 로 사용법을 확인하세요")


def test_removed_daangn_command_hint_names_naver_redevelopment(capsys: pytest.CaptureFixture[str]) -> None:
    # 없앤 명령은 Typer 의 'No such command ...' 문구를 정규식으로 읽어 찾는다 (subcommand_hint 도 같은 정규식).
    # Typer 를 올려 문구가 바뀌면 일반 --help 안내로 조용히 바뀌어 위 테스트로는 드러나지 않는다
    assert run(['daangn', 'developments', '역삼역']) == 2
    assert 'jibsa naver search redevelopments' in stderr_error(capsys)['hint']


@pytest.mark.parametrize('command,place,options', [
    (['search', 'listings'], '역삼동', ['-t', '오피스텔', '--structure', '분리형']),
    (['search', 'listings'], '역삼동', ['-t', '원룸', '--household-min', '100']),
    (['search', 'commute'], '역삼동', ['-t', '오피스텔', '--structure', '분리형']),
    (['search', 'commute'], '역삼동', ['--floor', '잘못된층']),
])
def test_daangn_invalid_filters_do_not_request_location(
    command: list[str],
    place: str,
    options: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    requests: list = []

    def unexpected_request(*args, **kwargs) -> None:
        requests.append(args)
        raise AssertionError('잘못된 검색 조건으로 위치를 조회하면 안 됩니다')

    monkeypatch.setattr(httpx.Client, 'send', unexpected_request)
    assert run(['daangn', *command, place, *options]) == 2
    assert stderr_error(capsys)['code'] == 'INVALID_ARGUMENT'
    assert requests == []


@pytest.mark.parametrize(
    ('arg', 'joined'),
    [
        ('--complex 111515 --pyeong-id 8,9 --compact', True),  # zsh 에서 따옴표 없는 $P 로 넘긴 옵션 묶음
        ('대치동 --limit 5', True),                         # 지역 인자에 옵션이 붙음
        ('-t 아파트', True),
        ('역삼동 719-28', False),                           # 번지의 '-' 는 옵션이 아니다
        ('강남구 신사동', False),
        ('search listings', False),                         # guide 절 이름
        ('--fields', False),
    ],
)
def test_joined_options_are_caught_without_blocking_plain_values(arg: str, joined: bool) -> None:
    # 셸이 나누지 않은 옵션 묶음은 요청 전에 막되, 공백이 든 보통 값은 막지 않는다 (막으면 명령이 아예 안 된다)
    assert (joined_options_arg(['naver', 'search', 'listings', arg]) == arg) is joined
    # guide 의 절 이름은 문서 제목('search listings --complex')이라 옵션 모양이어도 막지 않는다
    assert joined_options_arg(['--verbose', 'guide', 'naver', arg]) is None


@pytest.mark.parametrize(
    ('argv', 'expected'),
    [
        (
            ['zigbang', 'search', 'listings', 'apt', '송파구', '신천동', '--trade', '전세', '--compact'],
            ['zigbang', 'search', 'listings', 'apt', '송파구 신천동', '--trade', '전세', '--compact'],
        ),
        # 옵션을 건너 떨어진 낱말(번지 포함)은 잇지 않는다. 목록 옵션에 값을 띄어 쓴 실수(-t 원룸 오피스텔)를 지역 이름으로 읽지 않게 (2026-11-30)
        (['naver', 'search', 'listings', '-t', '원룸', '역삼동', '--limit=5', '719-28'], None),
        (['zigbang', 'search', 'listings', 'room', '역삼동', '-t', '원룸', '오피스텔'], None),
        # 지역 인자와 함께 줄 수 없는 이름 옵션은 값 바로 뒤 낱말을 그 값에 잇는다
        (
            ['daangn', 'search', 'listings', '--address', '테헤란로', '152', '-t', '원룸'],
            ['daangn', 'search', 'listings', '--address', '테헤란로 152', '-t', '원룸'],
        ),
        # 역은 노선 이름 뒤 낱말만 잇는다. '역' 없이 쓴 역 뒤의 동 이름은 지역 인자로 남아 요청 전에 막힌다
        (
            ['daangn', 'search', 'listings', '--station', '서울5호선', '양평역', '--limit', '1'],
            ['daangn', 'search', 'listings', '--station', '서울5호선 양평역', '--limit', '1'],
        ),
        (['daangn', 'search', 'listings', '--station', '강남', '역삼동'], None),
        # 옵션 값(-t 원룸)과 ID 인자는 잇지 않는다
        (['daangn', 'search', 'listings', '-t', '원룸', '대치동'], None),
        (['naver', 'listing', '111', '222'], None),
    ],
)
def test_split_name_is_joined_but_option_values_and_ids_are_not(argv: list[str], expected: list[str] | None) -> None:
    cli = typer.main.get_command(app)
    assert joined_name_args(argv, cli) == (expected or argv)


@pytest.mark.parametrize(
    'argv',
    [
        ['daangn', 'real-price', '1', '--trade', '전세', '--trade', '월세'],
        ['daangn', 'real-price', '1', '--trade=전세', '--trade', '월세'],
    ],
)
def test_repeated_single_value_option_is_rejected_before_request(
    argv: list[str],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Click 은 값 하나만 받는 옵션을 두 번 주면 마지막 값만 쓴다. 에이전트는 둘 다 받았다고 읽으므로 요청 전에 막는다
    def unexpected_request(*args, **kwargs) -> None:
        raise AssertionError('반복된 옵션 검증에서 HTTP 요청을 보내면 안 됩니다')

    monkeypatch.setattr(httpx.Client, 'send', unexpected_request)
    assert run(argv) == 2
    error = stderr_error(capsys)
    assert error['code'] == 'INVALID_ARGUMENT'
    assert '--trade' in error['message']


@pytest.mark.parametrize(
    ('argv', 'expected'),
    [
        # 반복을 받는 옵션(multiple)과 켜고 끄는 옵션은 세지 않는다
        (['daangn', 'search', 'listings', '역삼동', '-t', '원룸', '-t', '투룸', '--trade', '월세', '--trade', '전세'], None),
        (['daangn', 'real-price', '1', '--pretty', '--compact', '--pretty'], None),
        # `--limit=10` 꼴도 같은 옵션으로 센다
        (['daangn', 'search', 'listings', '역삼동', '--limit', '5', '--limit=10'], ('jibsa daangn search listings', '--limit')),
        # 값을 붙여 쓴 짧은 옵션(`-t아파트`)도 같은 옵션으로 센다. 반복을 받는 옵션(multiple)은 세지 않는다
        (['dabang', 'search', 'complexes', '역삼동', '-t아파트', '-t오피스텔'], ('jibsa dabang search complexes', '--type')),
        (['dabang', 'search', 'complexes', '역삼동', '--type', '아파트', '-t오피스텔'], ('jibsa dabang search complexes', '--type')),
        (['daangn', 'search', 'listings', '역삼동', '-t원룸', '-t투룸'], None),
        # 모르는 옵션을 만나면 거기서 멈추고 Click 이 알리게 둔다
        (['daangn', 'real-price', '1', '--trade', '전세', '--foo', '--trade', '월세'], None),
    ],
)
def test_repeated_option_ignores_repeatable_options_and_flags(argv: list[str], expected: tuple[str, str] | None) -> None:
    cli = typer.main.get_command(app)
    assert repeated_option(argv, cli) == expected


def test_jibsa_invalid_argument_exits_2_with_own_hint(capsys: pytest.CaptureFixture[str]) -> None:
    # 조회 중에야 알 수 있는 입력 오류(JibsaError)도 사용법 오류와 같은 exit 2 이고, 자기 힌트는 그대로 둔다
    # 단기임대 역 가까운 순은 역 이름 검색에서만 된다 (좌표 검색이라 지역을 찾는 요청 없이 서비스가 막는다)
    assert run(['zigbang', 'search', 'listings', 'stay', '--lat', '37.5', '--lng', '127.03', '--sort', 'distance']) == 2
    error = stderr_error(capsys)
    assert error['code'] == 'INVALID_ARGUMENT'
    assert '--sort recommended' in error['hint']


def test_limits_state_dir_failure_is_json_error(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 상태 디렉터리 자리에 파일이 있으면 만들 수 없다. traceback 대신 에러 JSON 이어야 한다
    blocker = tmp_path / 'not-a-dir'
    blocker.write_text('')
    monkeypatch.setenv('JIBSA_STATE_DIR', str(blocker))
    assert run(['limits']) == 1
    error = stderr_error(capsys)
    assert error['code'] == 'INTERNAL_ERROR'
    assert error['source'] == 'limits'


def test_success_exit_zero_and_json_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(['limits', '--compact']) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)['result']['sources']
    assert captured.err == ''


def test_listing_output_hides_coordinates(capsys: pytest.CaptureFixture[str]) -> None:
    from jibsa.cli.common.output import emit
    from jibsa.core.listing import Listing

    listing = Listing(source='zigbang', id='1', url='https://example.com/1', trade_type='월세', property_type='원룸', lat=37.0, lng=127.0)
    emit({'items': [listing.model_dump(mode='json', exclude_none=True)]}, pretty=False)
    payload = json.loads(capsys.readouterr().out)
    assert 'lat' not in payload['result']['items'][0]


@pytest.mark.parametrize('command', ['zigbang search listings room', 'naver search listings'])
@pytest.mark.parametrize('coordinate', [['--lat', '37.5'], ['--lng', '127.0']])
@pytest.mark.parametrize('query', [['역삼동'], []])
def test_one_coordinate_alone_is_rejected(
    command: str,
    coordinate: list[str],
    query: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 지역명과 함께 줘도 좌표 하나는 조용히 무시되므로 요청 전에 막는다.
    # 지역명이 없어도 '지역 이름을 주세요' 가 아니라 '둘 다 주세요' 로 안내한다.
    assert run([*command.split(), *query, *coordinate]) == 2
    error = stderr_error(capsys)
    assert error['code'] == 'INVALID_ARGUMENT'
    assert error['message'] == '--lat 과 --lng 는 함께 주어야 합니다'


def test_output_is_notes_and_result_even_without_notes(capsys: pytest.CaptureFixture[str]) -> None:
    from jibsa.cli.common.output import emit

    emit({'returned': 0}, pretty=False, notes=['안내'])
    assert json.loads(capsys.readouterr().out) == {'notes': ['[참고] 안내'], 'result': {'returned': 0}}
    emit({'returned': 0}, pretty=False, notes=[])
    assert json.loads(capsys.readouterr().out) == {'notes': [], 'result': {'returned': 0}}


def test_fields_keep_station_columns_and_page_fields_are_ordered(capsys: pytest.CaptureFixture[str]) -> None:
    # 통근 검색 꼴: 바깥 페이지 items 가 역이고 역마다 items 가 매물이다. --fields 는 매물만 줄이고 역 칸은 남기며,
    # 모든 페이지는 페이지 칸 여섯 → 나머지 칸 → items 순서다
    from jibsa.cli.common.output import emit

    def page(items: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
        return {'items': items, **extra, 'next': None, 'has_more': False, 'limit': None, 'returned': len(items), 'total': len(items),
                'total_approximate': False}

    station = page([{'id': '1', 'rent_manwon': 50}], station_name='역삼역')
    emit({'items': [station], 'region': '강남구', 'returned': 1, 'total': 1, 'limit': 5, 'has_more': False, 'next': None,
          'total_approximate': False},
         pretty=False, fields=['id'], head={'trade_type': '월세'})
    result = json.loads(capsys.readouterr().out)['result']
    assert list(result) == ['total', 'total_approximate', 'returned', 'limit', 'has_more', 'next', 'trade_type', 'region', 'items']
    inner = result['items'][0]
    assert list(inner) == ['total', 'total_approximate', 'returned', 'limit', 'has_more', 'next', 'station_name', 'items']
    assert inner['items'] == [{'id': '1'}]


def test_dropped_null_items_get_a_note_even_in_display_lists(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 근처 학교처럼 보여 주기만 하는 목록은 서비스가 세지 않아 소스 안내(null_items_note)가 없다. 거기서 뺀 빈 항목도 결과가
    # 알려야 한다 (예전에는 PARSE_ERROR 라 매일 감시가 알았다). 집계는 명령마다 0 에서 시작한다
    import jibsa.cli.zigbang.listing as zigbang_cli
    from jibsa.core.notes import null_items_note
    from jibsa.providers.zigbang.api.models.response.room.detail import (
        ZigbangBlsSchoolZonesV1ResponseModel,
    )
    from jibsa.providers.zigbang.service.common.models import ZigbangListingDetail

    school ={'name': '가상초등학교', 'distance': 300}
    source_notes: list[str] = []
    schools: list[dict | None] = []

    def fake_listing(*args: object, **kwargs: object) -> ZigbangListingDetail:
        ZigbangBlsSchoolZonesV1ResponseModel.model_validate({'elementary': {'schools': schools}})
        return ZigbangListingDetail(
            source='zigbang', id='1', url='https://example.com/1', trade_type='월세', property_type='원룸', notes=source_notes,
        )

    monkeypatch.setattr(zigbang_cli, 'get_any_listing', fake_listing)

    def notes_of_one_command() -> list[str]:
        assert run(['zigbang', 'listing', '1', '--pretty']) == 0
        return json.loads(capsys.readouterr().out)['notes']

    schools[:] = [None, school]
    assert notes_of_one_command() == [
        '[제외] 직방 응답의 목록에 빈 항목 1개가 와서 빼고 읽었습니다. jibsa 업데이트가 필요할 수 있습니다',
    ]
    # 같은 프로세스의 다음 명령은 앞 명령이 뺀 수를 물려받지 않는다
    schools[:] = [school]
    assert notes_of_one_command() == []
    # 소스가 이미 빈 항목 안내를 붙인 결과에는 공통 안내가 합을 알리는 문구로 그 뒤에 붙는다 (다른 목록에서 뺀 수가 묻히지 않게)
    schools[:] = [None, school]
    source_notes[:] = [null_items_note('직방 관리비 항목', 1, ('manage_cost_includes',))]
    assert notes_of_one_command() == [
        *source_notes,
        '[제외] 직방 응답 전체에서 뺀 빈 항목은 모두 1개입니다 (위 안내의 것과 겹칠 수 있습니다). jibsa 업데이트가 필요할 수 있습니다',
    ]


@pytest.mark.parametrize('value,text', [
    (440000, '44억 원'),
    (119700, '11억 9,700만 원'),
    (10000, '1억 원'),
    (1000, '1,000만 원'),
    (1234567, '123억 4,567만 원'),
])
def test_manwon_text(value: int, text: str) -> None:
    # notes 의 억 환산 예시가 틀리면 에이전트가 그 틀린 값을 그대로 옮긴다
    from jibsa.cli.common.output import manwon_text

    assert manwon_text(value) == text


def fake_upstream(monkeypatch: pytest.MonkeyPatch, response: httpx.Response) -> None:
    """모든 실제 전송(브라우저 fetch)을 `response` 로 바꾼다. 브라우저를 띄우지 않는다."""
    def handle_request(self: BrowserTransport, request: httpx.Request) -> httpx.Response:
        response.request = request
        return response

    monkeypatch.setattr(BrowserTransport, 'handle_request', handle_request)


def test_non_json_response_is_parse_error(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # 차단 페이지처럼 HTML 이 오면 traceback 이 아니라 에러 JSON 이어야 한다
    fake_upstream(monkeypatch, httpx.Response(200, text='<html>blocked</html>'))
    assert run(['naver', 'complex', '100001']) == 1
    assert stderr_error(capsys)['code'] == 'PARSE_ERROR'


def test_response_validation_error_is_not_invalid_argument(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 응답 형식이 바뀐 것은 입력 오류(exit 2)가 아니다
    fake_upstream(monkeypatch, httpx.Response(200, json={'isSuccess': True, 'result': {'name': None}}))
    assert run(['naver', 'complex', '100001']) == 1
    assert stderr_error(capsys)['code'] == 'PARSE_ERROR'


def test_unexpected_exception_is_internal_error(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise ZeroDivisionError('boom')

    monkeypatch.setattr('jibsa.cli.naver.complex.get_complex', broken)
    assert run(['naver', 'complex', '100001']) == 1
    assert stderr_error(capsys)['code'] == 'INTERNAL_ERROR'


def test_keyboard_interrupt_is_json_error_with_exit_130(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Typer 는 KeyboardInterrupt 를 아무것도 쓰지 않고 Exit(130) 으로 바꾼다. stderr 가 비면 안 된다
    def interrupted(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr('jibsa.cli.naver.complex.get_complex', interrupted)
    assert run(['naver', 'complex', '100001']) == 130
    error = stderr_error(capsys)
    assert error['code'] == 'INTERRUPTED'
    assert error['hint']


def test_naver_search_naver_rate_limit_is_naver_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 지역 조회에서 네이버가 막히면 네이버 에러로 끝낸다
    from jibsa.core.ratelimit import RateLimitedError

    def rate_limited(*args, **kwargs):
        raise RateLimitedError('naver', 900.0, 'cooldown')

    monkeypatch.setattr('jibsa.cli.naver.common.resolve_search_region', rate_limited)
    assert run(['naver', 'search', 'listings', '역삼동']) == 1
    error = stderr_error(capsys)
    assert (error['code'], error['source']) == ('RATE_LIMITED', 'naver')


def test_daangn_coordinate_search_with_rejected_map_query_is_upstream_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jibsa.cli.daangn.search.listings as daangn_listings_cli
    import jibsa.cli.daangn.search.locations as daangn_locations_cli
    from jibsa.providers.daangn.service.common.response import FeedQueryRejectedError

    def rejected(*args, **kwargs):
        raise FeedQueryRejectedError('PERSISTED_QUERY_NOT_IN_LIST')

    # 두 명령이 서로 다른 모듈의 이름을 쓴다 (search listings → search_map_area, search locations → region_by_coordinate)
    monkeypatch.setattr(daangn_listings_cli, 'search_map_area', rejected)
    monkeypatch.setattr(daangn_locations_cli, 'region_by_coordinate', rejected)
    for argv in (['daangn', 'search', 'listings', '--lat', '37.5', '--lng', '127.0'], ['daangn', 'search', 'locations', '--lat', '37.5', '--lng', '127.0']):
        assert run(argv) == 1
        error = stderr_error(capsys)
        assert (error['code'], error['source']) == ('UPSTREAM_ERROR', 'daangn')
        assert '동 이름으로' in error['hint']


def test_sources_do_not_import_each_other() -> None:
    # 소스끼리 부르지 않는다 (AGENTS.md). 예전에는 당근 위치 찾기가 직방·네이버를 불러, 당근 웹과 다른 결과를 내고 직방 요청
    # 제한이 당근 명령을 막았다 (#215). 소스 목록을 모두 아는 곳은 cli/app.py·cli/usage.py 뿐이다
    root = Path(__file__).resolve().parents[1] / 'src' / 'jibsa'
    sources = ('zigbang', 'naver', 'daangn', 'dabang', 'peterpanz')
    found: list[str] = []
    for source in sources:
        others = {other for other in sources if other != source}
        # 소스 CLI 는 폴더(cli/<소스>/, 명령마다 파일)다
        cli_paths = [*(root / 'cli' / source).rglob('*.py')]
        assert cli_paths
        for path in [*(root / 'providers' / source).rglob('*.py'), *cli_paths]:
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    # `from jibsa.cli import zigbang` 처럼 패키지에서 소스 모듈을 가져오는 꼴도 본다
                    modules = [node.module, *(f'{node.module}.{alias.name}' for alias in node.names)]
                else:
                    continue
                for module in modules:
                    parts = module.split('.')
                    if parts[:1] == ['jibsa'] and len(parts) > 2 and parts[1] in ('providers', 'cli') and parts[2] in others:
                        found.append(f'{path.relative_to(root)}: {module}')
    assert found == []


def test_endpoint_names_follow_action_id() -> None:
    # 엔드포인트의 변수·메서드·모델 이름은 주소로 만든 action id 다 (docs/development/provider-conventions.md "Action id 명명").
    # 피터팬을 더할 때 `/v5/apt/search` 를 apt_search 로 지어 버전이 빠졌는데 작성·리뷰에서 모두 놓쳤다 (2026-12-24)
    prefixes = {
        'zigbang': ('/house/property', '/apt'), 'naver': ('/front-api',), 'daangn': (), 'dabang': ('/api',), 'peterpanz': (),
    }
    # 규칙대로 지으면 다른 엔드포인트와 겹치거나 헷갈려 일부러 다르게 지은 이름 → 규칙대로의 이름 (각 client docstring)
    distinguished = {
        ('zigbang', 'items_officetels_building_v1'): 'items_officetels_v1',
        ('zigbang', 'store_article_store_v2'): 'store_article_stores_v2',
        ('daangn', 'map_dong_reviews'): 'map_reviews',
    }
    # 자기 메서드가 없는 주소: 모든 쿼리가 함께 쓰는 GraphQL 주소, `run_request_map_reviews` 가 동일 때 쓰는 두 번째 주소
    no_method = {('daangn', 'graphql'), ('daangn', 'map_dong_reviews')}
    # 규칙보다 먼저 지은 모델 이름. 새로 더하지 않는다
    old_models = {'DabangNurseryEducationV3ResponseModel', 'DabangKinderEducationV3ResponseModel'}

    def action_id(path: str, source_prefixes: tuple[str, ...]) -> str:
        for prefix in source_prefixes:
            if path.startswith(f'{prefix}/'):
                path = path.removeprefix(prefix)
                break
        segments = [segment for segment in path.split('/') if segment and '{' not in segment]
        versions = [segment for segment in segments if re.fullmatch(r'v?\d+', segment)]
        words = [re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', segment).replace('-', '_').lower() for segment in segments if segment not in versions]
        return '_'.join([*words, *(f"v{version.removeprefix('v')}" for version in versions[-1:])])

    wrong: list[str] = []
    for source, source_prefixes in prefixes.items():
        name = source.capitalize()
        client = getattr(importlib.import_module(f'jibsa.providers.{source}.api.client'), f'{name}Client')
        # GraphQL 쿼리는 주소가 하나라 이름을 주소와 대 볼 수 없어 메서드·모델 이름만 본다
        endpoints = {key.removesuffix('_endpoint'): value for key, value in vars(client).items() if key.endswith('_endpoint')}
        methods = {key.removeprefix('run_request_') for key in vars(client) if key.startswith('run_request_')}
        assert methods, source
        for action, path in endpoints.items():
            expected = action_id(path, source_prefixes)
            if distinguished.get((source, action), action) != expected:
                wrong.append(f'{source} {path}: {action} → {expected}')
            if action not in methods and (source, action) not in no_method:
                wrong.append(f'{source} run_request_{action} 없음')
        for action in methods:
            if not hasattr(client, f'arun_request_{action}'):
                wrong.append(f'{source} arun_request_{action} 없음')
            model = name + ''.join(word.capitalize() for word in action.split('_'))
            allowed = {f'{model}{suffix}' for suffix in ('RequestParameterModel', 'RequestPayloadModel', 'ResponseModel')} | old_models
            for hint in get_type_hints(getattr(client, f'run_request_{action}')).values():
                if hint.__name__.endswith('Model') and hint.__name__ not in allowed:
                    wrong.append(f'{source} run_request_{action}: {hint.__name__} → {model}…')
    assert wrong == []


def test_workflow_concurrency_limits_match() -> None:
    # 서브에이전트 워크플로(.claude/workflows/)는 다른 파일을 불러올 수 없어 같은 소스 동시 실행 상한을 파일마다 둔다
    # (docs/development/agents.md "동시에 띄울 때"). 한 파일만 고치면 그 워크플로만 같은 소스를 더 많이 동시에 부른다.
    # 소스별 예외(예전의 네이버 하나씩)는 2026-11-16 에 없앴다. 다시 두려면 두 파일과 그 절, 이 테스트를 함께 고친다
    root = Path(__file__).resolve().parents[1] / '.claude' / 'workflows'
    limits: dict[str, str] = {}
    for name in ('web-parity-panel', 'implement-bundles'):
        text = (root / f'{name}.js').read_text(encoding='utf-8')
        same = re.search(r'^const SAME_SOURCE_MAX = (\d+)', text, re.MULTILINE)
        assert same, name
        assert 'SAME_SOURCE_MAX_BY' not in text, name
        limits[name] = same.group(1)
    assert len(set(limits.values())) == 1, limits


def test_workflow_args_parsing_blocks_match() -> None:
    # 워크플로는 다른 파일을 불러올 수 없어 args 풀기 블록(빈 글자 처리 ~ 'bad-args' 응답)도 두 파일에 복사해 둔다.
    # 한 파일만 고치면 워크플로마다 잘못된 args 에 다르게 답한다
    root = Path(__file__).resolve().parents[1] / '.claude' / 'workflows'
    blocks: dict[str, str] = {}
    for name in ('web-parity-panel', 'implement-bundles'):
        lines = (root / f'{name}.js').read_text(encoding='utf-8').splitlines()
        start = next(i for i, line in enumerate(lines) if line.startswith("if (typeof a === 'string' && !a.trim())"))
        reason = next(i for i, line in enumerate(lines) if i > start and "reason: 'bad-args'" in line)
        end = next(i for i, line in enumerate(lines) if i > reason and line == '  }')
        blocks[name] = '\n'.join(line for line in lines[start:end + 1] if not line.lstrip().startswith('//'))
    assert len(set(blocks.values())) == 1, blocks


# --- 매일 API 감시 ---

def _load_api_monitor(monkeypatch: pytest.MonkeyPatch) -> Any:
    path = Path(__file__).resolve().parents[1] / 'scripts' / 'monitor' / 'api_check.py'
    spec = importlib.util.spec_from_file_location('api_check', path)
    assert spec is not None and spec.loader is not None
    monitor = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, 'api_check', monitor)  # dataclass 가 자기 모듈을 찾는다
    spec.loader.exec_module(monitor)
    return monitor


def test_api_monitor_calls_gone_listing_broken_when_next_one_is_gone_too(monkeypatch: pytest.MonkeyPatch) -> None:
    # 검색 직후 내려간 매물(LISTING_UNAVAILABLE)은 확인 못 함이지만, 상세 조회가 바뀌어 살아 있는 매물이 모두 내려간 매물로
    # 나오면 날마다 확인 못 함으로만 남는다 (2026-11-14 직방 아파트 상세). 같은 목록의 다음 매물도 내려간 매물이면 고장이다.
    # 그렇게 두 번 확인한 값은 뒤 명령이 다시 부르지 않고 확인 못 함으로 건너뛴다 (요청을 늘리지 않는다, 2026-11-15 리뷰)
    monitor = _load_api_monitor(monkeypatch)
    listing = ('fake', 'listing')
    monkeypatch.setitem(monitor.GROUPS, 'fake', (
        monitor.Step('목록', ('fake', 'search'), (), 'listings', (monitor.Capture('room', 'listings', 'id'),)),
        monitor.Step('상세', listing, ('{room}',), 'id'),
        monitor.Step('상세 한 번 더', listing, ('{room}',), 'id'),
    ))
    gone = monitor.StepResult(monitor.UNKNOWN, 'LISTING_UNAVAILABLE: 현재 거래할 수 없는 매물입니다', code='LISTING_UNAVAILABLE')
    alive: set[str] = set()
    called: list[str] = []

    def run_step(step: Any, values: dict[str, str]) -> Any:
        if step.command != listing:
            return monitor.StepResult(monitor.OK, '3건', {'listings': [{'id': 1}, {'id': 2}, {'id': 3}]})
        called.append(values['room'])
        return monitor.StepResult(monitor.OK, 'id 있음', {'id': values['room']}) if values['room'] in alive else gone

    monkeypatch.setattr(monitor, '_run_step', run_step)
    assert [step['status'] for step in monitor.run_group('fake')['steps']] == [monitor.OK, monitor.BROKEN, monitor.UNKNOWN]
    assert called == ['1', '2']

    # 다음 매물이 살아 있으면 정상이고, 뒤 명령도 그 매물로 부른다
    alive.add('2')
    called.clear()
    assert [step['status'] for step in monitor.run_group('fake')['steps']] == [monitor.OK, monitor.OK, monitor.OK]
    assert called == ['1', '2', '2']


def test_every_source_command_is_in_api_monitor(monkeypatch: pytest.MonkeyPatch) -> None:
    # 비공식 API 는 언제 바뀔지 몰라 매일 새벽 소스 명령을 모두 실제로 불러 본다 (scripts/monitor/api_check.py).
    # 새 명령을 만들고 감시 목록에 넣지 않으면 그 명령은 깨져도 모른다
    monitor = _load_api_monitor(monkeypatch)

    leaves: set[tuple[str, ...]] = set()
    groups: set[tuple[str, ...]] = set()

    def walk(command: object, path: tuple[str, ...]) -> None:
        commands = getattr(command, 'commands', None)
        if not commands:
            leaves.add(path)
            return
        groups.add(path)
        for name, sub in commands.items():
            walk(sub, (*path, name))

    walk(typer.main.get_command(app), ())
    source_commands = {leaf for leaf in leaves if leaf[0] in ('zigbang', 'naver', 'daangn', 'dabang', 'peterpanz')}
    monitored = {step.command for steps in monitor.GROUPS.values() for step in steps}
    assert source_commands - monitored == set()
    # 그룹 옵션으로 부르는 경로(search listings --complex)도 있어 그룹까지는 받는다. 그 밖은 없는 명령(오타)이다
    assert monitored - source_commands - groups == set()
