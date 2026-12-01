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


class PerPageMixin:
    """Allow users to choose page size (?per_page=10|20|25|50|100) on any ListView."""

    paginate_by = 20
    allowed_per_page = (10, 20, 25, 50, 100)
    request: HttpRequest

    def get_paginate_by(self, queryset: Any) -> int:
        raw = (self.request.GET.get("per_page") or "").strip()
        if raw.isdigit() and int(raw) in self.allowed_per_page:
            return int(raw)
        return self.paginate_by

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)  # type: ignore[misc]
        ctx["per_page_options"] = self.allowed_per_page
        ctx["current_per_page"] = self.get_paginate_by(None)
        return ctx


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
