from django.core.management.base import BaseCommand

from accounts.models import User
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
    help = "Create demo services and demo accounts (password: demo12345)"

    def handle(self, *args, **opts):
        for name, cat, kw, price, mins in SERVICES:
            Service.objects.get_or_create(name=name, defaults=dict(category=cat, keywords=kw, price=price, duration_minutes=mins))
        for username, role, first in (("admin", "admin", "Admin"), ("stylist", "professional", "Asha"), ("customer", "customer", "Demo")):
            user, created = User.objects.get_or_create(username=username, defaults=dict(role=role, first_name=first, email=f"{username}@example.com"))
            if created:
                user.set_password("demo12345")
                if role == "admin":
                    user.is_superuser = True
                user.save()
        self.stdout.write(self.style.SUCCESS("Demo data ready. Logins: admin / stylist / customer, password demo12345"))
