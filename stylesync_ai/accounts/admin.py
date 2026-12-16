from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class StyleSyncUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("StyleSync", {"fields": ("role", "phone")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("StyleSync", {"fields": ("role", "phone")}),)
    list_display = ("username", "email", "role", "is_active")
    list_filter = ("role", "is_active")
