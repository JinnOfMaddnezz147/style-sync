from django.contrib.auth.forms import UserCreationForm

from config.bootstrap import BootstrapMixin

from .models import User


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
