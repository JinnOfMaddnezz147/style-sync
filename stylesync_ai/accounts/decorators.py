from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

CUSTOMER = "customer"
PROFESSIONAL = "professional"
ADMIN = "admin"
STAFF = (PROFESSIONAL, ADMIN)


def role_required(*roles):
    """Login + role check. Raises 403 when the role is not allowed."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return login_required(wrapper)

    return decorator
