"""Module 7: approximate virtual makeover (hair colour, hairstyle overlay, lips, blush, eyeshadow, eyeliner)."""
import math

from . import hairstyles
from .imaging import (CHEEK_BLUSH, CHEEK_L, CHEEK_R, EYE_UPPER, LIPS_INNER, LIPS_OUTER, box_from_landmarks, cv2, detect_face,
                      get_landmarks, hair_mask, np)

HAIR_SHADES = [("", "No change"), ("#6B4423", "Chestnut brown"), ("#A9713B", "Honey brown"), ("#8B3A2B", "Copper red"), ("#2B1B17", "Espresso"), ("#4A2C4F", "Plum violet"), ("#C9A66B", "Caramel blonde")]
LIP_SHADES = [("", "No change"), ("#C21E56", "Raspberry"), ("#B22222", "Classic red"), ("#E2725B", "Terracotta"), ("#D08A9B", "Dusty rose"), ("#800020", "Wine"), ("#FF7F50", "Coral")]
BLUSH_SHADES = [("", "No change"), ("#E9967A", "Peach"), ("#E0829A", "Rose"), ("#CD6155", "Warm berry")]
EYESHADOW_SHADES = [("", "No change"), ("#8E6F9B", "Soft mauve"), ("#B87333", "Copper"), ("#C9A66B", "Champagne gold"), ("#6B8E7F", "Sage green"), ("#4A5D8F", "Smoky navy")]
EYELINER_SHADES = [("", "No eyeliner"), ("#1A1A1A", "Black"), ("#4A2C1A", "Brown")]
HAIRSTYLE_CHOICES = hairstyles.STYLE_CHOICES
MAX_SIDE = 1100  # photos are scaled down to this size before processing to keep previews quick


def _bgr(hex_colour):
    h = hex_colour.lstrip("#")
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))


def _blend(img, mask, colour, strength, sigma):
    mask = cv2.GaussianBlur(mask, (0, 0), max(sigma, 0.5)) * strength
    layer = np.empty_like(img, dtype=np.float32)
    layer[:] = _bgr(colour)
    return (img * (1 - mask[..., None]) + layer * mask[..., None]).astype(np.uint8)


def _recolor_hair(img, mask, hex_colour, strength=0.9):
    """Change hair colour but keep its light/dark strand detail (works in Lab colour space)."""
    lab = cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    b, g, r = _bgr(hex_colour)
    target = cv2.cvtColor(np.array([[[b, g, r]]], np.float32) / 255, cv2.COLOR_BGR2LAB)[0, 0]
    mean_l = lab[..., 0][mask > 0.5].mean()
    new = lab.copy()
    new[..., 0] = np.clip(lab[..., 0] + (target[0] - mean_l) * 0.6, 0, 100)
    chroma = np.clip(new[..., 0] / max(float(target[0]), 10.0), 0.5, 1.2)
    new[..., 1] = target[1] * chroma
    new[..., 2] = target[2] * chroma
    soft = cv2.GaussianBlur(mask, (0, 0), max(img.shape[:2]) / 250)[..., None] * strength
    mixed = lab * (1 - soft) + new * soft
    return np.clip(cv2.cvtColor(mixed.astype(np.float32), cv2.COLOR_LAB2BGR) * 255, 0, 255).astype(np.uint8)


def _remove_hair(img, mask):
    """Paint over the original hair so a new hairstyle template does not sit on top of the old one."""
    m = cv2.dilate((mask > 0.5).astype(np.uint8) * 255, np.ones((9, 9), np.uint8))
    return cv2.inpaint(img, m, 6, cv2.INPAINT_TELEA)


def _overlay_hairstyle(img, style, colour, centre, face_width):
    tpl = hairstyles.load_template(style)
    scale = face_width / hairstyles.FACE_WIDTH
    tpl = cv2.resize(tpl, (max(1, int(tpl.shape[1] * scale)), max(1, int(tpl.shape[0] * scale))), interpolation=cv2.INTER_AREA)
    x0 = int(centre[0] - hairstyles.FACE_CENTRE[0] * scale)
    y0 = int(centre[1] - hairstyles.FACE_CENTRE[1] * scale)
    H, W = img.shape[:2]
    tx0, ty0 = max(0, -x0), max(0, -y0)
    ix0, iy0 = max(0, x0), max(0, y0)
    ix1, iy1 = min(W, x0 + tpl.shape[1]), min(H, y0 + tpl.shape[0])
    if ix1 <= ix0 or iy1 <= iy0:
        return img
    part = tpl[ty0:ty0 + (iy1 - iy0), tx0:tx0 + (ix1 - ix0)]
    alpha = (part[..., 3:4].astype(np.float32) / 255) * 0.97
    tint = np.array(_bgr(colour), np.float32) * (part[..., :3].astype(np.float32) / hairstyles.BASE_SHADE)
    out = img.copy()
    region = out[iy0:iy1, ix0:ix1].astype(np.float32)
    out[iy0:iy1, ix0:ix1] = np.clip(region * (1 - alpha) + np.clip(tint, 0, 255) * alpha, 0, 255).astype(np.uint8)
    return out


