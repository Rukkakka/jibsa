import hashlib
import inspect
import json
import logging
import re
import shlex
import sys
import unicodedata
from collections.abc import Sequence
from functools import cache
from importlib.metadata import (
    PackageNotFoundError,
    distribution,
)
from importlib.resources import files
from pathlib import Path

import typer
from typer._click import (  # Typer 0.26 부터 Click 을 내부에 포함한다. 비공개 경로라 Typer 업그레이드 시 확인 필요.
    Command,
    Context,
    HelpFormatter,
)
from typer._click.exceptions import (
    BadParameter,
    ClickException,
    NoArgsIsHelpError,
    NoSuchOption,
    UsageError,
)
from typer.core import (
    TyperCommand,
    TyperGroup,
    TyperOption,
)

from jibsa.cli import (
    daangn,
    dabang,
    naver,
    zigbang,
)
from jibsa.cli.options import PrettyOption
from jibsa.cli.output import (
    ChangedUsage,
    UsageHints,
    check_choice,
    emit,
    emit_error,
    forget_spaced_value,
    handle_errors,
    remember_spaced_value,
    split_csv,
)
from jibsa.core.browser import install_chromium
from jibsa.core.errors import JibsaError
from jibsa.core.korean import LINE_NAME_PATTERN
from jibsa.core.state import state_dir
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.zigbang.api.client import ZigbangClient

from typing import Annotated


# SIGINT 로 끝난 프로세스의 관례적인 exit code (128 + 2). Typer 도 KeyboardInterrupt 를 이 값으로 바꾼다.
INTERRUPTED_EXIT_CODE: int = 130
INTERRUPTED_HINT: str = '호출한 쪽이 실행을 끊었습니다. 결과가 필요하면 같은 명령을 다시 실행하세요'
# 인자 하나 안에 공백 뒤(또는 맨 앞)의 옵션 모양('--limit', '-t')이 든 것. 주소의 '719-28' 같은 값은 걸리지 않는다
JOINED_OPTION_PATTERN: re.Pattern[str] = re.compile(r'(?:^|\s)--?[A-Za-z][\w-]*')
JOINED_OPTIONS_HINT: str = (
    '셸 변수에 옵션 여러 개를 담아 넘기면 인자 하나가 됩니다 (zsh 는 따옴표 없는 $VAR 도 나누지 않는다). '
    '옵션을 명령에 바로 쓰거나, zsh 는 ${=VAR}, bash 는 따옴표 없는 $VAR 로 넘기세요'
)
# 설치본에는 pyproject.toml 의 force-include 로 패키지 안에, 편집 가능 설치에는 저장소 docs/ 에만 있다
GUIDE_FILE: str = 'llm.md'
# `jibsa guide <주제>` 로 읽는 사용 문서
GUIDE_TOPICS: dict[str, str] = {
    'common': 'common.md',
    'zigbang': 'zigbang.md',
    'naver': 'naver.md',
    'daangn': 'daangn.md',
    'dabang': 'dabang.md',
}
HEADING_PATTERN: re.Pattern[str] = re.compile(r'^(#{2,4})\s+(.*)$')
BACKTICK_PATTERN: re.Pattern[str] = re.compile(r'`([^`]+)`')
# 안내 표가 없는 명령에 없는 옵션을 줬을 때 이 명령의 옵션을 알리는 소스 (`foreign_usage_hint`)
SOURCE_COMMANDS: frozenset[str] = frozenset({'zigbang', 'naver', 'daangn', 'dabang'})
# 따옴표 없이 띄어 쓴 이름(`송파구 신천동`)을 하나로 잇는 위치 인자 (`joined_name_args`). 지역·장소·학교·단지 이름만 두고
# ID 인자는 두지 않는다 (ID 두 개를 이어 찾지 않고 'unexpected extra argument' 로 알린다)
NAME_ARGUMENTS: frozenset[str] = frozenset({
    'query', 'dong', 'region', 'keyword', 'workplace', 'name', 'station', 'scope', 'complex_',
})
# 따옴표 없이 띄어 쓴 값('--address 테헤란로 152')의 뒤 낱말을 그 값에 잇는 옵션 (명령 함수의 인자 이름). 지역 이름 위치 인자와
# 함께 줄 수 없는 옵션만 둔다 (당근 search listings·search commute). 뒤 낱말을 위치 인자로 보면 둘을 함께 준 것이 되어 막혔다
# (2026-11-12 리뷰·실측: '--address 테헤란로 152' 가 주소 '테헤란로' 와 지역 '152' 로 나뉘어 '함께 줄 수 없습니다')
NAME_OPTIONS: frozenset[str] = frozenset({'station', 'university', 'address'})
# 이름 옵션 가운데 뒤 낱말을 이을 앞 낱말의 모양을 아는 것. 역 이름 값은 노선 이름 뒤에 역 이름 하나가 와서('서울5호선 양평역',
# '경의중앙선·서울5호선 양평', 당근 `find_station`), 지금까지 이은 마지막 낱말이 노선 이름일 때만 다음 낱말을 잇는다. 이으면
# '--station 강남역 역삼동' 이 역 '강남역 역삼동' 을 한 번 찾은 뒤 없는 역이라고 했다 (2026-11-12 리뷰). 예전에는 '역' 으로 끝나는지만
# 봐 '역' 없이 쓴 '--station 강남 역삼동' 은 그대로 이었다 (2026-11-13 리뷰). 잇지 않으면 지역 이름과 함께 준 것이라 요청 전에
# '함께 줄 수 없습니다' 로 막힌다
NAME_OPTION_PREFIX_WORDS: dict[str, re.Pattern[str]] = {'station': LINE_NAME_PATTERN}
# Click 이 명령마다 붙이는 도움말 옵션 (명령의 params 에는 없다)
HELP_OPTIONS: frozenset[str] = frozenset({'--help'})
# 하위 명령 자리에 온 지역 이름을 알아본다 (`subcommand_hint`)
HANGUL_PATTERN: re.Pattern[str] = re.compile(r'[가-힣]')
GUIDE_URL: str = 'https://github.com/Rukkakka/jibsa/blob/main/docs/llm.md'
# `git log --oneline` 과 같은 짧은 커밋 해시 길이
SHORT_COMMIT_LENGTH: int = 7
# 터미널이 아닐 때 도움말 폭. 옵션 설명이 줄바꿈 없이 한 줄에 들어가게 넉넉히 잡는다
PLAIN_HELP_WIDTH: int = 1000
# 다른 소스 표현을 옮겨 쓴 사용법 오류에 힌트를 주는 명령 (UsageHints)
USAGE_HINTS: dict[str, UsageHints] = {
    **zigbang.USAGE_HINTS, **naver.USAGE_HINTS, **daangn.USAGE_HINTS, **dabang.USAGE_HINTS,
}
# 예전 문서대로 부른 명령에 바뀐 사용법을 알린다 (`changed_usage_hint`)
CHANGED_USAGE: dict[str, ChangedUsage] = {**zigbang.CHANGED_USAGE, **daangn.CHANGED_USAGE}
# Click 은 없는 하위 명령 이름을 repr 로 감싸(작은따옴표가 든 이름은 큰따옴표) 마침표를 붙이고, 비슷한 이름이 있으면
# 'Did you mean' 을 잇는다
NO_SUCH_COMMAND_PATTERN: re.Pattern[str] = re.compile(r"No such command (['\"])(.*?)\1\.")

