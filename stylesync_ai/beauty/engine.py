"""
Rule-based recommendation + planning engine (modules 3, 4, 5, 6 and 8).

No API key or training needed: every suggestion comes from readable lookup tables,
so a student can explain, test and extend it easily. To add an LLM later, call it
inside `explain_plan()` at the bottom and keep everything else unchanged.
"""
import re

from django.conf import settings

from . import llm, ml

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
        recs.append(_rec("skin", "Strong sun-protection habit", "SPF 50 every morning, reapplied every 2-3 hours outdoors, plus a hat or umbrella. This protects every other skin result.", 600, "low", [], 1, {"safe": True}))
    if p.skin_type == "sensitive" or p.allergies:
        recs.append(_rec("skin", "Patch-test before new products", "Test any new product or salon treatment on a small area first and tell your stylist about your allergies before every visit.", 0, "low", [], 1, {"safe": True}))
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
        style = p.makeup_style or ("bold" if "bold" in goals_from_text(p.desired_look) else "natural")
        title, details, cost, effort = MAKEUP_LOOKS.get(style)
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
# (title, outfit formula)
OCCASION_STYLE = {
    "everyday": ("Everyday capsule wardrobe", "Pick 4 tops and 2 bottoms from your palette that all mix and match. Add one statement piece and one layer (jacket or shrug)."),
    "office": ("Professional capsule", "Tailored trousers or a skirt, two blazers in neutral palette shades and plain tops. Wear your best palette colour closest to the face. Add one polished bag and shoes."),
    "party": ("Evening looks", "One statement outfit in your strongest palette colour. Keep accessories simple so the outfit stands out, and choose fabrics with some sheen."),
    "bridal": ("Bridal and event styling", "Choose outfit and jewellery shades from your palette. Do a full trial (outfit, hair and makeup together) 4-6 weeks before, and plan a second outfit for the reception."),
    "casual": ("Relaxed weekend looks", "Soft knits, denim and easy dresses in palette colours. Keep one structured piece (jacket or good sneakers) so it looks put together."),
}
# face shape -> (earrings, necklines)
FACE_ACCESSORIES = {
    "oval": ("most earring shapes work; try studs, hoops or drops", "most necklines work"),
    "round": ("long drops, angular or geometric earrings that add length", "V-necks, open collars and long pendants"),
    "square": ("round hoops, soft drops and curved shapes that soften the jaw", "scoop, cowl and sweetheart necklines"),
    "heart": ("teardrop or chandelier earrings that widen toward the jaw", "scoop, sweetheart and boat necklines"),
    "oblong": ("wide studs, hoops and button earrings that add width", "boat, crew and high necklines; avoid very deep V-necks"),
}
# budget tiers: (upper limit, name, advice, estimated spend)
BUDGET_TIERS = [
    (5000, "Essentials", "Start with 3-4 versatile pieces; use sale and thrift shopping and re-style what you own.", 2000),
    (10000, "Core wardrobe", "Buy 5-6 mix-and-match pieces plus one good accessory. Spend more on items you wear most.", 4000),
    (20000, "Build-up", "Invest in a few quality staples (blazer, shoes, bag) and fill gaps with affordable pieces.", 7000),
    (None, "Investment", "Invest in tailored, higher-quality staples and one statement outfit; add seasonal pieces slowly.", 12000),
]


def _tier(budget):
    for limit, name, advice, cost in BUDGET_TIERS:
        if limit is None or (budget or 0) < limit:
            return name, advice, cost
    return BUDGET_TIERS[-1][1:]


