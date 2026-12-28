"""사용법 오류 전처리와 힌트. 이름이 띄어 쓰인 인자 잇기, 옵션 위치·반복 검사, 다른 소스 표현에 주는 힌트."""

import re
import shlex
from collections.abc import Sequence

from typer._click import Command
from typer._click.exceptions import (
    BadParameter,
    NoSuchOption,
    UsageError,
)
from typer.core import (
    TyperGroup,
    TyperOption,
)

from jibsa.cli import (
    daangn,
    dabang,
    naver,
    peterpanz,
    zigbang,
)
from jibsa.cli.common.options import (
    ChangedUsage,
    UsageHints,
    forget_spaced_value,
    remember_spaced_value,
)
from jibsa.core.korean import LINE_NAME_PATTERN


# 인자 하나 안에 공백 뒤(또는 맨 앞)의 옵션 모양('--limit', '-t')이 든 것. 주소의 '719-28' 같은 값은 걸리지 않는다
JOINED_OPTION_PATTERN: re.Pattern[str] = re.compile(r'(?:^|\s)--?[A-Za-z][\w-]*')
# 안내 표가 없는 명령에 없는 옵션을 줬을 때 이 명령의 옵션을 알리는 소스 (`foreign_usage_hint`)
SOURCE_COMMANDS: frozenset[str] = frozenset({'zigbang', 'naver', 'daangn', 'dabang', 'peterpanz'})
# 따옴표 없이 띄어 쓴 이름(`송파구 신천동`)을 하나로 잇는 위치 인자 (`joined_name_args`). 지역·장소·학교·단지 이름만 두고
# ID 인자는 두지 않는다 (ID 두 개를 이어 찾지 않고 'unexpected extra argument' 로 알린다)
NAME_ARGUMENTS: frozenset[str] = frozenset({
    'query', 'region', 'workplace', 'school', 'station', 'complex_',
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
# 다른 소스 표현을 옮겨 쓴 사용법 오류에 힌트를 주는 명령 (UsageHints)
USAGE_HINTS: dict[str, UsageHints] = {
    **zigbang.USAGE_HINTS, **naver.USAGE_HINTS, **daangn.USAGE_HINTS, **dabang.USAGE_HINTS,
    **peterpanz.USAGE_HINTS,
}
# 예전 문서대로 부른 명령에 바뀐 사용법을 알린다 (`changed_usage_hint`)
CHANGED_USAGE: dict[str, ChangedUsage] = {
    **zigbang.CHANGED_USAGE, **naver.CHANGED_USAGE, **daangn.CHANGED_USAGE, **dabang.CHANGED_USAGE,
    **peterpanz.CHANGED_USAGE,
}
# Click 은 없는 하위 명령 이름을 repr 로 감싸(작은따옴표가 든 이름은 큰따옴표) 마침표를 붙이고, 비슷한 이름이 있으면
# 'Did you mean' 을 잇는다
NO_SUCH_COMMAND_PATTERN: re.Pattern[str] = re.compile(r"No such command (['\"])(.*?)\1\.")


def joined_options_arg(args: Sequence[str]) -> str | None:
    """옵션 여러 개가 셸에서 나뉘지 않고 인자 하나로 온 것 (`'--complex 111515 --pyeong-id 8,9'`, `'대치동 --limit 5'`).

    그대로 넘기면 없는 옵션이나 없는 지역으로 끝나 '--help 를 보라' 같은 힌트만 받고, 지역 인자는 요청까지 보낸 뒤에야
    실패한다. 2026-10-24 에이전트 검증 8명 중 4명, 2026-10-31 재검증 7건(zsh 에서 `P="--complex …"; jibsa … $P`)이
    이렇게 틀려 요청 전에 막고 셸 문제라고 알린다. 공백이 없는 인자(`--fields id,title`)는 보지 않는다.
    `guide` 의 절 이름은 문서 제목을 그대로 받아 옵션 모양이 들어간다 (`jibsa guide naver 'search listings --complex'`,
    다섯 소스 문서에 그런 절이 있다. 2026-10-31 재검증에서 이 검사가 그 호출을 막았다).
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


def command_path_of(cli: Command, args: Sequence[str]) -> str:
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
        path = command_path_of(cli, rest)
        target = _find_command(cli, path)
        if path != command and target is not None and any(
            option in param.opts or option in param.secondary_opts for param in target.params
        ):
            # 옵션 이름 뒤에 조사를 붙이지 않는다 (code-style 1절)
            return f"{option} 옵션은 '{path}' 뒤에 준다 (예: {path} … {option}). '{path} --help' 로 사용법을 확인하세요"
    return None


def _takes_option(command: Command, option: str) -> bool:
    """`command` 나 그 아래 하위 명령 중 하나라도 `option` 을 받는지. 숨긴 하위 명령은 보지 않는다."""
    if any(option in (*param.opts, *param.secondary_opts) for param in command.params):
        return True
    return isinstance(command, TyperGroup) and any(
        _takes_option(child, option) for child in command.commands.values() if not child.hidden
    )


def foreign_usage_hint(exc: UsageError, command: str, args: Sequence[str], cli: Command) -> str | None:
    """없는 옵션이나 숫자로 못 바꾸는 값에, 이 명령에서 주는 법을 찾는다 (`UsageHints`). 목록 옵션의 틀린 값은 `split_csv` 가 본다.

    다른 소스 명령을 옮겨 쓴 오류가 대부분이다 (직방에 네이버 `--facility`, 직방 `--bathroom` 에 네이버 값 `1개`).
    표가 있는 매물 검색 명령에서 표에 없는 옵션이면 그 옵션이 있는 다른 매물 검색 명령을 알려, 이 명령에는 그 조건이 없다는
    것을 알게 한다. 표가 있는 명령까지 명령 트리 전체로 넓히면 단기임대 `stay` 처럼 다른 상품의 명령을 알려 되돌렸다
    (2026-10-24 리뷰: `room --parking` 이 `stay` 를 알렸다).

    표가 없는 소스 명령(상세·단지·실거래 등)은 이 명령의 옵션을 알린다 (2026-10-23 에이전트 검증: 상세 `daangn listing` 에
    검색의 `--fields` 를 붙여 5번 틀리고 --help 로 이 명령의 옵션을 본 뒤에야 뺐다). 그 옵션이 있는 다른 명령을 알리면
    같은 일을 다른 이름으로 하는 옵션을 가렸다 (2026-10-24 실측: `naver real-price --limit` 에 search 명령 3개를 알렸지만
    그때 이 명령에서 거래 수를 정하는 옵션은 `--pages`·`--period` 였다. 지금은 `--limit` 이다).
    옵션이 하나도 없는 명령 그룹은 하위 명령을 알린다 (2026-12-24 리뷰: 옵션 목록이 빈 채로 나갔다).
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
        if not options and isinstance(found, TyperGroup):
            children = [name for name, child in found.commands.items() if not child.hidden]
            takers = [name for name in children if _takes_option(found.commands[name], long_name)]
            # 옵션 이름·명령 이름 뒤에 조사를 붙이지 않는다 (code-style 1절)
            # 리뷰 오탐 (2026-12-28): 예시의 '…' 는 나머지 하위 명령·인자 자리다. takers 가 그룹이어도 옵션은 그 아래 명령이 받고,
            # 그룹에 그대로 주면 다음 단계를 다시 알려 옵션을 받는 명령에서 끝난다
            if takers:
                return (
                    f"{command} 에는 옵션이 없습니다. {long_name} 옵션은 하위 명령 {', '.join(takers)} 뒤에 준다 "
                    f"(예: {command} {takers[0]} … {long_name}). '{command} --help' 로 사용법을 확인하세요"
                )
            return f"{command} 에는 옵션이 없습니다. 하위 명령: {', '.join(children)}. '{command} --help' 로 사용법을 확인하세요"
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

    준 옵션의 안내만 낸다. 명령마다 hint 하나에 여러 옵션 안내를 이어 붙였더니 주지 않은 옵션의 안내
    (`--without-random` 을 없앴으니 옵션 없이 부르라)가 먼저 나왔다 (2026-12-02 리뷰).
    """
    match = NO_SUCH_COMMAND_PATTERN.match(exc.message)
    usage = CHANGED_USAGE.get(f'{command} {match.group(2)}' if match else command)
    if usage is None:
        return None
    hint = usage.hint
    if usage.by_option:
        if not isinstance(exc, NoSuchOption) or exc.option_name not in usage.by_option:
            return None
        hint = usage.by_option[exc.option_name]
    # 다른 사용법 오류처럼 --help 안내로 끝낸다 (test_usage_errors_are_json_with_exit_2)
    return f"{hint}. '{command} --help' 로 사용법을 확인하세요"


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
        # 직방·다방 search listings 는 room 을 예시로 든다. 하위 명령 순서(이름순)를 따르면 apt 가 되는데, 직방 apt 는
        # 시·도(서울)와 '○가' 로 나뉜 동(성수동)을 받지 않아 예시가 REGION_NOT_FOUND·REGION_AMBIGUOUS 에 이른다 (room 은 받는다)
        example = next((name for name in ('listings', 'room') if name in names), names[0])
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