# ---- landmark-based masks (fall back to ellipses on the face box when landmarks are unavailable)
def _poly(shape, pts):
    m = np.zeros(shape, np.float32)
    cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 1.0)
    return m


def _lip_mask(shape, pts, box):
    if pts is not None:
        return np.clip(_poly(shape, pts[LIPS_OUTER]) - _poly(shape, pts[LIPS_INNER]), 0, 1)
    x, y, w, h = box
    m = np.zeros(shape, np.float32)
    cv2.ellipse(m, (x + w // 2, y + int(0.79 * h)), (int(0.15 * w), int(0.04 * h)), 0, 0, 360, 1, -1)
    return m


def _blush_mask(shape, pts, box):
    m = np.zeros(shape, np.float32)
    if pts is not None:
        fw = math.dist(pts[CHEEK_L], pts[CHEEK_R])
        for i in CHEEK_BLUSH:
            cv2.ellipse(m, tuple(int(v) for v in pts[i]), (int(0.11 * fw), int(0.075 * fw)), 0, 0, 360, 1, -1)
        return m
    x, y, w, h = box
    for cx in (0.25, 0.75):
        cv2.ellipse(m, (x + int(cx * w), y + int(0.62 * h)), (int(0.12 * w), int(0.08 * h)), 0, 0, 360, 1, -1)
    return m


def _eyeshadow_mask(shape, pts):
    m = np.zeros(shape, np.float32)
    for idx in EYE_UPPER:
        lid = pts[idx]
        width = math.dist(lid[0], lid[-1])
        lift = np.array([0, -0.55 * width])
        arch = np.array([0.35, 0.8, 1, 1, 1, 1, 1, 0.8, 0.35])[:, None]
        top = lid + lift * arch
        m = np.maximum(m, _poly(shape, np.vstack([lid, top[::-1]])))
    return m


def _eyeliner_mask(shape, pts):
    m = np.zeros(shape, np.float32)
    for idx in EYE_UPPER:
        lid = pts[idx]
        thickness = max(1, int(math.dist(lid[0], lid[-1]) / 14))
        cv2.polylines(m, [np.round(lid).astype(np.int32)], False, 1.0, thickness)
    return m


def _face_geometry(pts, box):
    """(centre, face width) used to place a hairstyle template."""
    if pts is not None:
        fw = math.dist(pts[CHEEK_L], pts[CHEEK_R])
        return ((pts[CHEEK_L][0] + pts[CHEEK_R][0]) / 2, (pts[10][1] + pts[152][1]) / 2), fw
    x, y, w, h = box
    return (x + w / 2, y + 0.52 * h), w


def render_preview(src_path, hair=None, lip=None, blush=None, eyeshadow=None, eyeliner=None, hairstyle=None):
    """Return JPEG bytes of the preview, or raise ValueError with a friendly message."""
    if cv2 is None:
        raise ValueError("Virtual preview needs OpenCV (pip install opencv-python-headless).")
    img = cv2.imread(str(src_path))
    if img is None:
        raise ValueError("The photo could not be read.")
    scale = MAX_SIDE / max(img.shape[:2])
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    pts = get_landmarks(img)
    try:
        box = detect_face(img)
    except RuntimeError as exc:
        if pts is None:
            raise ValueError(str(exc))
        box = None
    if box is None and pts is not None:
        box = box_from_landmarks(pts)
    if box is None:
        raise ValueError("No clear front-facing face found in your photo.")
    if (eyeshadow or eyeliner) and pts is None:
        raise ValueError("Eyeshadow and eyeliner need MediaPipe face landmarks. Install mediapipe and run: python manage.py download_models")

    shape = img.shape[:2]
    out = img.copy()
    hair_colour = hair or None
    centre, face_w = _face_geometry(pts, box)

    if hairstyle:
        hm = hair_mask(img, box)
        if hm is not None:
            out = _remove_hair(out, hm)
            if not hair_colour:  # keep the person's own hair tone
                lab_med = np.median(img[hm > 0.5], axis=0)
                hair_colour = "#%02X%02X%02X" % (int(lab_med[2]), int(lab_med[1]), int(lab_med[0]))
        hair_colour = hair_colour or "#5A3A22"
    elif hair:
        hm = hair_mask(img, box)
        if hm is None:
            raise ValueError("Could not find your hair clearly. Use a front-facing photo with your hair visible above the forehead, in good light and against a plain background.")
        out = _recolor_hair(out, hm, hair)

    if lip:
        out = _blend(out, _lip_mask(shape, pts, box), lip, 0.5, face_w / 90)
    if blush:
        out = _blend(out, _blush_mask(shape, pts, box), blush, 0.28, face_w / 12)
    if eyeshadow:
        out = _blend(out, _eyeshadow_mask(shape, pts), eyeshadow, 0.35, face_w / 45)
    if eyeliner:
        out = _blend(out, _eyeliner_mask(shape, pts), eyeliner, 0.85, face_w / 160)
    if hairstyle:
        out = _overlay_hairstyle(out, hairstyle, hair_colour, centre, face_w)

    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError("Could not create the preview image.")
    return buf.tobytes()
