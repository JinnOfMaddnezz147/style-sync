from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import RegisterForm


def register(request):
    if request.user.is_authenticated:
        return redirect("post_login")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Welcome! Start by creating your beauty profile.")
        return redirect("profile_edit")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def post_login(request):
    """Send each role to its own home page after login."""
    if request.user.is_salon_staff:
        return redirect("pro_dashboard")
    return redirect("dashboard")
