from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone


class AccountFlowTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.session_url = "/api/auth/session/"
        self.profile_url = "/api/profile/"

    def csrf(self):
        return {"X-CSRFToken": self.client.cookies["csrftoken"].value}

    def exchange(self, uid, email, verified=False):
        self.client.get(self.session_url)
        with patch("accounts.views.verify_identity", return_value=(uid, email, verified)):
            return self.client.post(
                self.session_url, {"idToken": "test-token"},
                content_type="application/json", headers=self.csrf(),
            )

    def test_session_profile_and_logout(self):
        self.assertEqual(self.client.get(self.profile_url).status_code, 401)
        signup = self.exchange("first", "first@example.com")
        self.assertEqual(signup.status_code, 200)
        self.assertFalse(signup.json()["account"]["onboardingComplete"])
        self.assertFalse(signup.json()["account"]["emailVerified"])

        update = {"username": "Mary", "phone": "+254 700 000 000", "onboardingComplete": True}
        denied = self.client.patch(self.profile_url, update, content_type="application/json")
        self.assertEqual(denied.status_code, 403)
        saved = self.client.patch(
            self.profile_url, update, content_type="application/json", headers=self.csrf(),
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["account"]["username"], "Mary")
        self.assertTrue(self.client.get(self.session_url).json()["account"]["onboardingComplete"])

        logout = self.client.delete(self.session_url, headers=self.csrf())
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.client.get(self.profile_url).status_code, 401)

    def test_same_email_with_different_uid_does_not_claim_profile(self):
        self.exchange("first", "shared@example.com")
        self.client.patch(
            self.profile_url, {"username": "First"},
            content_type="application/json", headers=self.csrf(),
        )
        self.client.delete(self.session_url, headers=self.csrf())
        second = self.exchange("second", "shared@example.com")
        self.assertEqual(second.json()["account"]["username"], "")
        self.assertEqual(get_user_model().objects.count(), 2)

    def test_skip_persists_and_profile_can_be_edited_later(self):
        self.exchange("first", "first@example.com")
        skipped = self.client.patch(
            self.profile_url, {"onboardingComplete": True},
            content_type="application/json", headers=self.csrf(),
        )
        self.assertTrue(skipped.json()["account"]["onboardingComplete"])
        saved = self.client.patch(
            self.profile_url, {"username": "Mary"},
            content_type="application/json", headers=self.csrf(),
        )
        self.assertEqual(saved.json()["account"]["username"], "Mary")
        self.assertTrue(saved.json()["account"]["onboardingComplete"])

    def test_verified_identity_updates_existing_session(self):
        self.exchange("first", "first@example.com")
        verified = self.exchange("first", "first@example.com", verified=True)
        self.assertTrue(verified.json()["account"]["emailVerified"])
        self.assertTrue(self.client.get(self.session_url).json()["account"]["emailVerified"])
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_profile_change_limits(self):
        self.exchange("first", "first@example.com")

        def update(**fields):
            return self.client.patch(
                self.profile_url, fields, content_type="application/json", headers=self.csrf(),
            )

        now = timezone.now()
        with patch("accounts.views.timezone.now", return_value=now):
            initial = update(username="Mary", phone="100")
            self.assertEqual(initial.json()["account"]["usernameChangesRemaining"], 3)
            self.assertEqual(initial.json()["account"]["phoneChangesRemaining"], 2)
            for username in ("Mary A", "Mary B", "Mary C"):
                self.assertEqual(update(username=username).status_code, 200)
            self.assertEqual(update(username="Mary C").json()["account"]["usernameChangesRemaining"], 0)
            self.assertEqual(update(username="Mary D").status_code, 429)
            self.assertEqual(update(phone="200").json()["account"]["phoneChangesRemaining"], 1)
            self.assertEqual(update(phone="300").json()["account"]["phoneChangesRemaining"], 0)
            self.assertEqual(update(phone="400").status_code, 429)

        with patch("accounts.views.timezone.now", return_value=now + timedelta(days=7)):
            self.assertEqual(update(phone="400").json()["account"]["phoneChangesRemaining"], 1)
            self.assertEqual(update(username="Mary D").status_code, 429)

    def test_admin_link_and_access_follow_django_role(self):
        regular = self.exchange("first", "first@example.com")
        self.assertFalse(regular.json()["account"]["isSuperuser"])
        self.assertRedirects(
            self.client.get("/admin/"), "/admin/login/?next=/admin/",
        )

        get_user_model().objects.filter(username="firebase:first").update(
            is_staff=True, is_superuser=True,
        )
        session = self.client.get(self.session_url)
        self.assertTrue(session.json()["account"]["isSuperuser"])
        self.assertContains(self.client.get("/admin/"), "Root Website administration")
