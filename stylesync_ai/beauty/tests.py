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


# ====================================================================== audit-plan features
import io  # noqa: E402
import urllib.error  # noqa: E402

from django.core import mail  # noqa: E402,F401

from . import hairstyles, llm, ml  # noqa: E402
from .imaging import CHEEK_BLUSH, EYE_UPPER, LIPS_INNER, LIPS_OUTER  # noqa: E402


def fake_landmarks(cx=200):
    """478 fake MediaPipe points for a face centred on x=cx (face about 170 wide, 230 tall)."""
    import math

    pts = np.tile(np.array([cx, 250], np.float32), (478, 1))
    pts[10], pts[152] = (cx, 135), (cx, 365)
    pts[234], pts[454] = (cx - 85, 250), (cx + 85, 250)
    pts[58], pts[288] = (cx - 60, 320), (cx + 60, 320)
    pts[103], pts[332] = (cx - 70, 160), (cx + 70, 160)
    for ring, rx, ry in ((LIPS_OUTER, 35, 14), (LIPS_INNER, 25, 4)):
        for k, i in enumerate(ring):
            a = 2 * math.pi * k / len(ring)
            pts[i] = (cx + rx * math.cos(a), 320 + ry * math.sin(a))
    for lid, ex in zip(EYE_UPPER, (cx - 50, cx + 50)):
        for j, i in enumerate(lid):
            t = j / (len(lid) - 1)
            pts[i] = (ex - 17 + 34 * t, 225 - 10 * math.sin(math.pi * t))
    pts[CHEEK_BLUSH[0]], pts[CHEEK_BLUSH[1]] = (cx - 50, 285), (cx + 50, 285)
    return pts


def portrait(hair=(25, 35, 60)):
    img = np.full((500, 400, 3), (225, 225, 215), np.uint8)
    cv2.ellipse(img, (200, 200), (130, 170), 0, 0, 360, hair, -1)
    cv2.rectangle(img, (70, 200), (330, 420), hair, -1)
    cv2.ellipse(img, (200, 250), (85, 115), 0, 0, 360, (120, 160, 215), -1)
    return img


def _plan(profile, **recs_kw):
    recs = [Recommendation.objects.create(profile=profile, **r) for r in engine.generate_recommendations(profile)]
    return recs, engine.build_plan(profile, recs, list(Service.objects.filter(is_active=True)))


