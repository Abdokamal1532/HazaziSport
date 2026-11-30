"""Reusable CBV mixins for authentication, permissions, and audit fields."""

from typing import Any

from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.http import HttpRequest


class DashboardLoginMixin(LoginRequiredMixin):
    """Requires an authenticated dashboard user."""

    login_url = "login"


class DashboardPermissionMixin(LoginRequiredMixin, PermissionRequiredMixin):
    """Enforces standard Django permissions (view_, add_, change_, delete_)."""

    login_url = "login"
    raise_exception = False


class AuditedFormMixin:
    """Populates created_by and updated_by automatically on ModelForm save."""

    request: HttpRequest

    def form_valid(self, form: Any) -> Any:
        instance = form.save(commit=False)
        user = getattr(self.request, "user", None)
        if user and user.is_authenticated:
            if not instance.pk and hasattr(instance, "created_by") and not instance.created_by_id:
                instance.created_by = user
            if hasattr(instance, "updated_by"):
                instance.updated_by = user
        instance.save()
        if hasattr(form, "save_m2m"):
            form.save_m2m()
        return super().form_valid(form)  # type: ignore[misc]
