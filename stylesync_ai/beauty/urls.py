from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/", views.profile_edit, name="profile_edit"),
    path("profile/photo/analyse/", views.photo_analyse, name="photo_analyse"),
    path("profile/photo/delete/", views.photo_delete, name="photo_delete"),
    path("recommendations/", views.recommendations, name="recommendations"),
    path("recommendations/generate/", views.recs_generate, name="recs_generate"),
    path("makeover/", views.makeover_view, name="makeover"),
    path("makeover/<int:pk>/delete/", views.preview_delete, name="preview_delete"),
    path("plans/", views.plan_list, name="plan_list"),
    path("plans/generate/", views.plan_generate, name="plan_generate"),
    path("plans/<int:pk>/", views.plan_detail, name="plan_detail"),
]
