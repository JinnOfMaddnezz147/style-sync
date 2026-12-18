"""Editable site content with safe defaults, plus default service categories."""
from .models import SiteContent

DEFAULT_CONTENT = {
    "home_title": ("Home headline", "Your whole look, planned together."),
    "home_text": ("Home sub-text", "Skincare, haircare, hairstyle, makeup, colours and fashion in one personal plan, reviewed by the experts at our salon."),
    "footer_disclaimer": ("Footer disclaimer", "AI suggestions are estimates reviewed by salon professionals. They are cosmetic guidance, not medical advice."),
    "photo_consent_text": ("Photo consent wording", "I consent to my photo being analysed and stored by the salon so it can estimate my skin tone, hair and show makeover previews. I can delete it at any time."),
}

CORE_CATEGORIES = [
    ("skin", "Skincare", 10), ("hair", "Haircare", 20), ("hairstyle", "Hairstyle", 30),
    ("makeup", "Makeup", 40), ("colour", "Colour analysis / colouring", 50), ("fashion", "Fashion & styling", 60), ("other", "Other", 90),
]


def get_content():
    """Return {key: {'title','body'}} using DB overrides where they exist."""
    data = {k: {"title": t, "body": b} for k, (t, b) in DEFAULT_CONTENT.items()}
    for row in SiteContent.objects.filter(key__in=DEFAULT_CONTENT.keys()):
        if row.body.strip():
            data[row.key]["body"] = row.body
    return data


def ensure_default_categories():
    from .models import ServiceCategory

    for slug, name, order in CORE_CATEGORIES:
        ServiceCategory.objects.get_or_create(slug=slug, defaults={"name": name, "sort_order": order})


def inactive_categories():
    from .models import ServiceCategory

    return set(ServiceCategory.objects.filter(is_active=False).values_list("slug", flat=True))
