from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import CUSTOMER, STAFF, role_required
from salon.content import inactive_categories
from salon.models import Service

from . import engine, imaging, makeover
from .forms import MakeoverForm, ProfileForm
from .models import CATEGORY_CHOICES, BeautyProfile, MakeoverPreview, PlanStep, Recommendation, TransformationPlan


def home(request):
    return render(request, "home.html")


def _profile(user):
    profile, _ = BeautyProfile.objects.get_or_create(user=user)
    return profile


def _apply_analysis(profile, force=False):
    """Run photo analysis and fill blank fields (or all fields when force=True)."""
    result = imaging.analyse_photo(profile.photo.path)
    if result["ok"]:
        for field in ("face_shape", "skin_depth", "undertone"):
            if result[field] and (force or not getattr(profile, field)):
                setattr(profile, field, result[field])
    if result["ok"]:
        profile.skin_traits = result["skin_traits"]
        profile.hair_traits = result["hair_traits"]
    profile.analysis_note = result["message"][:300]
    profile.save()
    return result


def purge_photo(profile):
    """Delete the stored photo and every makeover preview, and withdraw consent (privacy)."""
    if profile.photo:
        profile.photo.delete(save=False)
    for preview in profile.previews.all():
        preview.image.delete(save=False)
        preview.delete()
    profile.photo = None
    profile.photo_consent = False
    profile.analysis_note = ""
    profile.skin_traits = {}
    profile.hair_traits = {}
    profile.save()


@role_required(CUSTOMER)
def dashboard(request):
    profile = _profile(request.user)
    return render(request, "beauty/dashboard.html", {
        "profile": profile,
        "rec_count": profile.recommendations.exclude(status="rejected").count(),
        "plan": profile.plans.exclude(status="superseded").first(),
    })


@role_required(CUSTOMER)
def profile_edit(request):
    profile = _profile(request.user)
    had_photo = bool(profile.photo)
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        profile = form.save()
        if had_photo and not profile.photo_consent:
            # consent withdrawn: the stored photo and previews must not be kept
            purge_photo(profile)
            messages.warning(request, "You withdrew photo consent, so your photo and makeover previews were deleted.")
        elif "photo" in form.changed_data and profile.photo and profile.photo_consent:
            result = _apply_analysis(profile)
            messages.info(request, result["message"])
        messages.success(request, "Profile saved.")
        return redirect("recommendations" if profile.ready_for_analysis else "dashboard")
    return render(request, "beauty/profile_form.html", {"form": form, "profile": profile})


@require_POST
@role_required(CUSTOMER)
def photo_analyse(request):
    profile = _profile(request.user)
    if not (profile.photo and profile.photo_consent):
        messages.error(request, "Upload a photo and give consent first.")
    else:
        messages.info(request, _apply_analysis(profile, force=True)["message"])
    return redirect("profile_edit")


@require_POST
@role_required(CUSTOMER)
def photo_delete(request):
    """Privacy: customers can remove their photo, previews and consent at any time."""
    purge_photo(_profile(request.user))
    messages.success(request, "Your photo and previews were deleted.")
    return redirect("profile_edit")


@role_required(CUSTOMER)
def recommendations(request):
    profile = _profile(request.user)
    recs = profile.recommendations.all()
    groups = [(label, [r for r in recs if r.category == key]) for key, label in CATEGORY_CHOICES]
    return render(request, "beauty/recommendations.html", {
        "profile": profile, "groups": [g for g in groups if g[1]], "has_recs": recs.exists(),
    })