def fashion_recommendations(p):
    pal = PALETTES[p.undertone or "neutral"]
    goals = goals_from_text(p.desired_look)
    occasion = p.occasion_focus or ("bridal" if "bridal" in goals else "office" if "professional" in goals else "everyday")
    title, details = OCCASION_STYLE.get(occasion, OCCASION_STYLE["everyday"])
    names = ", ".join(n for n, _ in pal["colours"][:4])
    tier_name, tier_advice, tier_cost = _tier(p.budget)
    recs = [_rec("fashion", title, f"{details} Core colours: {names}. {tier_name} budget tier: {tier_advice}", tier_cost, "low", ["styling", "personal styling"], 5)]
    ear, neck = FACE_ACCESSORIES.get(p.face_shape, (None, None))
    if ear:
        shape_text = f"For a {p.face_shape} face: earrings: {ear}. Necklines: {neck}."
    else:
        shape_text = "Add your face shape to get earring and neckline advice tailored to you."
    recs.append(_rec("fashion", "Accessories, earrings and necklines", f"Choose {pal['metal']} jewellery. {shape_text} A scarf or earrings in a palette colour lifts a simple outfit.", 800, "low", [], 6))
    return recs


# ---------------------------------------------------------------- photo observations (modules 3 and 4)
def photo_trait_recommendations(p):
    """Turn photo-based estimates (redness, shine, texture, hair tone, frizz) into gentle observations."""
    recs = []
    sk = p.skin_traits or {}
    notes = []
    if sk.get("redness") == "high":
        notes.append("visible redness (choose calming, fragrance-free products)")
    if sk.get("shine") == "high":
        notes.append("shine in the T-zone (an oil-balancing step may help)")
    if sk.get("texture") == "uneven":
        notes.append("uneven texture or blemish marks (gentle exfoliation and consistent SPF can help)")
    if notes:
        recs.append(_rec("skin", "Photo-based skin observations", "Your photo suggests " + "; ".join(notes) + ". These are rough estimates from one photo and are affected by lighting, makeup and camera, so a stylist will confirm in person.", 0, "low", [], 4, {"safe": True}))
    hr = p.hair_traits or {}
    notes = []
    if hr.get("tone"):
        notes.append(f"your current hair looks {hr['tone']}")
    if hr.get("frizz") == "high":
        notes.append("the hair edge looks textured or frizzy (a smoothing or hydrating routine may help)")
    if notes:
        recs.append(_rec("hair", "Photo-based hair observations", "From your photo: " + "; ".join(notes) + ". This is an estimate and a stylist will confirm.", 0, "low", [], 4, {"safe": True}))
    return recs


# ---------------------------------------------------------------- previous treatments, allergies, goals
RECENT = re.compile(
    r"\b(recent(?:ly)?|last (?:week|month|few weeks)|this (?:week|month)|yesterday|days? ago|weeks? ago|"
    r"(?:1|2|3|4|5|6|one|two|three|four|five|six) months? ago|currently|just (?:had|did|got))\b", re.I)
TREATMENT_PATTERNS = {
    "bleach": r"bleach|lighten(?:ed|ing)|highlights?|balayage|ombre",
    "colour": r"hair colou?r|\bdye[ds]?\b|colou?red my hair|\btint(?:ed)?\b|henna",
    "smoothing": r"keratin|smoothing|rebonding|straighten(?:ing|ed)|relax(?:er|ed)",
    "peel": r"\bpeel|microneedling|dermaroller|dermapen|dermabrasion",
    "retinoid": r"retinol|retinoid|tretinoin|isotretinoin|accutane|adapalene",
    "laser": r"\blaser|\bipl\b",
    "waxing": r"wax(?:ing|ed)|threading|dermaplaning",
    "filler": r"filler|botox|injectable|thread lift",
}
HAIR_RISKY_KEYWORDS = {"hair colour", "colouring", "smoothing", "keratin"}
SKIN_ACTIVE_FLAGS = {"peel", "retinoid", "laser"}


def parse_treatments(text):
    """Return (set of treatment flags, whether the text sounds recent)."""
    text = text or ""
    flags = {name for name, pattern in TREATMENT_PATTERNS.items() if re.search(pattern, text, re.I)}
    return flags, bool(RECENT.search(text))


def _note(category, title, details, priority=1):
    return _rec(category, title, details, 0, "low", [], priority, {"warning": True, "safe": True})


