import html
import json
from collections.abc import Callable
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import UUID

from django.conf import settings
from django.core.cache import cache
from django.db.models import Model
from django.http import HttpRequest, HttpResponse
from django.utils import translation
from django.utils.cache import patch_vary_headers
from redis import RedisError

from apps.users.models import CustomUser


def language_code(code: str | None) -> str:
    family = (code or "").lower().replace("_", "-").split("-", 1)[0]
    allowed = {code for code, _name in settings.LANGUAGES}
    return family if family in allowed else settings.LANGUAGE_CODE


def preferred_language_key(user_id: UUID) -> str:
    return f"users:{user_id}:preferred-language"


def cache_preferred_language(user_id: UUID, value: str) -> None:
    try:
        cache.set(preferred_language_key(user_id), language_code(value), timeout=3600)
    except RedisError:
        pass


def preferred_language(user: CustomUser) -> str:
    try:
        saved = cache.get(preferred_language_key(user.pk))
    except RedisError:
        saved = None

    if saved is None:
        saved = user.preferred_language
        cache_preferred_language(user.pk, saved)
    return language_code(saved)


def request_language(request: HttpRequest) -> str:
    if code := translation.get_language_from_path(request.path_info):
        return language_code(code)
    if request.user.is_authenticated:
        return preferred_language(request.user)
    return language_code(translation.get_language_from_request(request))


def activate_user_language(request: HttpRequest, user: CustomUser) -> None:
    if getattr(request, "_language_user_id", None) != user.pk or not hasattr(
        request, "LANGUAGE_CODE"
    ):
        request.LANGUAGE_CODE = preferred_language(user)
        request._language_user_id = user.pk
    translation.activate(request.LANGUAGE_CODE)


class PreferredLanguageMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request.LANGUAGE_CODE = request_language(request)
        request._language_user_id = request.user.pk
        with translation.override(request.LANGUAGE_CODE):
            response = self.get_response(request)
        response.setdefault("Content-Language", request.LANGUAGE_CODE)
        patch_vary_headers(response, ("Accept-Language", "Cookie", "Authorization"))
        return response


def localized_value(obj: Model, field: str, language: str | None = None) -> str | None:
    selected = language_code(language or translation.get_language())
    for code in dict.fromkeys(
        (selected, settings.LANGUAGE_CODE, getattr(obj, "original_language", None))
    ):
        if code and (value := getattr(obj, f"{field}_{code}", None)):
            return value
    return None


class TranslationUnavailable(Exception):
    pass


def translate_text(text: str, source: str, target: str) -> str:
    if not text or source == target:
        return text
    if not settings.TRANSLATION_API_KEY:
        raise TranslationUnavailable("The translation service is not configured")

    request = Request(
        "https://translation.googleapis.com/language/translate/v2",
        data=json.dumps(
            {"q": text, "source": source, "target": target, "format": "text"}
        ).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": settings.TRANSLATION_API_KEY,
        },
    )
    try:
        with urlopen(request, timeout=10) as response:
            payload = json.load(response)
        result = payload["data"]["translations"][0]["translatedText"]
        if isinstance(result, str) and result.strip():
            return html.unescape(result)
    except (URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError):
        pass
    raise TranslationUnavailable(
        "The translation service could not translate this text"
    )
