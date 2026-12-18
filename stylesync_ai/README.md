# StyleSync AI

AI-powered beauty consultation and transformation planning for a single salon (Django).
Implements all 10 modules from the project abstract plus the code-audit update plan.

## Quick start
```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt                       # needs Django 5.2+ (pip install -U Django if you have 5.0)
python manage.py migrate
python manage.py seed_demo                            # demo services + categories + 3 logins (password: demo12345)
python manage.py download_models                      # optional: MediaPipe face landmark model (see below)
python manage.py runserver
```
Open http://127.0.0.1:8000. Demo logins: `customer`, `stylist`, `admin` (password `demo12345`).
Run the tests with `python manage.py test` (79 tests). Bootstrap is bundled in `static/vendor`, so the UI works offline.

## Module map
| # | Module | Where |
|---|--------|-------|
| 1 | Users, login, roles, password change/reset | `accounts/` |
| 2 | Unified beauty profile | `beauty/models.py`, `profile_form.html` |
| 3 | Skin analysis (questionnaire + photo redness/shine/texture) | `engine.skin_recommendations`, `imaging.skin_traits` |
| 4 | Hair analysis + hairstyles (photo hair tone/frizz, face shape) | `engine.hair_*`, `imaging.hair_traits`, `face_shape_from_landmarks` |
| 5 | Makeup + colour analysis | `engine.colour_*`, `engine.makeup_*` |
| 6 | Personal styling (occasions, face-shape earrings/necklines, 4 budget tiers) | `engine.fashion_recommendations` |
| 7 | Virtual makeover (hairstyle overlays, hair colour, lips, blush, eyeshadow, eyeliner) | `beauty/makeover.py`, `hairstyles.py` |
| 8 | Transformation planner (scikit-learn service matching, optional LLM text) | `engine.build_plan`, `ml.py`, `llm.py` |
| 9 | Consultation + progress (stylists see makeover previews) | `salon/` |
| 10 | In-app admin: services, categories, staff, system content; reports + CSV exports | `salon/views_admin.py`, `/salon/manage/...` |

## How the AI works
- **Rules** (`beauty/engine.py`): readable lookup tables turn the profile into suggestions. The engine now also reads
  `previous_treatments` (recent bleach, keratin, peels, retinoids, lasers hold back conflicting advice and add recovery notes),
  `allergies` (each suggestion is checked against your allergy keywords, and risky ones are flagged or removed) and
  `desired_look` (bridal, glow, low-upkeep, volume, bold, professional adjust priorities and add suggestions).
- **scikit-learn** (`beauty/ml.py`): TF-IDF + cosine similarity picks the most relevant salon service for each suggestion.
- **LLM** (`beauty/llm.py`): optional. Set `ANTHROPIC_API_KEY` (and optionally `LLM_MODEL`) and the plan summary is written
  by the model; with no key, or on any error or timeout, the built-in template is used. Only the plan steps, costs, budget and
  the "desired look" sentence are sent. The name, photo, allergies and previous treatments are never sent.
- A budget of **0** now defers every paid step. A blank budget means no limit.
- Changing skin type, hair type, face shape or undertone and pressing "Refresh suggestions" marks earlier expert-reviewed
  suggestions as **outdated**; they are excluded from new plans and flagged to stylists.

## Photo features and MediaPipe
OpenCV handles face detection, skin and hair estimates and the makeover. Newer MediaPipe (0.10.x) removed `mp.solutions`, so
this project uses the **Tasks API**, which needs a model file: run `python manage.py download_models` (saves
`static/models/face_landmarker.task`; or download it manually from the URL printed by the command). With the model present you get
face shape from photos, landmark-based lips/blush and eyeshadow/eyeliner. Without it, face shape is chosen manually, lips and
blush fall back to simple ellipses, and eye makeup shows a helpful message.
Hairstyle overlays are stylised PNG templates in `static/hairstyles/` (regenerate with `python manage.py make_hair_templates`).
Customers can delete one preview, or their photo and all previews; unticking the photo-consent box also deletes them.

## MySQL
```sql
CREATE DATABASE stylesync CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'stylesync'@'localhost' IDENTIFIED BY 'change-me';
GRANT ALL ON stylesync.* TO 'stylesync'@'localhost';
```
Then set `DB_ENGINE=mysql DB_NAME=stylesync DB_USER=stylesync DB_PASSWORD=... DB_HOST=127.0.0.1` and run `python manage.py migrate`
(`mysqlclient` is in requirements.txt; on Linux install `libmysqlclient-dev` and `pkg-config` first). See `.env.example`.

## Production checklist
Set `DJANGO_DEBUG=0`, a strong `DJANGO_SECRET_KEY` (32+ characters; the app refuses to start otherwise), `DJANGO_ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS`, an SMTP `EMAIL_BACKEND` for password reset, and serve over HTTPS. Run `python manage.py collectstatic`
and serve `staticfiles/` and `media/` from your web server.

## Notes and limits
- Photo-based skin, hair and face-shape results are rough estimates; lighting, makeup and camera change them. A stylist confirms.
- The hairstyle preview is an illustration, not a photographic try-on. Hair detection works best with a plain background.
- Recommendations are cosmetic guidance, not medical advice.
