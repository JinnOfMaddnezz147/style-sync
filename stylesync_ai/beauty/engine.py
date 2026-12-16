"""
Rule-based recommendation + planning engine (modules 3, 4, 5, 6 and 8).

No API key or training needed: every suggestion comes from readable lookup tables,
so a student can explain, test and extend it easily. To add an LLM later, call it
inside `explain_plan()` at the bottom and keep everything else unchanged.
"""
from django.conf import settings

EFFORT_RANK = {"low": 1, "medium": 2, "high": 3}
CATEGORY_ORDER = ["skin", "hair", "hairstyle", "makeup", "colour", "fashion"]
PHASE_BY_CATEGORY = {"skin": 1, "hair": 1, "hairstyle": 2, "makeup": 2, "colour": 3, "fashion": 3}
START_WEEK = {1: 1, 2: 5, 3: 9, 4: 13}


def _rec(category, title, details, cost=0, effort="low", keywords=(), priority=5, extra=None):
    return {
        "category": category, "title": title, "details": details, "est_cost": cost,
        "effort": effort, "keywords": list(keywords), "priority": priority, "extra": extra or {},
    }


# ---------------------------------------------------------------- skin (module 3)
SKIN_BASE = {
    "dry": ("Hydration-first routine", "Cream cleanser, hyaluronic acid serum and a ceramide moisturiser morning and night. Avoid hot water and foaming cleansers.", 1800, ["hydrating facial", "facial"]),
    "oily": ("Oil-balancing routine", "Gel cleanser, niacinamide serum and an oil-free gel moisturiser. Clay mask once a week.", 1500, ["clean-up", "facial"]),
    "combination": ("Balanced-zone routine", "Gel cleanser, lightweight moisturiser everywhere and a richer cream only on dry patches. Niacinamide on the T-zone.", 1600, ["facial"]),
    "normal": ("Maintenance routine", "Mild cleanser, vitamin C serum in the morning, moisturiser and sunscreen. Gentle exfoliation once a week.", 1400, ["facial"]),
    "sensitive": ("Barrier-repair routine", "Fragrance-free cleanser, ceramide moisturiser and mineral sunscreen. Add one new product at a time and patch-test first.", 2000, ["soothing facial", "facial"]),
}
# (title, details, cost, effort, keywords, priority)
SKIN_CONCERNS = {
    "acne": ("Acne-control plan", "Salicylic acid (2%) three nights a week, non-comedogenic moisturiser, no picking. A deep-cleansing facial every 4 weeks helps. See a dermatologist for painful or severe acne.", 1200, "medium", ["acne", "clean-up", "facial"], 2),
    "pigmentation": ("Brightening and spot-care plan", "Vitamin C in the morning, sunscreen every day (essential) and a gentle brightening facial monthly. Results take 8-12 weeks.", 1500, "medium", ["brightening", "facial"], 2),
    "dullness": ("Glow-boost routine", "Weekly gentle exfoliation (lactic acid or enzyme), vitamin C and plenty of water. A glow facial before big occasions.", 1000, "low", ["glow", "facial"], 3),
    "ageing": ("Fine-line care", "Retinol (start 2 nights a week), peptide moisturiser and daily SPF. Add an anti-ageing facial every 4-6 weeks.", 2500, "medium", ["anti-ageing", "facial"], 3),
    "dark_circles": ("Under-eye care", "Caffeine or vitamin K eye cream, 7-8 hours of sleep and sunscreen around the eyes. A salon under-eye treatment can help.", 900, "low", ["eye", "facial"], 4),
    "redness": ("Redness-calming care", "Avoid hot water, scrubs and fragrance. Use centella or azelaic acid products and a soothing facial.", 1200, "low", ["soothing facial", "facial"], 3),
    "pores": ("Pore-refining routine", "Niacinamide daily, BHA twice a week and a clay mask weekly. A clean-up every 3-4 weeks keeps pores clear.", 1000, "low", ["clean-up", "facial"], 4),
}


