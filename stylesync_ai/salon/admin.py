from django.contrib import admin

from .models import Consultation, ProgressEntry, Service, ServiceCategory, SiteContent, Treatment


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "duration_minutes", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("name", "keywords")


admin.site.register(Consultation)
admin.site.register(Treatment)
admin.site.register(ProgressEntry)
admin.site.register(ServiceCategory)
admin.site.register(SiteContent)
