from django.conf import settings
from django.db import models

SKIN_TYPES = [("dry", "Dry"), ("oily", "Oily"), ("combination", "Combination"), ("normal", "Normal"), ("sensitive", "Sensitive")]
SKIN_CONCERNS = [
    ("acne", "Acne / breakouts"), ("pigmentation", "Pigmentation / dark spots"), ("dullness", "Dullness"),
    ("ageing", "Fine lines / ageing"), ("dark_circles", "Dark circles"), ("redness", "Redness"), ("pores", "Large pores"),
]
HAIR_TYPES = [("straight", "Straight"), ("wavy", "Wavy"), ("curly", "Curly"), ("coily", "Coily")]
HAIR_TEXTURES = [("fine", "Fine"), ("medium", "Medium"), ("coarse", "Coarse")]
HAIR_LENGTHS = [("short", "Short"), ("medium", "Medium"), ("long", "Long")]
HAIR_CONCERNS = [
    ("frizz", "Frizz"), ("dryness", "Dryness"), ("hair_fall", "Hair fall"), ("dandruff", "Dandruff"),
    ("thinning", "Thinning"), ("split_ends", "Split ends"), ("damage", "Colour / heat damage"),
]
MAKEUP_STYLES = [("natural", "Natural"), ("minimal", "Minimal"), ("glam", "Glam"), ("bold", "Bold")]
MAKEUP_FREQ = [("never", "Never"), ("occasionally", "Occasionally"), ("daily", "Daily")]
LEVELS = [("low", "Low"), ("medium", "Medium"), ("high", "High")]
OCCASIONS = [("everyday", "Everyday"), ("office", "Office / professional"), ("party", "Party / evenings"), ("bridal", "Bridal / wedding")]
FACE_SHAPES = [("oval", "Oval"), ("round", "Round"), ("square", "Square"), ("heart", "Heart"), ("oblong", "Oblong")]
SKIN_DEPTHS = [("fair", "Fair"), ("light", "Light"), ("medium", "Medium"), ("tan", "Tan"), ("deep", "Deep")]
UNDERTONES = [("warm", "Warm"), ("cool", "Cool"), ("neutral", "Neutral"), ("olive", "Olive")]

CATEGORY_CHOICES = [
    ("skin", "Skincare"), ("hair", "Haircare"), ("hairstyle", "Hairstyle"),
    ("makeup", "Makeup"), ("colour", "Colour analysis"), ("fashion", "Fashion & styling"),
]


