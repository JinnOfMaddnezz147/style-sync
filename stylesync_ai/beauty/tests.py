import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from salon.models import Consultation, Service, Treatment

from . import engine, imaging, makeover
from .models import BeautyProfile, Recommendation, TransformationPlan

MEDIA = tempfile.mkdtemp()


def make_profile(**kw):
    user = User.objects.create_user("cust", password="pw12345!x", first_name="Mina")
    defaults = dict(skin_type="oily", skin_concerns=["acne"], hair_type="curly", hair_texture="fine", hair_length="medium",
                    hair_concerns=["frizz"], makeup_style="natural", makeup_frequency="daily", occasion_focus="office",
                    maintenance="medium", budget=12000, face_shape="round", undertone="warm", desired_look="polished and low-effort")
    defaults.update(kw)
    return BeautyProfile.objects.create(user=user, **defaults)


class EngineTests(TestCase):
    def test_every_category_is_covered(self):
        cats = {r["category"] for r in engine.generate_recommendations(make_profile())}
        self.assertEqual(cats, set(engine.CATEGORY_ORDER))

    def test_unknown_face_shape_and_undertone_still_work(self):
        p = make_profile(face_shape="", undertone="")
        recs = engine.generate_recommendations(p)
        self.assertTrue(any("Add your face shape" in r["details"] for r in recs))
        self.assertTrue(any("palette" in r["extra"] for r in recs))

    def test_plan_respects_budget_and_maintenance(self):
        p = make_profile(budget=3000, maintenance="low")
        Service.objects.create(name="Facial", category="skin", keywords="facial", price=1200)
        recs = [Recommendation.objects.create(profile=p, **r) for r in engine.generate_recommendations(p)]
        plan = engine.build_plan(p, recs, list(Service.objects.all()))
        self.assertLessEqual(plan["total_cost"], 3000)
        self.assertTrue(any(s["deferred"] for s in plan["steps"]))
        self.assertTrue(all(s["category"] != "makeup" or s["title"] != "Soft-glam look" for s in plan["steps"]))

    def test_rejected_recommendations_are_left_out(self):
        p = make_profile(budget=None)
        recs = [Recommendation.objects.create(profile=p, **r) for r in engine.generate_recommendations(p)]
        recs[0].status = "rejected"
        plan = engine.build_plan(p, recs, [])
        self.assertNotIn(recs[0].title, [s["title"] for s in plan["steps"]])


class ImagingTests(TestCase):
    def test_undertone_and_depth(self):
        self.assertEqual(imaging.classify_undertone(224, 172, 105), "warm")
        self.assertEqual(imaging.classify_undertone(240, 200, 190), "cool")
        self.assertEqual(imaging.classify_undertone(210, 160, 130), "neutral")
        self.assertEqual(imaging.classify_undertone(200, 180, 130), "olive")
        self.assertEqual(imaging.classify_depth(240, 220, 210), "fair")
        self.assertEqual(imaging.classify_depth(90, 60, 45), "deep")

    def test_face_shape_rules(self):
        self.assertEqual(imaging.classify_face_shape(160, 100, 80, 85), "oblong")
        self.assertEqual(imaging.classify_face_shape(125, 100, 70, 90), "heart")
        self.assertEqual(imaging.classify_face_shape(125, 100, 90, 85), "square")
        self.assertEqual(imaging.classify_face_shape(125, 100, 75, 85), "round")
        self.assertEqual(imaging.classify_face_shape(145, 100, 78, 85), "oval")

    def test_no_face_gives_friendly_message(self):
        path = Path(tempfile.mkdtemp()) / "blank.jpg"
        cv2.imwrite(str(path), np.full((300, 300, 3), 200, np.uint8))
        result = imaging.analyse_photo(path)
        self.assertFalse(result["ok"])
        self.assertIn("No clear", result["message"])


