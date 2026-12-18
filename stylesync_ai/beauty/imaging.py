"""
Photo analysis (modules 3, 4, 5). Everything here is an *estimate* and depends on lighting, makeup
and camera quality, so the customer can always correct it and a stylist confirms in person.

- skin depth, undertone, redness, shine and texture come from colour/pixel statistics of the cheeks and forehead
- hair tone and frizz come from the detected hair region
- face shape and makeup masks use MediaPipe face landmarks when the package and its model file are available
"""
import math
import os

try:  # OpenCV is optional at import time so the site still runs without it
    import cv2
    import numpy as np
except ImportError:  # pragma: no cover
    cv2 = None
    np = None

# MediaPipe FaceMesh landmark indices (same numbering in the legacy and the Tasks API)
FACE_TOP, CHIN, CHEEK_L, CHEEK_R = 10, 152, 234, 454
JAW_L, JAW_R, FOREHEAD_L, FOREHEAD_R = 58, 288, 103, 332
LIPS_OUTER = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
LIPS_INNER = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95]
EYE_UPPER = ([33, 246, 161, 160, 159, 158, 157, 173, 133], [263, 466, 388, 387, 386, 385, 384, 398, 362])
CHEEK_BLUSH = (205, 425)


# ---------------------------------------------------------------- simple classifiers
def classify_depth(r, g, b):
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    if lum > 205:
        return "fair"
    if lum > 180:
        return "light"
    if lum > 150:
        return "medium"
    if lum > 120:
        return "tan"
    return "deep"


def classify_undertone(r, g, b):
    """Compare how yellow (G-B) vs how red (R-G) the skin is."""
    rg, gb = r - g, g - b
    if rg < 22 and gb > 25:
        return "olive"
    ratio = gb / max(rg, 1)
    if ratio > 0.9:
        return "warm"
    if ratio < 0.35:
        return "cool"
    return "neutral"


def classify_face_shape(length, cheek, jaw, forehead):
    """Rough rules from four landmark distances (any consistent unit)."""
    if min(length, cheek, jaw, forehead) <= 0:
        return ""
    ratio = length / cheek
    jaw_r = jaw / cheek
    fore_r = forehead / cheek
    if ratio >= 1.5:
        return "oblong"
    if jaw_r < 0.75 and fore_r / jaw_r > 1.15:
        return "heart"
    if ratio < 1.35:
        return "square" if jaw_r >= 0.82 else "round"
    return "oval"


def classify_level(value, medium, high):
    return "high" if value >= high else "medium" if value >= medium else "low"


def classify_hair_tone(lightness, a_channel):
    """L (0-100) and a* of the hair -> a plain label."""
    if lightness < 14:
        tone = "black"
    elif lightness < 28:
        tone = "dark brown"
    elif lightness < 44:
        tone = "brown"
    elif lightness < 60:
        tone = "light brown"
    elif lightness < 75:
        tone = "blonde"
    else:
        tone = "very light blonde or grey"
    if a_channel > 14 and 14 <= lightness < 60:
        tone = "reddish " + tone
    return tone


# ---------------------------------------------------------------- face finding
def _require_cv2():
    if cv2 is None:
        raise RuntimeError("OpenCV is not installed (pip install opencv-python-headless).")


def detect_face(img):
    """Largest face as (x, y, w, h) or None."""
    _require_cv2()
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if cascade.empty():
        raise RuntimeError("OpenCV face model not found. Install opencv-python-headless 4.x (pip install 'opencv-python-headless<5').")
    faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))
    if len(faces) == 0:
        return None
    return tuple(int(v) for v in max(faces, key=lambda f: f[2] * f[3]))


def _model_path():
    try:
        from django.conf import settings

        return settings.MEDIAPIPE_FACE_MODEL
    except Exception:
        return os.environ.get("MEDIAPIPE_FACE_MODEL", "")


def _landmarks_tasks(img):
    """MediaPipe Tasks API (needs the face_landmarker.task model file)."""
    path = _model_path()
    if not path or not os.path.exists(path):
        return None
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    options = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=path), num_faces=1, running_mode=vision.RunningMode.IMAGE)
    landmarker = vision.FaceLandmarker.create_from_options(options)
    try:
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)))
        result = landmarker.detect(image)
        if not result.face_landmarks:
            return None
        h, w = img.shape[:2]
        return np.array([(p.x * w, p.y * h) for p in result.face_landmarks[0]], dtype=np.float32)
    finally:
        landmarker.close()


def _landmarks_legacy(img):
    """Older MediaPipe builds that still ship mp.solutions.face_mesh."""
    import mediapipe as mp

    if not hasattr(mp, "solutions"):
        return None
    mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1)
    try:
        res = mesh.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        if not res.multi_face_landmarks:
            return None
        h, w = img.shape[:2]
        return np.array([(p.x * w, p.y * h) for p in res.multi_face_landmarks[0].landmark], dtype=np.float32)
    finally:
        mesh.close()


def get_landmarks(img):
    """Array of (x, y) pixel landmarks, or None when MediaPipe/its model is unavailable or no face is found."""
    if cv2 is None:
        return None
    for finder in (_landmarks_legacy, _landmarks_tasks):
        try:
            pts = finder(img)
        except Exception:
            pts = None
        if pts is not None and len(pts) >= 455:
            return pts
    return None


def box_from_landmarks(pts):
    xs, ys = pts[:, 0], pts[:, 1]
    x0, y0, x1, y1 = float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())
    return int(x0), int(y0), int(x1 - x0), int(y1 - y0)