def apply_history(profile, recs):
    """Use previous_treatments: add safety notes and, if the treatment sounds recent, remove conflicting advice."""
    flags, recent = parse_treatments(profile.previous_treatments)
    if not flags:
        return recs
    out = list(recs)
    hair_chem = flags & {"bleach", "colour", "smoothing"}
    if hair_chem:
        out.append(_note("hair", "Recovery first: chemically treated hair", "Because you have had hair colour, bleach or smoothing, start with moisture and bond-repair care, use heat protectant and avoid further chemical services until the hair feels strong. Tell your stylist what was done and when."))
        if not any(r["title"] == "Damage repair" for r in out):
            out.append(_rec("hair", *HAIR_CONCERNS["damage"][:5], 1))
    if recent and hair_chem:
        out = [r for r in out if not (r["category"] in ("hair", "colour") and (set(r["keywords"]) & HAIR_RISKY_KEYWORDS))]
        out = [r for r in out if r["title"] != "Hair colour shades that suit you"]
        out.append(_note("colour", "Wait before new hair colour or smoothing", "Your recent chemical hair treatment means colour and smoothing are held back for now. Most stylists advise waiting several weeks and doing a strand test first."))
    if "smoothing" in flags and recent:
        out.append(_note("hair", "Aftercare for smoothing or keratin", "Use sulphate-free shampoo and follow your stylist's aftercare timeline. Avoid colouring for a few weeks."))
    skin_active = flags & SKIN_ACTIVE_FLAGS
    if skin_active:
        if recent:
            out = [r for r in out if r["category"] != "skin" or r["extra"].get("safe")]
            out.append(_note("skin", "Gentle recovery care", "Because of your recent peel, laser or retinoid, pause exfoliating acids, retinol and scrubs. Use a gentle cleanser, a plain moisturiser and daily SPF, and follow the aftercare from whoever treated you. Ask your professional before adding actives."))
        else:
            out.append(_note("skin", "Tell us about past peels, lasers or retinoids", "Past peels, lasers or retinoids can make skin more reactive. Mention them before any facial and introduce exfoliating acids slowly."))
    if "waxing" in flags:
        out.append(_note("skin", "After waxing or threading", "Avoid scrubs, acids and heat on waxed areas for about 48 hours."))
    if "filler" in flags:
        out.append(_note("skin", "After fillers or injectables", "Tell your professional before facials or massage, and follow your clinician's advice about heat and pressure on the area."))
    return out


ALLERGY_PATTERNS = {
    # name: (regex on the customer's allergy text, words to look for in suggestions, remove rule?)
    "salicylic acid": (r"salicyl|\bbha\b|aspirin", ["salicylic", "bha"]),
    "retinol": (r"retin|vitamin a", ["retinol", "retinoid"]),
    "fragrance": (r"fragrance|perfume|parfum|scent", ["fragrance"]),
    "hair dye": (r"hair dye|\bdye\b|\bppd\b|paraphenylene|hair colou?r|ammonia|henna", ["hair colour", "colouring", "colour shades"]),
    "AHA acids": (r"glycolic|lactic|\baha\b", ["glycolic", "lactic", "aha"]),
    "vitamin C": (r"vitamin c|ascorbic", ["vitamin c"]),
    "niacinamide": (r"niacinamide|vitamin b3", ["niacinamide"]),
    "keratin or formaldehyde": (r"keratin|formaldehyde|formalin", ["keratin", "smoothing"]),
    "nickel or metals": (r"nickel|metal", ["jewellery"]),
}
REMOVE_FOR_ALLERGY = {"hair dye", "keratin or formaldehyde"}


def allergy_flags(text):
    return [name for name, (pattern, _) in ALLERGY_PATTERNS.items() if re.search(pattern, text or "", re.I)]


def apply_allergies(profile, recs):
    """Check the customer's allergies against each suggestion instead of one generic card."""
    flags = allergy_flags(profile.allergies)
    if not flags:
        return recs
    out, removed = [], []
    for r in recs:
        blob = " ".join([r["title"], r["details"], " ".join(r["keywords"])]).lower()
        hits = [f for f in flags if re.search(r"\b(?:" + "|".join(re.escape(w) for w in ALLERGY_PATTERNS[f][1]) + r")", blob)]
        if not hits:
            out.append(r)
            continue
        if set(hits) & REMOVE_FOR_ALLERGY and not r["extra"].get("safe"):
            removed.append(r["title"])
            continue
        r = dict(r)
        r["details"] += f" Allergy alert: this mentions {', '.join(hits)}, which you listed. Skip it or ask your stylist for a substitute."
        r["extra"] = {**r["extra"], "warning": True}
        out.append(r)
    out = [r for r in out if r["title"] != "Patch-test before new products"]
    detail = f"You listed allergies that match: {', '.join(flags)}. Tell your stylist before every visit and patch-test anything new."
    if removed:
        detail += f" Left out because of your allergy: {', '.join(removed)}."
    out.append(_note("skin", "Your allergy safety checks", detail))
    return out


