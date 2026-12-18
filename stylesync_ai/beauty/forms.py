from django import forms
from django.conf import settings

from config.bootstrap import BootstrapMixin

from . import makeover
from .models import HAIR_CONCERNS, SKIN_CONCERNS, BeautyProfile, Recommendation


class ProfileForm(BootstrapMixin, forms.ModelForm):
    skin_concerns = forms.MultipleChoiceField(choices=SKIN_CONCERNS, widget=forms.CheckboxSelectMultiple, required=False)
    hair_concerns = forms.MultipleChoiceField(choices=HAIR_CONCERNS, widget=forms.CheckboxSelectMultiple, required=False)

    class Meta:
        model = BeautyProfile
        fields = [
            "skin_type", "skin_concerns", "hair_type", "hair_texture", "hair_length", "hair_concerns",
            "makeup_style", "makeup_frequency", "occasion_focus", "sun_exposure", "maintenance", "budget",
            "desired_look", "previous_treatments", "allergies",
            "photo", "photo_consent", "face_shape", "skin_depth", "undertone",
        ]
        widgets = {
            "desired_look": forms.Textarea(attrs={"rows": 2}),
            "previous_treatments": forms.Textarea(attrs={"rows": 2}),
            "allergies": forms.Textarea(attrs={"rows": 2}),
        }
        help_texts = {
            "face_shape": "Filled automatically from your photo if possible. You can change it.",
            "skin_depth": "Estimated from your photo. You can change it.",
            "undertone": "Estimated from your photo. You can change it.",
        }

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "size") and photo.size > settings.MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(f"Photo must be smaller than {settings.MAX_PHOTO_MB} MB.")
        return photo

    def clean(self):
        data = super().clean()
        if "photo" in self.changed_data and data.get("photo") and not data.get("photo_consent"):
            self.add_error("photo_consent", "Tick the consent box to upload a photo.")
        return data


def _choices(shades):
    return [(hex_, name) for hex_, name in shades]


class MakeoverForm(BootstrapMixin, forms.Form):
    hair = forms.ChoiceField(choices=_choices(makeover.HAIR_SHADES), required=False, label="Hair shade")
    lip = forms.ChoiceField(choices=_choices(makeover.LIP_SHADES), required=False, label="Lip colour")
    blush = forms.ChoiceField(choices=_choices(makeover.BLUSH_SHADES), required=False, label="Blush")
    eyeshadow = forms.ChoiceField(choices=_choices(makeover.EYESHADOW_SHADES), required=False, label="Eyeshadow (needs MediaPipe)")
    eyeliner = forms.ChoiceField(choices=_choices(makeover.EYELINER_SHADES), required=False, label="Eyeliner (needs MediaPipe)")
    hairstyle = forms.ChoiceField(choices=makeover.HAIRSTYLE_CHOICES, required=False, label="Hairstyle (stylised overlay)",
                                  help_text="Pick a cut to see it on your face. The hair shade above (if chosen) colours it.")

    FIELDS = ("hairstyle", "hair", "lip", "blush", "eyeshadow", "eyeliner")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(self.FIELDS)

    def clean(self):
        data = super().clean()
        if not any(data.get(k) for k in self.FIELDS):
            raise forms.ValidationError("Choose at least one change to preview.")
        return data

    def label(self):
        names = []
        lists = {"hairstyle": makeover.HAIRSTYLE_CHOICES, "hair": makeover.HAIR_SHADES, "lip": makeover.LIP_SHADES, "blush": makeover.BLUSH_SHADES,
                 "eyeshadow": makeover.EYESHADOW_SHADES, "eyeliner": makeover.EYELINER_SHADES}
        for field in self.FIELDS:
            value = self.cleaned_data.get(field)
            if value:
                names.append(f"{field}: {dict(lists[field])[value]}")
        return ", ".join(names)


class RecReviewForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Recommendation
        fields = ["status", "details", "pro_note"]
        widgets = {"details": forms.Textarea(attrs={"rows": 3}), "pro_note": forms.Textarea(attrs={"rows": 2})}
