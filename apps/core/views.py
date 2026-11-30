"""Thin core views for the dashboard entry point."""

from django.views.generic import RedirectView, TemplateView

from apps.core.mixins import DashboardLoginMixin


class RootRedirectView(RedirectView):
    """Redirect root URL directly to the Sports Content dashboard."""

    pattern_name = "core:dashboard"


class DashboardHomeView(DashboardLoginMixin, TemplateView):
    """Stage 1 dashboard landing view showcasing the Sports Content shell."""

    template_name = "core/dashboard_home.html"
