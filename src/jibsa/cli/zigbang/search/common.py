"""직방 `jibsa zigbang search` 그룹 객체."""

import typer


search_app = typer.Typer(
    help=(
        '직방 장소 후보(locations), 역·학교·동·구 주변 아파트 단지(complexes)와 매물 찾기: 원룸·오피스텔·빌라(room), 아파트(apt), '
        '상가·사무실(store), 단기임대 서비스(stay). '
        '상세는 결과의 id 로 jibsa zigbang listing <id>'
    ),
    no_args_is_help=True,
)
