# Python modules
from typing import (
    Any,
    Optional,
    Sequence,
)
from urllib.parse import (
    parse_qs,
    urlparse,
)

# Django REST Framework
from rest_framework.pagination import (
    CursorPagination,
    LimitOffsetPagination,
    PageNumberPagination,
)
from rest_framework.response import Response as DRFResponse
from rest_framework.utils.serializer_helpers import ReturnList


def _extract_cursor_token(link: Optional[str], param: str = "cursor") -> Optional[str]:
    """Return just the cursor token from the link (?cursor=...) for easier frontend handling."""
    if not link:
        return None
    query: dict[str, list[str]] = parse_qs(urlparse(link).query)
    values: Optional[list[str]] = query.get(param)
    return values[-1] if values else None


class CustomPageNumberPagination(PageNumberPagination):
    """
    Page number paginator (?page=2&page_size=20) for catalogues and lists.
    """

    DEFAULT_PAGE_SIZE = 20
    page_size_query_param = "page_size"
    page_query_param = "page"
    max_page_size = 100

    def __init__(self, page_size: int = DEFAULT_PAGE_SIZE) -> None:
        """Initialize with a page size limited by max_page_size."""
        self.page_size = min(page_size, self.max_page_size)
        super().__init__()

    def get_dict_response(self, data: ReturnList) -> dict[str, Any]:
        """Get paginated response as a dictionary with filled data."""
        return {
            "count": self.page.paginator.count,
            "pages": self.page.paginator.num_pages,
            "page": self.page.number,
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),
            "results": data,
        }

    def get_paginated_response(self, data: ReturnList) -> DRFResponse:
        """Overridden method to return a paginated response in the unified format."""
        return DRFResponse(
            data=self.get_dict_response(data),
        )


class CustomLimitOffsetPagination(LimitOffsetPagination):
    """
    Limit-offset paginator (?limit=10&offset=20) for offset-based tables.
    """

    default_limit = 10
    limit_query_param = "limit"
    offset_query_param = "offset"
    max_limit = 100

    def get_dict_response(self, data: ReturnList) -> dict[str, Any]:
        """Get paginated response as a dictionary with filled data."""
        return {
            "count": self.count,
            "limit": self.limit,
            "offset": self.offset,
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),
            "results": data,
        }

    def get_paginated_response(self, data: ReturnList) -> DRFResponse:
        """Overridden method to return a paginated response in the unified format."""
        return DRFResponse(
            data=self.get_dict_response(data),
        )


class CustomCursorPagination(CursorPagination):
    """
    Cursor paginator (?cursor=...) for feeds and histories.
    Makes a single SQL query without OFFSET and COUNT(*).
    """

    DEFAULT_PAGE_SIZE = 20
    page_size_query_param = "page_size"
    cursor_query_param = "cursor"
    max_page_size = 100

    def __init__(
        self,
        page_size: int = DEFAULT_PAGE_SIZE,
        ordering: str | Sequence[str] = "-created_at",
    ) -> None:
        """Initialize with a page size and ordering."""
        self.page_size = min(page_size, self.max_page_size)
        self.ordering = ordering
        super().__init__()

    def get_dict_response(self, data: ReturnList) -> dict[str, Any]:
        """Get paginated response as a dictionary with links and raw cursor tokens."""
        next_link: Optional[str] = self.get_next_link()
        previous_link: Optional[str] = self.get_previous_link()
        return {
            "page_size": self.get_page_size(self.request),
            "next": next_link,
            "previous": previous_link,
            "next_cursor": _extract_cursor_token(
                link=next_link,
                param=self.cursor_query_param,
            ),
            "previous_cursor": _extract_cursor_token(
                link=previous_link,
                param=self.cursor_query_param,
            ),
            "results": data,
        }

    def get_paginated_response(self, data: ReturnList) -> DRFResponse:
        """Overridden method to return a paginated response in the unified format."""
        return DRFResponse(
            data=self.get_dict_response(data),
        )
