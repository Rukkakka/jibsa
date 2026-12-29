"""피터팬 상세 페이지 HTML 읽기.

웹·앱이 쓰는 JSON 상세 API 는 없고 (2026-12-23 실측), 페이지 안의 `var aptInfo = {...};` 가 매물 데이터다. aptInfo 에는 집주인 이름·
전화번호, 호수, 번지, 좌표, 설명 본문 같은 값이 들어 있어 정해 둔 칸(`INFO_FIELDS`)만 꺼내고 원본 dict 는 어디에도 남기지 않는다.
상세 표(`div.detail-table-row`)는 웹이 보여 주는 글자 그대로 읽는다 (관리비·입주가능일처럼 aptInfo 에 없는 글자가 있다).
"""
import html as htmllib
import json
import re
from html.parser import HTMLParser

from jibsa.providers.peterpanz.api.models.response.listing import (
    PeterpanzDetailRowModel,
    PeterpanzHouseResponseModel,
    PeterpanzListingInfoModel,
)

from typing import Any


class PeterpanzPageParseError(ValueError):
    """상세 페이지에서 aptInfo 를 찾지 못했거나 읽지 못한 것 (구조 변경). CLI 가 `PARSE_ERROR` 로 낸다. 메시지에 HTML 내용을 넣지 않는다."""


# aptInfo 에서 꺼내는 칸의 원래 키 이름 (`PeterpanzListingInfoModel` 의 칸과 같다). 개인정보가 든 칸은 넣지 않는다
INFO_FIELDS: tuple[str, ...] = (
    'hidx',
    'status',
    'contract_type',
    'trade_type',
    'building_type',
    'building_type_text',
    'room_type',
    'subject',
    'deposit',
    'monthly_fee',
    'maintenance_cost',
    'real_size',
    'supplied_size',
    'floor_type',
    'floor_text',
    'floors',
    'bedroom_count',
    'bathroom_count',
    'direction',
    'directionBaseName',
    'have_elevator',
    'have_parking_lot',
    'total_parking_space',
    'move_text',
    'live_start_date',
    'building_date',
    'building_date_type_name',
    'lawUsageName',
    'sido',
    'sigungu',
    'dong',
    'apt_id',
    'household',
    'aptDong',
    'illegal_building',
)
# 읽는 표의 절 제목. 다른 곳에 같은 클래스가 생겨도 중개사 정보가 섞이지 않게 이 세 절의 행만 남긴다 (2026-12-23 실측: 22행 모두 이 세 절).
# 절 제목(h3.detail-title)이 아닌 제목이 시작되면 그 뒤 행은 세 절 밖으로 본다 (2026-12-24 실측: 시설정보 뒤에 '주변학교'·'상세설명' 제목이 온다)
DETAIL_SECTIONS: frozenset[str] = frozenset({'거래정보', '매물정보', '시설정보'})
HEADING_TAGS: frozenset[str] = frozenset({'h1', 'h2', 'h3', 'h4', 'h5', 'h6'})
APT_INFO_PREFIX: str = 'var aptInfo = '
# 거래 완료·비공개 매물은 aptInfo 가 없고 제목으로만 알린다 (2026-12-23 실측: 둘 다 200)
TITLE_STATUSES: tuple[tuple[str, str], ...] = (
    ('거래가 완료된 매물입니다', 'COMPLETED'),
    ('비공개 처리된 매물입니다', 'PRIVATE'),
)
TITLE_PATTERN: re.Pattern[str] = re.compile(r'<title>(.*?)</title>', re.DOTALL)


