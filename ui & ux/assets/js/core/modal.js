/**
 * هزازي سبورت — النوافذ المنبثقة (#11 Modal Scale-In) واللوحات الجانبية (#12 Drawer Slide)
 * والخط السفلي المنزلق للتبويبات (#18 Tab Underline Slide)
 */

import { icon } from './icons.js';

export function openModal({ title, bodyHtml, footerHtml = '', maxWidth = '560px', onMount = null }) {
  const backdrop = document.createElement('div');
  backdrop.className = 'overlay-backdrop';
  backdrop.setAttribute('role', 'dialog');
  backdrop.setAttribute('aria-modal', 'true');

  backdrop.innerHTML = `
    <div class="modal-panel" style="max-width:${maxWidth}">
      <div class="card-header" style="margin-block-end:var(--sp-4)">
        <h3 class="card-title">${title}</h3>
        <button type="button" class="btn btn-ghost btn-icon" data-close-modal aria-label="إغلاق">
          ${icon('x', 18)}
        </button>
      </div>
      <div class="modal-body">${bodyHtml}</div>
      ${footerHtml ? `<div style="display:flex;justify-content:flex-end;gap:var(--sp-3);margin-block-start:var(--sp-6)">${footerHtml}</div>` : ''}
    </div>
  `;

  const close = () => {
    backdrop.style.opacity = '0';
    backdrop.style.transition = 'opacity 180ms ease';
    setTimeout(() => backdrop.remove(), 180);
    document.removeEventListener('keydown', onKey);
  };

  function onKey(e) {
    if (e.key === 'Escape') close();
  }

  backdrop.addEventListener('click', (e) => {
    if (e.target === backdrop || e.target.closest('[data-close-modal]')) {
      close();
    }
  });
  document.addEventListener('keydown', onKey);

  document.body.appendChild(backdrop);
  if (typeof onMount === 'function') onMount(backdrop, close);
  return { el: backdrop, close };
}

export function confirmDialog({
  title = 'تأكيد الإجراء',
  message = 'هل أنت متأكد من المتابعة؟',
  confirmText = 'تأكيد الحذف',
  cancelText = 'إلغاء',
  danger = true
}) {
  return new Promise((resolve) => {
    const { el, close } = openModal({
      title,
      maxWidth: '440px',
      bodyHtml: `<p style="color:var(--muted);font-size:var(--fs-sm);line-height:1.7">${message}</p>`,
      footerHtml: `
        <button type="button" class="btn btn-secondary" data-close-modal>${cancelText}</button>
        <button type="button" class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-confirm-yes>${confirmText}</button>
      `
    });

    el.querySelector('[data-confirm-yes]').addEventListener('click', () => {
      close();
      resolve(true);
    });
    el.addEventListener('click', (e) => {
      if (e.target === el || e.target.closest('[data-close-modal]')) {
        resolve(false);
      }
    });
  });
}

export function openDrawer({ title, bodyHtml, footerHtml = '', onMount = null }) {
  const backdrop = document.createElement('div');
  backdrop.className = 'drawer-backdrop';
  backdrop.setAttribute('role', 'dialog');
  backdrop.setAttribute('aria-modal', 'true');

  backdrop.innerHTML = `
    <div class="drawer-panel">
      <div class="drawer-header">
        <h3 class="card-title">${title}</h3>
        <button type="button" class="btn btn-ghost btn-icon" data-close-drawer aria-label="إغلاق">
          ${icon('x', 18)}
        </button>
      </div>
      <div class="drawer-body">${bodyHtml}</div>
      ${footerHtml ? `<div class="drawer-footer">${footerHtml}</div>` : ''}
    </div>
  `;

  const close = () => {
    backdrop.style.opacity = '0';
    backdrop.style.transition = 'opacity 200ms ease';
    setTimeout(() => backdrop.remove(), 200);
    document.removeEventListener('keydown', onKey);
  };

  function onKey(e) {
    if (e.key === 'Escape') close();
  }

  backdrop.addEventListener('click', (e) => {
    if (e.target === backdrop || e.target.closest('[data-close-drawer]')) {
      close();
    }
  });
  document.addEventListener('keydown', onKey);

  document.body.appendChild(backdrop);
  if (typeof onMount === 'function') onMount(backdrop, close);
  return { el: backdrop, close };
}

/** #18 Tab Underline Slide — تحريك الخط السفلي للتبويب النشط بسلاسة */
export function bindSlidingTabs(navEl, onSelect) {
  if (!navEl) return;
  let underline = navEl.querySelector('.tab-underline');
  if (!underline) {
    underline = document.createElement('span');
    underline.className = 'tab-underline';
    navEl.appendChild(underline);
  }

  const updatePosition = (activeBtn) => {
    if (!activeBtn) return;
    const navRect = navEl.getBoundingClientRect();
    const btnRect = activeBtn.getBoundingClientRect();
    const isRtl = document.documentElement.dir === 'rtl';
    const offset = isRtl
      ? navRect.right - btnRect.right
      : btnRect.left - navRect.left;
    underline.style.width = `${btnRect.width}px`;
    underline.style.transform = `translateX(${isRtl ? -offset : offset}px)`;
  };

  const buttons = Array.from(navEl.querySelectorAll('.tab-btn'));
  buttons.forEach((btn) => {
    btn.addEventListener('click', () => {
      buttons.forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      updatePosition(btn);
      if (typeof onSelect === 'function') {
        onSelect(btn.dataset.tab, btn);
      }
    });
  });

  const initial = navEl.querySelector('.tab-btn.active') || buttons[0];
  if (initial) {
    initial.classList.add('active');
    requestAnimationFrame(() => updatePosition(initial));
  }
  window.addEventListener('resize', () => {
    const cur = navEl.querySelector('.tab-btn.active');
    if (cur) updatePosition(cur);
  });
}
