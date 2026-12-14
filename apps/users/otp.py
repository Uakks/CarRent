import secrets

from django.conf import settings
from django.utils.crypto import salted_hmac
from redis import Redis

from apps.abstracts.rate_limits import redis_client

from .models import CustomUser

CODE_TTL = 300
CODE_ATTEMPTS = 5
REQUEST_COOLDOWN = 60

# A single Redis operation spends an attempt or consumes a valid code.
VERIFY_CODE = """
local value = redis.call('GET', KEYS[1])
if not value then return 0 end
local digest, attempts = string.match(value, '^([0-9a-f]+):(%d+)$')
if not attempts or tonumber(attempts) == 0 then return 0 end
local valid = digest == ARGV[1]
local remaining = valid and 0 or tonumber(attempts) - 1
redis.call('SET', KEYS[1], digest .. ':' .. remaining, 'KEEPTTL')
return valid and 1 or 0
"""


def _redis() -> Redis:
    return redis_client(settings.REDIS_CACHE_URL)


def _digest(purpose: str, value: str) -> str:
    return salted_hmac(f'carrent.otp.{purpose}', value, algorithm='sha256').hexdigest()


def _challenge_key(user: CustomUser) -> str:
    account = _digest('account', f'{user.pk}:{user.email}')
    return f'carrent:otp:challenge:{account}'


def eligible_otp_user(email: str) -> CustomUser | None:
    return CustomUser.objects.filter(
        email=email, is_active=True, deleted_at__isnull=True,
        is_staff=False, is_superuser=False,
    ).first()


def reserve_otp_request(email: str) -> bool:
    key = f'carrent:otp:request:{_digest("email", email)}'
    return bool(_redis().set(key, '1', ex=REQUEST_COOLDOWN, nx=True))


def create_otp(user: CustomUser) -> str | None:
    code = f'{secrets.randbelow(100_000_000):08d}'
    key = _challenge_key(user)
    digest = _digest(key, code)
    if _redis().set(key, f'{digest}:{CODE_ATTEMPTS}', ex=CODE_TTL, nx=True):
        return code
    return None


def verify_otp(user: CustomUser, code: str) -> bool:
    key = _challenge_key(user)
    return bool(_redis().eval(VERIFY_CODE, 1, key, _digest(key, code)))
