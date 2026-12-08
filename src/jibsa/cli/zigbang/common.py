"""직방 CLI 의 최상위 그룹 `jibsa zigbang` 과 여러 명령이 함께 쓰는 값."""

from collections.abc import Mapping

import typer

from jibsa.providers.zigbang.service.common.constants import COMPLEX_ID_PATTERN

from typing import Annotated


SOURCE: str = 'zigbang'


app = typer.Typer(
    help=(
        '직방: 매물 찾기(search listings room·apt·store·stay), 지역·단지(search locations, 역·학교·동·구 주변 단지 search complexes, complex, '
        'search listings --complex, real-price, 단지 직방시세 추이 price-trend), 동·구 지역 화면(지역 정보 region-info, 최근 실거래 region-real-price, 단지 랭킹 region-ranking), '
        '상세(listing, 아파트 같은 호 묶음 catalog) '
        '(로그인 불필요, 금액은 만원 단위)'
    ),
    no_args_is_help=True,
)


RegionArgument = Annotated[
    str,
    typer.Argument(help='동·구 이름 (예: 송파구, 가락동). 시·도, 역·학교·단지 이름은 받지 않는다'),
]


def require_complex_id(complex_id: str, param_hint: str = 'complex_id') -> None:
    if COMPLEX_ID_PATTERN.match(complex_id.strip()) is None:
        raise typer.BadParameter(
            f"직방 단지 ID 형식이 아닙니다: '{complex_id}'. jibsa zigbang search locations <단지 이름> 결과의 "
            "complex_id 를 그대로 주세요 (예: apt-68579, officetel-20227)",
            param_hint=param_hint,
        )


def sort_help(sorts_by_trade: Mapping[str, Mapping[str, object]]) -> str:
    """`--sort` 도움말. 정렬은 거래 유형마다 다르고 각 거래의 첫 정렬이 기본이다 (웹 이름 그대로, 빈칸 없이도 받는다)."""
    return '; '.join(f"{trade}: {', '.join(sorts)}" for trade, sorts in sorts_by_trade.items())
