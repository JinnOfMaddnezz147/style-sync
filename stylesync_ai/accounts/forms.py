from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from config.bootstrap import BootstrapMixin

from .models import User


class LoginForm(BootstrapMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"placeholder": "Username", "autocomplete": "username"})
        self.fields["password"].widget.attrs.update({"placeholder": "Password", "autocomplete": "current-password"})


class RegisterForm(BootstrapMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CUSTOMER  # self-registration is always a customer
        if commit:
            user.save()
        return user
