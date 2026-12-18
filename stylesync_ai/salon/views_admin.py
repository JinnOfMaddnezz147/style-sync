"""Module 10: in-app administration screens (administrator role only)."""
import csv
from datetime import datetime

from django.contrib import messages
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import ADMIN, role_required
from accounts.models import User
from beauty.models import PlanStep, Recommendation

from .content import DEFAULT_CONTENT, get_content
from .forms import ContentForm, ServiceCategoryForm, ServiceForm, StaffForm
from .models import Service, ServiceCategory, SiteContent, Treatment


# ---------------------------------------------------------------- services
@role_required(ADMIN)
def manage_services(request):
    category = request.GET.get("category", "")
    services = Service.objects.all()
    if category:
        services = services.filter(category=category)
    labels = dict(ServiceCategory.objects.values_list("slug", "name"))
    services = list(services)
    for s in services:
        s.label = labels.get(s.category, s.category)
    return render(request, "salon/manage_services.html", {"services": services, "categories": ServiceCategory.objects.all(), "selected": category})


@role_required(ADMIN)
def service_edit(request, pk=None):
    service = get_object_or_404(Service, pk=pk) if pk else None
    form = ServiceForm(request.POST or None, instance=service)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Service saved.")
        return redirect("manage_services")
    return render(request, "salon/manage_form.html", {"form": form, "title": "Edit service" if service else "New service", "back": "manage_services"})


@require_POST
@role_required(ADMIN)
def service_toggle(request, pk):
    service = get_object_or_404(Service, pk=pk)
    service.is_active = not service.is_active
    service.save(update_fields=["is_active"])
    messages.success(request, f"{service.name} is now {'active' if service.is_active else 'inactive'}.")
    return redirect("manage_services")


# ---------------------------------------------------------------- categories
@role_required(ADMIN)
def manage_categories(request):
    cats = ServiceCategory.objects.annotate(n=Count("id"))
    counts = dict(Service.objects.values_list("category").annotate(n=Count("id")))
    return render(request, "salon/manage_categories.html", {"categories": cats, "counts": counts})


@role_required(ADMIN)
def category_edit(request, pk=None):
    category = get_object_or_404(ServiceCategory, pk=pk) if pk else None
    form = ServiceCategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category saved.")
        return redirect("manage_categories")
    return render(request, "salon/manage_form.html", {"form": form, "title": "Edit category" if category else "New category", "back": "manage_categories"})


# ---------------------------------------------------------------- staff accounts
@role_required(ADMIN)
def manage_staff(request):
    return render(request, "salon/manage_staff.html", {"staff": User.objects.exclude(role="customer").order_by("role", "username")})


@role_required(ADMIN)
def staff_edit(request, pk=None):
    member = get_object_or_404(User.objects.exclude(role="customer"), pk=pk) if pk else None
    form = StaffForm(request.POST or None, instance=member, editing_self=bool(member and member.pk == request.user.pk))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Staff account saved.")
        return redirect("manage_staff")
    return render(request, "salon/manage_form.html", {"form": form, "title": "Edit staff account" if member else "New staff account", "back": "manage_staff"})


# ---------------------------------------------------------------- system content
@role_required(ADMIN)
def manage_content(request):
    if request.method == "POST":
        key = request.POST.get("key", "")
        if key in DEFAULT_CONTENT:
            if request.POST.get("reset"):
                SiteContent.objects.filter(key=key).delete()
                messages.success(request, "Reset to the default text.")
            else:
                form = ContentForm(request.POST)
                if form.is_valid():
                    SiteContent.objects.update_or_create(key=key, defaults={"title": DEFAULT_CONTENT[key][0], "body": form.cleaned_data["body"]})
                    messages.success(request, "Content saved.")
        return redirect("manage_content")
    content = get_content()
    items = [(key, DEFAULT_CONTENT[key][0], ContentForm(initial={"key": key, "body": content[key]["body"]})) for key in DEFAULT_CONTENT]
    return render(request, "salon/manage_content.html", {"items": items})


# ---------------------------------------------------------------- expanded reports and exports
def _date_range(request):
    def parse(name):
        try:
            return datetime.strptime(request.GET.get(name, ""), "%Y-%m-%d").date()
        except ValueError:
            return None

    return parse("start"), parse("end")


def _treatments(request):
    start, end = _date_range(request)
    qs = Treatment.objects.select_related("service", "profile__user", "professional")
    if start:
        qs = qs.filter(performed_on__gte=start)
    if end:
        qs = qs.filter(performed_on__lte=end)
    return qs, start, end


def category_breakdown(treatments):
    """Everything per beauty category: recommendations, plan steps and treatment revenue."""
    labels = dict(ServiceCategory.objects.values_list("slug", "name"))
    rows = {}

    def row(slug):
        return rows.setdefault(slug, {"slug": slug, "label": labels.get(slug, slug.title()), "recs": 0, "approved": 0, "modified": 0, "rejected": 0,
                                      "steps": 0, "planned_cost": 0, "treatments": 0, "revenue": 0})

    for r in Recommendation.objects.values("category", "status").annotate(n=Count("id")):
        entry = row(r["category"])
        entry["recs"] += r["n"]
        if r["status"] in ("approved", "modified", "rejected"):
            entry[r["status"]] += r["n"]
    for r in PlanStep.objects.filter(deferred=False).values("category").annotate(n=Count("id"), cost=Sum("cost")):
        entry = row(r["category"])
        entry["steps"], entry["planned_cost"] = r["n"], r["cost"] or 0
    for r in treatments.values("service__category").annotate(n=Count("id"), income=Sum("price")):
        entry = row(r["service__category"])
        entry["treatments"], entry["revenue"] = r["n"], r["income"] or 0
    return sorted(rows.values(), key=lambda e: -e["revenue"])


@role_required(ADMIN)
def export_revenue(request):
    treatments, _, _ = _treatments(request)
    labels = dict(ServiceCategory.objects.values_list("slug", "name"))
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="treatments_revenue.csv"'
    writer = csv.writer(response)
    writer.writerow(["Date", "Customer", "Service", "Category", "Professional", "Amount", "Notes"])
    for t in treatments.order_by("performed_on"):
        writer.writerow([t.performed_on, t.profile.user.display_name, t.service.name, labels.get(t.service.category, t.service.category),
                         t.professional.display_name if t.professional else "", t.price, t.notes])
    return response


@role_required(ADMIN)
def export_category_summary(request):
    treatments, _, _ = _treatments(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="category_summary.csv"'
    writer = csv.writer(response)
    writer.writerow(["Category", "Recommendations", "Approved", "Modified", "Rejected", "Plan steps", "Planned cost", "Treatments", "Revenue"])
    for r in category_breakdown(treatments):
        writer.writerow([r["label"], r["recs"], r["approved"], r["modified"], r["rejected"], r["steps"], r["planned_cost"], r["treatments"], r["revenue"]])
    return response
