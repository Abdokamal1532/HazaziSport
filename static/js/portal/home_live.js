/* Hazazi Sport — Homepage Tabs, Favorite Stars & 20s Live Score Sync */

(() => {
  /* 1. Match Tabs Switcher */
  const tabs = document.querySelectorAll("[data-hm-tab]");
  const panels = document.querySelectorAll("[data-hm-panel]");
  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.hmTab;
      tabs.forEach((t) => t.classList.toggle("active", t === tab));
      panels.forEach((p) => p.classList.toggle("active", p.dataset.hmPanel === target));
    });
  });

  /* 2. Match Favorite Stars (LocalStorage) */
  function syncFavStars() {
    if (!window.HazaziFavs) return;
    document.querySelectorAll("[data-fav-match]").forEach((btn) => {
      const active = window.HazaziFavs.has("matches", btn.dataset.favMatch);
      btn.classList.toggle("active", active);
      btn.textContent = active ? "★" : "☆";
    });
  }
  document.querySelectorAll("[data-fav-match]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!window.HazaziFavs) return;
      window.HazaziFavs.toggle("matches", btn.dataset.favMatch);
      syncFavStars();
    });
  });
  syncFavStars();

  /* 3. Lightweight 20s Live Scores Refresh */
  async function pollLiveScores() {
    try {
      const res = await fetch("/api/live-scores/", { headers: { "X-Requested-With": "XMLHttpRequest" } });
      if (!res.ok) return;
      const data = await res.json();
      (data.matches || []).forEach((m) => {
        document.querySelectorAll(`[data-match-id="${m.id}"]`).forEach((row) => {
          const hEl = row.querySelector("[data-home-score]");
          const aEl = row.querySelector("[data-away-score]");
          const cEl = row.querySelector("[data-clock-badge]");
          const changed = (hEl && String(hEl.textContent).trim() !== String(m.home_score ?? 0))
            || (aEl && String(aEl.textContent).trim() !== String(m.away_score ?? 0));
          if (hEl && m.home_score !== null) hEl.textContent = m.home_score;
          if (aEl && m.away_score !== null) aEl.textContent = m.away_score;
          if (cEl && m.clock) cEl.innerHTML = `<span class="pt-live-dot"></span> ${m.clock}`;
          if (changed) {
            row.classList.remove("goal-flash");
            void row.offsetWidth;
            row.classList.add("goal-flash");
          }
        });
      });
    } catch (_err) {
      /* silent retry on next tick */
    }
  }
  setInterval(pollLiveScores, 20000);

  /* 4. Auto-Sliding Breaking News Carousel (Every 3.5s, Left/Right Arrows, Pause on Hover) */
  const bkTrack = document.getElementById("hm-bk-track");
  const bkPrev = document.getElementById("hm-bk-prev");
  const bkNext = document.getElementById("hm-bk-next");
  if (bkTrack) {
    let paused = false;
    const step = 302;
    function slideBy(dir) {
      const maxScroll = bkTrack.scrollWidth - bkTrack.clientWidth;
      if (maxScroll <= 10) return;
      const cur = Math.abs(bkTrack.scrollLeft);
      if (dir > 0 && cur >= maxScroll - 8) {
        bkTrack.scrollTo({ left: 0, behavior: "smooth" });
      } else {
        bkTrack.scrollBy({ left: -dir * step, behavior: "smooth" });
      }
    }
    if (bkNext) bkNext.addEventListener("click", () => slideBy(1));
    if (bkPrev) bkPrev.addEventListener("click", () => slideBy(-1));
    bkTrack.addEventListener("mouseenter", () => { paused = true; });
    bkTrack.addEventListener("mouseleave", () => { paused = false; });
    setInterval(() => { if (!paused) slideBy(1); }, 3500);
  }
})();
