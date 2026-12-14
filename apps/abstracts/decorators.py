# Python modules
from functools import wraps
from typing import (
    Any,
    Callable,
    Optional,
    Type,
    TypeVar,
)
from uuid import UUID

# Django modules
from django.db.models import (
    Manager,
    Model,
    QuerySet,
)
from django.utils.translation import gettext
from django_ratelimit.core import get_usage

# Django REST Framework
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import Serializer
from rest_framework.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
    HTTP_429_TOO_MANY_REQUESTS,
)


T = TypeVar("T", bound=Model)

WRITE_METHODS = (
    "POST",
    "PUT",
    "PATCH",
)


def _parse_uuid(value: Any) -> Optional[UUID]:
    """Return UUID object from the value or None if the value is not a valid UUID."""
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def validate_serializer_data(
    serializer_class: Type[Serializer],
    many: bool = False,
) -> Callable:
    """
    Decorator to preprocess the request data validation.

    Validates request.data for POST/PUT/PATCH and request.query_params
    for other methods. Puts "serializer" and "validated_data" into kwargs.
    If "object" is in kwargs (see find_queryset_object_by_query_pk),
    the serializer is bound to that instance.
    """

    def decorator(
        func: Callable[..., DRFResponse],
    ) -> Callable[..., DRFResponse]:

        @wraps(func)
        def wrapper(
            self: Any,
            request: DRFRequest,
            *args: tuple[Any, ...],
            **kwargs: dict[str, Any],
        ) -> DRFResponse:
            """Validate the request data using the provided serializer class."""
            local_context: dict[str, Any] = {"request": request}

            if request.method in WRITE_METHODS:
                data: Any = request.data
            else:
                data = request.query_params

            if "pk" in kwargs:
                local_context["pk"] = kwargs["pk"]

            if "object" in kwargs:
                local_context["object"] = kwargs["object"]

            serializer: Serializer = serializer_class(
                instance=local_context.get("object"),
                data=data,
                context=local_context,
                many=many,
                partial=request.method == "PATCH",
            )
            if not serializer.is_valid():
                return DRFResponse(
                    data=serializer.errors,
                    status=HTTP_400_BAD_REQUEST,
                )

            kwargs["validated_data"] = serializer.validated_data.copy()
            kwargs["serializer"] = serializer
            return func(self, request, *args, **kwargs)

        return wrapper

    return decorator


def find_queryset_object_by_query_pk(
    queryset: QuerySet[T] | Manager[T],
    entity_name: str,
) -> Callable:
    """
    Decorator to find a not deleted object by its UUID primary key in the queryset.

    Puts the found object into kwargs["object"].

    - queryset: Base queryset (or manager) to search in.
    - entity_name: The name of the entity which will be used in the error message.
    """

    def decorator(
        func: Callable[..., DRFResponse],
    ) -> Callable[..., DRFResponse]:

        @wraps(func)
        def wrapper(
            self: Any,
            request: DRFRequest,
            *args: tuple[Any, ...],
            **kwargs: dict[str, Any],
        ) -> DRFResponse:
            """Pass the object to the view, or return a 400/404 response."""
            pk: Optional[Any] = kwargs.get("pk", None)
            if not pk:
                return DRFResponse(
                    data={
                        "details": [
                            gettext("%(entity)s ID is required.")
                            % {"entity": gettext(entity_name)}
                        ]
                    },
                    status=HTTP_400_BAD_REQUEST,
                )

            object_id: Optional[UUID] = _parse_uuid(pk)
            if object_id is None:
                return DRFResponse(
                    data={
                        "details": [
                            gettext("%(entity)s ID must be a valid UUID.")
                            % {"entity": gettext(entity_name)}
                        ]
                    },
                    status=HTTP_400_BAD_REQUEST,
                )

            try:
                kwargs["object"] = queryset.filter(deleted_at__isnull=True).get(
                    pk=object_id
                )
            except queryset.model.DoesNotExist:
                return DRFResponse(
                    data={
                        "details": [
                            gettext("%(entity)s with ID %(pk)s hasn't been found.")
                            % {
                                "entity": gettext(entity_name),
                                "pk": object_id,
                            }
                        ]
                    },
                    status=HTTP_404_NOT_FOUND,
                )
            except queryset.model.MultipleObjectsReturned:
                return DRFResponse(
                    data={
                        "details": [
                            gettext(
                                "Multiple %(entity)s objects returned for ID %(pk)s."
                            )
                            % {
                                "entity": gettext(entity_name),
                                "pk": object_id,
                            }
                        ]
                    },
                    status=HTTP_400_BAD_REQUEST,
                )

            return func(self, request, *args, **kwargs)

        return wrapper

    return decorator


def throttle(rate: str, key: str = "user_or_ip") -> Callable:
    """
    Decorator to limit requests via django-ratelimit.
    Returns 429 with the Retry-After header and the retry_after field.
    """

    def decorator(
        func: Callable[..., DRFResponse],
    ) -> Callable[..., DRFResponse]:
        group: str = f"{func.__module__}.{func.__qualname__}"

        @wraps(func)
        def wrapper(
            self: Any,
            request: DRFRequest,
            *args: tuple[Any, ...],
            **kwargs: dict[str, Any],
        ) -> DRFResponse:
            usage = get_usage(request, group=group, key=key, rate=rate, increment=True)
            if usage and usage["should_limit"]:
                retry_after: int = max(int(usage["time_left"]), 1)
                response = DRFResponse(
                    data={
                        "details": [gettext("Too many requests.")],
                        "retry_after": retry_after,
                    },
                    status=HTTP_429_TOO_MANY_REQUESTS,
                )
                response["Retry-After"] = str(retry_after)
                return response
            return func(self, request, *args, **kwargs)

        return wrapper

    return decorator
