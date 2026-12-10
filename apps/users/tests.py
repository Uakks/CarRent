from django.test import TestCase
from django.urls import reverse

from .models import CustomUser


class ArchivedAccountJWTTests(TestCase):
    def test_archive_blocks_existing_access_and_refresh_tokens(self):
        password = 'Account-archive-test-45'
        user = CustomUser.objects.create_user('archived@example.test', password)
        credentials = {'email': user.email, 'password': password}
        response = self.client.post(reverse('token_obtain_pair'), credentials)
        self.assertEqual(response.status_code, 200)
        tokens = response.json()
        headers = {'HTTP_AUTHORIZATION': f'JWT {tokens["access"]}'}
        self.assertEqual(self.client.get(reverse('user-me'), **headers).status_code, 200)
        self.assertEqual(self.client.delete(reverse('user-detail', args=[user.pk]), **headers).status_code, 204)

        self.assertEqual(self.client.get(reverse('user-me'), **headers).status_code, 401)
        self.assertEqual(self.client.post(reverse('token_refresh'), {'refresh': tokens['refresh']}).status_code, 401)
        self.assertEqual(self.client.post(reverse('token_obtain_pair'), credentials).status_code, 401)