def skin_recommendations(p):
    title, details, cost, kw = SKIN_BASE.get(p.skin_type or "normal")
    recs = [_rec("skin", title, details, cost, "low", kw, 1)]
    for concern in p.skin_concerns or []:
        if concern in SKIN_CONCERNS:
            recs.append(_rec("skin", *SKIN_CONCERNS[concern]))
    if p.sun_exposure == "high":
        recs.append(_rec("skin", "Strong sun-protection habit", "SPF 50 every morning, reapplied every 2-3 hours outdoors, plus a hat or umbrella. This protects every other skin result.", 600, "low", [], 1))
    if p.skin_type == "sensitive" or p.allergies:
        recs.append(_rec("skin", "Patch-test before new products", "Test any new product or salon treatment on a small area first and tell your stylist about your allergies before every visit.", 0, "low", [], 1))
    return recs


# ---------------------------------------------------------------- hair (module 4)
HAIR_BASE = {
    "straight": ("Lightweight smooth-hair care", "Volumising shampoo, light conditioner on the lengths only and a light serum. Avoid heavy oils that make straight hair limp.", 1000, "low", ["hair spa"], 3),
    "wavy": ("Wave-defining care", "Sulphate-free shampoo, leave-in conditioner and a curl cream scrunched into damp hair. Air-dry or diffuse.", 1100, "low", ["hair spa"], 3),
    "curly": ("Curl-moisture routine", "Co-wash or gentle shampoo, deep conditioner weekly, leave-in cream and gel. Detangle only when wet, with fingers or a wide-tooth comb.", 1300, "medium", ["hair spa"], 3),
    "coily": ("Deep-moisture routine", "Moisturise, seal with oil or butter, protective styles and a satin pillowcase. Deep condition weekly and detangle gently.", 1400, "medium", ["hair spa"], 3),
}
TEXTURE_NOTE = {
    "fine": " Fine hair: use lighter products and avoid heavy oils.",
    "medium": "",
    "coarse": " Coarse hair: richer creams and masks work well.",
}
HAIR_CONCERNS = {
    "frizz": ("Frizz control", "Use a silk or anti-frizz serum, avoid rough towel drying and consider a smoothing treatment at the salon.", 4500, "low", ["smoothing", "keratin"], 3),
    "dryness": ("Deep-conditioning treatment", "Weekly hair mask and a salon hair spa every 4-6 weeks. Reduce hot-tool use.", 1500, "low", ["hair spa", "conditioning"], 2),
    "hair_fall": ("Scalp-health plan", "Gentle scalp massage, a scalp treatment at the salon and a balanced diet with enough protein and iron. If hair fall is sudden or heavy, see a doctor.", 1800, "medium", ["scalp"], 2),
    "dandruff": ("Dandruff care", "Anti-dandruff shampoo (ketoconazole or zinc pyrithione) twice a week and an anti-dandruff scalp treatment.", 1200, "low", ["scalp", "dandruff"], 2),
    "thinning": ("Volume and thinning care", "A volumising layered cut, root-lift products and scalp massage. Avoid tight hairstyles.", 1500, "medium", ["scalp"], 3),
    "split_ends": ("Split-end repair", "Trim every 8-10 weeks and use a leave-in serum on the ends. Treatments cannot rejoin split ends, only a trim removes them.", 600, "low", ["trim", "haircut"], 3),
    "damage": ("Damage repair", "Bond-repair treatment, heat protectant every time and no bleaching until the hair recovers.", 3000, "medium", ["repair", "hair spa"], 2),
}


def hair_recommendations(p):
    title, details, cost, effort, kw, prio = HAIR_BASE.get(p.hair_type or "straight")
    details += TEXTURE_NOTE.get(p.hair_texture, "")
    recs = [_rec("hair", title, details, cost, effort, kw, prio)]
    for concern in p.hair_concerns or []:
        if concern in HAIR_CONCERNS:
            recs.append(_rec("hair", *HAIR_CONCERNS[concern]))
    return recs