@require_POST
@role_required(CUSTOMER)
def recs_generate(request):
    profile = _profile(request.user)
    if not profile.ready_for_analysis:
        messages.error(request, "Please fill in at least your skin type and hair type first.")
        return redirect("profile_edit")
    traits = engine.core_traits(profile)
    profile.recommendations.filter(status="ai").delete()
    outdated = 0
    for r in profile.recommendations.filter(is_outdated=False):  # reviewed items made for different traits
        if r.generated_for and r.generated_for != traits:
            r.is_outdated = True
            r.save(update_fields=["is_outdated"])
            outdated += 1
    kept = set(profile.recommendations.filter(is_outdated=False).values_list("category", "title"))
    created = 0
    for r in engine.generate_recommendations(profile, skip_categories=inactive_categories()):
        if (r["category"], r["title"]) not in kept:
            Recommendation.objects.create(profile=profile, generated_for=traits, **r)
            created += 1
    if outdated:
        messages.warning(request, f"{outdated} earlier expert-reviewed suggestion{'s' if outdated != 1 else ''} no longer match your updated profile and {'were' if outdated != 1 else 'was'} marked outdated.")
    messages.success(request, f"{created} personalised suggestions created.")
    return redirect("recommendations")


@role_required(CUSTOMER)
def makeover_view(request):
    profile = _profile(request.user)
    can_preview = bool(profile.photo and profile.photo_consent)
    form = MakeoverForm(request.POST or None)
    if request.method == "POST" and can_preview and form.is_valid():
        try:
            data = makeover.render_preview(
                profile.photo.path, hair=form.cleaned_data["hair"], lip=form.cleaned_data["lip"], blush=form.cleaned_data["blush"],
                eyeshadow=form.cleaned_data["eyeshadow"], eyeliner=form.cleaned_data["eyeliner"], hairstyle=form.cleaned_data["hairstyle"],
            )
        except ValueError as exc:
            messages.error(request, str(exc))
        else:
            preview = MakeoverPreview(profile=profile, label=form.label())
            preview.image.save("preview.jpg", ContentFile(data), save=True)
            messages.success(request, "Preview created (approximate).")
            return redirect("makeover")
    return render(request, "beauty/makeover.html", {
        "profile": profile, "form": form, "can_preview": can_preview, "previews": profile.previews.all()[:6],
    })


@require_POST
@role_required(CUSTOMER)
def preview_delete(request, pk):
    """Customers can remove any one of their own makeover previews."""
    preview = get_object_or_404(MakeoverPreview, pk=pk, profile__user=request.user)
    preview.image.delete(save=False)
    preview.delete()
    messages.success(request, "Preview deleted.")
    return redirect("makeover")


@role_required(CUSTOMER)
def plan_list(request):
    profile = _profile(request.user)
    return render(request, "beauty/plan_list.html", {"profile": profile, "plans": profile.plans.all()})


@require_POST
@role_required(CUSTOMER)
def plan_generate(request):
    profile = _profile(request.user)
    recs = list(profile.recommendations.exclude(status="rejected").exclude(is_outdated=True))
    if not recs:
        messages.error(request, "Generate your recommendations first.")
        return redirect("recommendations")
    data = engine.build_plan(profile, recs, list(Service.objects.filter(is_active=True)), skip_categories=inactive_categories())
    profile.plans.exclude(status="superseded").update(status="superseded")
    plan = TransformationPlan.objects.create(
        profile=profile, title=data["title"], summary=data["summary"],
        budget_snapshot=data["budget"], total_cost=data["total_cost"],
    )
    PlanStep.objects.bulk_create([
        PlanStep(plan=plan, order=s["order"], phase=s["phase"], category=s["category"], title=s["title"],
                 description=s["description"], cost=s["cost"], start_week=s["start_week"],
                 service=s["service"], deferred=s["deferred"])
        for s in data["steps"]
    ])
    messages.success(request, "Your transformation plan is ready and has been sent to the salon for review.")
    return redirect("plan_detail", pk=plan.pk)


def _plan_for(user, pk):
    plan = get_object_or_404(TransformationPlan.objects.select_related("profile__user"), pk=pk)
    if plan.profile.user_id != user.id and not user.is_salon_staff:
        raise PermissionDenied
    return plan


@role_required(CUSTOMER, *STAFF)
def plan_detail(request, pk):
    plan = _plan_for(request.user, pk)
    steps = list(plan.steps.select_related("service"))
    phases = []
    for number in (1, 2, 3, 4):
        group = [s for s in steps if s.phase == number]
        if group:
            phases.append((PlanStep.PHASES[number], group))
    return render(request, "beauty/plan_detail.html", {"plan": plan, "phases": phases})