GOAL_PATTERNS = {
    "bridal": r"bridal|bride|wedding|engagement|reception",
    "glow": r"\bglow|radiant|luminous|clear skin|bright(?:er)? skin",
    "low_upkeep": r"low[- ]?(?:upkeep|maintenance)|easy|quick|minimal|wash[- ]and[- ]go|effortless|no[- ]fuss",
    "volume": r"volum|thick(?:er)?|fuller|body",
    "bold": r"\bbold|statement|dramatic|edgy|glam",
    "natural": r"natural|no[- ]makeup|fresh|subtle",
    "professional": r"professional|office|corporate|polished|interview",
    "anti_ageing": r"younger|anti[- ]?age|firm|wrinkle|youthful",
}


def goals_from_text(text):
    return {name for name, pattern in GOAL_PATTERNS.items() if re.search(pattern, text or "", re.I)}


def apply_goals(profile, recs):
    """Use desired_look keywords to add suggestions and move the matching ones up the priority list."""
    goals = goals_from_text(profile.desired_look)
    if not goals:
        return recs
    out = [dict(r) for r in recs]
    titles = {r["title"] for r in out}

    def boost(categories):
        for r in out:
            if r["category"] in categories and not r["extra"].get("safe"):
                r["priority"] = max(1, r["priority"] - 1)

    def add(rec):
        if rec["title"] not in titles:
            out.append(rec)
            titles.add(rec["title"])

    if "bridal" in goals:
        boost({"skin", "hairstyle", "makeup", "hair"})
        add(_rec("makeup", "Bridal trial and timeline", "Start skin prep about 3 months before. Do a hair and makeup trial 4-6 weeks ahead, use only products you have already tested on your skin, and keep a touch-up kit for the day.", 1500, "low", ["makeup", "bridal"], 2))
    if "glow" in goals:
        boost({"skin"})
        add(_rec("skin", *SKIN_CONCERNS["dullness"]))
    if "anti_ageing" in goals:
        add(_rec("skin", *SKIN_CONCERNS["ageing"]))
    if "volume" in goals:
        boost({"hair", "hairstyle"})
        add(_rec("hair", *HAIR_CONCERNS["thinning"]))
    if "bold" in goals:
        boost({"makeup", "colour"})
    if "professional" in goals:
        boost({"fashion", "hairstyle"})
    return out


def effective_maintenance(profile):
    """Declared upkeep time, but 'low upkeep' in the desired look wins."""
    if "low_upkeep" in goals_from_text(profile.desired_look):
        return "low"
    return profile.maintenance or "medium"


# ---------------------------------------------------------------- orchestration
def core_traits(profile):
    """Traits that, when changed, make earlier reviewed recommendations out of date."""
    return {"skin_type": profile.skin_type, "hair_type": profile.hair_type, "face_shape": profile.face_shape, "undertone": profile.undertone}


def generate_recommendations(profile, skip_categories=()):
    """Return a list of recommendation dicts for a profile."""
    recs = []
    for fn in (skin_recommendations, hair_recommendations, hairstyle_recommendations,
               colour_recommendations, makeup_recommendations, fashion_recommendations, photo_trait_recommendations):
        recs.extend(fn(profile))
    recs = apply_goals(profile, recs)
    recs = apply_history(profile, recs)
    recs = apply_allergies(profile, recs)
    seen, unique = set(), []
    for r in recs:
        if r["category"] in skip_categories or r["title"] in seen:
            continue
        seen.add(r["title"])
        unique.append(r)
    return unique


