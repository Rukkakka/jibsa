"""네이버 `jibsa naver region-trend` 명령: 동네 아파트 주간 추이."""

import typer

from jibsa.cli.common.options import (
    PrettyOption,
    check_choice,
)
from jibsa.cli.common.output import (
    emit,
    handle_errors,
)
from jibsa.cli.naver.common import (
    SOURCE,
    app,
    districts_of_city,
    require_location,
    resolve_location,
)
from jibsa.core.address import normalize_address
from jibsa.core.errors import (
    RegionAmbiguousError,
    RegionNotFoundError,
)
from jibsa.core.korean import (
    is_ri_code,
)
from jibsa.core.notes import note
from jibsa.providers.naver.api.client import NaverClient
from jibsa.providers.naver.service.common.constants import (
    SALE_JEONSE_CODE_BY_NAME,
)
from jibsa.providers.naver.service.region.search import (
    legal_division_code_at,
)
from jibsa.providers.naver.service.trend.constants import (
    NATIONWIDE_CODE,
    NATIONWIDE_NAME,
    TREND_PERIOD_BY_NAME,
    TREND_PYEONG_RANGES,
)
from jibsa.providers.naver.service.trend.trend import get_district_trend

from typing import (
    Annotated,
)


def _trend_district(
    client: NaverClient,
    query: str | None,
    lat: float | None,
    lng: float | None,
) -> tuple[str, str | None, list[str]]:
    """region-trend 가 추이를 볼 법정동 코드, 그 이름, 안내. 이름·좌표로 지역을 찾고 리·주소·역·좌표는 그 자리의 법정동으로 바꾼다.

    구 있는 시(성남시)는 네이버가 시 코드의 추이를 매물 수·거래 수 모두 0 으로 줘서(2026-11-18 실측) 구 이름을 알리며
    REGION_AMBIGUOUS 로 멈춘다. 이름이 시일 때만 구가 있는지 묻는 요청 1회가 는다.
    """
    region, kind, notes = resolve_location(client, query, lat, lng, None, radius_search=False)
    districts = districts_of_city(client, region, kind)
    if districts:
        # 리뷰 오탐 (2026-11-18): message 는 REGION_AMBIGUOUS 공통 문구('… 해당하는 곳이 N곳'), 시 → 구 안내는 hint 가 한다
        raise RegionAmbiguousError(
            query or region.name,
            candidates=districts,
            total=len(districts),
            hint=(
                '구가 있는 시는 네이버가 시 전체 추이를 주지 않습니다. 구를 골라 다시 부르세요 '
                f"(예: jibsa naver region-trend '{districts[0]}')"
            ),
        )
    # 리뷰 오탐 (2026-12-09): 구를 확인하지 못한 까닭(서버 오류·거절·빈 항목·구 이름 모름)이 무엇이든 할 일이 같아(값이 모두 0 이면
    # regions 로 구 이름을 보고 다시 부르기) 까닭을 가리지 않는다. 요청 제한은 덤 조회가 삼키지 않고, 하위 지역 목록(legalDivision/
    # subInfoList)이 고장 나면 매일 감시의 '하위 지역 강남구' 단계가 같은 엔드포인트로 잡는다
    if districts is None:
        notes.append(note(
            '실패',
            f"'{region.name}': 구가 있는 시인지 확인하지 못했습니다. 구가 있는 시면 네이버가 시 추이를 0 으로 주니, "
            f"값이 모두 0 이면 jibsa naver regions '{region.name}' 로 구 이름을 보고 구 이름으로 다시 부르세요",
        ))
    division: str | None
    code = region.legal_division_code
    # 단지는 이름이 단지 이름이라 주소로만 정한다 (비면 아래 안내가 법정동 코드를 쓴다)
    division = normalize_address(region.address) if kind == '단지' else normalize_address(region.address or region.name)
    # 리 코드(…21)는 네이버가 매물 수·호가·거래를 모두 0 으로 준다 (장현리 매물 0, 같은 진접읍 1,394, 2026-10-10)
    ri = is_ri_code(code)
    if ri or kind == '주소':
        # 번지·도로명 주소는 이름이 법정동 이름이 아니라서('역삼동 719-28'), 리는 추이가 없어서 그 자리의
        # 법정동으로 찾는다. 좌표로 찾으면 리 자리는 읍·면 코드가 온다 (장현리 → 진접읍 4136025300)
        code = None
    # 단지는 자동완성이 준 단지의 법정동 코드를 그대로 써 좌표 조회를 아끼지만, 역·좌표처럼 그 자리의 동 추이라고 알린다
    at_spot = code is None or kind == '단지'
    if code is None:
        # 역·행정동·좌표는 법정동 코드가 없어 그 자리의 법정동으로 본다
        # 좌표가 없는 후보는 코드를 버리는 갈래(코드 없음·리·주소)에서 서비스가 먼저 멈춰 여기까지 오지 않지만, 오지 않는다고 단정하지 않는다
        if region.lat is None or region.lng is None:
            raise RegionNotFoundError(region.name, hint="동·구 이름(예: '역삼동')으로 다시 주세요")
        found = legal_division_code_at(client, region.lat, region.lng)
        if found is None:
            # 입력이 틀린 게 아니라 그 자리에 법정동이 없는 것이다 (바다 좌표 35.5,125.8 → searchByCoordinate 빈 결과, 2026-10-10)
            raise RegionNotFoundError(region.name, hint="동·구 이름(예: '역삼동')으로 다시 주세요")
        code, division = found[0], normalize_address(found[1])
    # 법정동 이름을 모르면 안내에 글자 None 이 찍히지 않게 코드로 쓴다
    label = division or f'법정동 코드 {code}'
    if ri:
        notes.append(note('범위', f"'{region.name}': 리 단위 추이는 네이버가 주지 않아 {label} 추이입니다"))
    elif at_spot:
        notes.append(note('범위', f"'{region.name}' 자리의 법정동({label}) 추이입니다"))
    return code, division, notes