# hairstyle by face shape and current length: (title, details, effort)
HAIRSTYLES = {
    "oval": {
        "short": ("Textured pixie or crop", "Oval faces suit almost anything. Try a textured crop that shows off balanced proportions.", "low"),
        "medium": ("Layered lob", "A collarbone-length cut with soft layers. Easy to style straight or wavy.", "low"),
        "long": ("Long layers", "Long layers with face-framing pieces keep the balance without losing length.", "low"),
    },
    "round": {
        "short": ("Asymmetric cut with height", "Volume on top and shorter sides lengthen the face. Avoid chin-length bobs.", "medium"),
        "medium": ("Long layered cut past the chin", "Long layers and a side parting create length. Avoid blunt cuts that end at the cheeks.", "medium"),
        "long": ("Long layers with side-swept fringe", "Layers starting below the chin and a side fringe slim the face.", "low"),
    },
    "square": {
        "short": ("Soft, textured crop", "Soft texture on top and rounded edges balance a strong jawline.", "medium"),
        "medium": ("Soft waves and side part", "Waves around the jaw soften angles. Avoid blunt, jaw-length bobs.", "medium"),
        "long": ("Long layers with soft curls", "Long layers with curled ends and a side parting soften the jaw.", "medium"),
    },
    "heart": {
        "short": ("Chin-length bob with side fringe", "A bob with volume near the chin balances a wider forehead.", "low"),
        "medium": ("Layered cut with side-swept fringe", "Side-swept bangs soften the forehead and layers add width at the jaw.", "low"),
        "long": ("Long layers, volume at the ends", "Curls or waves at the ends and a side part balance a narrower chin.", "medium"),
    },
    "oblong": {
        "short": ("Chin-length bob with fringe", "Fringe and width at the sides shorten a longer face.", "low"),
        "medium": ("Voluminous layers with fringe", "Layers with volume at the sides and a fringe add width.", "medium"),
        "long": ("Long layers with curtain bangs", "Curtain bangs and waves add width. Avoid very long, flat, straight hair.", "medium"),
    },
    "unknown": {
        "short": ("Classic textured crop", "Add your face shape for a more tailored cut. A textured crop suits most people.", "low"),
        "medium": ("Soft layered cut", "Add your face shape for a more tailored cut. Soft layers suit most people.", "low"),
        "long": ("Long layers", "Add your face shape for a more tailored cut. Long layers suit most people.", "low"),
    },
}


def hairstyle_recommendations(p):
    shape = p.face_shape or "unknown"
    length = p.hair_length or "medium"
    title, details, effort = HAIRSTYLES[shape][length]
    if p.hair_type in ("curly", "coily"):
        details += " Ask the stylist to cut curly hair dry or in its natural curl pattern."
    return [_rec("hairstyle", f"{title} ({shape} face)" if shape != "unknown" else title, details, 900, effort, ["haircut", "hairstyle"], 2)]


# ---------------------------------------------------------------- colour + makeup (module 5)
PALETTES = {
    "warm": {"name": "Warm", "colours": [("Coral", "#FF7F50"), ("Terracotta", "#E2725B"), ("Mustard", "#E1AD01"), ("Olive", "#808000"), ("Warm brown", "#8B5A2B"), ("Peach", "#FFCBA4")],
             "avoid": "icy pastels and stark blue-whites", "metal": "gold", "hair": "golden brown, honey, copper", "foundation": "golden or yellow-based shades", "lip": "coral, peach, brick red"},
    "cool": {"name": "Cool", "colours": [("Navy", "#1F3A93"), ("Emerald", "#2E8B57"), ("Royal blue", "#4169E1"), ("Raspberry", "#C21E56"), ("Lavender", "#B57EDC"), ("Charcoal", "#36454F")],
             "avoid": "orange, mustard and warm browns", "metal": "silver or white gold", "hair": "ash brown, espresso, blue-black", "foundation": "pink or rosy-based shades", "lip": "berry, rose, blue-red"},
    "neutral": {"name": "Neutral", "colours": [("Teal", "#008080"), ("Dusty rose", "#D08A9B"), ("Soft plum", "#8E4585"), ("Sage", "#9CAF88"), ("Taupe", "#B38B6D"), ("Cream", "#F5F0E1")],
                "avoid": "very neon or very dull shades that wash you out", "metal": "rose gold, or both gold and silver", "hair": "chestnut, soft black, mushroom brown", "foundation": "neutral shades (a mix of yellow and pink)", "lip": "rosewood, mauve, soft red"},
    "olive": {"name": "Olive", "colours": [("Forest green", "#228B22"), ("Burgundy", "#800020"), ("Burnt orange", "#CC5500"), ("Bronze", "#CD7F32"), ("Deep teal", "#006D6D"), ("Khaki", "#BDB76B")],
              "avoid": "pale yellow and washed-out pastels", "metal": "antique gold or bronze", "hair": "dark chocolate, deep espresso, warm mahogany", "foundation": "olive or golden-neutral shades (avoid pink-based)", "lip": "brick, wine, deep coral"},
}
MAKEUP_LOOKS = {
    "natural": ("Skin-first natural look", "Skin tint or tinted moisturiser, cream blush, brow gel and a tinted lip balm. Quick and fresh.", 1500, "low"),
    "minimal": ("Minimal 5-minute look", "Concealer where needed, mascara, tinted lip balm and brow gel. Nothing more.", 900, "low"),
    "glam": ("Soft-glam look", "Full-coverage base, contour and highlight, shimmer eyeshadow, lashes and a defined lip.", 3500, "high"),
    "bold": ("Bold statement look", "Clean base with one strong feature: a vivid lip or graphic eyeliner. Keep the rest simple.", 2500, "medium"),
}


