"""다방 `jibsa dabang region-info` 명령: 동네 정보."""

import typer

from jibsa.cli.common.options import PrettyOption, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.neighborhood.constants import (
    NEIGHBORHOOD_TOPICS,
    RANK_TOPICS,
    RANK_TYPES_BY_TOPIC,
)
from jibsa.providers.dabang.service.neighborhood.info import get_neighborhood
from jibsa.providers.dabang.service.region.region import resolve_dong

from typing import Annotated


# --ranks 도움말: 주제마다 종류 수 ('학교 5·편의 5·교통 4·안전 3'), 고른 주제를 모두 받을 때의 요청 수. 종류마다 요청 1회다
RANK_TYPE_COUNTS: str = '·'.join(f'{topic} {len(types)}' for topic, types in RANK_TYPES_BY_TOPIC.items())
RANK_ALL_REQUESTS: int = sum(len(types) for types in RANK_TYPES_BY_TOPIC.values())

@app.command('region-info')
def neighborhood_command(
    region: Annotated[str, typer.Argument(help="법정동 이름 (예: 역삼동, '강남구 신사동')")],
    topic: Annotated[
        list[str] | None,
        typer.Option('--topic', help=f"주제: {', '.join(NEIGHBORHOOD_TOPICS)}. 반복하거나 쉼표로 구분. 기본 전체 (주제마다 요청 1회)"),
    ] = None,
    ranks: Annotated[
        bool,
        typer.Option('--ranks', help=(
            '학교·편의·교통·안전 주제의 종류마다 합계·구성과 전국·시도·구 순위를 더한다 (다방 동네정보 탭의 요약 칸). 종류마다 요청 '
            f'1회 더: {RANK_TYPE_COUNTS} (모두면 {RANK_ALL_REQUESTS}회). --topic 으로 주제를 좁히면 그 주제의 종류만 받는다'
        )),
    ] = False,
    pretty: PrettyOption = None,
) -> None:
    """다방 동네정보: 매물 수·거래량·아파트/오피스텔 평균가·인구(전국·시도·구 순위 포함)와 학교·편의·교통·안전 시설 수.
    --ranks 면 학교·편의·교통·안전도 종류마다 순위(ranks)를 붙인다.

    예: jibsa dabang region-info 역삼동
        jibsa dabang region-info 역삼동 --topic 매물,인구,학교
        jibsa dabang region-info 역삼동 --topic 편의,안전 --ranks
    """
    topics = split_csv(topic, NEIGHBORHOOD_TOPICS, '--topic')
    if ranks and topics and not any(item in RANK_TOPICS for item in topics):
        raise typer.BadParameter(
            f"--ranks 는 {'·'.join(RANK_TOPICS)} 주제의 순위입니다. --topic 에 그 주제를 넣거나 --ranks 를 빼세요", param_hint='--ranks',
        )
    with handle_errors(SOURCE), DabangClient() as client:
        dong = resolve_dong(
            client, region, subject='동네정보', elsewhere='jibsa dabang station-prices <역> 이나 jibsa dabang search listings room <역>',
        )
        result = get_neighborhood(client, dong, topics, ranks=ranks)
        emit(result, pretty)
