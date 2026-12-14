import json
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.cache import cache
from redis import Redis, RedisError

PREFERENCE_LIST_TTL = 300
MATCHES_RESULT_TTL = 300
SUMMARY_TTL = 600


def _user_version_key(user_id: UUID | str) -> str:
    return f"matching:user:{user_id}:version"


def _preference_version_key(preference_id: UUID | str) -> str:
    return f"matching:pref:{preference_id}:version"


def get_user_cache_version(user_id: UUID | str) -> int:
    key = _user_version_key(user_id)
    try:
        version = cache.get(key)
        if version is None:
            version = 1
            cache.set(key, version, timeout=None)
        return int(version)
    except Exception:
        return 1


def get_preference_cache_version(preference_id: UUID | str) -> int:
    key = _preference_version_key(preference_id)
    try:
        version = cache.get(key)
        if version is None:
            version = 1
            cache.set(key, version, timeout=None)
        return int(version)
    except Exception:
        return 1


def invalidate_user_preferences_cache(user_id: UUID | str) -> None:
    key = _user_version_key(user_id)
    try:
        version = cache.get(key)
        cache.set(key, (int(version) + 1) if version is not None else 2, timeout=None)
    except Exception:
        pass


def invalidate_preference_matches_cache(preference_id: UUID | str) -> None:
    key = _preference_version_key(preference_id)
    try:
        version = cache.get(key)
        cache.set(key, (int(version) + 1) if version is not None else 2, timeout=None)
        cache.delete(preference_summary_key(preference_id))
    except Exception:
        pass


def user_preferences_list_key(
    user_id: UUID | str, lang: str, page: str, page_size: str
) -> str:
    ver = get_user_cache_version(user_id)
    return f"matching:user:{user_id}:v{ver}:prefs:{lang}:p{page}:s{page_size}"


def preference_matches_key(
    preference_id: UUID | str,
    lang: str,
    page: str,
    page_size: str,
    starts_at: str = "",
    ends_at: str = "",
) -> str:
    ver = get_preference_cache_version(preference_id)
    return (
        f"matching:pref:{preference_id}:v{ver}:matches:{lang}:"
        f"p{page}:s{page_size}:from:{starts_at}:to:{ends_at}"
    )


def preference_summary_key(preference_id: UUID | str) -> str:
    return f"matching:pref:{preference_id}:summary"


def safe_cache_get(key: str) -> Any:
    try:
        return cache.get(key)
    except Exception:
        return None


def safe_cache_set(key: str, value: Any, timeout: int = MATCHES_RESULT_TTL) -> None:
    try:
        cache.set(key, value, timeout=timeout)
    except Exception:
        pass


def publish_matching_event(event_type: str, payload: dict[str, Any]) -> None:
    """Publish a real-time matching event to Redis Pub/Sub when Redis is configured."""
    redis_url = getattr(settings, "REDIS_CACHE_URL", None)
    if not redis_url or getattr(settings, "RATE_LIMIT_REDIS_URL", None) is None:
        return
    try:
        client = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        message = json.dumps({"event": event_type, "payload": payload}, default=str)
        client.publish("carrent:matching:events", message)
    except RedisError:
        pass
