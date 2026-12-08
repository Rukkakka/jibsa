"""다방 `jibsa dabang region-ranking` 명령: 지역 랭킹."""

import typer

from jibsa.cli.common.options import PrettyOption, check_choice, split_csv
from jibsa.cli.common.output import emit, handle_errors
from jibsa.cli.dabang.common import SOURCE, app, one
from jibsa.providers.dabang.api.client import DabangClient
from jibsa.providers.dabang.service.common.constants import COMPLEX_KINDS, VILLA_LABEL
from jibsa.providers.dabang.service.ranking.constants import (
    RANKING_TRADE_BY_LABEL,
    REGION_RANKING_MAX_LIMIT,
    ROOM_RANKING_METRIC_BY_LABEL,
)
from jibsa.providers.dabang.service.ranking.region import (
    METRIC_BY_LABEL,
    InfoMetricSpec,
    check_scope_name,
    get_region_ranking,
    is_room_ranking,
    takes_dong_scope,
)
from jibsa.providers.dabang.service.region.region import resolve_scope

from typing import Annotated, Literal


RANKING_UNITS: tuple[str, ...] = ('동', '단지')
RANKING_ORDERS: tuple[str, ...] = ('높은순', '낮은순')

REAL_ESTATE_METRICS: tuple[str, ...] = tuple(label for label, spec in METRIC_BY_LABEL.items() if not isinstance(spec, InfoMetricSpec))
INFO_METRICS: tuple[str, ...] = tuple(label for label, spec in METRIC_BY_LABEL.items() if isinstance(spec, InfoMetricSpec))

