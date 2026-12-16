from django.contrib import admin

from .models import BeautyProfile, MakeoverPreview, PlanStep, Recommendation, TransformationPlan


class StepInline(admin.TabularInline):
    model = PlanStep
    extra = 0


@admin.register(BeautyProfile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "skin_type", "hair_type", "budget", "updated_at")
    search_fields = ("user__username", "user__first_name", "user__last_name")


@admin.register(Recommendation)
class RecAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "profile", "status")
    list_filter = ("category", "status")


@admin.register(TransformationPlan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "total_cost", "created_at")
    list_filter = ("status",)
    inlines = [StepInline]


admin.site.register(MakeoverPreview)
