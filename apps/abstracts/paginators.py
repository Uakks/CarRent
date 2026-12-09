from rest_framework.pagination import CursorPagination, LimitOffsetPagination, PageNumberPagination
from rest_framework.response import Response


class CustomPageNumberPagination(PageNumberPagination):
    page_size, page_size_query_param, max_page_size = 20, "page_size", 100

    def get_paginated_response(self, data):
        return Response({
            "count": self.page.paginator.count, "pages": self.page.paginator.num_pages,
            "page": self.page.number, "next": self.get_next_link(),
            "previous": self.get_previous_link(), "results": data,
        })


class CustomLimitOffsetPagination(LimitOffsetPagination):
    default_limit, max_limit = 20, 100


class CustomCursorPagination(CursorPagination):
    page_size, page_size_query_param, max_page_size = 20, "page_size", 100
    ordering = "-created_at"