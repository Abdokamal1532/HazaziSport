/**
 * 1-minute live auto-refresher for:
 * 1) Live matches strip + sidebar LIVE count badge ([data-live-partial-url])
 * 2) Active live match detail page: score, goals, substitutions, lineups & stats ([data-live-match-refresh])
 * Automatically pauses when the browser tab is hidden.
 */
(() => {
  const containers = document.querySelectorAll('[data-live-partial-url]');
  const matchRefreshEl = document.querySelector('[data-live-match-refresh]');

  async function refreshStrips() {
    if (document.hidden || !containers.length) return;
    for (const el of containers) {
      const url = el.dataset.livePartialUrl;
      if (!url) continue;
      try {
        const res = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
        if (res.ok) {
          el.innerHTML = await res.text();
          const liveCount = res.headers.get('X-Live-Count');
          if (liveCount !== null) {
            document.querySelectorAll('.nav-badge-live').forEach((badge) => {
              const n = parseInt(liveCount, 10) || 0;
              badge.textContent = `LIVE ${n}`;
              badge.style.display = n > 0 ? '' : 'none';
            });
          }
        }
      } catch {
        // Silent retry on next 60s tick
      }
    }
  }

  async function refreshLiveMatchDetail() {
    if (document.hidden || !matchRefreshEl) return;
    const url = matchRefreshEl.dataset.liveMatchRefresh;
    if (!url) return;
    try {
      const res = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
      if (res.ok) {
        window.location.reload();
      }
    } catch {
      // Silent retry on next 60s tick
    }
  }

  if (containers.length) {
    setInterval(refreshStrips, 60000);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) refreshStrips();
    });
  }

  if (matchRefreshEl) {
    setInterval(refreshLiveMatchDetail, 60000);
  }
})();
