import csv

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import ADMIN, CUSTOMER, STAFF, role_required
from accounts.models import User
from beauty.forms import RecReviewForm
from beauty.models import BeautyProfile, PlanStep, Recommendation, TransformationPlan

from .forms import ConsultationForm, PlanReviewForm, ProgressForm, TreatmentForm
from .models import Consultation, ProgressEntry, Service, Treatment


@role_required(*STAFF)
def pro_dashboard(request):
    return render(request, "salon/pro_dashboard.html", {
        "pending_plans": TransformationPlan.objects.filter(status="pending").select_related("profile__user"),
        "unreviewed": Recommendation.objects.filter(status="ai").count(),
        "recent": Consultation.objects.select_related("profile__user")[:5],
        "customer_count": User.objects.filter(role="customer").count(),
    })


@role_required(*STAFF)
def customer_list(request):
    q = request.GET.get("q", "").strip()
    profiles = BeautyProfile.objects.select_related("user")
    if q:
        profiles = profiles.filter(Q(user__username__icontains=q) | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q))
    return render(request, "salon/customer_list.html", {"profiles": profiles.order_by("user__first_name", "user__username"), "q": q})


@role_required(*STAFF)
def customer_detail(request, pk):
    profile = get_object_or_404(BeautyProfile.objects.select_related("user"), pk=pk)
    recs = list(profile.recommendations.all())
    for r in recs:
        r.review_form = RecReviewForm(instance=r, prefix=f"r{r.pk}")
    return render(request, "salon/customer_detail.html", {
        "profile": profile, "recs": recs,
        "plans": profile.plans.all(),
        "previews": profile.previews.all()[:6] if profile.photo_consent else [],
        "consultations": profile.consultations.select_related("professional"),
        "treatments": profile.treatments.select_related("service"),
        "progress": profile.progress.select_related("author"),
        "consultation_form": ConsultationForm(prefix="c"),
        "treatment_form": TreatmentForm(prefix="t"),
        "progress_form": ProgressForm(prefix="p"),
    })


@require_POST
@role_required(*STAFF)
def rec_review(request, pk):
    rec = get_object_or_404(Recommendation, pk=pk)
    form = RecReviewForm(request.POST, instance=rec, prefix=f"r{rec.pk}")
    if form.is_valid():
        rec = form.save(commit=False)
        if "details" in form.changed_data and rec.status in ("ai", "approved"):
            rec.status = "modified"
        rec.reviewed_by, rec.reviewed_at = request.user, timezone.now()
        rec.save()
        messages.success(request, f"Updated: {rec.title}")
    else:
        messages.error(request, "Could not save the review.")
    return redirect("customer_detail", pk=rec.profile_id)


@require_POST
@role_required(*STAFF)
def plan_review(request, pk):
    plan = get_object_or_404(TransformationPlan, pk=pk)
    form = PlanReviewForm(request.POST)
    if form.is_valid():
        plan.status = form.cleaned_data["decision"]
        plan.pro_note = form.cleaned_data["pro_note"]
        plan.reviewed_by, plan.reviewed_at = request.user, timezone.now()
        plan.save()
        messages.success(request, "Plan review saved.")
    return redirect("plan_detail", pk=plan.pk)


@require_POST
@role_required(*STAFF)
def step_toggle(request, pk):
    step = get_object_or_404(PlanStep, pk=pk)
    step.done = not step.done
    step.save(update_fields=["done"])
    return redirect("plan_detail", pk=step.plan_id)


def _add(request, pk, form_class, prefix, success):
    profile = get_object_or_404(BeautyProfile, pk=pk)
    form = form_class(request.POST, prefix=prefix)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.profile = profile
        if hasattr(obj, "professional"):
            obj.professional = request.user
        if hasattr(obj, "author"):
            obj.author = request.user
        obj.save()
        messages.success(request, success)
    else:
        messages.error(request, "Please check the form: " + "; ".join(f"{k}: {v[0]}" for k, v in form.errors.items()))
    return profile


@require_POST
@role_required(*STAFF)
def consultation_add(request, pk):
    _add(request, pk, ConsultationForm, "c", "Consultation recorded.")
    return redirect("customer_detail", pk=pk)


@require_POST
@role_required(*STAFF)
def treatment_add(request, pk):
    _add(request, pk, TreatmentForm, "t", "Treatment recorded.")
    return redirect("customer_detail", pk=pk)


@require_POST
@role_required(CUSTOMER, *STAFF)
def progress_add(request, pk):
    profile = get_object_or_404(BeautyProfile, pk=pk)
    if profile.user_id != request.user.id and not request.user.is_salon_staff:
        raise PermissionDenied
    _add(request, pk, ProgressForm, "p", "Progress note saved.")
    return redirect("customer_detail" if request.user.is_salon_staff else "history", **({"pk": pk} if request.user.is_salon_staff else {}))


@role_required(CUSTOMER)
def history(request):
    profile, _ = BeautyProfile.objects.get_or_create(user=request.user)
    return render(request, "salon/history.html", {
        "profile": profile,
        "consultations": profile.consultations.all(),
        "treatments": profile.treatments.select_related("service"),
        "progress": profile.progress.all(),
        "plan": profile.plans.exclude(status="superseded").first(),
        "progress_form": ProgressForm(prefix="p"),
    })


@role_required(ADMIN)
def reports(request):
    from .views_admin import _treatments, category_breakdown

    treatments, start, end = _treatments(request)
    services = Service.objects.filter(treatments__in=treatments).annotate(times=Count("treatments"), income=Sum("treatments__price")).order_by("-times")[:8]
    plans = {row["status"]: row["n"] for row in TransformationPlan.objects.values("status").annotate(n=Count("id"))}
    recs = {row["status"]: row["n"] for row in Recommendation.objects.values("status").annotate(n=Count("id"))}
    return render(request, "salon/reports.html", {
        "customers": User.objects.filter(role="customer").count(),
        "profiles": BeautyProfile.objects.count(),
        "consultations": Consultation.objects.count(),
        "treatments": treatments.count(),
        "revenue": treatments.aggregate(t=Sum("price"))["t"] or 0,
        "services": services, "plans": plans, "recs": recs,
        "avg_satisfaction": ProgressEntry.objects.exclude(satisfaction=None).aggregate(a=Avg("satisfaction"), n=Count("id")),
        "categories": category_breakdown(treatments),
        "start": start, "end": end,
        "query": "?" + "&".join(f"{k}={v}" for k, v in (("start", start), ("end", end)) if v),
    })


@role_required(ADMIN)
def export_consultations(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="consultation_summaries.csv"'
    writer = csv.writer(response)
    writer.writerow(["Date", "Customer", "Professional", "Summary", "Follow-up date"])
    for c in Consultation.objects.select_related("profile__user", "professional"):
        writer.writerow([c.created_at.date(), c.profile.user.display_name, c.professional.display_name if c.professional else "", c.summary, c.follow_up_date or ""])
    return response