@app.command('region-trend')
def trend_command(
    query: Annotated[
        str | None,
        typer.Argument(help=f'동·구 이름 (예: 역삼동, 강남구) 또는 {NATIONWIDE_NAME}. 역·주소·단지면 그 자리의 법정동. --lat/--lng 를 주면 생략')
    ] = None,
    lat: Annotated[float | None, typer.Option(help='위도 (그 자리의 법정동)')] = None,
    lng: Annotated[float | None, typer.Option(help='경도 (그 자리의 법정동)')] = None,
    trade: Annotated[
        str,
        typer.Option('--trade', help=f"거래 유형: {', '.join(SALE_JEONSE_CODE_BY_NAME)} (네이버가 월세 추이는 주지 않는다)")
    ] = '매매',
    period: Annotated[
        str,
        typer.Option('--period', help=f"기간: {', '.join(TREND_PERIOD_BY_NAME)}")
    ] = '1년',
    pyeong_range: Annotated[
        int | None,
        typer.Option('--pyeong-range', help=f"평형대 하한 (평): {', '.join(map(str, TREND_PYEONG_RANGES))}. 30 이면 30~40평. 기본 전체")
    ] = None,
    pretty: PrettyOption = None,
) -> None:
    """동네 아파트 주간 추이: 매물 수·평균 평당 호가(만원)·실거래 건수. 오피스텔·빌라 추이는 네이버가 주지 않는다 (추이 요청 3회 + 지역 이름을 찾는 요청).

    전국은 지역을 찾지 않고 네이버 홈의 전국(시·도 전체) 추이를 그대로 준다.

    예: jibsa naver region-trend 역삼동 --trade 전세 --period 3년 --pyeong-range 30
    예: jibsa naver region-trend 전국
    """
    require_location(query, lat, lng)
    trade = check_choice(trade, SALE_JEONSE_CODE_BY_NAME, '--trade')
    period = check_choice(period, TREND_PERIOD_BY_NAME, '--period')
    if pyeong_range is not None:
        pyeong_range = check_choice(pyeong_range, TREND_PYEONG_RANGES, '--pyeong-range')

    with handle_errors(SOURCE), NaverClient() as client:
        division: str | None
        notes: list[str]
        # 좌표를 함께 주면 좌표가 이름보다 앞서(`resolve_location`) '전국' 도 이름으로 쓰지 않는다
        if query is not None and query.strip() == NATIONWIDE_NAME and lat is None and lng is None:
            code, division, notes = NATIONWIDE_CODE, NATIONWIDE_NAME, []
        else:
            code, division, notes = _trend_district(client, query, lat, lng)
        trend = get_district_trend(client, code, trade_type=trade, period=period, pyeong_range=pyeong_range)
        if trend.trade_count_trend is not None:
            # 거래는 계약 주에 세어지는데 신고가 계약 뒤 30일 안이라 최근 주일수록 덜 모였다. 안내가 없으면 줄어드는 끝을
            # 거래가 줄었다고 전했다 (2026-11-11 LLM 사용 시험·실측: 마포구 6개월 주간 거래 19·13·6·0, latest 0)
            notes.append(note(
                '참고',
                '실거래는 계약 뒤 30일 안에 신고해 최근 4주쯤의 trade_count_trend 는 신고가 덜 모여 적게 나옵니다 '
                '(마지막 주 0건도 거래가 없었다는 뜻이 아닐 수 있습니다). 거래 흐름은 한 달 넘게 지난 주로 보세요',
            ))
        emit(trend, pretty, notes=notes, head={'legal_division': division})
