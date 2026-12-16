# StyleSync AI

AI-powered beauty consultation and transformation planning for a single salon (Django).
Implements all 10 modules from the project abstract.

## Quick start
```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo                            # demo services + 3 logins (password: demo12345)
python manage.py runserver
```
Open http://127.0.0.1:8000. Demo logins: `customer`, `stylist`, `admin` (password `demo12345`).
Run the tests with `python manage.py test`.

## Module map
| # | Module | Where |
|---|--------|-------|
| 1 | Users, login, roles | `accounts/` (customer / professional / admin) |
| 2 | Unified beauty profile | `beauty/models.py: BeautyProfile`, `profile_form.html` |
| 3 | Skin analysis | `beauty/engine.py: skin_recommendations`, `imaging.py` (skin depth/undertone) |
| 4 | Hair analysis + hairstyles | `hair_recommendations`, `hairstyle_recommendations`, face shape in `imaging.py` |
| 5 | Makeup + colour analysis | `colour_recommendations`, `makeup_recommendations` |
| 6 | Personal styling | `fashion_recommendations` |
| 7 | Virtual makeover | `beauty/makeover.py` (hair tint, lip, blush; approximate) |
| 8 | Transformation planner | `engine.build_plan` (budget, upkeep, salon services, 3 phases) |
| 9 | Consultation + progress | `salon/` (review recs/plans, consultations, treatments, progress) |
| 10 | Reports + administration | `/salon/reports/`, CSV export, Django admin (`/admin/`) for services |

## How the "AI" works (kept simple on purpose)
`beauty/engine.py` is a rule-based engine: readable lookup tables turn the profile into
recommendations, then `build_plan` filters by upkeep time, matches suggestions to your salon
services, spends the budget in priority order and groups steps into phases. No API key needed.
To add an LLM later, replace the body of `explain_plan()` only.
Photo analysis uses OpenCV (face detection + skin colour). Face shape needs the optional
`mediapipe` package; without it the customer picks the face shape manually.

## Using MySQL (as in the abstract)
`pip install mysqlclient`, create a database, then set environment variables:
`DB_ENGINE=mysql DB_NAME=stylesync DB_USER=... DB_PASSWORD=... DB_HOST=127.0.0.1` and run `migrate`.

## Settings you can change
`SALON_NAME`, `CURRENCY_SYMBOL` (default ₹), `TIME_ZONE`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (env vars).

## Notes and limits
- Photo features are optional and need explicit consent; customers can delete their photo and previews anytime.
- Skin/undertone/face-shape results are estimates, and every plan is reviewed by a salon professional.
- Recommendations are cosmetic guidance, not medical advice.
- Production: set `DJANGO_DEBUG=0`, a real secret key, HTTPS, and serve `media/` properly.
