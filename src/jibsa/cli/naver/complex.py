"""네이버 `jibsa naver complex` 명령: 단지 정보."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
    split_ints,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.naver.common import SOURCE, app, lookup_complex_number, split_dongs
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.common.labels import (
    dong_key,
    dong_label,
)
from jibsa.providers.naver.service.complex.complex import get_complex

from typing import (
    Annotated,
)


@app.command('complex')
def complex_command(
    complex_: Annotated[
        str,
        typer.Argument(
            metavar='complex',
            help='단지 번호 (fin.land.naver.com/complexes/{번호}) 또는 단지 이름 (예: 개포자이). 이름이면 네이버 단지 검색으로 번호를 찾는다',
        )
    ],
    pyeong: Annotated[
        list[str] | None,
        typer.Option('--pyeong-id', metavar='<int>', help='평형 번호 (평형 ID, 평수 아님; 결과의 pyeongs[].pyeong_id). 주면 매물 수·호가 범위를 그 평형만으로 센다. 하나만 주면 그 평형의 관리비·시세·최근 3년(없으면 5년) 실거래 요약과 3개월 평균 실거래·평당가도 붙인다 (요청 최대 8회 추가). 반복하거나 쉼표로 구분')
    ] = None,
    dong: Annotated[
        list[str] | None,
        typer.Option('--building-dong', help='동 이름 (예: 104 또는 104동). 주면 매물 수·호가 범위를 그 동만으로 센다. 반복하거나 쉼표로 구분')
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """단지 정보·거래유형별 매물 수·호가 범위·평형 목록·평형 묶음(pyeong_groups). 결과의 complex_id 를 search listings --complex·real-price 에 넘긴다.

    예: jibsa naver complex 개포자이 --pyeong-id 1   # 1번 평형 매물 수·호가·관리비·시세·실거래 요약
    """
    dong_names = split_dongs(dong)
    pyeong_numbers = split_ints(pyeong, '--pyeong-id')
    with handle_errors(SOURCE), NaverClient() as client:
        complex_number, villa, notes = lookup_complex_number(client, complex_, 'complex')
        summary = get_complex(client, complex_number, pyeong_numbers=pyeong_numbers, dong_names=dong_names, villa=villa)
        scope: list[str] = []
        if pyeong_numbers:
            scope.append(f"{', '.join(map(str, pyeong_numbers))}번 평형")
        if dong_names:
            scope.append(', '.join(dong_label(key) for key in dict.fromkeys(map(dong_key, dong_names))))
        if scope:
            notes.append(
                f"listing_counts·호가 범위는 {' · '.join(scope)} 매물만 센 값입니다 (단지 정보와 pyeongs·pyeong_groups 는 단지 전체)"
            )
        emit(summary, pretty, notes=notes)
