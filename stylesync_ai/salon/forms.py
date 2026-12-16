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
