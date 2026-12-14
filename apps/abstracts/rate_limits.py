import hashlib
import math
import time
from collections.abc import Callable
from functools import lru_cache, wraps
from typing import Any, TypeVar, cast

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from redis import Redis, RedisError
from rest_framework.exceptions import APIException, NotAuthenticated, Throttled
from rest_framework.request import Request

Method = TypeVar("Method", bound=Callable[..., Any])

WINDOW_SECONDS = {"second": 1, "seconds": 1, "minute": 60}
INCREMENT_WINDOW = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return count
"""


class RateLimitUnavailable(APIException):
    status_code = 503
    default_detail = _("Rate limiting is temporarily unavailable")


@lru_cache(maxsize=4)
def redis_client(url: str) -> Redis:
    return Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)


def rate_limit(
    *, scope: str, requests: int, period: str = "minute"
) -> Callable[[Method], Method]:
    if scope not in {"user", "ip", "user_or_ip"}:
        raise ValueError("Invalid rate limit scope")
    if period not in WINDOW_SECONDS or not isinstance(requests, int) or requests < 1:
        raise ValueError("Specify a positive request count per second or minute")
    window_seconds = WINDOW_SECONDS[period]

    def decorate(method: Method) -> Method:
        @wraps(method)
        def limited(view: object, request: Request, *args: Any, **kwargs: Any) -> Any:
            ip = request.META.get("REMOTE_ADDR", "unknown")
            if scope != "ip" and request.user.is_authenticated:
                identity = f"user:{request.user.pk}"
            elif scope == "user":
                raise NotAuthenticated()
            else:
                identity = f"ip:{ip}"

            if settings.RATE_LIMIT_REDIS_URL:
                match = request.resolver_match
                endpoint = match.view_name if match else type(view).__name__
                policy = f"{method.__module__}.{method.__qualname__}"
                bucket = (
                    f"{endpoint}:{request.method}:{policy}:{scope}:{window_seconds}:{identity}"
                )
                digest = hashlib.sha256(bucket.encode()).hexdigest()
                now = time.time()
                window = int(now // window_seconds)
                key = f"carrent:rate-limit:{digest}:{window}"
                try:
                    count = redis_client(settings.RATE_LIMIT_REDIS_URL).eval(
                        INCREMENT_WINDOW,
                        1,
                        key,
                        window_seconds * 2,
                    )
                except RedisError as exc:
                    raise RateLimitUnavailable() from exc
                if count > requests:
                    raise Throttled(wait=math.ceil((window + 1) * window_seconds - now))
            return method(view, request, *args, **kwargs)

        return cast(Method, limited)

    return decorate
