/**
 * Hazazi Sport Django MVT — Core UI micro-interactions.
 * Preserves exact ui & ux animations: Theme Circle Reveal, Sidebar Collapse,
 * Active Nav Indicator, Button Ripple, Toast auto-dismiss, Modals, and Drawers.
 */
(() => {
  const THEME_KEY = 'hazazi_theme';

  function getTheme() {
    return localStorage.getItem(THEME_KEY) || 'dark';
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem(THEME_KEY, theme);
  }

  applyTheme(getTheme());

  function toggleTheme(event) {
    const next = getTheme() === 'dark' ? 'light' : 'dark';
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!event || reduced || !document.startViewTransition) {
      applyTheme(next);
      return;
    }
    const x = event.clientX ?? window.innerWidth / 2;
    const y = event.clientY ?? 32;
    const r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    const tr = document.startViewTransition(() => applyTheme(next));
    tr.ready.then(() => {
      document.documentElement.animate(
        { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
        { duration: 480, easing: 'cubic-bezier(0.22, 1, 0.36, 1)', pseudoElement: '::view-transition-new(root)' }
      );
    }).catch(() => {});
  }

  function positionActiveNavIndicator() {
    const ind = document.getElementById('nav-active-indicator');
    const active = document.querySelector('.sidebar-nav .nav-item.active');
    if (!ind || !active) return;
    ind.style.transform = `translateY(${active.offsetTop + (active.offsetHeight - 28) / 2}px)`;
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (localStorage.getItem('hazazi_sidebar_collapsed') === '1') {
      document.body.classList.add('sidebar-collapsed');
    }
    positionActiveNavIndicator();

    document.getElementById('btn-theme-toggle')?.addEventListener('click', toggleTheme);
    document.getElementById('btn-sidebar-collapse')?.addEventListener('click', () => {
      const collapsed = document.body.classList.toggle('sidebar-collapsed');
      localStorage.setItem('hazazi_sidebar_collapsed', collapsed ? '1' : '0');
      setTimeout(positionActiveNavIndicator, 310);
    });

    // Dropdowns
    document.querySelectorAll('[data-dropdown-toggle]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const wrap = btn.closest('.dropdown');
        document.querySelectorAll('.dropdown.open').forEach((d) => { if (d !== wrap) d.classList.remove('open'); });
        wrap?.classList.toggle('open');
      });
    });
    document.addEventListener('click', () => {
      document.querySelectorAll('.dropdown.open').forEach((d) => d.classList.remove('open'));
    });

    // Mobile drawer toggle
    document.getElementById('btn-mobile-more')?.addEventListener('click', (e) => {
      e.preventDefault();
      document.body.classList.toggle('mobile-drawer-open');
    });

    // Toast auto-dismiss after 4s
    document.querySelectorAll('.toast[data-autodismiss]').forEach((toast) => {
      const dismiss = () => { toast.style.opacity = '0'; setTimeout(() => toast.remove(), 220); };
      toast.querySelector('[data-toast-close]')?.addEventListener('click', dismiss);
      setTimeout(dismiss, 4000);
    });

    // Drawers & Confirm Modals
    document.querySelectorAll('[data-open-drawer]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const el = document.getElementById(btn.dataset.openDrawer);
        if (el) el.style.display = 'flex';
      });
    });
    document.querySelectorAll('[data-close-overlay]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const overlay = btn.closest('.drawer-backdrop, .overlay-backdrop');
        if (overlay) overlay.style.display = 'none';
      });
    });

    // Confirm Delete Modal wiring
    const delModal = document.getElementById('confirm-delete-modal');
    if (delModal) {
      const form = delModal.querySelector('form');
      const msgEl = delModal.querySelector('[data-confirm-message]');
      document.querySelectorAll('[data-confirm-delete]').forEach((btn) => {
        btn.addEventListener('click', () => {
          form.action = btn.dataset.confirmDelete;
          if (msgEl && btn.dataset.confirmText) msgEl.textContent = btn.dataset.confirmText;
          delModal.style.display = 'flex';
        });
      });
    }
  });

  // Button Ripple (#5)
  document.addEventListener('pointerdown', (e) => {
    const btn = e.target.closest('.btn');
    if (!btn || btn.disabled) return;
    const rect = btn.getBoundingClientRect();
    const wave = document.createElement('span');
    wave.className = 'ripple-wave';
    wave.style.left = `${e.clientX - rect.left}px`;
    wave.style.top = `${e.clientY - rect.top}px`;
    btn.appendChild(wave);
    setTimeout(() => wave.remove(), 500);
  });
})();
