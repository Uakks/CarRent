from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import NotAuthenticated

from .rate_limits import rate_limit


class RateLimitScopeTests(SimpleTestCase):
    def make_request(self, user_id=None, ip="127.0.0.1"):
        return SimpleNamespace(
            user=SimpleNamespace(pk=user_id, is_authenticated=user_id is not None),
            META={"REMOTE_ADDR": ip},
            method="GET",
            resolver_match=None,
        )

    @override_settings(RATE_LIMIT_REDIS_URL="redis://127.0.0.1/0")
    @patch("apps.abstracts.rate_limits.redis_client")
    def test_user_or_ip_separates_accounts_and_uses_ip_for_guests(self, redis_client):
        redis_client.return_value.eval.return_value = 1
        check = rate_limit(scope="user_or_ip", requests=1, period="second")(
            lambda view, request: None
        )
        with patch("apps.abstracts.rate_limits.time.time", return_value=120):
            check(None, self.make_request("first"))
            check(None, self.make_request("first", ip="127.0.0.2"))
            check(None, self.make_request("second"))
            check(None, self.make_request())
            check(None, self.make_request(ip="127.0.0.2"))

        buckets = [
            call.args[2] for call in redis_client.return_value.eval.call_args_list
        ]
        self.assertEqual(buckets[0], buckets[1])
        self.assertEqual(len(set(buckets)), 4)

    def test_user_limit_requires_an_authenticated_user(self):
        check = rate_limit(scope="user", requests=1)(lambda view, request: None)
        with self.assertRaises(NotAuthenticated):
            check(None, self.make_request())
