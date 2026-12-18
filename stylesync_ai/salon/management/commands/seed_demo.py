from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from beauty.models import BeautyProfile, Recommendation, TransformationPlan, PlanStep
from salon.content import ensure_default_categories
from salon.models import Service

SERVICES = [
    ("Classic Facial", "skin", "facial", 1200, 60), ("Hydrating Facial", "skin", "hydrating facial, facial", 1800, 75),
    ("Deep-Cleansing Clean-up", "skin", "clean-up, acne, facial", 900, 45), ("Brightening Facial", "skin", "brightening, glow, facial", 2000, 75),
    ("Anti-Ageing Facial", "skin", "anti-ageing, facial", 2800, 90), ("Soothing Facial", "skin", "soothing facial, redness", 1700, 60),
    ("Hair Spa", "hair", "hair spa, conditioning, repair", 1500, 60), ("Scalp Treatment", "hair", "scalp, dandruff", 1800, 45),
    ("Smoothing Treatment", "hair", "smoothing, keratin", 5500, 180), ("Haircut and Style", "hairstyle", "haircut, hairstyle, trim", 800, 45),
    ("Trim", "hairstyle", "trim", 400, 20), ("Makeup Application", "makeup", "makeup", 2500, 60),
    ("Makeup Lesson and Shade Match", "makeup", "makeup lesson, shade matching", 1500, 60), ("Colour Analysis Session", "colour", "colour analysis, consultation", 1000, 45),
    ("Global Hair Colour", "colour", "hair colour, colouring", 4000, 150), ("Personal Styling Session", "fashion", "styling, personal styling", 2000, 90),
]


class Command(BaseCommand):
    help = "Create realistic demo salon data (admin password: 1234; other demo accounts: Password@123)"

    @transaction.atomic
    def handle(self, *args, **opts):
        ensure_default_categories()
        for name, cat, kw, price, mins in SERVICES:
            Service.objects.get_or_create(name=name, defaults=dict(category=cat, keywords=kw, price=price, duration_minutes=mins))
        people = [
            ("admin", "admin", "Admin", "", "admin@example.com"),
            ("stylist", "professional", "Sofia", "Patel", "sofia.stylist@example.com"),
            ("emma.wilson", "customer", "Emma", "Wilson", "emma.wilson@example.com"),
            ("amelia.clarke", "customer", "Amelia", "Clarke", "amelia.clarke@example.com"),
            ("mia.thompson", "customer", "Mia", "Thompson", "mia.thompson@example.com"),
        ]
        users = {}
        for username, role, first, last, email in people:
            user, created = User.objects.get_or_create(username=username, defaults={"role": role, "first_name": first, "last_name": last, "email": email})
            if role == "admin":
                user.set_password("1234")
                user.is_superuser = True
            else:
                user.role, user.first_name, user.last_name, user.email = role, first, last, email
                user.set_password("Password@123")
            user.save()
            users[username] = user

        profiles = [
            ("emma.wilson", "combination", "wavy", "medium", "long", ["dullness", "dark_circles"], ["frizz"], "natural", "party", 12000, "Soft, polished glow with low-maintenance waves."),
            ("amelia.clarke", "dry", "curly", "coarse", "medium", ["redness"], ["dryness", "damage"], "minimal", "office", 9000, "Healthy defined curls and a fresh everyday look."),
            ("mia.thompson", "oily", "straight", "fine", "long", ["pores", "acne"], ["hair_fall"], "glam", "bridal", 25000, "Elegant event-ready style with luminous makeup."),
        ]
        for username, skin, hair, texture, length, skin_issues, hair_issues, makeup, occasion, budget, look in profiles:
            profile, _ = BeautyProfile.objects.get_or_create(user=users[username])
            profile.skin_type, profile.skin_concerns = skin, skin_issues
            profile.hair_type, profile.hair_texture, profile.hair_length, profile.hair_concerns = hair, texture, length, hair_issues
            profile.makeup_style, profile.occasion_focus, profile.budget, profile.desired_look = makeup, occasion, budget, look
            profile.maintenance, profile.undertone = "medium", "neutral"
            profile.save()
            rec, _ = Recommendation.objects.get_or_create(profile=profile, category="skin", title="A gentle, balanced skincare routine", defaults={"details": "Keep the routine simple with a gentle cleanser, comfortable moisturiser and daily broad-spectrum sunscreen. Introduce new products one at a time.", "est_cost": 1800, "effort": "low", "priority": 1, "status": "approved", "reviewed_by": users["stylist"], "pro_note": "Reviewed by Sofia. Adjust if your skin feels uncomfortable."})
            plan, _ = TransformationPlan.objects.get_or_create(profile=profile, title="Your personalised beauty plan", defaults={"summary": "A considered starting point for your skincare, haircare and personal style. Your salon professional can tailor each step with you.", "budget_snapshot": budget, "total_cost": 3000, "status": "approved", "reviewed_by": users["stylist"], "pro_note": "Approved. We can refine the routine at your next consultation."})
            PlanStep.objects.get_or_create(plan=plan, order=1, defaults={"phase": 1, "category": "skin", "title": "Begin a gentle daily routine", "description": "Use a gentle cleanser, moisturiser and sunscreen consistently.", "cost": 1800, "start_week": 1})
            PlanStep.objects.get_or_create(plan=plan, order=2, defaults={"phase": 2, "category": "hair", "title": "Book a hair and scalp consultation", "description": "Discuss your hair goals and a suitable care routine with your stylist.", "cost": 1200, "start_week": 5})
        self.stdout.write(self.style.SUCCESS("Demo data ready. Admin password: 1234. Other demo account passwords: Password@123."))
        self.stdout.write("admin (existing credentials), stylist (Sofia Patel), emma.wilson, amelia.clarke, mia.thompson")
