"""Tests for Zero-Login Fan Profile, Hybrid Identity, Soft-Delete Archive & Admin Fan CRM."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.analytics.fan_models import FanActivity, FanFavorite, FanProfile, FanSearchLog

User = get_user_model()


@pytest.mark.django_db
def test_fan_profile_lifecycle_and_admin_soft_delete_archive(client):
    # 1. Opening /profile/ creates FanProfile & sets persistent hz_vid cookie
    resp = client.get(reverse("portal:fan_profile"))
    assert resp.status_code == 200
    assert "hz_vid" in resp.cookies
    fan = FanProfile.objects.get(fan_uuid=resp.cookies["hz_vid"].value)
    assert fan.sync_code.startswith("HZ-")

    # 2. Favorite toggle & soft-remove preserves Admin history
    r_add = client.post(
        reverse("portal:api_fan_fav_toggle"),
        data=json.dumps({"kind": "team", "object_id": "999"}),
        content_type="application/json",
    )
    assert r_add.status_code == 200 and r_add.json()["added"] is True
    r_rm = client.post(
        reverse("portal:api_fan_fav_toggle"),
        data=json.dumps({"kind": "team", "object_id": "999"}),
        content_type="application/json",
    )
    assert r_rm.status_code == 200 and r_rm.json()["added"] is False
    fav = FanFavorite.objects.get(fan=fan, kind="team", object_id="999")
    assert fav.is_active is False and fav.removed_at is not None

    # 3. Soft-delete activity & search hides from fan but keeps permanently for Admin
    act = FanActivity.objects.create(fan=fan, kind="article", title="خبر تجربة", url="/news/test/")
    srch = FanSearchLog.objects.create(fan=fan, query="الأهلي")
    assert client.post(reverse("portal:api_fan_history_delete"), data=json.dumps({"action": "delete_activity", "id": act.pk}), content_type="application/json").status_code == 200
    assert client.post(reverse("portal:api_fan_history_delete"), data=json.dumps({"action": "delete_search", "id": srch.pk}), content_type="application/json").status_code == 200
    act.refresh_from_db()
    srch.refresh_from_db()
    assert act.hidden_by_fan is True
    assert srch.hidden_by_fan is True

    # 4. Cross-device sync code transfer
    r_link = client.post(reverse("portal:api_fan_link_code"), data=json.dumps({"sync_code": fan.sync_code}), content_type="application/json")
    assert r_link.status_code == 200 and r_link.json()["fan_uuid"] == fan.fan_uuid

    # 5. Admin CRM views render cleanly with permanent archive
    staff = User.objects.create_user(username="crm_admin", email="crm@hazazi.test", password="x", is_staff=True, is_superuser=True)
    client.force_login(staff)
    assert client.get(reverse("analytics:fans")).status_code == 200
    detail = client.get(reverse("analytics:fan_detail", args=[fan.pk]))
    assert detail.status_code == 200
    assert "حذفه المشجع" in detail.content.decode("utf-8")
