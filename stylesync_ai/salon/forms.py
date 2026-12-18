from django import forms
from django.utils import timezone

from config.bootstrap import BootstrapMixin

from .models import Consultation, ProgressEntry, Service, Treatment


class ConsultationForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Consultation
        fields = ["summary", "follow_up_date"]
        widgets = {"summary": forms.Textarea(attrs={"rows": 3}), "follow_up_date": forms.DateInput(attrs={"type": "date"})}


class TreatmentForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Treatment
        fields = ["service", "performed_on", "price", "notes"]
        widgets = {"performed_on": forms.DateInput(attrs={"type": "date"}), "notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = Service.objects.filter(is_active=True)
        self.fields["performed_on"].initial = timezone.localdate()

    def clean(self):
        data = super().clean()
        if data.get("service") and data.get("price") is None:
            data["price"] = data["service"].price
        return data


class ProgressForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ProgressEntry
        fields = ["note", "satisfaction"]
        widgets = {"note": forms.Textarea(attrs={"rows": 2})}


class PlanReviewForm(BootstrapMixin, forms.Form):
    DECISIONS = [("approved", "Approve plan"), ("changes", "Request changes")]
    decision = forms.ChoiceField(choices=DECISIONS)
    pro_note = forms.CharField(label="Expert note", widget=forms.Textarea(attrs={"rows": 2}), required=False)


# ---------------------------------------------------------------- Module 10: in-app administration
from django.contrib.auth import password_validation  # noqa: E402

from accounts.models import User  # noqa: E402

from .models import ServiceCategory  # noqa: E402


class ServiceForm(BootstrapMixin, forms.ModelForm):
    category = forms.ChoiceField(choices=[])

    class Meta:
        model = Service
        fields = ["name", "category", "keywords", "price", "duration_minutes", "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        cats = list(ServiceCategory.objects.filter(is_active=True).values_list("slug", "name"))
        current = self.instance.category if self.instance and self.instance.pk else None
        if current and current not in [c[0] for c in cats]:
            cats.append((current, f"{current} (inactive)"))
        self.fields["category"].choices = cats


class ServiceCategoryForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ServiceCategory
        fields = ["slug", "name", "description", "sort_order", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["slug"].disabled = True  # the slug is referenced by services, so it is fixed once created


class StaffForm(BootstrapMixin, forms.ModelForm):
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput, required=False, help_text="Required for a new account. Leave empty to keep the current password.")
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput, required=False)
    role = forms.ChoiceField(choices=[("professional", "Salon professional"), ("admin", "Administrator")])

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "phone", "role", "is_active"]

    def __init__(self, *args, editing_self=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.editing_self = editing_self
        if editing_self:  # an administrator cannot lock themselves out
            self.fields["role"].disabled = True
            self.fields["is_active"].disabled = True

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if not self.instance.pk and not p1:
            self.add_error("password1", "Set a password for the new account.")
        if p1 or p2:
            if p1 != p2:
                self.add_error("password2", "The two passwords do not match.")
            elif p1:
                try:
                    password_validation.validate_password(p1, self.instance)
                except forms.ValidationError as exc:
                    self.add_error("password1", exc)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password1"):
            user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class ContentForm(BootstrapMixin, forms.Form):
    key = forms.CharField(widget=forms.HiddenInput)
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), label="Text")