app = typer.Typer(
    name='jibsa',
    help=(
        '부동산 매물 조회 CLI (직방·네이버·당근·다방). 결과는 JSON 으로 stdout 에, 에러는 '
        '{"error": {...}} JSON 으로 stderr 에 쓴다. 금액은 모두 만원 단위. '
        'LLM 에이전트는 처음 쓰기 전에 `jibsa guide` 를 읽는다.'
    ),
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)


class PlainHelpFormatter(HelpFormatter):
    """터미널이 아닐 때 쓰는 Click 도움말 형식. 폭을 넓게 잡고 설명은 docstring 의 줄바꿈대로 쓴다.

    Click 기본 형식은 설명 문단의 줄을 이어 붙여 예시 명령 여러 개가 한 줄로 붙는다. Rich 도움말(터미널)처럼
    줄바꿈을 그대로 둔다.
    """

    def __init__(self, indent_increment: int = 2, width: int | None = None, max_width: int | None = None) -> None:
        super().__init__(indent_increment, width=PLAIN_HELP_WIDTH, max_width=PLAIN_HELP_WIDTH)

    def write_text(self, text: str) -> None:
        indent = ' ' * self.current_indent
        for line in text.splitlines():
            self.write(f'{indent}{line}\n' if line.strip() else '\n')


class PlainHelpContext(Context):
    formatter_class = PlainHelpFormatter


app.add_typer(zigbang.app, name='zigbang')


app.add_typer(naver.app, name='naver')


app.add_typer(daangn.app, name='daangn')


app.add_typer(dabang.app, name='dabang')


def show_version(value: bool) -> None:
    """`--version` 이 주어지면 버전 한 줄을 stdout 에 쓰고 명령을 실행하지 않고 끝낸다."""
    if not value:
        return
    # 설치 정보가 없거나 설치 출처 파일이 깨져도 버전 줄을 쓴다 (`_install`). 그 밖에 메타데이터를 읽다 난 오류는 에러 JSON 으로 낸다
    with handle_errors('version'):
        typer.echo(version_text())
    raise typer.Exit()


@app.callback()
def configure_logging(
    verbose: Annotated[bool, typer.Option('--verbose', '-v', help='재시도 등 진행 로그를 stderr 에 출력')] = False,
    version: Annotated[
        bool,
        typer.Option('--version', callback=show_version, is_eager=True, help='설치된 jibsa 버전을 출력하고 끝낸다'),
    ] = False,
) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.ERROR,
        format='%(levelname)s %(name)s: %(message)s',
    )


