from jibsa.core.result import with_notes

from .api.client import PeterpanzClient
from .service.common.models import PeterpanzListing
from .service.listing.detail import get_listing as _get_listing
from .service.listing.models.detail import PeterpanzListingDetail
from .service.listing.models.search import PeterpanzSearchResult
from .service.listing.search import search_listings as _search_listings
from .service.location.location import point_place, resolve_place
from .service.location.models import PeterpanzPlace


# 파이썬에서 부르는 정문 함수는 with_notes 로 감싸 결과 notes 에 못 읽은 날짜·뺀 빈 항목 안내를 넣는다.
# CLI 는 service 모듈의 감싸지 않은 함수를 쓴다 (core.result.with_notes)
get_listing = with_notes('peterpanz')(_get_listing)
search_listings = with_notes('peterpanz')(_search_listings)
