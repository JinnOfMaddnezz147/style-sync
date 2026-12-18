import tempfile
from datetime import date

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from beauty.models import BeautyProfile, MakeoverPreview, PlanStep, Recommendation, TransformationPlan

from .content import get_content
from .models import Consultation, Service, ServiceCategory, SiteContent, Treatment

PW = "pw12345!x"


class SalonBase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("boss", password=PW, role="admin")
        self.pro = User.objects.create_user("stylist", password=PW, role="professional", first_name="Asha")
        self.cust = User.objects.create_user("cust", password=PW, first_name="Mina")
        self.profile = BeautyProfile.objects.create(user=self.cust, skin_type="oily", hair_type="wavy")
        self.facial = Service.objects.create(name="Facial", category="skin", keywords="facial", price=1200)
        self.cut = Service.objects.create(name="Haircut", category="hairstyle", keywords="haircut", price=800)

    def login(self, name):
        self.client.logout()
        self.assertTrue(self.client.login(username=name, password=PW))


class CategoryServiceAdminTests(SalonBase):
    def test_default_categories_are_seeded_by_migration(self):
        self.assertTrue({"skin", "hair", "hairstyle", "makeup", "colour", "fashion"} <= set(ServiceCategory.objects.values_list("slug", flat=True)))

    def test_only_admin_can_open_manage_pages(self):
        names = ("manage_services", "service_new", "manage_categories", "category_new", "manage_staff", "staff_new", "manage_content", "export_revenue")
        for who, expected in (("cust", 403), ("stylist", 403), ("boss", 200)):
            self.login(who)
            for name in names:
                resp = self.client.get(reverse(name))
                self.assertEqual(resp.status_code, expected, f"{who} {name}")

    def test_service_create_edit_toggle(self):
        self.login("boss")
        resp = self.client.post(reverse("service_new"), {"name": "Glow Facial", "category": "skin", "keywords": "glow,facial", "price": 1500, "duration_minutes": 60, "is_active": "on"})
        self.assertRedirects(resp, reverse("manage_services"))
        svc = Service.objects.get(name="Glow Facial")
        self.client.post(reverse("service_edit", args=[svc.pk]), {"name": "Glow Facial", "category": "skin", "keywords": "glow", "price": 1700, "duration_minutes": 45, "is_active": "on"})
        svc.refresh_from_db()
        self.assertEqual((svc.price, svc.duration_minutes), (1700, 45))
        self.client.post(reverse("service_toggle", args=[svc.pk]))
        svc.refresh_from_db()
        self.assertFalse(svc.is_active)
        self.assertContains(self.client.get(reverse("manage_services") + "?category=skin"), "Glow Facial")
        self.assertNotContains(self.client.get(reverse("manage_services") + "?category=hair"), "Glow Facial")

    def test_service_rejects_unknown_category(self):
        self.login("boss")
        resp = self.client.post(reverse("service_new"), {"name": "X", "category": "nope", "price": 1, "duration_minutes": 10})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Service.objects.filter(name="X").exists())

    def test_category_create_rename_and_slug_is_locked(self):
        self.login("boss")
        self.client.post(reverse("category_new"), {"slug": "nails", "name": "Nail care", "sort_order": 70, "is_active": "on"})
        cat = ServiceCategory.objects.get(slug="nails")
        self.client.post(reverse("category_edit", args=[cat.pk]), {"slug": "changed", "name": "Nails and hands", "sort_order": 70, "is_active": "on"})
        cat.refresh_from_db()
        self.assertEqual((cat.slug, cat.name), ("nails", "Nails and hands"))
        svc = Service.objects.create(name="Manicure", category="nails", price=500)
        self.assertEqual(svc.category_label, "Nails and hands")

    def test_inactive_category_stops_recommendations_and_plan_steps(self):
        ServiceCategory.objects.filter(slug="fashion").update(is_active=False)
        self.login("cust")
        self.client.post(reverse("profile_edit"), {"skin_type": "dry", "hair_type": "wavy"})
        self.client.post(reverse("recs_generate"))
        self.assertFalse(self.cust.beauty_profile.recommendations.filter(category="fashion").exists())
        self.assertTrue(self.cust.beauty_profile.recommendations.filter(category="skin").exists())