class EngineRulesTests(TestCase):
    def test_budget_zero_defers_all_paid_items(self):
        p = make_profile(budget=0)
        _, plan = _plan(p)
        self.assertEqual(plan["total_cost"], 0)
        self.assertTrue(all(s["deferred"] or s["cost"] == 0 for s in plan["steps"]))
        self.assertTrue(any(s["deferred"] for s in plan["steps"]))
        self.assertIn("budget", plan["summary"])

    def test_no_budget_means_no_limit(self):
        p = make_profile(budget=None)
        _, plan = _plan(p)
        self.assertFalse(any(s["deferred"] for s in plan["steps"]))

    def test_recent_hair_chemicals_hold_back_colour_and_smoothing(self):
        p = make_profile(previous_treatments="Bleached and keratin smoothing last month", hair_concerns=["frizz"])
        titles = [r["title"] for r in engine.generate_recommendations(p)]
        self.assertIn("Recovery first: chemically treated hair", titles)
        self.assertIn("Wait before new hair colour or smoothing", titles)
        self.assertNotIn("Hair colour shades that suit you", titles)
        self.assertNotIn("Frizz control", titles)
        self.assertIn("Damage repair", titles)

    def test_old_hair_treatment_only_adds_caution(self):
        p = make_profile(previous_treatments="Hair colour two years back", hair_concerns=["frizz"])
        titles = [r["title"] for r in engine.generate_recommendations(p)]
        self.assertIn("Recovery first: chemically treated hair", titles)
        self.assertIn("Hair colour shades that suit you", titles)  # not recent, so not blocked

    def test_recent_peel_or_retinoid_pauses_actives(self):
        p = make_profile(previous_treatments="Chemical peel last week", skin_concerns=["pigmentation", "ageing"])
        skin = [r for r in engine.generate_recommendations(p) if r["category"] == "skin"]
        titles = [r["title"] for r in skin]
        self.assertIn("Gentle recovery care", titles)
        self.assertNotIn("Brightening and spot-care plan", titles)
        self.assertNotIn("Fine-line care", titles)
        self.assertTrue(all(r["extra"].get("safe") for r in skin))

    def test_allergies_flag_or_remove_suggestions(self):
        p = make_profile(allergies="Allergic to salicylic acid and hair dye", skin_concerns=["acne"], hair_concerns=[])
        recs = {r["title"]: r for r in engine.generate_recommendations(p)}
        self.assertIn("Allergy alert", recs["Acne-control plan"]["details"])
        self.assertNotIn("Hair colour shades that suit you", recs)
        self.assertIn("Your allergy safety checks", recs)
        self.assertNotIn("Patch-test before new products", recs)

    def test_hyaluronic_acid_does_not_trigger_aha_allergy(self):
        p = make_profile(allergies="glycolic acid", skin_type="dry", skin_concerns=[], hair_concerns=[])
        recs = {r["title"]: r for r in engine.generate_recommendations(p)}
        self.assertNotIn("Allergy alert", recs["Hydration-first routine"]["details"])

    def test_desired_look_changes_recommendations(self):
        p = make_profile(desired_look="Bridal look with a glow, low upkeep", skin_concerns=[], hair_concerns=[])
        recs = {r["title"]: r for r in engine.generate_recommendations(p)}
        self.assertIn("Bridal trial and timeline", recs)
        self.assertIn("Glow-boost routine", recs)
        self.assertEqual(engine.effective_maintenance(p), "low")
        self.assertEqual(recs["Bridal trial and timeline"]["priority"], 2)

    def test_expanded_fashion_rules(self):
        p = make_profile(face_shape="square", budget=3000, occasion_focus="casual")
        by_title = {r["title"]: r for r in engine.fashion_recommendations(p)}
        self.assertIn("Relaxed weekend looks", by_title)
        self.assertIn("Essentials", by_title["Relaxed weekend looks"]["details"])
        self.assertIn("hoops", by_title["Accessories, earrings and necklines"]["details"])
        self.assertEqual(engine._tier(25000)[0], "Investment")

    def test_regenerating_marks_reviewed_recommendations_outdated(self):
        user = User.objects.create_user("c9", password="pw12345!x")
        self.client.login(username="c9", password="pw12345!x")
        self.client.post(reverse("profile_edit"), dict(skin_type="oily", hair_type="wavy", face_shape="oval", undertone="warm"))
        self.client.post(reverse("recs_generate"))
        profile = user.beauty_profile
        reviewed = profile.recommendations.filter(category="hairstyle").get()
        reviewed.status, reviewed.pro_note = "approved", "good"
        reviewed.save()
        self.client.post(reverse("profile_edit"), dict(skin_type="oily", hair_type="wavy", face_shape="round", undertone="warm"))
        self.client.post(reverse("recs_generate"))
        reviewed.refresh_from_db()
        self.assertTrue(reviewed.is_outdated)
        self.assertTrue(profile.recommendations.filter(category="hairstyle", is_outdated=False, status="ai").exists())
        recs = list(profile.recommendations.exclude(is_outdated=True))
        plan = engine.build_plan(profile, recs + [reviewed], [])
        self.assertNotIn(reviewed.title, [s["title"] for s in plan["steps"]])


