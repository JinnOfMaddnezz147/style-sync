import re

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from .models import User


class RegistrationAndRoleTests(TestCase):
    def test_self_registration_creates_customer_and_ignores_role_field(self):
        resp = self.client.post(reverse("register"), {
            "username": "nia", "password1": "Str0ng!pass9", "password2": "Str0ng!pass9", "role": "admin", "is_staff": "on", "is_superuser": "on"})
        self.assertRedirects(resp, reverse("profile_edit"))
        user = User.objects.get(username="nia")
        self.assertEqual(user.role, "customer")
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_superuser_and_admin_roles_get_staff_access(self):
        su = User.objects.create_superuser("root", password="pw12345!x")
        self.assertEqual(su.role, "admin")
        admin = User.objects.create_user("boss", password="pw12345!x", role="admin")
        self.assertTrue(admin.is_staff)
        pro = User.objects.create_user("pro", password="pw12345!x", role="professional")
        self.assertFalse(pro.is_staff)
        self.assertTrue(pro.is_salon_staff and not pro.is_customer)

    def test_login_redirects_by_role(self):
        for name, role, target in (("c", "customer", "dashboard"), ("p", "professional", "pro_dashboard"), ("a", "admin", "pro_dashboard")):
            User.objects.create_user(name, password="pw12345!x", role=role)
            resp = self.client.post(reverse("login"), {"username": name, "password": "pw12345!x"}, follow=True)
            self.assertEqual(resp.redirect_chain[-1][0], reverse(target), role)
            self.client.logout()

    def test_anonymous_users_are_sent_to_login(self):
        for name in ("dashboard", "profile_edit", "pro_dashboard", "manage_services"):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse("login"), resp.url)

    def test_logout_requires_post(self):
        User.objects.create_user("c", password="pw12345!x")
        self.client.login(username="c", password="pw12345!x")
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)


class PasswordViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sam", password="Old!pass12345", email="sam@example.com")

    def test_password_change(self):
        self.client.login(username="sam", password="Old!pass12345")
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 200)
        resp = self.client.post(reverse("password_change"), {"old_password": "Old!pass12345", "new_password1": "New!pass67890x", "new_password2": "New!pass67890x"})
        self.assertRedirects(resp, reverse("password_change_done"))
        self.assertEqual(self.client.get(reverse("password_change_done")).status_code, 200)
        self.client.logout()
        self.assertTrue(self.client.login(username="sam", password="New!pass67890x"))

    def test_password_change_requires_login(self):
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 302)

    def test_password_reset_flow(self):
        self.assertContains(self.client.get(reverse("login")), "Forgot your password?")
        self.assertEqual(self.client.get(reverse("password_reset")).status_code, 200)
        resp = self.client.post(reverse("password_reset"), {"email": "sam@example.com"})
        self.assertRedirects(resp, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        link = re.search(r"http://testserver(\S+)", mail.outbox[0].body).group(1)
        resp = self.client.get(link, follow=True)
        set_url = resp.redirect_chain[-1][0]
        resp = self.client.post(set_url, {"new_password1": "Reset!pass4455", "new_password2": "Reset!pass4455"})
        self.assertRedirects(resp, reverse("password_reset_complete"))
        self.assertTrue(self.client.login(username="sam", password="Reset!pass4455"))

    def test_reset_for_unknown_email_does_not_reveal_it(self):
        resp = self.client.post(reverse("password_reset"), {"email": "nobody@example.com"})
        self.assertRedirects(resp, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_bad_reset_link_is_rejected_politely(self):
        resp = self.client.get(reverse("password_reset_confirm", args=["MQ", "bad-token"]), follow=True)
        self.assertContains(resp, "invalid or already used")
