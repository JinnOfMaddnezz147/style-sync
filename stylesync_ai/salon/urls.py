from django.urls import path

from . import views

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
]