class StaffAdminTests(SalonBase):
    def test_create_staff_account_and_it_can_log_in(self):
        self.login("boss")
        resp = self.client.post(reverse("staff_new"), {"username": "newpro", "first_name": "Ravi", "role": "professional", "is_active": "on", "password1": "Staff!pass2468", "password2": "Staff!pass2468"})
        self.assertRedirects(resp, reverse("manage_staff"))
        self.assertEqual(User.objects.get(username="newpro").role, "professional")
        self.client.logout()
        resp = self.client.post(reverse("login"), {"username": "newpro", "password": "Staff!pass2468"}, follow=True)
        self.assertEqual(resp.redirect_chain[-1][0], reverse("pro_dashboard"))

    def test_new_staff_needs_a_valid_matching_password(self):
        self.login("boss")
        for pw1, pw2 in (("", ""), ("Staff!pass2468", "different"), ("12345678", "12345678")):
            resp = self.client.post(reverse("staff_new"), {"username": "x1", "role": "professional", "password1": pw1, "password2": pw2})
            self.assertEqual(resp.status_code, 200, pw1)
        self.assertFalse(User.objects.filter(username="x1").exists())

    def test_edit_staff_keeps_password_when_blank_and_can_deactivate(self):
        self.login("boss")
        old_hash = self.pro.password
        self.client.post(reverse("staff_edit", args=[self.pro.pk]), {"username": "stylist", "first_name": "Asha", "role": "professional"})  # is_active unchecked
        self.pro.refresh_from_db()
        self.assertEqual(self.pro.password, old_hash)
        self.assertFalse(self.pro.is_active)

    def test_admin_cannot_demote_or_deactivate_themselves(self):
        self.login("boss")
        self.client.post(reverse("staff_edit", args=[self.admin.pk]), {"username": "boss", "role": "professional"})  # tries role change + inactive
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, "admin")
        self.assertTrue(self.admin.is_active)

    def test_customers_are_not_editable_here(self):
        self.login("boss")
        self.assertEqual(self.client.get(reverse("staff_edit", args=[self.cust.pk])).status_code, 404)


class SystemContentTests(SalonBase):
    def test_defaults_then_override_then_reset(self):
        self.assertIn("planned together", self.client.get(reverse("home")).content.decode())
        self.login("boss")
        self.client.post(reverse("manage_content"), {"key": "home_title", "body": "Glow up with us"})
        self.assertEqual(get_content()["home_title"]["body"], "Glow up with us")
        self.assertContains(self.client.get(reverse("home")), "Glow up with us")
        self.client.post(reverse("manage_content"), {"key": "home_title", "reset": "1"})
        self.assertFalse(SiteContent.objects.filter(key="home_title").exists())
        self.assertContains(self.client.get(reverse("home")), "planned together")

    def test_unknown_content_key_is_ignored(self):
        self.login("boss")
        self.client.post(reverse("manage_content"), {"key": "evil", "body": "x"})
        self.assertFalse(SiteContent.objects.filter(key="evil").exists())

    def test_content_is_escaped(self):
        self.login("boss")
        self.client.post(reverse("manage_content"), {"key": "footer_disclaimer", "body": "<script>alert(1)</script>"})
        html = self.client.get(reverse("home")).content.decode()
        self.assertNotIn("<script>alert(1)</script>", html)


