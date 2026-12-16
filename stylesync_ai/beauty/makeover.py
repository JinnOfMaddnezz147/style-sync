"""Module 7: approximate virtual makeover (hair tint, lip colour, blush)."""
from .imaging import cv2, np, detect_face

HAIR_SHADES = [("", "No change"), ("#6B4423", "Chestnut brown"), ("#A9713B", "Honey brown"), ("#8B3A2B", "Copper red"), ("#2B1B17", "Espresso"), ("#4A2C4F", "Plum violet"), ("#C9A66B", "Caramel blonde")]
LIP_SHADES = [("", "No change"), ("#C21E56", "Raspberry"), ("#B22222", "Classic red"), ("#E2725B", "Terracotta"), ("#D08A9B", "Dusty rose"), ("#800020", "Wine"), ("#FF7F50", "Coral")]
BLUSH_SHADES = [("", "No change"), ("#E9967A", "Peach"), ("#E0829A", "Rose"), ("#CD6155", "Warm berry")]


def _bgr(hex_colour):
    h = hex_colour.lstrip("#")
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))


def _blend(img, mask, colour, strength):
    mask = cv2.GaussianBlur(mask, (0, 0), max(img.shape[:2]) / 120) * strength
    layer = np.empty_like(img, dtype=np.float32)
    layer[:] = _bgr(colour)
    return (img * (1 - mask[..., None]) + layer * mask[..., None]).astype(np.uint8)


def _clamp_box(img, x0, y0, x1, y1):
    h, w = img.shape[:2]
    return max(0, int(x0)), max(0, int(y0)), min(w, int(x1)), min(h, int(y1))


def _hair_mask(img, box):
    """
    Find the hair: sample the colour just above the forehead, then keep connected pixels
    of a similar colour around the head (skin and the face area are excluded).
    Returns a float mask (0..1) or None if the hair cannot be found clearly.
    """
    x, y, w, h = box
    H, W = img.shape[:2]
    lab = cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)

    sx0, sy0, sx1, sy1 = _clamp_box(img, x + 0.3 * w, y - 0.2 * h, x + 0.7 * w, y)
    if sy1 - sy0 < 6:  # head touches the top of the photo: sample inside the box top instead
        sx0, sy0, sx1, sy1 = _clamp_box(img, x + 0.3 * w, y, x + 0.7 * w, y + 0.08 * h)
    seed = lab[sy0:sy1, sx0:sx1].reshape(-1, 3)
    if len(seed) < 30:
        return None
    ref = np.median(seed, axis=0)
    thr = float(np.clip(15 + 2 * seed.std(axis=0).mean(), 20, 45))
    dist = np.sqrt((0.5 * (lab[..., 0] - ref[0])) ** 2 + (lab[..., 1] - ref[1]) ** 2 + (lab[..., 2] - ref[2]) ** 2)
    cand = (dist < thr).astype(np.uint8)

    roi = np.zeros((H, W), np.uint8)
    rx0, ry0, rx1, ry1 = _clamp_box(img, x - 0.6 * w, y - 0.8 * h, x + 1.6 * w, y + 1.3 * h)
    roi[ry0:ry1, rx0:rx1] = 1
    face = np.zeros((H, W), np.uint8)
    cv2.ellipse(face, (x + w // 2, y + h // 2), (int(0.46 * w), int(0.5 * h)), 0, 0, 360, 1, -1)
    # a pixel counts as hair only if it is closer to the hair colour than to this person's skin colour
    cheeks = []
    for cx0, cx1 in ((0.15, 0.35), (0.65, 0.85)):
        c0, r0, c1, r1 = _clamp_box(img, x + cx0 * w, y + 0.5 * h, x + cx1 * w, y + 0.7 * h)
        if c1 > c0 and r1 > r0:
            cheeks.append(lab[r0:r1, c0:c1].reshape(-1, 3))
    if cheeks:
        skin_ref = np.median(np.vstack(cheeks), axis=0)
        dist_skin = np.sqrt((0.5 * (lab[..., 0] - skin_ref[0])) ** 2 + (lab[..., 1] - skin_ref[1]) ** 2 + (lab[..., 2] - skin_ref[2]) ** 2)
        cand = cand & (dist < dist_skin).astype(np.uint8)

    cand = cand & roi & (1 - face)
    cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    cand = cv2.morphologyEx(cand, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    n, labels, _, _ = cv2.connectedComponentsWithStats(cand)
    counts = np.bincount(labels[sy0:sy1, sx0:sx1].ravel(), minlength=n)
    counts[0] = 0
    if counts.max() == 0:
        return None
    mask = (labels == counts.argmax()).astype(np.float32)
    if mask.sum() < 0.12 * w * h:
        return None
    return mask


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


def render_preview(src_path, hair=None, lip=None, blush=None):
    """Return JPEG bytes of the preview, or raise ValueError with a friendly message."""
    if cv2 is None:
        raise ValueError("Virtual preview needs OpenCV (pip install opencv-python-headless).")
    img = cv2.imread(str(src_path))
    if img is None:
        raise ValueError("The photo could not be read.")
    try:
        box = detect_face(img)
    except RuntimeError as exc:
        raise ValueError(str(exc))
    if box is None:
        raise ValueError("No clear front-facing face found in your photo.")
    x, y, w, h = box
    shape = img.shape[:2]
    out = img.copy()
    if hair:
        hair_mask = _hair_mask(img, box)
        if hair_mask is None:
            raise ValueError("Could not find your hair clearly. Use a front-facing photo with your hair visible above the forehead, in good light and against a plain background.")
        out = _recolor_hair(out, hair_mask, hair)
    if lip:
        m = np.zeros(shape, np.float32)
        cv2.ellipse(m, (x + w // 2, y + int(0.79 * h)), (int(0.15 * w), int(0.04 * h)), 0, 0, 360, 1, -1)
        out = _blend(out, m, lip, 0.45)
    if blush:
        m = np.zeros(shape, np.float32)
        for cx in (0.25, 0.75):
            cv2.ellipse(m, (x + int(cx * w), y + int(0.62 * h)), (int(0.12 * w), int(0.08 * h)), 0, 0, 360, 1, -1)
        out = _blend(out, m, blush, 0.25)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError("Could not create the preview image.")
    return buf.tobytes()