def match_service(rec, services, ranker=None):
    """
    Pick the best salon service for a recommendation.
    Candidates are services with a matching keyword; if none, same-category services that the
    TF-IDF similarity (beauty/ml.py) scores as a clear match. Advice with no keywords is product-only.
    """
    if not rec.keywords:
        return None
    active = [s for s in services if s.is_active]
    if not active:
        return None
    wanted = [k.lower() for k in rec.keywords]
    hits = []
    for s in active:
        s_keys = [k.strip().lower() for k in s.keywords.split(",") if k.strip()]
        if any(w in s_keys or w in s.name.lower() for w in wanted):
            hits.append(s)
    ranker = ranker or ml.ServiceRanker(active)
    query = f"{rec.title} {rec.details} {' '.join(rec.keywords)}"
    scores = {s.pk: score for s, score in ranker.rank(query)}
    pool = hits or [s for s in active if s.category == rec.category and scores.get(s.pk, 0) >= 0.2]
    if not pool:
        return None
    return max(pool, key=lambda s: (scores.get(s.pk, 0), -s.price))


def build_plan(profile, recs, services, skip_categories=()):
    """
    Combine all categories into one plan.
    1. drop AI suggestions that need more upkeep than the customer wants
    2. match each suggestion to a real salon service (use its price)
    3. spend the budget in priority order; the rest become "later" steps (a budget of 0 funds only free items)
    4. group steps into 3 phases (foundation, look, finishing)
    """
    maint = EFFORT_RANK.get(effective_maintenance(profile), 2)
    active_services = [s for s in services if s.is_active]
    ranker = ml.ServiceRanker(active_services)
    items = []
    for r in recs:
        if r.status == "rejected" or getattr(r, "is_outdated", False) or r.category in skip_categories:
            continue
        if r.status == "ai" and EFFORT_RANK.get(r.effort, 1) > maint and not r.extra.get("safe"):
            continue
        svc = match_service(r, active_services, ranker)
        items.append((r, svc, svc.price if svc else r.est_cost))
    items.sort(key=lambda t: (t[0].priority, CATEGORY_ORDER.index(t[0].category), t[0].id or 0))

    remaining = profile.budget  # None = no limit; 0 = nothing paid fits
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

    plan = {"steps": steps, "total_cost": total, "budget": profile.budget if profile.budget is not None else 0,
            "has_budget": profile.budget is not None}
    plan["title"] = f"Transformation plan for {profile.user.display_name}"
    plan["summary"] = explain_plan(profile, plan)
    return plan


def template_explanation(profile, plan):
    """Built-in explanation used when no LLM is configured or the LLM call fails."""
    cur = settings.CURRENCY_SYMBOL
    active = [s for s in plan["steps"] if not s["deferred"]]
    later = [s for s in plan["steps"] if s["deferred"]]
    cats = ", ".join(c for c in CATEGORY_ORDER if any(s["category"] == c for s in active)) or "none"
    parts = []
    if profile.desired_look:
        parts.append(f"Goal: {profile.desired_look.strip()}")
    parts.append(f"This plan has {len(active)} steps across {cats}, ordered so skin and hair health come first, then your cut and makeup, then colour and styling.")
    if plan["has_budget"]:
        parts.append(f"Estimated cost: {cur}{plan['total_cost']:,} of your {cur}{plan['budget']:,} budget.")
    else:
        parts.append(f"Estimated cost: {cur}{plan['total_cost']:,}.")
    if later:
        parts.append(f"{len(later)} more suggestions are parked under 'Later' because they go beyond the budget.")
    effective = effective_maintenance(profile)
    if effective in ("low", "medium") and (profile.maintenance in ("low", "medium") or effective == "low"):
        parts.append(f"Suggestions needing high upkeep were left out because you want {effective} maintenance.")
    return " ".join(parts)


def explain_plan(profile, plan):
    """LLM explanation when ANTHROPIC_API_KEY is set; otherwise (or on any failure) the template."""
    text = llm.explain_with_llm(profile, plan) or template_explanation(profile, plan)
    return text + " A salon professional will review this plan before you start."