class MLAndLLMTests(TestCase):
    def test_tfidf_ranks_the_relevant_service_first(self):
        acne = Service.objects.create(name="Acne Clean-up", category="skin", keywords="acne,clean-up", price=900, description="deep cleansing for breakouts")
        Service.objects.create(name="Bridal Makeup", category="makeup", keywords="makeup,bridal", price=5000, description="full bridal makeup")
        ranker = ml.ServiceRanker(Service.objects.all())
        ranked = ranker.rank("Acne-control plan salicylic acid breakouts deep cleansing facial")
        self.assertEqual(ranked[0][0], acne)
        self.assertTrue(ml.available())

    def test_match_service_skips_product_only_advice(self):
        p = make_profile()
        rec = Recommendation.objects.create(profile=p, category="skin", title="Sun", details="SPF", keywords=[])
        Service.objects.create(name="Facial", category="skin", keywords="facial", price=1000)
        self.assertIsNone(engine.match_service(rec, list(Service.objects.all())))

    def test_inactive_services_are_never_matched(self):
        p = make_profile()
        rec = Recommendation.objects.create(profile=p, category="skin", title="Facial", details="facial", keywords=["facial"])
        Service.objects.create(name="Facial", category="skin", keywords="facial", price=1000, is_active=False)
        self.assertIsNone(engine.match_service(rec, list(Service.objects.all())))

    def _fake_response(self, text):
        import json

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        return Resp(json.dumps({"content": [{"type": "text", "text": text}]}).encode())

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_llm_explanation_used_and_private_data_not_sent(self):
        p = make_profile(allergies="peanut oil", previous_treatments="keratin in 2023", desired_look="soft glam")
        sent = {}

        def fake_urlopen(request, timeout=0):
            sent["body"] = request.data.decode()
            sent["key"] = request.headers.get("X-api-key")
            return self._fake_response("A friendly LLM summary.")

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            _, plan = _plan(p)
        self.assertTrue(plan["summary"].startswith("A friendly LLM summary."))
        self.assertIn("A salon professional will review", plan["summary"])
        self.assertEqual(sent["key"], "test-key")
        for private in ("peanut", "keratin", "Mina"):
            self.assertNotIn(private, sent["body"])
        self.assertIn("soft glam", sent["body"])

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_llm_failure_falls_back_to_template(self):
        p = make_profile()
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            _, plan = _plan(p)
        self.assertIn("This plan has", plan["summary"])

    @override_settings(ANTHROPIC_API_KEY="")
    def test_no_key_means_no_network_call(self):
        p = make_profile()
        with mock.patch("urllib.request.urlopen") as net:
            _plan(p)
        net.assert_not_called()
        self.assertFalse(llm.is_configured())


class PhotoAnalysisTests(TestCase):
    def test_face_shape_from_landmarks(self):
        self.assertEqual(imaging.face_shape_from_landmarks(fake_landmarks()), "heart")
        self.assertEqual(imaging.face_shape_from_landmarks(None), "")

    def test_analyse_photo_uses_landmarks_for_face_shape(self):
        path = Path(tempfile.mkdtemp()) / "p.png"
        cv2.imwrite(str(path), portrait())
        with mock.patch.object(imaging, "get_landmarks", return_value=fake_landmarks()):
            result = imaging.analyse_photo(path)
        self.assertTrue(result["ok"])
        self.assertEqual(result["face_shape"], "heart")
        self.assertIn("redness", result["skin_traits"])
        self.assertIn("tone", result["hair_traits"])
        self.assertEqual(result["hair_traits"]["tone"], "dark brown")

    def test_missing_mediapipe_model_returns_none_not_error(self):
        with override_settings(MEDIAPIPE_FACE_MODEL="/nonexistent/model.task"):
            self.assertIsNone(imaging.get_landmarks(portrait()))

    def test_skin_trait_levels(self):
        smooth = np.full((300, 300, 3), (150, 175, 225), np.uint8)
        traits = imaging.skin_traits(smooth, (50, 50, 200, 200))
        self.assertEqual((traits["shine"], traits["texture"]), ("low", "smooth"))
        rng = np.random.default_rng(0)
        noisy = np.clip(smooth.astype(int) + rng.normal(0, 18, smooth.shape), 0, 255).astype(np.uint8)
        noisy[60:100, 100:240] = 250  # bright, shiny forehead
        traits = imaging.skin_traits(noisy, (50, 50, 200, 200))
        self.assertEqual(traits["shine"], "high")
        self.assertEqual(traits["texture"], "uneven")
        red = np.full((300, 300, 3), (140, 150, 235), np.uint8)
        self.assertEqual(imaging.skin_traits(red, (50, 50, 200, 200))["redness"], "high")

    def test_hair_tone_labels(self):
        self.assertEqual(imaging.classify_hair_tone(10, 0), "black")
        self.assertEqual(imaging.classify_hair_tone(45, 20), "reddish light brown")
        self.assertEqual(imaging.classify_hair_tone(70, 2), "blonde")

    def test_traits_feed_recommendations(self):
        p = make_profile(skin_traits={"redness": "high", "shine": "low", "texture": "smooth"}, hair_traits={"tone": "brown", "frizz": "high"})
        titles = {r["title"] for r in engine.generate_recommendations(p)}
        self.assertIn("Photo-based skin observations", titles)
        self.assertIn("Photo-based hair observations", titles)