class BeautyProfile(models.Model):
    """Module 2: the unified beauty profile."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="beauty_profile")

    # skin
    skin_type = models.CharField(max_length=20, choices=SKIN_TYPES, blank=True)
    skin_concerns = models.JSONField(default=list, blank=True)
    # hair
    hair_type = models.CharField(max_length=20, choices=HAIR_TYPES, blank=True)
    hair_texture = models.CharField(max_length=20, choices=HAIR_TEXTURES, blank=True)
    hair_length = models.CharField(max_length=20, choices=HAIR_LENGTHS, blank=True)
    hair_concerns = models.JSONField(default=list, blank=True)
    # style and lifestyle
    makeup_style = models.CharField(max_length=20, choices=MAKEUP_STYLES, blank=True)
    makeup_frequency = models.CharField(max_length=20, choices=MAKEUP_FREQ, blank=True)
    occasion_focus = models.CharField(max_length=20, choices=OCCASIONS, blank=True)
    sun_exposure = models.CharField(max_length=10, choices=LEVELS, blank=True)
    maintenance = models.CharField("Time you can spend on upkeep", max_length=10, choices=LEVELS, blank=True)
    budget = models.PositiveIntegerField(null=True, blank=True, help_text="Total budget for the whole transformation plan")
    desired_look = models.TextField(blank=True)
    previous_treatments = models.TextField(blank=True)
    allergies = models.TextField("Allergies / sensitivities", blank=True)

    # optional photo (explicit consent)
    photo = models.ImageField(upload_to="photos/%Y/%m/", null=True, blank=True)
    photo_consent = models.BooleanField(
        "I consent to my photo being analysed and stored by the salon", default=False
    )
    face_shape = models.CharField(max_length=20, choices=FACE_SHAPES, blank=True)
    skin_depth = models.CharField(max_length=20, choices=SKIN_DEPTHS, blank=True)
    undertone = models.CharField(max_length=20, choices=UNDERTONES, blank=True)
    analysis_note = models.CharField(max_length=300, blank=True)
    skin_traits = models.JSONField(default=dict, blank=True)  # photo estimate: redness, shine, texture
    hair_traits = models.JSONField(default=dict, blank=True)  # photo estimate: tone, frizz

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user.display_name}"

    @property
    def completeness(self):
        keys = [self.skin_type, self.hair_type, self.hair_length, self.makeup_style, self.occasion_focus,
                self.maintenance, self.budget, self.desired_look, self.face_shape, self.undertone]
        return int(100 * sum(1 for k in keys if k) / len(keys))

    @property
    def ready_for_analysis(self):
        return bool(self.skin_type and self.hair_type)


class Recommendation(models.Model):
    """Modules 3-6: one AI suggestion, reviewable by a salon professional."""

    STATUS = [("ai", "AI suggestion"), ("approved", "Approved"), ("modified", "Modified by expert"), ("rejected", "Rejected")]

    profile = models.ForeignKey(BeautyProfile, on_delete=models.CASCADE, related_name="recommendations")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    title = models.CharField(max_length=160)
    details = models.TextField()
    est_cost = models.PositiveIntegerField(default=0)
    effort = models.CharField(max_length=10, choices=LEVELS, default="low")
    priority = models.PositiveSmallIntegerField(default=5)
    keywords = models.JSONField(default=list, blank=True)
    extra = models.JSONField(default=dict, blank=True)  # e.g. colour palette swatches
    status = models.CharField(max_length=10, choices=STATUS, default="ai")
    generated_for = models.JSONField(default=dict, blank=True)  # core traits when generated
    is_outdated = models.BooleanField(default=False)  # profile traits changed since this was reviewed
    pro_note = models.TextField("Expert note", blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "priority", "id"]

    def __str__(self):
        return f"{self.get_category_display()}: {self.title}"


class TransformationPlan(models.Model):
    """Module 8: the unified plan."""

    STATUS = [
        ("pending", "Awaiting salon review"), ("approved", "Approved"),
        ("changes", "Changes requested"), ("superseded", "Superseded"),
    ]

    profile = models.ForeignKey(BeautyProfile, on_delete=models.CASCADE, related_name="plans")
    title = models.CharField(max_length=160)
    summary = models.TextField()
    budget_snapshot = models.PositiveIntegerField(default=0)
    total_cost = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=12, choices=STATUS, default="pending")
    pro_note = models.TextField("Expert note", blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def active_steps(self):
        return self.steps.filter(deferred=False)

    @property
    def progress_percent(self):
        steps = self.active_steps
        total = steps.count()
        return int(100 * steps.filter(done=True).count() / total) if total else 0


class PlanStep(models.Model):
    PHASES = {1: "Phase 1 · Weeks 1-4 · Foundation", 2: "Phase 2 · Weeks 5-8 · Look", 3: "Phase 3 · Weeks 9-12 · Finishing", 4: "Later · outside current budget"}

    plan = models.ForeignKey(TransformationPlan, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveSmallIntegerField(default=0)
    phase = models.PositiveSmallIntegerField(default=1)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    title = models.CharField(max_length=160)
    description = models.TextField()
    cost = models.PositiveIntegerField(default=0)
    start_week = models.PositiveSmallIntegerField(default=1)
    service = models.ForeignKey("salon.Service", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    deferred = models.BooleanField(default=False)
    done = models.BooleanField(default=False)

    class Meta:
        ordering = ["phase", "order"]

    @property
    def phase_label(self):
        return self.PHASES.get(self.phase, "")


class MakeoverPreview(models.Model):
    """Module 7: saved virtual preview."""

    profile = models.ForeignKey(BeautyProfile, on_delete=models.CASCADE, related_name="previews")
    image = models.ImageField(upload_to="previews/%Y/%m/")
    label = models.CharField(max_length=160)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
