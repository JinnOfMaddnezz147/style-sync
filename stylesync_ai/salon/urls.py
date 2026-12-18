from django.urls import path

from . import views, views_admin

urlpatterns = [
    path("pro/", views.pro_dashboard, name="pro_dashboard"),
    path("pro/customers/", views.customer_list, name="customer_list"),
    path("pro/customers/<int:pk>/", views.customer_detail, name="customer_detail"),
    path("pro/customers/<int:pk>/consultation/", views.consultation_add, name="consultation_add"),
    path("pro/customers/<int:pk>/treatment/", views.treatment_add, name="treatment_add"),
    path("progress/<int:pk>/add/", views.progress_add, name="progress_add"),
    path("pro/recommendation/<int:pk>/review/", views.rec_review, name="rec_review"),
    path("pro/plan/<int:pk>/review/", views.plan_review, name="plan_review"),
    path("pro/step/<int:pk>/toggle/", views.step_toggle, name="step_toggle"),
    path("my/history/", views.history, name="history"),
    path("reports/", views.reports, name="reports"),
    path("reports/consultations.csv", views.export_consultations, name="export_consultations"),
    # Module 10: in-app administration (administrator only)
    path("reports/revenue.csv", views_admin.export_revenue, name="export_revenue"),
    path("reports/categories.csv", views_admin.export_category_summary, name="export_category_summary"),
    path("manage/services/", views_admin.manage_services, name="manage_services"),
    path("manage/services/new/", views_admin.service_edit, name="service_new"),
    path("manage/services/<int:pk>/edit/", views_admin.service_edit, name="service_edit"),
    path("manage/services/<int:pk>/toggle/", views_admin.service_toggle, name="service_toggle"),
    path("manage/categories/", views_admin.manage_categories, name="manage_categories"),
    path("manage/categories/new/", views_admin.category_edit, name="category_new"),
    path("manage/categories/<int:pk>/edit/", views_admin.category_edit, name="category_edit"),
    path("manage/staff/", views_admin.manage_staff, name="manage_staff"),
    path("manage/staff/new/", views_admin.staff_edit, name="staff_new"),
    path("manage/staff/<int:pk>/edit/", views_admin.staff_edit, name="staff_edit"),
    path("manage/content/", views_admin.manage_content, name="manage_content"),
]