@override_settings(MEDIA_ROOT=MEDIA)
class FlowTests(TestCase):
    def setUp(self):
        self.pro = User.objects.create_user("stylist", password="pw12345!x", role="professional")
        self.admin = User.objects.create_user("boss", password="pw12345!x", role="admin")
        Service.objects.create(name="Classic Facial", category="skin", keywords="facial", price=1200)
        Service.objects.create(name="Haircut", category="hairstyle", keywords="haircut,hairstyle", price=800)

    def test_register_makes_customer_and_full_customer_journey(self):
        resp = self.client.post(reverse("register"), dict(username="new", first_name="Nia", password1="Str0ng!pass9", password2="Str0ng!pass9"))
        self.assertRedirects(resp, reverse("profile_edit"))
        user = User.objects.get(username="new")
        self.assertEqual(user.role, "customer")

        data = dict(skin_type="dry", hair_type="wavy", hair_length="long", makeup_style="glam", makeup_frequency="occasionally",
                    occasion_focus="party", maintenance="high", budget=20000, desired_look="Glam for events", skin_concerns=["dullness"])
        self.assertEqual(self.client.post(reverse("profile_edit"), data).status_code, 302)
        self.client.post(reverse("recs_generate"))
        self.assertTrue(user.beauty_profile.recommendations.exists())
        resp = self.client.post(reverse("plan_generate"))
        plan = TransformationPlan.objects.get()
        self.assertRedirects(resp, reverse("plan_detail", args=[plan.pk]))
        self.assertEqual(plan.status, "pending")
        for name in ("dashboard", "recommendations", "makeover", "plan_list", "history", "profile_edit"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_role_protection(self):
        cust = make_profile()
        self.client.login(username="cust", password="pw12345!x")
        for name in ("pro_dashboard", "customer_list", "reports"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        self.assertEqual(self.client.get(reverse("customer_detail", args=[cust.pk])).status_code, 403)
        self.client.logout()
        self.client.login(username="stylist", password="pw12345!x")
        self.assertEqual(self.client.get(reverse("reports")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("pro_dashboard")).status_code, 200)

    def test_customer_cannot_open_someone_elses_plan(self):
        p = make_profile()
        plan = TransformationPlan.objects.create(profile=p, title="x", summary="y")
        User.objects.create_user("other", password="pw12345!x")
        self.client.login(username="other", password="pw12345!x")
        self.assertEqual(self.client.get(reverse("plan_detail", args=[plan.pk])).status_code, 403)

    def test_professional_workflow(self):
        p = make_profile()
        rec = Recommendation.objects.create(profile=p, category="skin", title="T", details="orig", est_cost=100)
        plan = TransformationPlan.objects.create(profile=p, title="x", summary="y")
        self.client.login(username="stylist", password="pw12345!x")
        self.client.post(reverse("rec_review", args=[rec.pk]), {f"r{rec.pk}-status": "ai", f"r{rec.pk}-details": "edited", f"r{rec.pk}-pro_note": "ok"})
        rec.refresh_from_db()
        self.assertEqual((rec.status, rec.details, rec.reviewed_by), ("modified", "edited", self.pro))
        self.client.post(reverse("plan_review", args=[plan.pk]), {"decision": "approved", "pro_note": "Great"})
        plan.refresh_from_db()
        self.assertEqual(plan.status, "approved")
        self.client.post(reverse("consultation_add", args=[p.pk]), {"c-summary": "Talked colours"})
        self.assertEqual(Consultation.objects.count(), 1)
        svc = Service.objects.first()
        self.client.post(reverse("treatment_add", args=[p.pk]), {"t-service": svc.pk, "t-performed_on": "2026-01-05", "t-price": 1000})
        self.assertEqual(Treatment.objects.get().price, 1000)
        self.client.post(reverse("progress_add", args=[p.pk]), {"p-note": "Skin clearer", "p-satisfaction": 5})
        self.assertEqual(p.progress.count(), 1)
        self.assertEqual(self.client.get(reverse("customer_detail", args=[p.pk])).status_code, 200)

    def test_admin_reports_and_csv(self):
        p = make_profile()
        Consultation.objects.create(profile=p, professional=self.pro, summary="hello")
        self.client.login(username="boss", password="pw12345!x")
        self.assertEqual(self.client.get(reverse("reports")).status_code, 200)
        csv_resp = self.client.get(reverse("export_consultations"))
        self.assertIn("hello", csv_resp.content.decode())

    def test_photo_requires_consent_then_delete(self):
        img = cv2.imencode(".jpg", np.full((120, 120, 3), 180, np.uint8))[1].tobytes()
        user = User.objects.create_user("pic", password="pw12345!x")
        self.client.login(username="pic", password="pw12345!x")
        base = dict(skin_type="dry", hair_type="wavy")
        resp = self.client.post(reverse("profile_edit"), {**base, "photo": SimpleUploadedFile("a.jpg", img, "image/jpeg")})
        self.assertContains(resp, "Tick the consent box")
        resp = self.client.post(reverse("profile_edit"), {**base, "photo_consent": "on", "photo": SimpleUploadedFile("a.jpg", img, "image/jpeg")})
        self.assertEqual(resp.status_code, 302)
        profile = user.beauty_profile
        self.assertTrue(profile.photo)
        self.client.post(reverse("photo_delete"))
        profile.refresh_from_db()
        self.assertFalse(profile.photo)
        self.assertFalse(profile.photo_consent)

    def test_makeover_recolours_hair_only(self):
        def portrait(hair):
            img = np.full((500, 400, 3), (225, 225, 215), np.uint8)
            cv2.ellipse(img, (200, 200), (130, 170), 0, 0, 360, hair, -1)
            cv2.rectangle(img, (70, 200), (330, 420), hair, -1)
            cv2.ellipse(img, (200, 250), (85, 115), 0, 0, 360, (120, 160, 215), -1)
            return img

        box = (115, 135, 170, 230)
        for hair in ((25, 35, 60), (15, 15, 18), (110, 160, 200)):  # brown, black, blonde (BGR)
            path = Path(tempfile.mkdtemp()) / "f.png"
            src = portrait(hair)
            cv2.imwrite(str(path), src)
            with mock.patch.object(makeover, "detect_face", return_value=box):
                out = cv2.imdecode(np.frombuffer(makeover.render_preview(path, hair="#8B3A2B"), np.uint8), cv2.IMREAD_COLOR)
            diff = lambda rows, cols: np.abs(out[rows, cols].astype(int) - src[rows, cols]).mean()
            self.assertGreater(diff(slice(60, 80), slice(180, 220)), 15)    # top hair changed
            self.assertGreater(diff(slice(330, 380), slice(90, 140)), 15)   # side hair changed
            self.assertLess(diff(slice(480, 495), slice(5, 30)), 3)         # background untouched
            self.assertLess(diff(slice(230, 270), slice(170, 230)), 3)      # face untouched

    def test_customer_can_delete_only_own_preview(self):
        from django.core.files.base import ContentFile

        from .models import MakeoverPreview

        mine = make_profile()
        other_user = User.objects.create_user("other2", password="pw12345!x")
        theirs = BeautyProfile.objects.create(user=other_user)
        jpg = cv2.imencode(".jpg", np.full((50, 50, 3), 120, np.uint8))[1].tobytes()
        p1, p2 = MakeoverPreview(profile=mine, label="a"), MakeoverPreview(profile=theirs, label="b")
        p1.image.save("a.jpg", ContentFile(jpg)); p2.image.save("b.jpg", ContentFile(jpg))
        self.client.login(username="cust", password="pw12345!x")
        self.assertEqual(self.client.post(reverse("preview_delete", args=[p2.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("preview_delete", args=[p1.pk])).status_code, 302)
        self.assertFalse(MakeoverPreview.objects.filter(pk=p1.pk).exists())
        self.assertTrue(MakeoverPreview.objects.filter(pk=p2.pk).exists())

    def test_makeover_lip_and_blush_and_no_face(self):
        path = Path(tempfile.mkdtemp()) / "f.jpg"
        cv2.imwrite(str(path), np.full((400, 400, 3), 170, np.uint8))
        with mock.patch.object(makeover, "detect_face", return_value=(100, 120, 200, 220)):
            data = makeover.render_preview(path, lip="#C21E56", blush="#E9967A")
            out = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            self.assertFalse(np.array_equal(out, cv2.imread(str(path))))
            with self.assertRaises(ValueError):  # flat image has no findable hair
                makeover.render_preview(path, hair="#6B4423")
        with self.assertRaises(ValueError):
            makeover.render_preview(path, lip="#C21E56")  # no face detected
