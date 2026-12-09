from rest_framework.response import Response


class DRFResponseMixin:
    def get_drf_response(self, request, data, serializer_class, many=False, paginator=None, status_code=200):
        context = {"request": request, "view": self}
        if paginator is not None:
            page = paginator.paginate_queryset(data, request, view=self)
            return paginator.get_paginated_response(serializer_class(page, many=True, context=context).data)
        return Response(serializer_class(data, many=many, context=context).data, status=status_code)