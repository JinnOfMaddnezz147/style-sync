from django.conf import settings
from django.db import models

CATEGORIES = [
    ("skin", "Skincare"),
    ("hair", "Haircare"),
    ("hairstyle", "Hairstyle"),
    ("makeup", "Makeup"),
    ("colour", "Colour analysis / colouring"),
    ("fashion", "Fashion & styling"),
    ("other", "Other"),
]


class Service(models.Model):
    """Module 10: salon service catalogue (managed by admin)."""

    name = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    keywords = models.CharField(
        max_length=200, blank=True,
        help_text="Comma-separated words the planner uses to match this service, e.g. facial, clean-up",
    )
    price = models.PositiveIntegerField()
    duration_minutes = models.PositiveIntegerField(default=60)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return self.name


class Consultation(models.Model):
    """Module 9: a consultation visit with expert notes."""

    profile = models.ForeignKey("beauty.BeautyProfile", on_delete=models.CASCADE, related_name="consultations")
    professional = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    summary = models.TextField()
    follow_up_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Treatment(models.Model):
    profile = models.ForeignKey("beauty.BeautyProfile", on_delete=models.CASCADE, related_name="treatments")
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="treatments")
    professional = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    performed_on = models.DateField()
    price = models.PositiveIntegerField(help_text="Amount charged")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-performed_on", "-id"]


class ProgressEntry(models.Model):
    """Progress note or customer feedback after a visit."""

    profile = models.ForeignKey("beauty.BeautyProfile", on_delete=models.CASCADE, related_name="progress")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    note = models.TextField()
    satisfaction = models.PositiveSmallIntegerField(
        null=True, blank=True, choices=[(i, f"{i} / 5") for i in range(1, 6)], help_text="Optional rating"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "progress entries"
