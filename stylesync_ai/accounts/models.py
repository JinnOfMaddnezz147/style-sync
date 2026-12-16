from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Module 1: one user model, three roles."""

    class Role(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        PROFESSIONAL = "professional", "Salon professional"
        ADMIN = "admin", "Administrator"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    phone = models.CharField(max_length=20, blank=True)

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        if self.role == self.Role.ADMIN:
            self.is_staff = True
        super().save(*args, **kwargs)

    @property
    def is_customer(self):
        return self.role == self.Role.CUSTOMER

    @property
    def is_professional(self):
        return self.role == self.Role.PROFESSIONAL

    @property
    def is_salon_staff(self):
        return self.role in (self.Role.PROFESSIONAL, self.Role.ADMIN)

    @property
    def display_name(self):
        return self.get_full_name() or self.username