@override_settings(MEDIA_ROOT=MEDIA)
class MakeoverFeatureTests(TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "f.png"
        self.src = portrait()
        cv2.imwrite(str(self.path), self.src)
        self.box = (115, 135, 170, 230)

    def _render(self, landmarks=None, **kw):
        with mock.patch.object(makeover, "detect_face", return_value=self.box), \
                mock.patch.object(makeover, "get_landmarks", return_value=landmarks):
            data = makeover.render_preview(self.path, **kw)
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)

    @staticmethod
    def _diff(a, b, rows, cols):
        return np.abs(a[rows, cols].astype(int) - b[rows, cols]).mean()

    def test_every_template_exists_and_is_transparent_png(self):
        for slug in hairstyles.STYLES:
            self.assertTrue(hairstyles.template_path(slug).exists(), slug)
            tpl = hairstyles.load_template(slug)
            self.assertEqual(tpl.shape, (1000, 800, 4))
            cx, cy = hairstyles.FACE_CENTRE
            self.assertEqual(tpl[cy, cx, 3], 0)       # the face is cut out
            self.assertEqual(tpl[5, 5, 3], 0)         # corners are transparent

    def test_hairstyle_overlay_changes_hair_not_face(self):
        for style, expect_long in (("pixie", False), ("long_layers", True)):
            for landmarks in (None, fake_landmarks()):
                out = self._render(landmarks, hairstyle=style, hair="#C9A66B")
                self.assertGreater(self._diff(out, self.src, slice(60, 110), slice(160, 240)), 10, style)   # crown recoloured
                self.assertLess(self._diff(out, self.src, slice(230, 270), slice(170, 230)), 3, style)       # face unchanged
                self.assertLess(self._diff(out, self.src, slice(480, 495), slice(5, 30)), 3, style)          # background unchanged
        long_out = self._render(None, hairstyle="long_layers", hair="#C9A66B")
        pixie_out = self._render(None, hairstyle="pixie", hair="#C9A66B")
        # long layers reach further down the sides than the pixie cut
        self.assertGreater(self._diff(long_out, pixie_out, slice(380, 440), slice(110, 140)), 10)

    def test_hairstyle_without_hair_colour_keeps_own_tone(self):
        out = self._render(None, hairstyle="bob")
        self.assertEqual(out.shape, self.src.shape)

    def test_landmark_lips_blush_eyeshadow_eyeliner(self):
        pts = fake_landmarks()
        out = self._render(pts, lip="#C21E56", blush="#E0829A", eyeshadow="#4A5D8F", eyeliner="#1A1A1A")
        self.assertGreater(self._diff(out, self.src, slice(310, 330), slice(180, 220)), 8)    # lips
        self.assertGreater(self._diff(out, self.src, slice(275, 295), slice(140, 160)), 2)    # blush
        self.assertGreater(self._diff(out, self.src, slice(195, 222), slice(135, 170)), 3)    # eyeshadow above the lid
        self.assertLess(self._diff(out, self.src, slice(400, 440), slice(190, 210)), 3)       # chin untouched

    def test_eye_makeup_requires_landmarks(self):
        with self.assertRaises(ValueError) as ctx:
            self._render(None, eyeshadow="#4A5D8F")
        self.assertIn("landmarks", str(ctx.exception))

    def test_lips_fallback_without_landmarks(self):
        out = self._render(None, lip="#C21E56")
        self.assertGreater(self._diff(out, self.src, slice(308, 326), slice(185, 215)), 5)

    def test_makeover_page_offers_new_options(self):
        user = User.objects.create_user("mk", password="pw12345!x")
        BeautyProfile.objects.create(user=user, photo_consent=True, photo=SimpleUploadedFile("a.png", cv2.imencode(".png", self.src)[1].tobytes(), "image/png"))
        self.client.login(username="mk", password="pw12345!x")
        html = self.client.get(reverse("makeover")).content.decode()
        for text in ("Hairstyle", "Eyeshadow", "Eyeliner", "Curly bob"):
            self.assertIn(text, html)
        with mock.patch.object(makeover, "detect_face", return_value=self.box), mock.patch.object(makeover, "get_landmarks", return_value=None):
            resp = self.client.post(reverse("makeover"), {"hairstyle": "bob", "hair": "#6B4423"})
        self.assertEqual(resp.status_code, 302)
        self.assertIn("hairstyle: Chin-length bob", user.beauty_profile.previews.get().label)