class ReportTests(SalonBase):
    def setUp(self):
        super().setUp()
        Treatment.objects.create(profile=self.profile, service=self.facial, professional=self.pro, performed_on=date(2026, 1, 10), price=1200)
        Treatment.objects.create(profile=self.profile, service=self.cut, professional=self.pro, performed_on=date(2026, 2, 20), price=800)
        Recommendation.objects.create(profile=self.profile, category="skin", title="A", details="d", status="approved")
        Recommendation.objects.create(profile=self.profile, category="hair", title="B", details="d", status="rejected")
        plan = TransformationPlan.objects.create(profile=self.profile, title="P", summary="s")
        PlanStep.objects.create(plan=plan, category="skin", title="S1", description="d", cost=1000)
        PlanStep.objects.create(plan=plan, category="skin", title="S2", description="d", cost=900, deferred=True)

    def test_category_breakdown_and_date_filter(self):
        self.login("boss")
        resp = self.client.get(reverse("reports"))
        rows = {c["slug"]: c for c in resp.context["categories"]}
        self.assertEqual(rows["skin"]["revenue"], 1200)
        self.assertEqual(rows["hairstyle"]["revenue"], 800)
        self.assertEqual((rows["skin"]["recs"], rows["skin"]["approved"], rows["hair"]["rejected"]), (1, 1, 1))
        self.assertEqual((rows["skin"]["steps"], rows["skin"]["planned_cost"]), (1, 1000))  # deferred steps excluded
        self.assertEqual(resp.context["revenue"], 2000)
        resp = self.client.get(reverse("reports") + "?start=2026-02-01&end=2026-12-31")
        self.assertEqual(resp.context["revenue"], 800)
        self.assertEqual(resp.context["treatments"], 1)
        self.assertEqual(self.client.get(reverse("reports") + "?start=garbage").context["revenue"], 2000)

    def test_revenue_csv_export(self):
        self.login("boss")
        resp = self.client.get(reverse("export_revenue"))
        self.assertEqual(resp["Content-Type"], "text/csv")
        lines = resp.content.decode().strip().splitlines()
        self.assertEqual(lines[0], "Date,Customer,Service,Category,Professional,Amount,Notes")
        self.assertEqual(len(lines), 3)
        self.assertIn("Skincare", lines[1])
        filtered = self.client.get(reverse("export_revenue") + "?start=2026-02-01").content.decode().strip().splitlines()
        self.assertEqual(len(filtered), 2)
        self.assertIn("Haircut", filtered[1])

    def test_category_summary_csv(self):
        self.login("boss")
        text = self.client.get(reverse("export_category_summary")).content.decode()
        self.assertTrue(text.startswith("Category,Recommendations"))
        self.assertIn("Skincare,1,1,0,0,1,1000,1,1200", text)

    def test_stylist_cannot_download_revenue(self):
        self.login("stylist")
        self.assertEqual(self.client.get(reverse("export_revenue")).status_code, 403)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class StylistSeesPreviewsTests(SalonBase):
    def _preview(self, consent):
        import cv2
        import numpy as np

        jpg = cv2.imencode(".jpg", np.full((40, 40, 3), 120, np.uint8))[1].tobytes()
        self.profile.photo_consent = consent
        self.profile.save()
        preview = MakeoverPreview(profile=self.profile, label="hairstyle: Chin-length bob")
        preview.image.save("p.jpg", ContentFile(jpg))
        return preview

    def test_previews_shown_to_stylist_with_consent(self):
        preview = self._preview(True)
        self.login("stylist")
        html = self.client.get(reverse("customer_detail", args=[self.profile.pk])).content.decode()
        self.assertIn("Virtual makeover previews", html)
        self.assertIn(preview.image.url, html)
        self.assertIn("Chin-length bob", html)

    def test_previews_hidden_without_consent(self):
        preview = self._preview(False)
        self.login("stylist")
        html = self.client.get(reverse("customer_detail", args=[self.profile.pk])).content.decode()
        self.assertNotIn("Virtual makeover previews", html)
        self.assertNotIn(preview.image.url, html)

    def test_outdated_recommendation_is_flagged_for_stylist(self):
        Recommendation.objects.create(profile=self.profile, category="skin", title="Old", details="d", status="approved", is_outdated=True)
        self.login("stylist")
        self.assertContains(self.client.get(reverse("customer_detail", args=[self.profile.pk])), "Outdated: profile changed")

    def test_consultation_still_recorded(self):
        self.login("stylist")
        self.client.post(reverse("consultation_add", args=[self.profile.pk]), {"c-summary": "Colour chat"})
        self.assertEqual(Consultation.objects.get().professional, self.pro)
