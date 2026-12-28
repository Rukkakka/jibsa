"""피터팬 CLI 의 최상위 그룹 `jibsa peterpanz` 와 여러 명령이 함께 쓰는 옵션·헬퍼."""

import typer


SOURCE: str = 'peterpanz'

app = typer.Typer(
    help=(
        '피터팬: 매물 찾기(search listings room·villa·officetel·store·apt, 아파트 단지 매물은 search listings apt --complex), '
        '장소·단지 후보(search locations), 상세(listing) (로그인 불필요, 금액은 만원 단위)'
    ),
    no_args_is_help=True,
)