def face_shape_from_landmarks(pts):
    if pts is None or len(pts) < 455:
        return ""

    def d(a, b):
        return math.dist(pts[a], pts[b])

    return classify_face_shape(d(FACE_TOP, CHIN), d(CHEEK_L, CHEEK_R), d(JAW_L, JAW_R), d(FOREHEAD_L, FOREHEAD_R))


def face_shape_mediapipe(img):
    """Kept for compatibility: face shape straight from an image, or ''."""
    return face_shape_from_landmarks(get_landmarks(img))


# ---------------------------------------------------------------- skin
def _patch(img, box, x0, y0, x1, y1):
    x, y, w, h = box
    H, W = img.shape[:2]
    return img[max(0, int(y + y0 * h)):min(H, int(y + y1 * h)), max(0, int(x + x0 * w)):min(W, int(x + x1 * w))]


def skin_rgb(img, box):
    """Median RGB of forehead and both cheeks."""
    patches = [(0.35, 0.08, 0.65, 0.22), (0.15, 0.50, 0.35, 0.70), (0.65, 0.50, 0.85, 0.70)]
    pixels = []
    for p in patches:
        crop = _patch(img, box, *p)
        if crop.size:
            pixels.append(crop.reshape(-1, 3))
    if not pixels:
        return None
    b, g, r = np.median(np.vstack(pixels), axis=0)
    return int(r), int(g), int(b)


def skin_traits(img, box):
    """Visible redness, shine and texture. Rough estimates, so lighting changes them."""
    cheeks = [c for c in (_patch(img, box, 0.15, 0.50, 0.35, 0.70), _patch(img, box, 0.65, 0.50, 0.85, 0.70)) if c.size]
    forehead = _patch(img, box, 0.30, 0.06, 0.70, 0.24)
    if not cheeks or not forehead.size:
        return {}
    cheek_px = np.vstack([c.reshape(-1, 3) for c in cheeks]).astype(np.float32) / 255
    lab = cv2.cvtColor(cheek_px.reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(-1, 3)
    redness = float(np.median(lab[:, 1]))  # a* channel: higher = redder
    hsv = cv2.cvtColor(forehead, cv2.COLOR_BGR2HSV)
    shiny = float(np.mean((hsv[..., 2] > 230) & (hsv[..., 1] < 70)))
    texture = []
    for c in cheeks:
        gray = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY).astype(np.float32)
        texture.append(float(np.std(gray - cv2.GaussianBlur(gray, (9, 9), 0))))
    tex = max(texture)
    return {
        "redness": classify_level(redness, 16, 22),
        "shine": classify_level(shiny, 0.03, 0.08),
        "texture": "uneven" if tex >= 6 else "moderate" if tex >= 3.5 else "smooth",
    }


# ---------------------------------------------------------------- hair
def _clamp_box(img, x0, y0, x1, y1):
    h, w = img.shape[:2]
    return max(0, int(x0)), max(0, int(y0)), min(w, int(x1)), min(h, int(y1))


def hair_mask(img, box):
    """
    Find the hair: sample the colour just above the forehead, then keep connected pixels of a
    similar colour around the head, excluding skin-coloured pixels and the face area.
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


def hair_traits(img, box):
    """Natural hair tone and a rough frizz level (edge density inside the hair region)."""
    mask = hair_mask(img, box)
    if mask is None:
        return {}
    sel = mask > 0.5
    lab = cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    tone = classify_hair_tone(float(np.median(lab[..., 0][sel])), float(np.median(lab[..., 1][sel])))
    gray = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    edges = cv2.Canny(gray, 40, 110) > 0
    inner = cv2.erode(sel.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    density = float(edges[inner].mean()) if inner.any() else 0.0
    return {"tone": tone, "frizz": classify_level(density, 0.05, 0.11)}


# ---------------------------------------------------------------- main entry
def analyse_photo(path):
    """
    Return {'ok', 'message', 'face_shape', 'skin_depth', 'undertone', 'skin_traits', 'hair_traits'}.
    Never raises for bad photos: it returns ok=False and a friendly message.
    """
    result = {"ok": False, "message": "", "face_shape": "", "skin_depth": "", "undertone": "", "skin_traits": {}, "hair_traits": {}}
    if cv2 is None:
        result["message"] = "Photo analysis needs OpenCV. Please choose your values manually."
        return result
    img = cv2.imread(str(path))
    if img is None:
        result["message"] = "The photo could not be read."
        return result
    pts = get_landmarks(img)
    try:
        box = detect_face(img)
    except RuntimeError as exc:
        if pts is None:
            result["message"] = str(exc)
            return result
        box = None
    if box is None and pts is not None:
        box = box_from_landmarks(pts)
    if box is None:
        result["message"] = "No clear front-facing face found. Use good light, look straight at the camera and try again, or choose values manually."
        return result
    rgb = skin_rgb(img, box)
    if rgb:
        result["skin_depth"] = classify_depth(*rgb)
        result["undertone"] = classify_undertone(*rgb)
    result["skin_traits"] = skin_traits(img, box)
    result["hair_traits"] = hair_traits(img, box)
    result["face_shape"] = face_shape_from_landmarks(pts)
    result["ok"] = True
    notes = ["Estimated from your photo: skin depth, undertone, skin traits (redness, shine, texture)"
             + (" and hair tone." if result["hair_traits"] else ".")]
    notes.append("Face shape estimated." if result["face_shape"] else "Face shape not estimated; please select it manually.")
    notes.append("Lighting, makeup and camera quality affect these estimates, so a stylist will confirm in person.")
    result["message"] = " ".join(notes)
    return result
