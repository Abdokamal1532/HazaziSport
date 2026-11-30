"""Stage 1 tests for core utilities, template tags, auth protection, and shell rendering."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.core.templatetags.ui_tags import pitch_grid_vars, ui_icon
from apps.core.utils.names import normalize_name

User = get_user_model()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Al Ahly SC", "ahly"),
        ("Al-Ahly Cairo FC", "ahly cairo"),
        ("Atlético de Madrid CF", "atletico de madrid"),
        ("  El   Zamalek   Club ", "zamalek"),
    ],
)
def test_normalize_name(raw: str, expected: str) -> None:
    assert normalize_name(raw) == expected


def test_ui_tags_render_safely() -> None:
    svg = ui_icon("trophy", 20)
    assert "<svg" in svg and 'width="20"' in svg
    css_vars = pitch_grid_vars(2, 3)
    assert "--row:" in css_vars and "--col:" in css_vars


@pytest.mark.django_db
def test_dashboard_requires_login(client) -> None:
    resp = client.get(reverse("core:dashboard"))
    assert resp.status_code == 302
    assert reverse("login") in resp.url


@pytest.mark.django_db
def test_login_page_renders(client) -> None:
    resp = client.get(reverse("login"))
    assert resp.status_code == 200
    assert "csrfmiddlewaretoken" in resp.content.decode("utf-8")


@pytest.mark.django_db
def test_dashboard_home_renders_for_authenticated_user(client) -> None:
    user = User.objects.create_user(username="admin_test", password="StrongPassword!123")
    client.force_login(user)
    resp = client.get(reverse("core:dashboard"))
    html = resp.content.decode("utf-8")
    assert resp.status_code == 200
    assert 'dir="rtl"' in html
    assert "المحتوى الرياضي" in html
    assert "مركز الجلب API" in html