def colour_recommendations(p):
    key = p.undertone or "neutral"
    pal = PALETTES[key]
    guessed = "" if p.undertone else " (undertone not set, so this is a neutral starting point; ask your stylist to confirm with a drape test)"
    depth = f" Skin depth: {p.skin_depth}." if p.skin_depth else ""
    colours = [{"name": n, "hex": h} for n, h in pal["colours"]]
    palette = _rec(
        "colour", f"Your colour palette: {pal['name']} undertone",
        f"Best colours: {', '.join(c['name'] for c in colours)}. Avoid {pal['avoid']}. Jewellery metal: {pal['metal']}.{depth}{guessed}",
        0, "low", ["colour analysis", "consultation"], 2, {"palette": colours},
    )
    hair = _rec("colour", "Hair colour shades that suit you", f"Try {pal['hair']}. A salon colour consultation avoids shades that clash with your skin.", 3500, "high", ["hair colour", "colouring"], 4)
    return [palette, hair]


def makeup_recommendations(p):
    key = p.undertone or "neutral"
    pal = PALETTES[key]
    recs = []
    if p.makeup_frequency == "never":
        recs.append(_rec("makeup", "Makeup starter kit (optional)", "Start with SPF tinted moisturiser, a brow gel and a tinted lip balm. Add one product at a time.", 800, "low", ["makeup lesson"], 5))
    else:
        title, details, cost, effort = MAKEUP_LOOKS.get(p.makeup_style or "natural")
        if p.makeup_frequency == "daily" and effort == "high":
            details += " For daily wear keep the base lightweight and save the full look for occasions."
        recs.append(_rec("makeup", title, details, cost, effort, ["makeup"], 3))
    shade = f"Foundation: {pal['foundation']}. Lips: {pal['lip']}."
    if p.skin_depth:
        shade += f" Depth: {p.skin_depth}."
    if not p.undertone:
        shade += " Undertone not set. Get a shade-match at the salon."
    recs.append(_rec("makeup", "Shade guide", shade, 0, "low", ["shade matching", "makeup"], 3))
    return recs


# ---------------------------------------------------------------- fashion (module 6)
OCCASION_STYLE = {
    "everyday": ("Everyday capsule wardrobe", "Pick 4 tops and 2 bottoms from your palette that all mix and match. Add one statement piece."),
    "office": ("Professional capsule", "Tailored trousers or skirt, two blazers in neutral palette shades and plain tops. Use palette colours near the face."),
    "party": ("Evening looks", "One statement outfit in your strongest palette colour. Keep accessories simple to let it stand out."),
    "bridal": ("Bridal and event styling", "Choose outfit and jewellery shades from your palette. Do a trial look with hair and makeup together a few weeks before."),
}


def fashion_recommendations(p):
    pal = PALETTES[p.undertone or "neutral"]
    title, details = OCCASION_STYLE.get(p.occasion_focus or "everyday")
    names = ", ".join(n for n, _ in pal["colours"][:4])
    budget = p.budget or 0
    tier = "Start with 3-4 versatile pieces and thrift or sale shopping." if budget and budget < 8000 else "Invest in a few good-quality staples and build up over time."
    recs = [_rec("fashion", title, f"{details} Core colours: {names}. {tier}", 2500 if budget < 8000 else 5000, "low", ["styling", "personal styling"], 5)]
    recs.append(_rec("fashion", "Accessories", f"Choose {pal['metal']} jewellery. A scarf or earrings in a palette colour lifts a simple outfit.", 800, "low", [], 6))
    return recs


