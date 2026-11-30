/**
 * Partial HTML live refresher for Live Matches.
 * Polls every 30s and automatically pauses when the browser tab is hidden.
 */
(() => {
  const containers = document.querySelectorAll('[data-live-partial-url]');
  if (!containers.length) return;

  async function refreshAll() {
    if (document.hidden) return;
    for (const el of containers) {
      const url = el.dataset.livePartialUrl;
      if (!url) continue;
      try {
        const res = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
        if (res.ok) {
          el.innerHTML = await res.text();
        }
      } catch {
        // Silent retry on next interval
      }
    }
  }

  setInterval(refreshAll, 30000);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshAll();
  });
})();
