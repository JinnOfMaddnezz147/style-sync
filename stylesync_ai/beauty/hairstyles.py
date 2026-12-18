"""
Module 7: transparent hairstyle templates (PNG) used by the virtual makeover.

Each template is an 800x1000 image whose RGB channels hold grey strand shading and whose alpha
channel is the hair shape with a face-shaped hole, so the customer's real face stays visible.
The renderer scales the template to the face width, positions it on the face and tints it.
Templates live in static/hairstyles/. They are stylised illustrations, not photographs.
Regenerate them with: python manage.py make_hair_templates
"""
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None

W, H = 800, 1000
FACE_CENTRE = (400, 480)      # where the face sits inside the template
FACE_AXES = (150, 205)        # half width / half height of the face hole
FACE_WIDTH = 2 * FACE_AXES[0]  # the renderer scales the template so this matches the customer's face width
BASE_SHADE = 190.0            # grey value that means "exactly the chosen colour"
TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "static" / "hairstyles"


def _ellipse(m, centre, axes):
    cv2.ellipse(m, centre, axes, 0, 0, 360, 255, -1)


def _poly(m, pts):
    cv2.fillPoly(m, [np.array(pts, np.int32)], 255)


def _mirror(pts):
    return [(W - x, y) for x, y in pts]


def _pixie(m):
    _ellipse(m, (400, 385), (195, 205))
    m[545:] = 0


def _bob(m):
    _ellipse(m, (400, 375), (200, 195))
    _ellipse(m, (400, 470), (218, 205))
    m[690:] = 0


def _lob(m):
    _bob(m)
    left = [(190, 470), (200, 800), (240, 822), (278, 800), (265, 470)]
    _poly(m, left)
    _poly(m, _mirror(left))


def _long_layers(m):
    _bob(m)
    left = [(180, 470), (170, 900), (205, 938), (228, 905), (255, 952), (278, 470)]
    _poly(m, left)
    _poly(m, _mirror(left))


def _curly_bob(m):
    _ellipse(m, (400, 375), (200, 195))
    _ellipse(m, (400, 470), (205, 195))
    for deg in range(0, 181, 14):
        a = np.deg2rad(deg)
        cv2.circle(m, (int(400 + 215 * np.cos(a)), int(470 + 200 * np.sin(a))), 38, 255, -1)
    for deg in range(180, 361, 24):
        a = np.deg2rad(deg)
        cv2.circle(m, (int(400 + 205 * np.cos(a)), int(385 + 195 * np.sin(a))), 30, 255, -1)


CURTAIN_LEFT = [(400, 262), (318, 272), (262, 345), (248, 445), (285, 350), (335, 300), (400, 285)]
SIDE_SWEEP = [(580, 262), (255, 300), (246, 430), (320, 395), (430, 350), (540, 330), (580, 300)]

# slug: (label, shape function, fringe polygons drawn on top of the face hole)
STYLES = {
    "pixie": ("Textured pixie", _pixie, []),
    "bob": ("Chin-length bob", _bob, []),
    "lob": ("Shoulder-length lob", _lob, []),
    "long_layers": ("Long layers", _long_layers, []),
    "curtain_bangs": ("Long layers with curtain bangs", _long_layers, [CURTAIN_LEFT, _mirror(CURTAIN_LEFT)]),
    "side_fringe_bob": ("Bob with side-swept fringe", _bob, [SIDE_SWEEP]),
    "curly_bob": ("Curly bob", _curly_bob, []),
}
STYLE_CHOICES = [("", "No hairstyle change")] + [(slug, label) for slug, (label, _, _) in STYLES.items()]


def _shading(seed):
    """Grey strand texture: lighter at the crown, darker at the tips, with thin light/dark strands."""
    rng = np.random.default_rng(seed)
    base = np.full((H, W), BASE_SHADE, np.float32) + np.linspace(28, -28, H, dtype=np.float32)[:, None]
    strands = np.zeros((H, W), np.float32)
    for _ in range(1100):
        x, y = int(rng.integers(150, 650)), int(rng.integers(150, 900))
        length, drift = int(rng.integers(40, 170)), float(rng.normal(0, 16))
        cv2.line(strands, (x, y), (int(x + drift), y + length), float(rng.choice([-24, 24])), 1)
    strands = cv2.GaussianBlur(strands, (0, 0), 1.2)
    return np.clip(base + strands * 1.5, 90, 255).astype(np.uint8)


def build_template(slug):
    """Return a BGRA array for the style."""
    if cv2 is None:
        raise RuntimeError("OpenCV is not installed.")
    _, shape_fn, fringes = STYLES[slug]
    alpha = np.zeros((H, W), np.uint8)
    shape_fn(alpha)
    cv2.ellipse(alpha, FACE_CENTRE, FACE_AXES, 0, 0, 360, 0, -1)  # cut the face out
    for fringe in fringes:
        _poly(alpha, fringe)
    alpha = cv2.GaussianBlur(alpha, (0, 0), 2.0)
    grey = _shading(sum(map(ord, slug)))
    return np.dstack([grey, grey, grey, alpha])


def template_path(slug):
    return TEMPLATE_DIR / f"{slug}.png"


def write_templates(overwrite=True):
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    written = []
    for slug in STYLES:
        path = template_path(slug)
        if overwrite or not path.exists():
            cv2.imwrite(str(path), build_template(slug))
            written.append(path)
    return written


def load_template(slug):
    """BGRA template; generated on the fly if the PNG file is missing."""
    if slug not in STYLES:
        raise ValueError("Unknown hairstyle.")
    path = template_path(slug)
    tpl = cv2.imread(str(path), cv2.IMREAD_UNCHANGED) if path.exists() else None
    if tpl is None or tpl.ndim != 3 or tpl.shape[2] != 4:
        tpl = build_template(slug)
    return tpl
