"""
Photo analysis (modules 3, 4, 5). Everything here is an *estimate*:
- skin depth and undertone come from the average colour of cheek/forehead patches
- face shape uses MediaPipe landmarks if installed (optional), otherwise stays blank
The customer can always correct the results in the profile form.
"""
import math

try:  # OpenCV is optional at import time so the site still runs without it
    import cv2
    import numpy as np
except ImportError:  # pragma: no cover
    cv2 = None
    np = None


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


def detect_face(img):
    """Largest face as (x, y, w, h) or None."""
    if cv2 is None:
        raise RuntimeError("OpenCV is not installed (pip install opencv-python-headless).")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if cascade.empty():
        raise RuntimeError("OpenCV face model not found. Install opencv-python-headless 4.x (pip install 'opencv-python-headless<5').")
    faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))
    if len(faces) == 0:
        return None
    return tuple(int(v) for v in max(faces, key=lambda f: f[2] * f[3]))


def skin_rgb(img, box):
    """Median RGB of forehead and both cheeks."""
    x, y, w, h = box
    patches = [(0.35, 0.08, 0.65, 0.22), (0.15, 0.50, 0.35, 0.70), (0.65, 0.50, 0.85, 0.70)]
    pixels = []
    for x0, y0, x1, y1 in patches:
        crop = img[int(y + y0 * h):int(y + y1 * h), int(x + x0 * w):int(x + x1 * w)]
        if crop.size:
            pixels.append(crop.reshape(-1, 3))
    if not pixels:
        return None
    b, g, r = np.median(np.vstack(pixels), axis=0)
    return int(r), int(g), int(b)


def face_shape_mediapipe(img):
    try:
        import mediapipe as mp
        mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1)
    except Exception:
        return ""
    try:
        res = mesh.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        if not res.multi_face_landmarks:
            return ""
        lm = res.multi_face_landmarks[0].landmark
        h, w = img.shape[:2]

        def d(a, b):
            return math.dist((lm[a].x * w, lm[a].y * h), (lm[b].x * w, lm[b].y * h))

        # 10 top, 152 chin, 234/454 cheekbones, 58/288 jaw corners, 103/332 forehead
        return classify_face_shape(d(10, 152), d(234, 454), d(58, 288), d(103, 332))
    except Exception:
        return ""
    finally:
        mesh.close()


def analyse_photo(path):
    """Return {'ok', 'message', 'face_shape', 'skin_depth', 'undertone'}."""
    result = {"ok": False, "message": "", "face_shape": "", "skin_depth": "", "undertone": ""}
    if cv2 is None:
        result["message"] = "Photo analysis needs OpenCV. Please choose your values manually."
        return result
    img = cv2.imread(str(path))
    if img is None:
        result["message"] = "The photo could not be read."
        return result
    try:
        box = detect_face(img)
    except RuntimeError as exc:
        result["message"] = str(exc)
        return result
    if box is None:
        result["message"] = "No clear front-facing face found. Use good light, look straight at the camera and try again, or choose values manually."
        return result
    rgb = skin_rgb(img, box)
    if rgb:
        result["skin_depth"] = classify_depth(*rgb)
        result["undertone"] = classify_undertone(*rgb)
    result["face_shape"] = face_shape_mediapipe(img)
    result["ok"] = True
    notes = ["Estimated from your photo: skin depth and undertone."]
    notes.append("Face shape estimated." if result["face_shape"] else "Face shape not estimated; please select it manually.")
    notes.append("Lighting and makeup affect results, so a stylist will confirm.")
    result["message"] = " ".join(notes)
    return result