@app.command('region-ranking')
def region_ranking_command(
    region: Annotated[
        str,
        typer.Argument(help=(
            "범위: 시·군·구(예: 강남구, '성남시 분당구'), 시·도(예: 서울), 전국. --unit 단지 의 부동산 항목은 동(예: 역삼동, "
            "'강남구 신사동')도 받는다 (그 동 안 단지 순위)"
        )),
    ],
    by: Annotated[
        str,
        typer.Option('--sort', help=(
            f"항목. 부동산(동·단지): {', '.join(REAL_ESTATE_METRICS)} (전세가율·갭가격은 --unit 단지만). "
            f"동네정보(동만): {', '.join(INFO_METRICS)}"
        )),
    ],
    unit: Annotated[list[str] | None, typer.Option('--unit', help='동 또는 단지. 기본 동')] = None,
    complex_type: Annotated[
        list[str] | None,
        typer.Option('--type', '-t', help=(
            '단지 유형: 아파트, 오피스텔 (부동산 항목만, 세대수·연식은 받지 않음). 평균가·평당가·시세증감·최고가증감은 하나(기본 아파트), '
            '거래량·매물수·거래증감·매물증감·선호도·전세가율·갭가격은 주지 않거나 둘 다 주면(반복하거나 쉼표로 구분) 아파트·오피스텔 합산(다방 웹 기본). '
            f"{VILLA_LABEL}(주택/빌라)를 넣으면 매물수·거래량·선호도를 다방 동네정보 '매물정보' 탭 순위(동만)로 받는다: 고른 매물 유형 "
            f"({VILLA_LABEL}·오피스텔·아파트) 합산. 아파트·오피스텔만 주면 '시세정보' 탭 순위다"
        )),
    ] = None,
    trade: Annotated[
        list[str] | None,
        typer.Option('--trade', help=(
            '거래 유형. 평균가·평당가·시세증감·최고가증감은 매매·전세 중 하나(기본 매매), 거래량·매물수·거래증감·매물증감·선호도는 '
            f"{'·'.join(RANKING_TRADE_BY_LABEL)} 여럿(기본 전체, 반복하거나 쉼표로 구분)"
        )),
    ] = None,
    kind: Annotated[
        list[str] | None,
        typer.Option('--kind', help=(
            '동네정보 항목의 종류 하나. 학원수: 입시(기본)·예체능·외국어·특성화·종합·인문사회·코딩, 학교 수: 국공립·사립, '
            '어린이집수: 공공·민간·가정·직장·협동, 시설: 의료시설은 병원·의원·약국·응급의료센터처럼 그 시설의 종류. 기본 전체'
        )),
    ] = None,
    order: Annotated[list[str] | None, typer.Option('--order', help='높은순 또는 낮은순. 기본 높은순')] = None,
    limit: Annotated[int, typer.Option(min=1, max=REGION_RANKING_MAX_LIMIT, help='최대 순위 수 (부동산 50곳, 동네정보·-t 빌라 30곳마다 요청 1회)')] = 20,
    pretty: PrettyOption = None,
) -> None:
    """범위 안 동·단지 순위 (다방 부동산·동네정보 랭킹).

    부동산(동네정보 '시세정보' 탭, 아파트·오피스텔): 평균가·평당가·거래량·매물수·시세증감·최고가증감·거래증감(전월대비)·
    매물증감(최근 30일 전 대비)·선호도·세대수·연식, 단지는 전세가율·갭가격도. 금액은 국토교통부 실거래, 매물수·매물증감·선호도는
    다방 기준이다. 단지 순위는 동 안으로도 좁힌다. -t 빌라 를 주면 매물수·거래량·선호도를 '매물정보' 탭(주택/빌라 포함)으로 받는다.
    동네정보(동만): 진학률(중학교 → 과학고·외국어고·자사고·예술체육고, 고등학교 → 대학교·전문대학, 학교알리미), 학원·학교 수,
    인구·인구증감, 편의·교통·안전 시설 수.

    예: jibsa dabang region-ranking 강남구 --sort 평균가
        jibsa dabang region-ranking 서울 --sort 전세가율 --unit 단지 --limit 10
        jibsa dabang region-ranking 역삼동 --sort 평균가 --unit 단지
        jibsa dabang region-ranking 강남구 --sort 거래증감
        jibsa dabang region-ranking 강남구 --sort 매물수 -t 빌라
        jibsa dabang region-ranking 강남구 --sort 과학고진학률
        jibsa dabang region-ranking 서울 --sort 학원수 --kind 입시
    """
    by = check_choice(by, METRIC_BY_LABEL, '--sort')
    spec = METRIC_BY_LABEL[by]
    chosen_unit = one(unit, RANKING_UNITS, '--unit', '동')
    trades = split_csv(trade, tuple(RANKING_TRADE_BY_LABEL), '--trade')
    chosen_kind: str | None = None
    complex_types = split_csv(complex_type, (*COMPLEX_KINDS, VILLA_LABEL), '--type')
    if is_room_ranking(complex_types) and not isinstance(spec, InfoMetricSpec):
        # 주택/빌라 순위는 동네정보 '매물정보' 탭뿐이고 그 탭에는 매물수·거래량·선호도의 동 순위만 있다 (room-info 청크 2026-11-13)
        if by not in ROOM_RANKING_METRIC_BY_LABEL:
            raise typer.BadParameter(
                f"{VILLA_LABEL}(주택/빌라) 순위는 {'·'.join(ROOM_RANKING_METRIC_BY_LABEL)}만 있습니다 (다방 동네정보 '매물정보' 탭). "
                f'{by} 순위는 아파트·오피스텔만 받습니다',
                param_hint='--type',
            )
        if chosen_unit != '동':
            raise typer.BadParameter(f"{VILLA_LABEL}(주택/빌라) 순위는 동 단위만 있습니다 (다방 동네정보 '매물정보' 탭)", param_hint='--unit')
    if isinstance(spec, InfoMetricSpec):
        if chosen_unit != '동':
            raise typer.BadParameter(f'{by} 순위는 동 단위만 있습니다', param_hint='--unit')
        if trades:
            raise typer.BadParameter(f'{by} 순위는 거래 유형을 받지 않습니다', param_hint='--trade')
        if kind and not spec.kinds:
            raise typer.BadParameter(f'{by} 순위는 종류를 받지 않습니다', param_hint='--kind')
        if complex_type:
            raise typer.BadParameter(f'{by} 순위는 단지 유형을 받지 않습니다', param_hint='--type')
        if spec.kinds:
            chosen_kind = one(kind, tuple(spec.kinds), '--kind', '') or None
    else:
        if spec.complex_only and chosen_unit != '단지':
            raise typer.BadParameter(f'{by} 순위는 단지 단위에만 있습니다. --unit 단지 를 주세요', param_hint='--sort')
        if kind:
            raise typer.BadParameter(f'--kind 는 동네정보 항목만 받습니다: {by}', param_hint='--kind')
        if spec.trade == 'none' and trades:
            raise typer.BadParameter(f'{by} 순위는 거래 유형을 받지 않습니다', param_hint='--trade')
        if spec.types == 'none' and complex_types:
            # 다방이 단지 유형을 받지 않는 항목이라 요청에서 빠진다. 받아 두면 오피스텔 순위로 잘못 읽는다
            raise typer.BadParameter(f'{by} 순위는 단지 유형을 받지 않습니다', param_hint='--type')
        if spec.types == 'one' and len(set(complex_types)) > 1:
            # 웹도 이 항목은 유형을 하나만 고른다 (합산 순위가 없다)
            raise typer.BadParameter(f'{by} 순위는 아파트·오피스텔 중 하나만 받습니다', param_hint='--type')
        if spec.trade == 'one' and (len(trades) > 1 or '월세' in trades):
            raise typer.BadParameter(f'{by} 순위는 매매·전세 중 하나만 받습니다', param_hint='--trade')
    chosen_order = one(order, RANKING_ORDERS, '--order', '높은순')
    ranking_unit: Literal['동', '단지'] = '단지' if chosen_unit == '단지' else '동'
    with handle_errors(SOURCE), DabangClient() as client:
        check_scope_name(region, metric_label=by, unit=ranking_unit, complex_types=complex_types)
        result = get_region_ranking(
            client,
            resolve_scope(client, region, dong=takes_dong_scope(by, ranking_unit)),
            metric_label=by,
            unit=ranking_unit,
            complex_types=complex_types,
            trades=trades,
            order='낮은순' if chosen_order == '낮은순' else '높은순',
            limit=limit,
            kind_label=chosen_kind,
        )
        emit(result, pretty)
