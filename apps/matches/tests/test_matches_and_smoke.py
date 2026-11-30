"""Smoke tests for all 6 Sports Content pages + seed_demo + lineup/event services."""

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse

from apps.matches.models import Match

User = get_user_model()


@pytest.mark.django_db
def test_all_six_sports_pages_smoke_after_seed(client) -> None:
    call_command("seed_demo")
    admin_user = User.objects.get(username="admin")
    client.force_login(admin_user)

    match = Match.objects.first()
    assert match is not None

    urls = [
        reverse("core:dashboard"),
        reverse("matches:list"),
        reverse("matches:live_partial"),
        reverse("matches:detail_select"),
        reverse("matches:detail", args=[match.pk]) + "?tab=overview",
        reverse("matches:detail", args=[match.pk]) + "?tab=lineups",
        reverse("matches:detail", args=[match.pk]) + "?tab=changes",
        reverse("matches:detail", args=[match.pk]) + "?tab=events",
        reverse("matches:detail", args=[match.pk]) + "?tab=stats",
        reverse("teams:list"),
        reverse("leagues:list"),
        reverse("players:list"),
        reverse("sync:center") + "?tab=providers",
        reverse("sync:center") + "?tab=jobs",
        reverse("sync:center") + "?tab=runs",
        reverse("sync:center") + "?tab=pending",
        reverse("sync:center") + "?tab=matrix",
    ]
    for url in urls:
        resp = client.get(url)
        assert resp.status_code == 200, f"Failed {url}: {resp.status_code}"

    # Verify all 5 providers appear on the Sync Center page
    sync_html = client.get(reverse("sync:center")).content.decode("utf-8")
    for name in ("TheSportsDB", "Football-Data.org", "ESPN Public", "API-Football v3", "Sportmonks v3"):
        assert name in sync_html
