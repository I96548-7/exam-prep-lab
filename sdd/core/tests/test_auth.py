from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()

PASSWORD = "StrongPass123!"


class RegistrationTests(TestCase):
    def test_register_creates_user_and_redirects_to_login(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newuser",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
        self.assertRedirects(response, reverse("login"))
        self.assertTrue(User.objects.filter(username="newuser").exists())

    def test_register_rejects_mismatched_passwords(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newuser",
                "password1": PASSWORD,
                "password2": "AnotherPass123!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_register_rejects_weak_password(self):
        response = self.client.post(
            reverse("register"),
            {"username": "newuser", "password1": "123", "password2": "123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password=PASSWORD)

    def test_login_redirects_to_topics(self):
        response = self.client.post(
            reverse("login"),
            {"username": "alice", "password": PASSWORD},
        )
        self.assertRedirects(response, reverse("core:topics"))
        self.assertEqual(
            int(self.client.session["_auth_user_id"]), self.user.pk
        )

    def test_login_with_wrong_credentials_shows_error(self):
        response = self.client.post(
            reverse("login"),
            {"username": "alice", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        self.assertTrue(response.context["form"].errors)

    def test_logout_redirects_to_login(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("logout"))
        self.assertEqual(response.status_code, 405)


class AccessControlTests(TestCase):
    def test_anonymous_user_redirected_to_login(self):
        for url in (
            reverse("core:home"),
            reverse("core:topics"),
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            parsed = urlparse(response.url)
            self.assertEqual(parsed.path, reverse("login"))
            self.assertEqual(parse_qs(parsed.query)["next"], [url])

    def test_authenticated_user_can_open_topics(self):
        user = User.objects.create_user("bob", password=PASSWORD)
        self.client.force_login(user)
        response = self.client.get(reverse("core:topics"))
        self.assertEqual(response.status_code, 200)
