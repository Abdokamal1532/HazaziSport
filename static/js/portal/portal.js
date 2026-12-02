/* Hazazi Sport — Public Portal Shared JS (Theme, 7-Competitions Menu, LocalStorage Favorites, Timezone, Cookies) */

(() => {
  /* 1. Theme Toggle */
  const themeBtn = document.getElementById("pt-theme-toggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("hazazi_portal_theme", next);
    });
  }

  /* 2. 7-Competitions Dropdown */
  const compDrop = document.getElementById("pt-comp-dropdown");
  const compBtn = document.getElementById("pt-comp-btn");
  const mobCompBtn = document.getElementById("pt-mob-comp-btn");

  function toggleCompMenu(force) {
    if (!compDrop) return;
    const isOpen = typeof force === "boolean" ? force : !compDrop.classList.contains("open");
    compDrop.classList.toggle("open", isOpen);
    if (compBtn) compBtn.setAttribute("aria-expanded", String(isOpen));
  }

  if (compBtn) compBtn.addEventListener("click", (e) => { e.stopPropagation(); toggleCompMenu(); });
  if (mobCompBtn) mobCompBtn.addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
  document.addEventListener("click", (e) => {
    if (compDrop && !compDrop.contains(e.target)) toggleCompMenu(false);
  });

  /* 3. LocalStorage Favorites Manager (Zero Login Needed!) */
  const FAV_KEY = "hazazi_favorites_v1";
  window.HazaziFavs = {
    load() {
      try {
        const d = JSON.parse(localStorage.getItem(FAV_KEY) || "{}");
        return { teams: d.teams || [], leagues: d.leagues || [], matches: d.matches || [], players: d.players || [] };
      } catch (_e) {
        return { teams: [], leagues: [], matches: [], players: [] };
      }
    },
    save(data) {
      localStorage.setItem(FAV_KEY, JSON.stringify(data));
      this.syncBadge();
    },
    toggle(kind, id, skipServer = false) {
      const data = this.load();
      const arr = data[kind] || [];
      const key = String(id);
      const idx = arr.indexOf(key);
      if (idx >= 0) arr.splice(idx, 1);
      else arr.push(key);
      data[kind] = arr;
      this.save(data);
      if (!skipServer) {
        fetch("/api/fan/favorite/toggle/", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kind, object_id: key, fan_uuid: localStorage.getItem("hazazi_fan_uuid") || "" }),
        }).catch(() => {});
      }
      return idx < 0;
    },
    has(kind, id) {
      return (this.load()[kind] || []).includes(String(id));
    },
    syncBadge() {
      const el = document.getElementById("pt-fav-count");
      if (!el) return;
      const d = this.load();
      el.textContent = String(d.teams.length + d.leagues.length + d.matches.length + (d.players || []).length);
    },
  };
  window.HazaziFavs.syncBadge();

  /* 3b. Hybrid Fan Identity Auto-Healing & Background Favorite Sync */
  (() => {
    const syncKey = "hazazi_fan_synced_v1";
    const storedUid = localStorage.getItem("hazazi_fan_uuid") || "";
    const hasCookie = document.cookie.includes("hz_vid=");
    if (!hasCookie || !sessionStorage.getItem(syncKey)) {
      fetch("/api/fan/sync/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fan_uuid: storedUid, favorites: window.HazaziFavs.load() }),
      })
        .then((r) => r.json())
        .then((d) => {
          if (d && d.ok && d.fan_uuid) {
            localStorage.setItem("hazazi_fan_uuid", d.fan_uuid);
            sessionStorage.setItem(syncKey, "1");
            if (d.favorites) {
              const cur = window.HazaziFavs.load();
              const merged = {
                teams: Array.from(new Set([...cur.teams, ...(d.favorites.teams || [])])),
                leagues: Array.from(new Set([...cur.leagues, ...(d.favorites.leagues || [])])),
                matches: Array.from(new Set([...cur.matches, ...(d.favorites.matches || [])])),
                players: Array.from(new Set([...(cur.players || []), ...(d.favorites.players || [])])),
              };
              window.HazaziFavs.save(merged);
              syncPlayerStars();
            }
          }
        })
        .catch(() => {});
    }
  })();

  /* 3c. Global Player Favorite Stars & Home Stars 3-Tab Switcher */
  function syncPlayerStars() {
    document.querySelectorAll("[data-fav-player]").forEach((btn) => {
      const on = window.HazaziFavs.has("players", btn.dataset.favPlayer);
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-pressed", String(on));
    });
  }
  syncPlayerStars();
  document.addEventListener("click", (e) => {
    const pBtn = e.target.closest("[data-fav-player]");
    if (pBtn) {
      e.preventDefault();
      e.stopPropagation();
      window.HazaziFavs.toggle("players", pBtn.dataset.favPlayer);
      syncPlayerStars();
      return;
    }
    const psTab = e.target.closest("[data-ps-tab]");
    if (psTab) {
      const sec = psTab.closest(".ps-section");
      if (!sec) return;
      const target = psTab.dataset.psTab;
      sec.querySelectorAll("[data-ps-tab]").forEach((b) => b.classList.toggle("active", b === psTab));
      sec.querySelectorAll("[data-ps-panel]").forEach((p) => p.classList.toggle("active", p.dataset.psPanel === target));
    }
  });

  /* 4. Automatic User-Timezone Formatter for [data-utc-time] */
  document.querySelectorAll("[data-utc-time]").forEach((el) => {
    const iso = el.dataset.utcTime;
    if (!iso) return;
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return;
    el.textContent = new Intl.DateTimeFormat("ar", { hour: "2-digit", minute: "2-digit" }).format(d);
  });

  /* 5. Cookie Consent Bar */
  const cookieBar = document.getElementById("pt-cookie-bar");
  const cookieAccept = document.getElementById("pt-cookie-accept");
  if (cookieBar && !localStorage.getItem("hazazi_cookie_ok")) {
    cookieBar.hidden = false;
  }
  if (cookieAccept && cookieBar) {
    cookieAccept.addEventListener("click", () => {
      localStorage.setItem("hazazi_cookie_ok", "1");
      cookieBar.hidden = true;
    });
  }

  /* 6. Dismissible Ad Slots (X Button) */
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-close-ad]");
    if (!btn) return;
    const slot = btn.closest(".portal-ad-slot");
    if (!slot) return;
    slot.classList.add("dismissed");
    setTimeout(() => slot.remove(), 240);
  });

  /* 7. Collapsible League Accordions & Load More Pagination */
  document.addEventListener("click", (e) => {
    const accBtn = e.target.closest("[data-toggle-league]");
    if (accBtn) {
      const blk = accBtn.closest(".hm-league-block");
      if (blk) blk.classList.toggle("collapsed");
      return;
    }
    const moreBtn = e.target.closest("[data-load-more-btn]");
    if (moreBtn) {
      const bar = moreBtn.closest(".hm-load-more-bar");
      const wrap = moreBtn.closest("[data-load-more-wrap]") || (bar && bar.previousElementSibling);
      if (!wrap) return;
      const step = parseInt(wrap.dataset.pageSize || "6", 10);
      const hidden = Array.from(wrap.querySelectorAll(".hm-extra-hidden"));
      hidden.slice(0, step).forEach((el) => el.classList.remove("hm-extra-hidden"));
      const rem = hidden.length - Math.min(step, hidden.length);
      const cntEl = moreBtn.querySelector("[data-remaining-count]");
      if (rem <= 0 && bar) bar.remove();
      else if (cntEl) cntEl.textContent = String(rem);
    }
  });
})();
