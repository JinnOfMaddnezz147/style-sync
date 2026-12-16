from django.conf import settings


def site(request):
    return {"SALON_NAME": settings.SALON_NAME, "CURRENCY": settings.CURRENCY_SYMBOL}
