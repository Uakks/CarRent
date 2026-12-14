from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from redis.exceptions import ConnectionError as RedisConnectionError

from .models import CustomUser


@override_settings(CELERY_TASK_ALWAYS_EAGER=True, RATE_LIMIT_REDIS_URL=None)
class EmailOTPTests(TestCase):
    def setUp(self) -> None:
        self.user = CustomUser.objects.create_user('renter@example.test')
        self.request_url = reverse('user-otp-request')
        self.verify_url = reverse('user-otp-verify')

    @patch('apps.users.otp._redis')
    @patch('apps.users.otp.secrets.randbelow', return_value=42)
    def test_request_and_verify_code(self, random_code, redis_client) -> None:
        redis = redis_client.return_value
        redis.set.side_effect = [True, True, False]
        redis.eval.side_effect = [1, 0]

        data = {'email': self.user.email}
        self.assertEqual(self.client.post(self.request_url, data).status_code, 204)
        self.assertEqual(self.client.post(self.request_url, data).status_code, 204)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn('00000042', mail.outbox[0].body)
        self.assertNotIn('00000042', redis.set.call_args_list[1].args[1])
        self.assertEqual(redis.set.call_args_list[1].kwargs, {'ex': 300, 'nx': True})

        data['code'] = '00000042'
        verification = self.client.post(self.verify_url, data)
        self.assertEqual(verification.status_code, 200)
        headers = {'HTTP_AUTHORIZATION': f'JWT {verification.json()["access"]}'}
        self.assertEqual(self.client.get(reverse('user-me'), **headers).status_code, 200)
        self.assertEqual(self.client.post(self.verify_url, data).status_code, 400)

    @patch('apps.users.otp._redis')
    def test_unknown_and_privileged_emails_do_not_receive_codes(self, redis_client) -> None:
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        redis = redis_client.return_value

        for email in (self.user.email, 'unknown@example.test'):
            with self.subTest(email=email):
                data = {'email': email}
                self.assertEqual(self.client.post(self.request_url, data).status_code, 204)
                data['code'] = '00000042'
                self.assertEqual(self.client.post(self.verify_url, data).status_code, 400)

        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(redis.set.call_count, 2)
        redis.eval.assert_not_called()

    @patch('apps.users.otp._redis')
    def test_redis_outage_cannot_issue_tokens(self, redis_client) -> None:
        redis = redis_client.return_value
        redis.eval.side_effect = RedisConnectionError()
        data = {'email': self.user.email, 'code': '00000042'}
        self.assertEqual(self.client.post(self.verify_url, data).status_code, 503)
