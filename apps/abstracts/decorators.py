import uuid
from functools import wraps

from django.utils.translation import gettext as _
from django_ratelimit.core import get_usage
from rest_framework.response import Response


def throttle(rate, key="user_or_ip"):
    def decorator(func):
        group = f"{func.__module__}.{func.__qualname__}"

        @wraps(func)
        def wrapper(self, request, *args, **kwargs):
            usage = get_usage(request, group=group, key=key, rate=rate, increment=True)
            if usage and usage["should_limit"]:
                retry_after = max(int(usage["time_left"]), 1)
                response = Response({"detail": _("Too many requests."), "retry_after": retry_after}, status=429)
                response["Retry-After"] = str(retry_after)
                return response
            return func(self, request, *args, **kwargs)
        return wrapper
    return decorator


def find_queryset_object_by_query_pk(queryset, entity_name):
    def decorator(func):
        @wraps(func)
        def wrapper(self, request, *args, **kwargs):
            try:
                pk = uuid.UUID(str(kwargs.get("pk")))
            except ValueError:
                return Response({"detail": _("Invalid %(entity)s id.") % {"entity": entity_name}}, status=400)
            obj = queryset.all().filter(pk=pk).first()
            if obj is None:
                return Response({"detail": _("%(entity)s not found.") % {"entity": entity_name}}, status=404)
            kwargs["requested_object"] = obj
            return func(self, request, *args, **kwargs)
        return wrapper
    return decorator


def validate_serializer_data(serializer_class, source="data"):
    def decorator(func):
        @wraps(func)
        def wrapper(self, request, *args, **kwargs):
            data = request.query_params.dict() if source == "query_params" else request.data
            serializer = serializer_class(
                instance=kwargs.get("requested_object"), data=data,
                partial=request.method == "PATCH", context={"request": request, "view": self},
            )
            if not serializer.is_valid():
                return Response(serializer.errors, status=400)
            kwargs["serializer"] = serializer
            return func(self, request, *args, **kwargs)
        return wrapper
    return decorator