@app.command('limits')
def limits_command(
    reset: Annotated[
        list[str] | None,
        typer.Option('--reset', help='쿨다운·서버 오류 대기·요청 기록을 지울 소스 (zigbang, naver, daangn, dabang). 반복하거나 쉼표로 구분')
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """소스별 요청 제한 상태 (쿨다운·서버 오류 대기 남은 시간, 최근 1분 요청 수, 정책).

    상태는 모든 jibsa 프로세스가 공유한다 (JIBSA_STATE_DIR, 기본 ~/.cache/jibsa).
    """
    clients = {
        'zigbang': ZigbangClient,
        'naver': NaverClient,
        'daangn': DaangnClient,
        'dabang': DabangClient,
    }
    sources = split_csv(reset, tuple(clients), '--reset')
    # 상태 파일을 읽고 쓰므로 권한·디스크 오류도 에러 JSON 으로 낸다
    with handle_errors('limits'):
        for source in sources:
            clients[source]().rate_limiter.reset()
        emit(
            {
                'state_dir': str(state_dir()),
                'sources': [client().rate_limiter.status() for client in clients.values()],
            },
            pretty,
        )


@app.command('install-browser')
def install_browser_command(
    pretty: PrettyOption = None,
) -> None:
    """jibsa 가 사이트에 요청할 때 쓰는 Chromium 을 내려받고 실제로 한 번 띄워 본다.

    jibsa 는 모든 요청을 사이트 첫 화면을 연 Chromium 으로 보낸다. 처음 한 번, 그리고 jibsa 를 업데이트한 뒤
    실행한다 (이미 있으면 내려받지 않는다). 한 줄 설치 스크립트가 대신 실행한다. 결과(Chromium 버전·실행 파일 경로)는
    JSON 으로 stdout 에 쓴다. 내려받기 진행은 터미널에서 실행했거나 `jibsa --verbose install-browser` 로 실행했을
    때만 stderr 에 보인다 (--verbose 는 install-browser 앞에 붙는 전역 옵션이다).
    """
    with handle_errors('install-browser'):
        emit(install_chromium(), pretty)


@app.command('guide')
def guide_command(
    topic: Annotated[
        str | None,
        typer.Argument(help=f"사용 문서: {', '.join(GUIDE_TOPICS)}. 없으면 LLM 가이드")
    ] = None,
    # 따옴표 없이 준 여러 단어(`jibsa guide daangn search listings`)도 한 절 이름으로 잇는다. 하나만 받으면 Typer 가
    # 'unexpected extra argument' 로 막았다 (2026-10-23 실측)
    section: Annotated[
        list[str] | None,
        typer.Argument(help="절 제목에 든 글자 (예: 'search listings', 'listing', '출력 읽기'). 주면 그 절만 쓴다")
    ] = None,
    whole: Annotated[
        bool,
        typer.Option('--all', help='소스 문서를 절 목록 대신 통째로 쓴다'),
    ] = False,
) -> None:
    """LLM 에이전트용 사용 가이드를 출력한다 (명령 고르기, 출력 읽기, 에러 대응).

    소스 이름만 주면 그 소스 사용 문서(옵션 표·반환값·주의사항)의 절 목록을, 절 이름까지 주면 그 절만 쓴다.
    소스 문서는 가이드의 3~5배라 통째로 쓰면 셸 출력이 잘려 필요한 절만 읽는다 (통째로는 --all). 설치한 버전과
    내용이 맞다. `--help` 처럼 JSON 이 아닌 마크다운 텍스트를 stdout 에 쓴다. 네트워크 요청은 보내지 않는다.

    예: jibsa guide
        jibsa guide daangn
        jibsa guide daangn 'search listings'
        jibsa guide zigbang listing
    """
    if topic is not None:
        topic = check_choice(topic, GUIDE_TOPICS, 'TOPIC')
    # 파일이 없는 깨진 설치와 없는 절도 에러 JSON 으로 낸다
    with handle_errors('guide'):
        if topic is None:
            typer.echo(read_guide(), nl=False)
            return
        text = read_guide(GUIDE_TOPICS[topic])
        query = ' '.join(section or []).strip()
        if query:
            text = guide_section(text, query, topic)
        elif not whole:
            text = guide_contents(text, topic)
        typer.echo(text, nl=False)


def read_guide(name: str = GUIDE_FILE) -> str:
    """패키지에 들어 있는 문서를, 없으면(편집 가능 설치) 저장소의 `docs/<name>` 을 읽는다.

    Raises:
        JibsaError: 둘 다 없을 때 (`INTERNAL_ERROR`, 설치가 깨짐).
    """
    packaged = files('jibsa').joinpath(name)
    if packaged.is_file():
        return packaged.read_text(encoding='utf-8')
    # src/jibsa/cli/app.py → 저장소 루트
    in_repo = Path(__file__).resolve().parents[3] / 'docs' / name
    if in_repo.is_file():
        return in_repo.read_text(encoding='utf-8')
    # 문서 파일이 없는 것은 다시 설치하면 풀린다. 일반 내부 오류 hint(에러를 사용자에게 보여 주라는 안내)는 여기에 맞지 않는다
    raise JibsaError(
        code='INTERNAL_ERROR',
        message=f'설치된 jibsa 에 문서 파일({name})이 없습니다',
        hint=f'README 의 설치 방법대로 jibsa 를 다시 설치하세요. 같은 내용은 {GUIDE_URL} 에서도 볼 수 있습니다',
    )


def guide_contents(text: str, topic: str) -> str:
    """소스 문서의 제목과 절 목록(`##`·`###`). 절 하나는 `guide_section` 으로 읽는다.

    소스 문서를 통째로 쓰면 3만~4만 자라 셸 출력을 잘라 보여 주는 에이전트는 앞부분만 본다 (2026-10-20 실측: 직방
    3.2만·네이버 2.7만·당근 3.9만 자).
    """
    lines = text.splitlines()
    title = next((line for line in lines if line.startswith('# ')), f'# {topic}')
    entries: list[str] = []
    for line in lines:
        match = HEADING_PATTERN.match(line)
        if match and len(match.group(1)) <= 3:
            entries.append(f"{'  ' * (len(match.group(1)) - 2)}- {match.group(2).strip()}")
    commands = [code for line in lines if (match := HEADING_PATTERN.match(line)) for code in BACKTICK_PATTERN.findall(match.group(2))]
    example = f"jibsa guide {topic} '{commands[0]}'" if commands else f"jibsa guide {topic} '<절 제목 일부>'"
    return (
        f'{title}\n\n'
        f"문서 전체는 {len(text):,}자라 절 목록만 쓴다. 필요한 절만 `jibsa guide {topic} '<절 제목 일부>'` 로 읽는다 "
        f'(예: `{example}`). 통째로는 `jibsa guide {topic} --all`.\n\n'
        + '\n'.join(entries) + '\n'
    )


def guide_section(text: str, query: str, topic: str) -> str:
    """문서에서 제목에 `query` 가 든 절(그 아래 하위 절 포함)만 이어 붙인다. 대소문자·백틱은 가리지 않는다.

    제목의 백틱 안 명령 이름과 똑같은 절이 있으면 그 절만 고른다 (`listing` 이 `search listings room` 까지 고르지 않게).

    Raises:
        JibsaError: 맞는 절이 없을 때 (`NOT_FOUND`, 힌트에 큰 절 제목).
    """
    def plain(value: str) -> str:
        return value.replace('`', '').casefold().strip()

    lines = text.splitlines(keepends=True)
    headings = [
        (index, len(match.group(1)), match.group(2).strip())
        for index, line in enumerate(lines)
        if (match := HEADING_PATTERN.match(line.rstrip('\n')))
    ]
    exact = {index for index, _, title in headings if plain(query) in (plain(code) for code in BACKTICK_PATTERN.findall(title))}
    picked: list[str] = []
    covered_until = -1
    for position, (index, level, title) in enumerate(headings):
        matched = index in exact if exact else plain(query) in plain(title)
        if index < covered_until or not matched:
            continue
        end = next((later for later, later_level, _ in headings[position + 1:] if later_level <= level), len(lines))
        picked.append(''.join(lines[index:end]).rstrip('\n') + '\n')
        covered_until = end
    if not picked:
        titles = [title.replace('`', '') for _, level, title in headings if level == 2]
        raise JibsaError(
            code='NOT_FOUND',
            message=f"{topic} 문서에서 찾지 못한 절 제목: '{query}'",
            hint=f"절 제목: {' / '.join(titles)}",
        )
    return '\n'.join(picked)


def version_text() -> str:
    """`jibsa --version` 이 쓰는 한 줄 (`jibsa 0.2.0 (커밋 a1b2c3d)`). 이어 받기 표(`paging`)도 이 줄로 만든 버전을 담는다 (`build_text`).

    버전은 pyproject.toml 에만 적고 설치 메타데이터에서 읽는다. `main` 을 git 주소로 설치하면 릴리스 사이의 커밋도
    버전이 같으므로, pip·uv 가 남긴 `direct_url.json`(PEP 610)의 커밋을 붙인다. PyPI 설치는 버전만 쓴다. 편집 가능
    설치는 저장소 코드를 그대로 따라가 버전만으로는 어느 코드인지 알 수 없어 `(개발 설치)` 를 붙인다. 설치하지 않은
    소스 폴더를 바로 돌리면(`PYTHONPATH=src python -m jibsa`) 메타데이터가 없어 `(설치 정보 없음)`, `direct_url.json` 을
    읽지 못하면 `(설치 출처 모름)` 이다. 이어 받기 표가 한 명령에서 만들고 읽으며 두 번 부르므로 한 번만 읽는다 (`_install`).
    """
    return _install()[0]


@cache
def _install() -> tuple[str, bool]:
    """(`version_text` 한 줄, 그 줄이 코드를 가르지 못하는지). 개발 설치·로컬 폴더·파일 설치·설치 정보 없음·설치 출처 모름은 코드가 바뀌어도 줄이 같다."""
    try:
        dist = distribution('jibsa')
    except PackageNotFoundError:
        # 예전에는 그대로 올라가, 매물을 다 받은 뒤 next 를 만들다 INTERNAL_ERROR 로 끝났다 (2026-11-12 리뷰)
        return 'jibsa (설치 정보 없음)', True
    text = f'jibsa {dist.version}'
    try:
        raw = dist.read_text('direct_url.json')
        origin = {} if raw is None else json.loads(raw)
        commit = origin.get('vcs_info', {}).get('commit_id')
        editable = origin.get('dir_info', {}).get('editable')
    except (ValueError, AttributeError):
        # 쓰다 끊기거나(0바이트 포함) 꼴이 다른 설치 출처 파일(PEP 610). 설치 정보 없음처럼 버전 줄을 주고 코드 지문으로 가른다. 예전에는
        # 그대로 올라가 매물을 다 받은 뒤 next 를 만들다 PARSE_ERROR 로 끝났고, --next 는 traceback 을 냈다 (2026-11-12 리뷰)
        return f'{text} (설치 출처 모름)', True
    if commit:
        return f'{text} (커밋 {commit[:SHORT_COMMIT_LENGTH]})', False
    if editable:
        return f'{text} (개발 설치)', True
    # direct_url.json 이 있는 설치는 인덱스(PyPI)에서 받은 것이 아니라(PEP 610: 인덱스 설치는 이 파일이 없다) 로컬 폴더·wheel·압축
    # 파일처럼 같은 버전 번호로 코드만 바꿔 다시 설치할 수 있다. 커밋이 없으면 코드 지문으로 가른다
    return text, bool(origin)


@cache
def build_text() -> str:
    """이어 받기 표(`paging`)가 만든 jibsa 를 가르는 값. 버전 한 줄(`version_text`)이 코드를 가르지 못하면 코드 지문을 붙인다.

    개발 설치·로컬 폴더·파일 설치·설치 정보 없음·설치 출처 모름은 코드를 고쳐도 버전 줄이 같아, 고치기 전에 만든 표가 버전 확인을 지나 바뀐 꼴의 위치를 읽다
    엉뚱한 조건 오류나 KeyError 로 끝날 수 있었다 (2026-11-12 리뷰). 지문은 패키지 `.py` 파일 경로와 내용의 해시다. `jibsa --version`
    에는 붙이지 않는다.
    """
    text, tracks_source = _install()
    if not tracks_source:
        return text
    package = Path(__file__).resolve().parent.parent
    digest = hashlib.sha256()
    for path in sorted(package.rglob('*.py')):
        digest.update(path.relative_to(package).as_posix().encode())
        digest.update(path.read_bytes())
    return f'{text} 코드 {digest.hexdigest()[:SHORT_COMMIT_LENGTH]}'


def use_plain_help(command: Command) -> None:
    """도움말을 Rich 표 대신 Click 줄글로 쓰게 명령 트리 전체를 바꾼다. stdout 이 터미널이 아닐 때 쓴다.

    Rich 는 터미널이 아니면 폭을 80칸으로 잡아 옵션 설명을 '…' 로 자르고, 테두리·줄 맞춤 공백이 출력의 대부분이다
    (2026-10-15 실측: `zigbang search listings room --help` 9.7KB 중 공백 74%, 잘린 곳 8). 셸로 부르는 LLM 은 늘
    이 경우다. 명령 목록의 설명은 Click 기본이 첫 문장에서 자르므로 Rich 처럼 첫 문단 전체를 쓴다.
    """
    if isinstance(command, TyperCommand | TyperGroup):
        command.rich_markup_mode = None
    command.context_class = PlainHelpContext
    if command.short_help is None and command.help:
        first_paragraph = inspect.cleandoc(command.help).partition('\f')[0].split('\n\n')[0]
        command.short_help = ' '.join(first_paragraph.split())
    if isinstance(command, TyperGroup):
        for subcommand in command.commands.values():
            use_plain_help(subcommand)


def run(argv: Sequence[str] | None = None) -> int:
    """CLI 를 실행하고 exit code 를 돌려준다.

    Typer 를 standalone 모드 없이 돌려 사용법 오류도 `{"error": {...}}` JSON 으로
    stderr 에 쓴다 (exit 2). 그래서 stdout 은 결과 JSON, stderr 는 에러 JSON 이라는
    규칙에 예외가 없다. 인자 없이 실행하면 `--help` 처럼 도움말을 stdout 에 쓴다.
    stdout 이 터미널이 아니면 도움말을 Rich 표 대신 줄글로 쓴다 (`use_plain_help`).
    Ctrl+C 로 끊기면 INTERRUPTED 에러 JSON 을 쓰고 130 으로 끝난다.
    """
    # macOS 에서 복사한 한글은 자모가 나뉜 NFD 로 올 수 있다. 직방·당근 검색은 NFD 를 다른 글자로 봐 0건을 준다
    # (2026-10-11 실측: NFD '역삼동' 이 직방·당근 REGION_NOT_FOUND, 네이버만 정상). 화면에는 같아 보여 원인을 알 수 없다
    args = [unicodedata.normalize('NFC', arg) for arg in (sys.argv[1:] if argv is None else argv)]
    cli = typer.main.get_command(app)
    if not sys.stdout.isatty():
        use_plain_help(cli)
    if (joined := joined_options_arg(args)) is not None:
        emit_error(
            'INVALID_ARGUMENT',
            f"옵션이 든 인자가 하나로 넘어왔습니다: '{joined}'",
            JOINED_OPTIONS_HINT,
            command=_command_path_of(cli, args),
        )
        return 2
    args = joined_name_args(args, cli)
    if (repeated := repeated_option(args, cli)) is not None:
        forget_spaced_value()
        command, option = repeated
        emit_error(
            'INVALID_ARGUMENT',
            f'한 번만 받는 옵션이 두 번 왔습니다: {option}',
            f"값 하나만 주세요. 여러 값을 받는 옵션은 '{command} --help' 에 '반복' 이나 '쉼표' 로 적혀 있습니다",
            command=command,
        )
        return 2
    try:
        result = cli.main(args=args, prog_name='jibsa', standalone_mode=False)
    except NoArgsIsHelpError as exc:
        typer.echo(exc.format_message())
        return 0
    except UsageError as exc:
        command = exc.ctx.command_path if exc.ctx is not None else _command_path_of(cli, args)
        emit_error(
            'INVALID_ARGUMENT',
            exc.format_message(),
            getattr(exc, 'hint', None)
            or misplaced_option_hint(exc, command, args, cli)
            or changed_usage_hint(exc, command)
            or foreign_usage_hint(exc, command, args, cli)
            or extra_argument_hint(exc, command, cli)
            or subcommand_hint(exc)
            or f"'{command} --help' 로 사용법을 확인하세요",
            command=command,
        )
        return exc.exit_code
    except ClickException as exc:
        emit_error('CLI_ERROR', exc.format_message())
        return exc.exit_code
    except typer.Abort:
        # 프롬프트 입력 중 EOF. jibsa 에는 프롬프트가 없지만 중단은 모두 같은 코드로 알린다
        emit_error('INTERRUPTED', '중단되었습니다', INTERRUPTED_HINT)
        return 1
    finally:
        forget_spaced_value()
    if result == INTERRUPTED_EXIT_CODE:
        # Typer 는 KeyboardInterrupt 를 아무것도 쓰지 않고 Exit(130) 으로 바꿔 돌려준다.
        # handle_errors 도 BaseException 인 KeyboardInterrupt 는 잡지 않으므로 여기서 에러 JSON 을 쓴다
        emit_error('INTERRUPTED', '인터럽트(Ctrl+C, SIGINT)로 중단되었습니다', INTERRUPTED_HINT)
        return result
    return result if isinstance(result, int) else 0


def joined_options_arg(args: Sequence[str]) -> str | None:
    """옵션 여러 개가 셸에서 나뉘지 않고 인자 하나로 온 것 (`'--complex 111515 --pyeong 8,9'`, `'대치동 --limit 5'`).

    그대로 넘기면 없는 옵션이나 없는 지역으로 끝나 '--help 를 보라' 같은 힌트만 받고, 지역 인자는 요청까지 보낸 뒤에야
    실패한다. 2026-10-24 에이전트 검증 8명 중 4명, 2026-10-31 재검증 7건(zsh 에서 `P="--complex …"; jibsa … $P`)이
    이렇게 틀려 요청 전에 막고 셸 문제라고 알린다. 공백이 없는 인자(`--fields id,title`)는 보지 않는다.
    `guide` 의 절 이름은 문서 제목을 그대로 받아 옵션 모양이 들어간다 (`jibsa guide naver 'search listings --complex'`,
    네 소스 문서에 그런 절이 있다. 2026-10-31 재검증에서 이 검사가 그 호출을 막았다).
    """
    if next((arg for arg in args if not arg.startswith('-')), None) == 'guide':
        return None
    return next((arg for arg in args if ' ' in arg.strip() and JOINED_OPTION_PATTERN.search(arg.strip())), None)


def joined_name_args(args: Sequence[str], cli: Command) -> list[str]:
    """이름 인자 하나만 받는 명령에 따옴표 없이 띄어 쓴 이름(`송파구 신천동`)을 인자 하나로 잇는다.

    나뉜 채로 넘기면 Click 이 'unexpected extra argument (신천동)' 로 막고 '--help 를 보라' 만 알렸다. 에이전트가
    `REGION_AMBIGUOUS` 힌트의 '송파구 신천동' 을 따옴표 없이 옮겨 한 번 더 불렀다 (2026-11-01 에이전트 검증). 옵션 값은
    명령의 옵션 정의로 건너뛰고, 모르는 옵션이나 `--` 가 있으면 그대로 둬 Click 이 알리게 한다. 이름 옵션(`NAME_OPTIONS`)의 값
    바로 뒤에 붙은 낱말은 위치 인자가 아니라 그 값으로 잇는다 (`--address 테헤란로 152`). 뒤 낱말을 이을 앞 낱말의 모양을 아는
    옵션은 마지막 낱말이 그 모양일 때만 잇는다 (`NAME_OPTION_PREFIX_WORDS`: `--station 서울5호선 양평역` 은 노선 뒤라 잇고
    `--station 강남 역삼동`·`--station 강남역 역삼동` 의 역삼동은 위치 인자).
    위치 낱말은 처음 이어진 한 묶음만 잇는다. 옵션을 건너 떨어진 낱말(`역삼동 -t 원룸 오피스텔`, `역삼동 --limit 5 719-28`)은
    잇지 않고 Click 이 남은 인자로 막게 둔다 (목록 옵션에 값을 띄어 쓴 실수를 지역 이름으로 읽지 않게, 2026-11-30).
    목록 옵션(`multiple`)의 값 바로 뒤에서 시작한 위치 낱말(`-t 원룸 오피스텔 역삼동`)은 옵션 값을 띄어 쓴 것일 수 있어 기록해 둔다
    (`remember_spaced_value`). 허용값인지는 명령 본문의 `split_csv` 가 가려 막고, 여기서는 잇는 동작을 바꾸지 않는다.
    """
    # 띄어 쓴 낱말 기록(`remember_spaced_value`)은 이 명령 하나의 것이다. 앞 호출(테스트·라이브러리)의 것이 남지 않게 지운다
    forget_spaced_value()
    command, index = cli, 0
    while isinstance(command, TyperGroup) and index < len(args):
        arg = args[index]
        if arg in command.commands:
            command = command.commands[arg]
            index += 1
        elif arg.startswith('-') and (width := _option_width(command, arg)) is not None:
            index += width
        else:
            return list(args)
    if not _takes_name(command):
        return list(args)
    # 같은 이름으로 이을 인자 묶음. 첫 자리에 이어 붙인 값을 두고 나머지 자리는 뺀다
    groups: list[list[int]] = []
    positions: list[int] = []
    # 위치 낱말을 모은 뒤 옵션이 나왔는지. 그 뒤의 위치 낱말은 잇지 않고 Click 이 남은 인자로 막게 둔다
    positions_closed = False
    # 바로 앞이 목록 옵션(`multiple`)의 값이면 그 옵션의 (긴 이름, 값). 위치 낱말 묶음이 그 자리에서 시작했는지 가르는 데 쓴다
    list_option: tuple[str, str] | None = None
    spaced_after: tuple[str, str] | None = None
    # 바로 앞이 이름 옵션 값이면 그 값의 묶음 (뒤 낱말을 잇는다)과 뒤 낱말을 이을 앞 낱말의 모양
    option_group: list[int] | None = None
    prefix: re.Pattern[str] | None = None
    while index < len(args):
        arg = args[index]
        if arg.startswith('-') and len(arg) > 1:
            width = _option_width(command, arg)
            if width is None:
                return list(args)
            option_group = None
            positions_closed = positions_closed or bool(positions)
            list_option = None
            param = _option_param(command, arg)
            if param is not None and param.multiple and not param.is_flag:
                # 값 읽기: `--type 원룸` 은 다음 인자, `--type=원룸` 은 `=` 뒤, 붙여 쓴 짧은 옵션 `-t원룸` 은 `-t` 뒤
                flag, equals, tail = arg.partition('=')
                if equals:
                    given: str | None = tail
                elif flag in (*param.opts, *param.secondary_opts):
                    given = args[index + 1] if index + 1 < len(args) else None
                else:
                    given = arg[2:]
                if given:
                    list_option = (next((opt for opt in param.opts if opt.startswith('--')), param.opts[0]), given)
            name = _option_name(command, arg)
            if name in NAME_OPTIONS and index + width - 1 < len(args):
                option_group = [index + width - 1]
                groups.append(option_group)
                prefix = NAME_OPTION_PREFIX_WORDS.get(name)
            index += width
        else:
            if option_group is not None:
                option_group.append(index)
            elif not positions_closed:
                if not positions:
                    spaced_after = list_option
                positions.append(index)
            index += 1
        if option_group is not None and prefix is not None and not all(
            prefix.fullmatch(part) for part in args[option_group[-1]].split('·')
        ):
            option_group = None
    if positions and spaced_after is not None:
        remember_spaced_value(*spaced_after, [args[position] for position in positions])
    groups.append(positions)
    groups = [group for group in groups if len(group) > 1]
    if not groups:
        return list(args)
    joined = {group[0]: ' '.join(args[position] for position in group) for group in groups}
    dropped = {position for group in groups for position in group[1:]}
    return [joined.get(position, arg) for position, arg in enumerate(args) if position not in dropped]


def repeated_option(args: Sequence[str], cli: Command) -> tuple[str, str] | None:
    """값 하나만 받는 옵션이 같은 명령에서 두 번 온 것의 (명령 경로, 옵션 이름). 없으면 None.

    Click 은 `multiple` 이 아닌 옵션을 두 번 주면 에러 없이 마지막 값만 쓴다. `real-price --trade 전세 --trade 월세` 가
    월세만 주는데 에이전트는 둘 다 받았다고 읽는다 (2026-11-19 당근 리뷰 N1·N2). 옵션마다 막지 않고 2026-11-20 공통 층 한 곳으로
    옮겼다. 같은 옵션인지는 명령 함수 인자 이름으로 가려 `-t` 와 `--type`, `--trade=전세` 와 `--trade 전세` 를 같게 본다.
    반복을 받는 옵션(`multiple`)과 켜고 끄는 옵션(`--pretty`/`--compact`)·세는 옵션은 세지 않는다. 하위 명령으로 내려가면 새로
    센다. 모르는 옵션이나 `--` 를 만나면 거기서 멈추고 Click 이 알리게 둔다 (`joined_name_args` 와 같다).
    """
    command, path = cli, ['jibsa']
    seen: set[str] = set()
    index = 0
    while index < len(args):
        arg = args[index]
        if isinstance(command, TyperGroup) and arg in command.commands:
            command = command.commands[arg]
            path.append(arg)
            seen = set()
            index += 1
        elif arg.startswith('-') and len(arg) > 1:
            width = _option_width(command, arg)
            if width is None:
                return None
            name = _option_name(command, arg)
            param = next((p for p in command.params if isinstance(p, TyperOption) and p.name == name), None)
            if param is not None and param.name is not None and not (param.multiple or param.is_flag or param.count):
                if param.name in seen:
                    return ' '.join(path), next((opt for opt in param.opts if opt.startswith('--')), param.opts[0])
                seen.add(param.name)
            index += width
        elif isinstance(command, TyperGroup):
            return None
        else:
            index += 1
    return None


def _option_param(command: Command, arg: str) -> TyperOption | None:
    """옵션 인자 `arg`(`--address`, `--address=테헤란로`, 값을 붙여 쓴 짧은 옵션 `-t원룸`)의 옵션 정의. 모르는 옵션이면 None.

    정확히 맞는 옵션을 먼저 찾고, 없을 때만 붙여 쓴 짧은 옵션으로 읽는다 (`_option_name`·`_option_width` 가 이 판정을 쓴다).
    """
    name = arg.partition('=')[0]
    params = [param for param in command.params if isinstance(param, TyperOption)]
    exact = next((param for param in params if name in (*param.opts, *param.secondary_opts)), None)
    if exact is not None:
        return exact
    return next((param for param in params if not name.startswith('--') and name[:2] in param.opts), None)


def _option_name(command: Command, arg: str) -> str | None:
    """옵션 인자 `arg`(`--address`, `--address=테헤란로`, 값을 붙여 쓴 짧은 옵션 `-t원룸`)의 명령 함수 인자 이름. 모르는 옵션이면 None."""
    param = _option_param(command, arg)
    return param.name if param is not None else None


def _option_width(command: Command, arg: str) -> int | None:
    """옵션 인자 `arg` 가 값까지 차지하는 인자 수. 모르는 옵션이나 `--` 면 None."""
    name, equals, _ = arg.partition('=')
    param = _option_param(command, arg)
    if param is None:
        return 1 if name in HELP_OPTIONS else None
    if name not in (*param.opts, *param.secondary_opts):
        # 값을 붙여 쓴 짧은 옵션 (`-t원룸`)
        return 1
    return 1 if param.is_flag or param.count or equals else 1 + param.nargs


def _command_path_of(cli: Command, args: Sequence[str]) -> str:
    """문맥(ctx) 없이 온 사용법 오류의 명령 경로. 인자에서 하위 명령 이름을 따라 내려간다 (옵션은 건너뛴다).

    Typer 에 든 Click 파서는 값이 빠진 옵션(`... --sort` 로 끝남)을 ctx 없이 던져, 에러가 `jibsa` 명령으로 `'jibsa --help'`
    를 안내했다 (2026-10-24 에이전트 검증: `naver search listings --complex … --sort`).
    """
    path, command = ['jibsa'], cli
    for arg in args:
        if isinstance(command, TyperGroup) and arg in command.commands:
            path.append(arg)
            command = command.commands[arg]
        elif not arg.startswith('-'):
            break
    return ' '.join(path)


def misplaced_option_hint(exc: UsageError, command: str, args: Sequence[str], cli: Command) -> str | None:
    """하위 명령의 옵션을 그 명령 이름보다 앞(`jibsa --compact daangn school …`)에 준 호출에, 명령 끝에 주라고 알린다.

    가이드의 '--compact 를 붙인다' 를 읽은 에이전트가 맨 앞에 붙여 'jibsa --help' 만 안내받았다 (2026-10-24 에이전트 검증).
    값을 받는 옵션이면 그 값도 빼고 명령 경로를 찾는다.
    """
    if not isinstance(exc, NoSuchOption):
        return None
    option = exc.option_name
    global_option = next(
        (param for param in cli.params if param.name in ('verbose', 'version') and option in (*param.opts, *param.secondary_opts)),
        None,
    )
    if global_option is not None and command != 'jibsa':
        # 전역 옵션(--verbose·--version)을 명령 뒤에 준 호출. --version 은 버전만 찍고 끝나 예에 명령을 붙이지 않는다.
        # 옵션 이름 뒤에 조사를 붙이지 않는다 (code-style 1절)
        example = f'jibsa {option}' if global_option.name == 'version' else f"jibsa {option} {command.removeprefix('jibsa ')} …"
        return f"{option} 옵션은 jibsa 바로 뒤에 준다 (예: {example}). 'jibsa --help' 로 전역 옵션을 확인하세요"
    index = args.index(option) if option in args else -1
    for skip in (1, 2):
        rest = [*args[:index], *args[index + skip:]] if index >= 0 else list(args)
        path = _command_path_of(cli, rest)
        target = _find_command(cli, path)
        if path != command and target is not None and any(
            option in param.opts or option in param.secondary_opts for param in target.params
        ):
            # 옵션 이름 뒤에 조사를 붙이지 않는다 (code-style 1절)
            return f"{option} 옵션은 '{path}' 뒤에 준다 (예: {path} … {option}). '{path} --help' 로 사용법을 확인하세요"
    return None


def foreign_usage_hint(exc: UsageError, command: str, args: Sequence[str], cli: Command) -> str | None:
    """없는 옵션이나 숫자로 못 바꾸는 값에, 이 명령에서 주는 법을 찾는다 (`UsageHints`). 목록 옵션의 틀린 값은 `split_csv` 가 본다.

    다른 소스 명령을 옮겨 쓴 오류가 대부분이다 (직방에 네이버 `--facility`, 직방 `--bathroom` 에 네이버 값 `1개`).
    표가 있는 매물 검색 명령에서 표에 없는 옵션이면 그 옵션이 있는 다른 매물 검색 명령을 알려, 이 명령에는 그 조건이 없다는
    것을 알게 한다. 표가 있는 명령까지 명령 트리 전체로 넓히면 단기임대 `stay` 처럼 다른 상품의 명령을 알려 되돌렸다
    (2026-10-24 리뷰: `room --parking` 이 `stay` 를 알렸다).

    표가 없는 소스 명령(상세·단지·실거래 등)은 이 명령의 옵션을 알린다 (2026-10-23 에이전트 검증: 상세 `daangn listing` 에
    검색의 `--fields` 를 붙여 5번 틀리고 --help 로 이 명령의 옵션을 본 뒤에야 뺐다). 그 옵션이 있는 다른 명령을 알리면
    같은 일을 다른 이름으로 하는 옵션을 가렸다 (2026-10-24 실측: `naver real-price --limit` 에 search 명령 3개를 알렸지만
    이 명령에서 거래 수를 정하는 옵션은 `--pages`·`--period` 다).
    """
    hints = USAGE_HINTS.get(command)
    if isinstance(exc, NoSuchOption):
        names = [exc.option_name]
    elif isinstance(exc, BadParameter) and exc.param is not None and hints is not None:
        names = list(exc.param.opts)
    else:
        return None
    long_name = next((name for name in names if name.startswith('--')), names[0])
    if hints is None:
        # 소스 밖 명령(guide·limits)과 루트는 None
        source = command.split()[1:2]
        found = _find_command(cli, command)
        if not source or source[0] not in SOURCE_COMMANDS or found is None:
            return None
        options = [
            next((name for name in param.opts if name.startswith('--')), param.opts[0])
            for param in found.params
            if param.param_type_name == 'option'
        ]
        return f"{command} 에는 {long_name} 옵션이 없습니다. 이 명령의 옵션: {', '.join(options)}. '{command} --help' 로 사용법을 확인하세요"
    # `args` 에서 옵션(`names` 중 하나)에 준 마지막 값. `--옵션=값` 과 `--옵션 값` 을 모두 본다. 값이 없으면 None
    option_value = None
    for index, arg in enumerate(args):
        name, equals, inline = arg.partition('=')
        if name not in names:
            continue
        if equals:
            option_value = inline
        elif index + 1 < len(args) and not args[index + 1].startswith('-'):
            option_value = args[index + 1]
    hint = hints.hint(long_name, option_value)
    if hint or not isinstance(exc, NoSuchOption):
        return hint
    elsewhere: list[str] = []
    for path in USAGE_HINTS:
        if path == command:
            continue
        # `path`(`jibsa naver search listings`) 명령에 `long_name` 이 있는지 본다
        target = _find_command(cli, path)
        if target is not None and any(long_name in param.opts for param in target.params):
            elsewhere.append(path)
    # 하위 명령과 같은 옵션을 받는 그룹(직방 search listings --complex)은 하위 명령만 알린다
    elsewhere = [path for path in elsewhere if not any(other.startswith(f'{path} ') for other in elsewhere)]
    if not elsewhere:
        return None
    return f"{long_name} 옵션은 {', '.join(elsewhere)} 에 있습니다. '{command} --help' 로 사용법을 확인하세요"


def changed_usage_hint(exc: UsageError, command: str) -> str | None:
    """예전 문서대로 부른 명령(인자·옵션이 바뀌었거나 없앤 명령)에 바뀐 사용법을 알린다 (`CHANGED_USAGE`).

    당근 `preschools` 가 지역·역·반경 대신 단지 ID 를 받게 바뀌어, 예전 문서의 `preschools 역삼역 -t 어린이집` 은
    'No such option: -t' 와 이 명령의 옵션(--pretty)만 안내받았다. 없앤 `developments` 는 당근 하위 명령 목록만 받아
    네이버 재개발 명령으로 가는 길을 알 수 없었다 (2026-11-11 리뷰). 없앤 명령은 그룹 경로 뒤에 그 이름을 붙여 찾는다.

    옵션을 뺀 명령은 뺀 옵션을 줬을 때만 알린다. 모든 사용법 오류에 붙이면 새 사용법의 옵션 오타
    (`preschools 10697092 --prety`)·인자 누락까지 예전 사용법 탓으로 알렸다 (2026-11-11 리뷰). 예전처럼 준 이름은
    (띄어 써도 첫 단어에서) 인자 값 검사가 먼저 막아 여기까지 오지 않는다.
    """
    match = NO_SUCH_COMMAND_PATTERN.match(exc.message)
    usage = CHANGED_USAGE.get(f'{command} {match.group(2)}' if match else command)
    if usage is None:
        return None
    if usage.removed_options and not (isinstance(exc, NoSuchOption) and exc.option_name in usage.removed_options):
        return None
    # 다른 사용법 오류처럼 --help 안내로 끝낸다 (test_usage_errors_are_json_with_exit_2)
    return f"{usage.hint}. '{command} --help' 로 사용법을 확인하세요"


def subcommand_hint(exc: UsageError) -> str | None:
    """그룹에 없는 하위 명령에 그 그룹의 하위 명령을 알린다 (`jibsa zigbang search listings 역삼동`).

    네이버·당근 `search listings` 는 지역을 바로 받아, 직방도 그렇게 부르다 유형(room·apt·store·stay)을 빼먹기 쉽다
    (2026-10-23 실측: 'No such command' 에 --help 만 안내했다). 하위 명령이 모두 끝 명령이고 빠뜨린 자리에 한글(지역
    이름)이 왔을 때만 예시를 붙인다. 하위 그룹이 섞인 곳(`jibsa naver`)은 첫 하위 명령이 그 이름을 받는다는 보장이 없다.
    예시는 매물 검색(`listings`)이 있으면 그것으로 든다 (지역을 하위 명령 자리에 준 사람은 대개 매물을 찾는다). 한글·영숫자와
    `.,·/-` 밖의 글자가 든 이름은 셸 따옴표로 감싸 그대로 붙여 넣어도 인자 하나가 되게 한다.
    """
    context = exc.ctx
    match = NO_SUCH_COMMAND_PATTERN.match(exc.message)
    if context is None or match is None or not isinstance(context.command, TyperGroup):
        return None
    group = context.command
    commands = {name: group.get_command(context, name) for name in group.list_commands(context)}
    names = [name for name, command in commands.items() if command is not None and not command.hidden]
    if not names:
        return None
    word = match.group(2)
    # 이름 뒤에 조사를 붙이지 않는다 (영어·숫자도 온다, code-style 1절)
    hint = f"{context.command_path} 에 없는 하위 명령입니다. 하위 명령: {', '.join(names)}"
    # 'Did you mean' 이 붙은 오타(`listings역삼동`)는 click 이 고칠 이름을 이미 알려 예시를 붙이지 않는다. click 이 비슷한
    # 이름을 못 찾아도 명령 이름에 지역을 붙여 쓴 오타면 예시가 'room listings역삼동' 처럼 되어 붙이지 않는다 (명령 이름은
    # 소문자라 'DMC역' 같은 지역 이름과 가른다)
    glued = re.match(r'[a-z][a-z-]*', word)
    typo = 'Did you mean' in exc.message or (glued is not None and glued.group() in {*names, *context.command_path.split()})
    if HANGUL_PATTERN.search(word) and not typo and not any(isinstance(commands[name], TyperGroup) for name in names):
        example = 'listings' if 'listings' in names else names[0]
        shown = word if re.fullmatch(r'[\w.,·/-]+', word) else shlex.quote(word)
        hint += f' (지역 이름이면 하위 명령 뒤에 준다. 예: {context.command_path} {example} {shown})'
    # 다른 사용법 오류처럼 --help 안내로 끝낸다 (test_usage_errors_are_json_with_exit_2)
    return f"{hint}. '{context.command_path} --help' 로 사용법을 확인하세요"


def extra_argument_hint(exc: UsageError, command: str, cli: Command) -> str | None:
    """이름 인자 하나를 받는 명령에 남는 낱말이 있다는 사용법 오류(`Got unexpected extra argument`)의 힌트. 아니면 None.

    이름은 붙여 쓰거나 따옴표로 묶고, 목록 옵션에 여러 값을 줄 때는 쉼표로 이어야 한다. 이름 잇기(`joined_name_args`)가 잇지
    못한 낱말(`역삼동 --limit 5 719-28`)이나 옵션 값을 띄어 쓴 낱말이 이 오류가 된다. 잇는 명령과 같은 판정(`_takes_name`)이다.
    """
    target = _find_command(cli, command)
    if target is None or not exc.format_message().startswith('Got unexpected extra argument') or not _takes_name(target):
        return None
    return (
        "이름은 붙여 쓰거나 따옴표로 묶고(예: '역삼동 719-28'), 목록 옵션에 여러 값을 줄 때는 쉼표로 잇습니다(예: 전세,월세). "
        f"'{command} --help' 로 사용법을 확인하세요"
    )


def _takes_name(command: Command) -> bool:
    """이름 하나를 인자로 받는 명령인지 (하위 명령 그룹이 아니고, 인자가 정확히 하나이며 그 이름이 `NAME_ARGUMENTS` 에 있다)."""
    if isinstance(command, TyperGroup):
        return False
    arguments = [param for param in command.params if param.param_type_name == 'argument']
    return len(arguments) == 1 and arguments[0].name in NAME_ARGUMENTS


def _find_command(cli: Command, path: str) -> Command | None:
    """`path`(`jibsa naver search listings`) 의 명령. 없으면 None."""
    command: Command | None = cli
    for name in path.split()[1:]:
        command = command.commands.get(name) if isinstance(command, TyperGroup) else None
    return command


def main() -> None:
    sys.exit(run())
