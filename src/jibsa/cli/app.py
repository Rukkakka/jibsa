import inspect
import logging
import re
import sys
import unicodedata
from collections.abc import Sequence
from importlib.resources import files
from pathlib import Path

import typer
from typer._click import (  # Typer 0.26 부터 Click 을 내부에 포함한다. 비공개 경로라 Typer 업그레이드 시 확인 필요.
    Command,
    Context,
    HelpFormatter,
)
from typer._click.exceptions import (
    ClickException,
    NoArgsIsHelpError,
    UsageError,
)
from typer.core import (
    TyperCommand,
    TyperGroup,
)

from jibsa.cli import (
    daangn,
    dabang,
    naver,
    peterpanz,
    zigbang,
)
from jibsa.cli.common.options import (
    PrettyOption,
    check_choice,
    forget_spaced_value,
    split_csv,
)
from jibsa.cli.common.output import (
    emit,
    emit_error,
    handle_errors,
)
from jibsa.cli.common.version import version_text
from jibsa.cli.usage import (
    changed_usage_hint,
    command_path_of,
    extra_argument_hint,
    foreign_usage_hint,
    joined_name_args,
    joined_options_arg,
    misplaced_option_hint,
    repeated_option,
    subcommand_hint,
)
from jibsa.core.browser import install_chromium
from jibsa.core.errors import JibsaError
from jibsa.core.state import state_dir
from jibsa.providers.daangn.api.client import DaangnClient
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.peterpanz.api.client import PeterpanzClient
from jibsa.providers.zigbang.api.client import ZigbangClient

from typing import Annotated


# SIGINT 로 끝난 프로세스의 관례적인 exit code (128 + 2). Typer 도 KeyboardInterrupt 를 이 값으로 바꾼다.
INTERRUPTED_EXIT_CODE: int = 130
INTERRUPTED_HINT: str = '호출한 쪽이 실행을 끊었습니다. 결과가 필요하면 같은 명령을 다시 실행하세요'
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
    'peterpanz': 'peterpanz.md',
}
HEADING_PATTERN: re.Pattern[str] = re.compile(r'^(#{2,4})\s+(.*)$')
BACKTICK_PATTERN: re.Pattern[str] = re.compile(r'`([^`]+)`')
GUIDE_URL: str = 'https://github.com/Rukkakka/jibsa/blob/main/docs/llm.md'
# 터미널이 아닐 때 도움말 폭. 옵션 설명이 줄바꿈 없이 한 줄에 들어가게 넉넉히 잡는다
PLAIN_HELP_WIDTH: int = 1000

app = typer.Typer(
    name='jibsa',
    help=(
        '부동산 매물 조회 CLI (직방·네이버·당근·다방·피터팬). 결과는 JSON 으로 stdout 에, 에러는 '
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


app.add_typer(peterpanz.app, name='peterpanz')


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
        typer.Option('--reset', help='쿨다운·서버 오류 대기·요청 기록을 지울 소스 (zigbang, naver, daangn, dabang, peterpanz). 반복하거나 쉼표로 구분')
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
        'peterpanz': PeterpanzClient,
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
        topic = check_choice(topic, GUIDE_TOPICS, 'topic')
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
            command=command_path_of(cli, args),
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
        command = exc.ctx.command_path if exc.ctx is not None else command_path_of(cli, args)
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


def main() -> None:
    sys.exit(run())
