from django.conf import settings
from django.db.utils import OperationalError, ProgrammingError


def site(request):
    ctx = {"SALON_NAME": settings.SALON_NAME, "CURRENCY": settings.CURRENCY_SYMBOL}
    try:
        from salon.content import get_content

        ctx["SITE"] = get_content()
    except (OperationalError, ProgrammingError):  # tables not created yet (before migrate)
        ctx["SITE"] = {}
    return ctx