@override_settings(MEDIA_ROOT=MEDIA)
class PrivacyConsentTests(TestCase):
    def test_unchecking_consent_deletes_photo_and_previews(self):
        from django.core.files.base import ContentFile

        from .models import MakeoverPreview

        user = User.objects.create_user("pv", password="pw12345!x")
        img = cv2.imencode(".jpg", np.full((60, 60, 3), 150, np.uint8))[1].tobytes()
        profile = BeautyProfile.objects.create(user=user, skin_type="dry", hair_type="wavy", photo_consent=True, skin_traits={"redness": "high"})
        profile.photo.save("a.jpg", ContentFile(img))
        preview = MakeoverPreview(profile=profile, label="x")
        preview.image.save("p.jpg", ContentFile(img))
        photo_path, preview_path = profile.photo.path, preview.image.path
        self.client.login(username="pv", password="pw12345!x")
        resp = self.client.post(reverse("profile_edit"), {"skin_type": "dry", "hair_type": "wavy"})  # consent box left unchecked
        self.assertEqual(resp.status_code, 302)
        profile.refresh_from_db()
        self.assertFalse(profile.photo)
        self.assertFalse(profile.photo_consent)
        self.assertEqual(profile.skin_traits, {})
        self.assertFalse(MakeoverPreview.objects.exists())
        self.assertFalse(Path(photo_path).exists())
        self.assertFalse(Path(preview_path).exists())

    def test_keeping_consent_keeps_photo(self):
        from django.core.files.base import ContentFile

        user = User.objects.create_user("pk", password="pw12345!x")
        img = cv2.imencode(".jpg", np.full((60, 60, 3), 150, np.uint8))[1].tobytes()
        profile = BeautyProfile.objects.create(user=user, photo_consent=True)
        profile.photo.save("a.jpg", ContentFile(img))
        self.client.login(username="pk", password="pw12345!x")
        self.client.post(reverse("profile_edit"), {"skin_type": "dry", "hair_type": "wavy", "photo_consent": "on"})
        profile.refresh_from_db()
        self.assertTrue(profile.photo)
        self.assertTrue(profile.photo_consent)
