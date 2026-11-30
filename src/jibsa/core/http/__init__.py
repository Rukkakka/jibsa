"""HTTP 클라이언트 바탕 모듈 모음.

`client.py` 는 `BaseHTTPClient`, `errors.py` 는 HTTP 에러 응답을 에러 문구로 만드는 함수, `retry.py` 는 재시도 판정과 Retry-After 를
다룬다. 이 `__init__` 은 순환 import 를 막으려고 아무것도 다시 내보내지 않는다. 하위 모듈에서 바로 가져온다.
"""