class DetailTableParser(HTMLParser):
    """상세 표를 읽는다. div 가 겹쳐 있어 div 깊이를 세어 행·th·td 의 끝을 찾는다.

    `<img>`·`<br>` 같은 끝 태그 없는 태그는 div 가 아니라 깊이에 영향이 없다.
    절은 `h3.detail-title` 이 끝날 때 정하고 다른 제목이 시작되면 비운다.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[PeterpanzDetailRowModel] = []
        self._depth: int = 0
        self._section: str | None = None
        self._title_parts: list[str] | None = None
        self._row_depth: int | None = None
        self._cell: str | None = None
        self._cell_depth: int = 0
        self._label: list[str] = []
        self._texts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = set((dict(attrs).get('class') or '').split()) if tag in ('div', 'h3') else set()
        if tag == 'h3' and 'detail-title' in classes:
            self._title_parts = []
        elif tag in HEADING_TAGS:
            if self._row_depth is None:
                self._section = None
        elif tag == 'div':
            self._depth += 1
            if self._row_depth is None:
                if 'detail-table-row' in classes:
                    self._row_depth = self._depth
                    self._label = []
                    self._texts = []
            elif self._cell is None:
                if 'detail-table-th' in classes:
                    self._cell = 'th'
                    self._cell_depth = self._depth
                elif 'detail-table-td' in classes:
                    self._cell = 'td'
                    self._cell_depth = self._depth

    def handle_endtag(self, tag: str) -> None:
        if tag == 'h3' and self._title_parts is not None:
            self._section = ' '.join(self._title_parts)
            self._title_parts = None
        elif tag == 'div':
            if self._cell is not None and self._depth == self._cell_depth:
                self._cell = None
            elif self._row_depth is not None and self._depth == self._row_depth:
                self._finish_row()
            self._depth -= 1

    def handle_data(self, data: str) -> None:
        piece = ' '.join(data.split())
        if not piece:
            return
        if self._title_parts is not None:
            self._title_parts.append(piece)
        elif self._cell == 'th':
            self._label.append(piece)
        elif self._cell == 'td':
            self._texts.append(piece)

    def _finish_row(self) -> None:
        self._row_depth = None
        if self._section in DETAIL_SECTIONS:
            self.rows.append(PeterpanzDetailRowModel(section=self._section, label=' '.join(self._label), texts=self._texts))


def parse_house_html(html: str, hidx: int) -> PeterpanzHouseResponseModel:
    """상세 페이지 HTML 에서 상태·정해 둔 aptInfo 칸·상세 표를 읽는다.

    거래 완료·비공개 제목이면 aptInfo 를 읽지 않고 상태만 돌려준다. 그 밖에는 `var aptInfo = ` 뒤의 JSON 객체 하나를 읽는다
    (`};` 를 정규식으로 찾지 않는다. 설명 글에 들어갈 수 있다).

    Raises:
        PeterpanzPageParseError: aptInfo 를 찾지 못했거나 JSON 으로 읽지 못했을 때 (구조 변경).
    """
    title_match = TITLE_PATTERN.search(html)
    if title_match is not None:
        title = htmllib.unescape(title_match.group(1)).strip()
        for prefix, status in TITLE_STATUSES:
            if title.startswith(prefix):
                return PeterpanzHouseResponseModel(status=status)
    start = html.find(APT_INFO_PREFIX)
    if start < 0:
        raise PeterpanzPageParseError(f'listing page {hidx}: aptInfo not found')
    try:
        data: Any = json.JSONDecoder().raw_decode(html, start + len(APT_INFO_PREFIX))[0]
    except ValueError:
        # JSONDecodeError 의 문서 칸에 페이지 전체가 있어 연결하지 않는다
        raise PeterpanzPageParseError(f'listing page {hidx}: aptInfo is not valid JSON') from None
    if not isinstance(data, dict):
        raise PeterpanzPageParseError(f'listing page {hidx}: aptInfo not found')
    picked = {key: data[key] for key in INFO_FIELDS if key in data}
    info = PeterpanzListingInfoModel.model_validate(picked)
    # 상세 표는 절 제목이 `DETAIL_SECTIONS` 안인 행만 남는다
    table = DetailTableParser()
    table.feed(html)
    table.close()
    return PeterpanzHouseResponseModel(status=info.status or None, info=info, rows=table.rows)