# ---------------------------------------------------------------- orchestration
def generate_recommendations(profile):
    """Return a list of recommendation dicts for a profile."""
    recs = []
    for fn in (skin_recommendations, hair_recommendations, hairstyle_recommendations,
               colour_recommendations, makeup_recommendations, fashion_recommendations):
        recs.extend(fn(profile))
    return recs


def match_service(rec, services):
    """Cheapest active salon service whose keywords or name match the recommendation."""
    wanted = [k.lower() for k in (rec.keywords or [])]
    found = []
    for s in services:
        if not s.is_active:
            continue
        s_keys = [k.strip().lower() for k in s.keywords.split(",") if k.strip()]
        name = s.name.lower()
        if any(w in s_keys or w in name for w in wanted):
            found.append(s)
    return min(found, key=lambda s: s.price) if found else None


def build_plan(profile, recs, services):
    """
    Combine all categories into one plan.
    1. drop AI suggestions that need more upkeep than the customer wants
    2. match each suggestion to a real salon service (use its price)
    3. spend the budget in priority order; the rest become "later" steps
    4. group steps into 3 phases (foundation, look, finishing)
    """
    maint = EFFORT_RANK.get(profile.maintenance or "medium", 2)
    items = []
    for r in recs:
        if r.status == "rejected":
            continue
        if r.status == "ai" and EFFORT_RANK.get(r.effort, 1) > maint:
            continue
        svc = match_service(r, services)
        items.append((r, svc, svc.price if svc else r.est_cost))
    items.sort(key=lambda t: (t[0].priority, CATEGORY_ORDER.index(t[0].category), t[0].id))

    remaining = profile.budget if profile.budget else None
    steps, total = [], 0
    for r, svc, cost in items:
        affordable = remaining is None or cost <= remaining
        if affordable:
            total += cost
            if remaining is not None:
                remaining -= cost
        phase = PHASE_BY_CATEGORY[r.category] if affordable else 4
        steps.append({
            "phase": phase, "category": r.category, "title": r.title, "description": r.details,
            "cost": cost, "start_week": START_WEEK[phase], "service": svc, "deferred": not affordable,
        })
    steps.sort(key=lambda s: (s["phase"], CATEGORY_ORDER.index(s["category"])))
    for i, s in enumerate(steps, 1):
        s["order"] = i

    plan = {"steps": steps, "total_cost": total, "budget": profile.budget or 0}
    plan["title"] = f"Transformation plan for {profile.user.display_name}"
    plan["summary"] = explain_plan(profile, plan)
    return plan


def explain_plan(profile, plan):
    """Template-based explanation. Swap in an LLM call here if you want richer text."""
    cur = settings.CURRENCY_SYMBOL
    active = [s for s in plan["steps"] if not s["deferred"]]
    later = [s for s in plan["steps"] if s["deferred"]]
    cats = ", ".join(c for c in CATEGORY_ORDER if any(s["category"] == c for s in active)) or "none"
    parts = []
    if profile.desired_look:
        parts.append(f"Goal: {profile.desired_look.strip()}")
    parts.append(f"This plan has {len(active)} steps across {cats}, ordered so skin and hair health come first, then your cut and makeup, then colour and styling.")
    if plan["budget"]:
        parts.append(f"Estimated cost: {cur}{plan['total_cost']:,} of your {cur}{plan['budget']:,} budget.")
    else:
        parts.append(f"Estimated cost: {cur}{plan['total_cost']:,}.")
    if later:
        parts.append(f"{len(later)} more suggestions are parked under 'Later' because they go beyond the budget.")
    if profile.maintenance in ("low", "medium"):
        parts.append(f"Suggestions needing high upkeep were left out because you chose {profile.maintenance} maintenance.")
    parts.append("A salon professional will review this plan before you start.")
    return " ".join(parts)
