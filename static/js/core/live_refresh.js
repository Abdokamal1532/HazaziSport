/**
 * 20-second real-time live auto-refresher with visible countdown timer for:
 * 1) Live matches strip + sidebar LIVE count badge ([data-live-partial-url])
 * 2) Active live match detail page: score, ALL goals/cards/subs, overview & stats ([data-live-match-refresh])
 */
(() => {
  const INTERVAL_SEC = 20;
  const containers = document.querySelectorAll('[data-live-partial-url]');
  const matchRefreshEl = document.querySelector('[data-live-match-refresh]');
  const countdownEls = document.querySelectorAll('[data-live-countdown]');

  let secondsLeft = INTERVAL_SEC;
  let busy = false;

  function renderCountdown(text) {
    countdownEls.forEach((el) => {
      el.textContent = text;
    });
  }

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
        // Retry automatically on next 20s tick
      }
    }
  }

  async function refreshLiveMatchDetail() {
    if (document.hidden || !matchRefreshEl || busy) return;
    const url = matchRefreshEl.dataset.liveMatchRefresh;
    if (!url) return;
    busy = true;
    renderCountdown('جاري التحديث...');
    try {
      const res = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
      if (res.ok) {
        window.location.reload();
        return;
      }
    } catch {
      // Retry automatically on next 20s tick
    } finally {
      busy = false;
    }
  }

  if (containers.length || matchRefreshEl) {
    renderCountdown(`${secondsLeft}s`);
    setInterval(() => {
      if (document.hidden) return;
      secondsLeft -= 1;
      if (secondsLeft <= 0) {
        secondsLeft = INTERVAL_SEC;
        if (matchRefreshEl) {
          refreshLiveMatchDetail();
        } else {
          renderCountdown('جاري التحديث...');
          refreshStrips().finally(() => renderCountdown(`${secondsLeft}s`));
        }
      } else {
        renderCountdown(`${secondsLeft}s`);
      }
    }, 1000);

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && containers.length) refreshStrips();
    });
  }
})();
