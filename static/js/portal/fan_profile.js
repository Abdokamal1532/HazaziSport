/* Hazazi Sport — Fan Profile Interactive Controller */
(() => {
  const shell = document.getElementById("fpShell");
  if (!shell) return;

  const URLS = {
    favToggle: shell.dataset.favToggleUrl,
    historyDel: shell.dataset.historyDelUrl,
    update: shell.dataset.updateUrl,
    linkCode: shell.dataset.linkCodeUrl,
  };

  function toast(msg, isErr = false) {
    const el = document.createElement("div");
    el.className = "fp-toast";
    if (isErr) el.style.background = "#f43f5e";
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 2600);
  }

  async function postJson(url, payload) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return r.json();
  }

  /* 1. Tabs switching */
  document.querySelectorAll(".fp-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".fp-tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".fp-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      const target = document.getElementById(btn.dataset.tab);
      if (target) target.classList.add("active");
    });
  });

  /* 2. Activity kind filter */
  document.querySelectorAll("[data-act-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-act-filter]").forEach((b) => b.classList.remove("fp-btn-primary"));
      btn.classList.add("fp-btn-primary");
      const kind = btn.dataset.actFilter;
      document.querySelectorAll("[data-act-row]").forEach((row) => {
        row.style.display = !kind || row.dataset.actKind === kind ? "" : "none";
      });
    });
  });

  /* 3. Soft-delete individual activity or clear all (preserved for Admin!) */
  document.addEventListener("click", async (e) => {
    const delAct = e.target.closest("[data-del-act]");
    if (delAct) {
      const id = delAct.dataset.delAct;
      const res = await postJson(URLS.historyDel, { action: "delete_activity", id });
      if (res.ok) {
        delAct.closest("[data-act-row]")?.remove();
        toast("تم حذف العنصر من سجلك");
      }
      return;
    }

    const delSearch = e.target.closest("[data-del-search]");
    if (delSearch) {
      const id = delSearch.dataset.delSearch;
      const res = await postJson(URLS.historyDel, { action: "delete_search", id });
      if (res.ok) {
        delSearch.closest("[data-search-row]")?.remove();
        toast("تم حذف عملية البحث من سجلك");
      }
      return;
    }

    const rmFav = e.target.closest("[data-rm-fav]");
    if (rmFav) {
      const kind = rmFav.dataset.favKind;
      const oid = rmFav.dataset.rmFav;
      const res = await postJson(URLS.favToggle, { kind, object_id: oid });
      if (res.ok) {
        if (window.HazaziFavs) {
          const map = { team: "teams", league: "leagues", match: "matches" };
          if (map[kind] && window.HazaziFavs.has(map[kind], oid)) {
            window.HazaziFavs.toggle(map[kind], oid, true);
          }
        }
        rmFav.closest(".fp-row")?.remove();
        toast("تمت الإزالة من المفضلة");
      }
    }
  });

  document.getElementById("btnClearActs")?.addEventListener("click", async () => {
    const res = await postJson(URLS.historyDel, { action: "clear_activities" });
    if (res.ok) {
      document.querySelectorAll("[data-act-row]").forEach((r) => r.remove());
      toast("تم مسح سجل التصفح من بروفايلك");
    }
  });

  document.getElementById("btnClearSearches")?.addEventListener("click", async () => {
    const res = await postJson(URLS.historyDel, { action: "clear_searches" });
    if (res.ok) {
      document.querySelectorAll("[data-search-row]").forEach((r) => r.remove());
      toast("تم مسح سجل البحث من بروفايلك");
    }
  });

  /* 4. Avatar Team Picker & Save Profile Preferences */
  let selectedTeamId = shell.dataset.favTeamId || "";
  document.querySelectorAll("[data-pick-team]").forEach((el) => {
    el.addEventListener("click", () => {
      document.querySelectorAll("[data-pick-team]").forEach((x) => x.classList.remove("selected"));
      el.classList.add("selected");
      selectedTeamId = el.dataset.pickTeam;
    });
  });

  document.getElementById("btnSaveProfile")?.addEventListener("click", async () => {
    const nickname = (document.getElementById("fpNickname")?.value || "").trim();
    const timeFormat = document.getElementById("fpTimeFmt")?.value || "12";
    const goalSound = Boolean(document.getElementById("fpGoalSound")?.checked);
    const res = await postJson(URLS.update, {
      nickname,
      favorite_team_id: selectedTeamId,
      preferences: { time_format: timeFormat, goal_sound: goalSound, theme: document.documentElement.dataset.theme || "dark" },
    });
    if (res.ok) {
      const h = document.getElementById("fpDisplayName");
      if (h) h.textContent = res.display_name;
      toast("تم حفظ إعدادات بروفايلك بنجاح");
    }
  });

  /* 5. Copy & Link Cross-Device Sync Code */
  document.getElementById("btnCopySync")?.addEventListener("click", () => {
    const code = document.getElementById("fpSyncCode")?.textContent?.trim();
    if (code && navigator.clipboard) {
      navigator.clipboard.writeText(code);
      toast("تم نسخ كود المزامنة: " + code);
    }
  });

  document.getElementById("btnLinkSync")?.addEventListener("click", async () => {
    const code = (document.getElementById("fpLinkInput")?.value || "").trim();
    if (!code) return;
    const res = await postJson(URLS.linkCode, { sync_code: code });
    if (res.ok) {
      localStorage.setItem("hazazi_fan_uuid", res.fan_uuid);
      toast("تم ربط البروفايل بنجاح! جاري التحديث...");
      setTimeout(() => location.reload(), 700);
    } else {
      toast(res.error || "كود غير صحيح", true);
    }
  });
})();
