/**
 * هزازي سبورت — القالب الأساسي للوحة التحكم (Sidebar + Topbar + Breadcrumb + Mobile Nav + Ctrl+K + ?)
 */

import { icon } from './icons.js';
import { initTheme, getTheme, toggleTheme, toggleReducedMotion } from './theme.js';
import { initLang, getLang, toggleLang, t, pick } from './i18n.js';
import { showToast, initGlobalMicroInteractions } from './toast.js';
import { openModal } from './modal.js';
import { storage } from '../services/storage.js';
import { api } from '../services/api.js';

const NAV_GROUPS = [
  {
    labelKey: 'navMain',
    items: [
      { id: 'dashboard', labelKey: 'dashboard', icon: 'layout-dashboard', href: 'index.html', ready: true },
      { id: 'public-site', labelKey: 'publicSite', icon: 'external-link', href: '../site/index.html', ready: true }
    ]
  },
  {
    labelKey: 'navSports',
    items: [
      { id: 'matches', labelKey: 'matches', icon: 'calendar', href: 'matches.html', badge: '4 LIVE', badgeType: 'live', ready: true },
      { id: 'match-detail', labelKey: 'matchDetail', icon: 'trophy', href: 'match-detail.html?id=m-101', ready: true },
      { id: 'teams', labelKey: 'teams', icon: 'shield', href: 'teams.html', ready: true },
      { id: 'leagues', labelKey: 'leagues', icon: 'trophy', href: 'leagues.html', ready: true },
      { id: 'players', labelKey: 'players', icon: 'user-check', href: 'players.html', ready: true },
      { id: 'api-center', labelKey: 'apiCenter', icon: 'cpu', href: 'api-center.html', ready: true }
    ]
  },
  {
    labelKey: 'navEditorial',
    items: [
      { id: 'news', labelKey: 'news', icon: 'newspaper', href: 'news.html', ready: true },
      { id: 'news-editor', labelKey: 'newsEditor', icon: 'edit-3', href: 'news-editor.html', ready: true },
      { id: 'ads', labelKey: 'ads', icon: 'megaphone', href: 'ads.html', ready: true },
      { id: 'media', labelKey: 'media', icon: 'image', href: 'media.html', ready: true }
    ]
  },
  {
    labelKey: 'navSystem',
    items: [
      { id: 'users', labelKey: 'users', icon: 'users', href: 'users.html', ready: true },
      { id: 'logs', labelKey: 'logs', icon: 'file-clock', href: 'logs.html', ready: true },
      { id: 'analytics', labelKey: 'analytics', icon: 'bar-chart-3', href: 'analytics.html', ready: true },
      { id: 'seo', labelKey: 'seo', icon: 'globe', href: 'seo.html', ready: true },
      { id: 'integrations', labelKey: 'integrations', icon: 'plug', href: 'integrations.html', ready: true },
      { id: 'notifications', labelKey: 'notifications', icon: 'bell', href: 'notifications.html', ready: true },
      { id: 'settings', labelKey: 'settings', icon: 'settings', href: 'settings.html', ready: true }
    ]
  }
];

export async function mountAdminShell({ activeId = 'dashboard', breadcrumbs = [] } = {}) {
  initTheme();
  initLang();
  initGlobalMicroInteractions();

  const collapsed = storage.get('sidebar_collapsed', false);
  if (collapsed) document.body.classList.add('sidebar-collapsed');

  const user = storage.getSession();
  const dash = await api.getDashboardOverview();
  const notifications = storage.get('notifications_list', dash.notifications || []);
  const unreadCount = notifications.filter((n) => n.unread).length;

  const sidebarEl = document.getElementById('app-sidebar');
  const topbarEl = document.getElementById('app-topbar');
  const breadcrumbEl = document.getElementById('app-breadcrumb');
  const mobileNavEl = document.getElementById('app-mobile-nav');

  if (sidebarEl) {
    sidebarEl.innerHTML = buildSidebarHtml(activeId, user);
  }
  if (topbarEl) {
    topbarEl.innerHTML = buildTopbarHtml(user, notifications, unreadCount);
  }
  if (breadcrumbEl) {
    breadcrumbEl.innerHTML = buildBreadcrumbHtml(breadcrumbs);
  }
  if (mobileNavEl) {
    mobileNavEl.innerHTML = buildMobileNavHtml(activeId);
  }

  bindShellEvents(activeId, notifications);
  positionActiveIndicator();
}

function buildSidebarHtml(activeId, user) {
  const groupsHtml = NAV_GROUPS.map((g) => {
    const links = g.items.map((item) => {
      const isActive = item.id === activeId;
      const badgeHtml = item.badge
        ? `<span class="nav-item-badge ${item.badgeType || ''}">${item.badge}</span>`
        : (!item.ready ? `<span class="nav-item-badge soon">م${item.stage}</span>` : '');
      return `
        <a href="${item.ready ? item.href : '#'}"
           class="nav-item ${isActive ? 'active' : ''}"
           data-nav-id="${item.id}"
           ${!item.ready ? `data-upcoming-stage="${item.stage}" data-upcoming-title="${t(item.labelKey)}" data-upcoming-desc="${item.descAr}"` : ''}>
          ${icon(item.icon, 20)}
          <span class="nav-item-text">${t(item.labelKey)}</span>
          ${badgeHtml}
        </a>
      `;
    }).join('');

    return `
      <div class="nav-group">
        <div class="nav-group-label">${t(g.labelKey)}</div>
        ${links}
      </div>
    `;
  }).join('');

  return `
    <div class="sidebar-header">
      <a href="index.html" class="sidebar-brand" aria-label="هزازي سبورت">
        <img src="../assets/img/logo-dark.png" alt="هزازي سبورت" class="brand-logo-dark">
        <img src="../assets/img/logo-light.png" alt="هزازي سبورت" class="brand-logo-light">
        <span class="sidebar-brand-badge">${t('brandBadge')}</span>
      </a>
      <button type="button" class="sidebar-collapse-btn" id="btn-sidebar-collapse" title="تقليص/توسيع القائمة">
        ${icon('panel-right-close', 18)}
      </button>
    </div>
    <nav class="sidebar-nav" id="sidebar-nav" aria-label="القائمة الرئيسية">
      <span class="nav-active-indicator" id="nav-active-indicator"></span>
      ${groupsHtml}
    </nav>
    <div class="sidebar-footer">
      <div class="sidebar-user-card">
        <div class="avatar">${user.initials || 'أه'}</div>
        <div class="sidebar-user-meta">
          <div class="sidebar-user-name">${pick(user, 'name')}</div>
          <div class="sidebar-user-role">${pick(user, 'role')}</div>
        </div>
      </div>
    </div>
  `;
}

function buildTopbarHtml(user, notifications, unreadCount) {
  const isDark = getTheme() === 'dark';
  const lang = getLang();

  const notifItems = notifications.map((n) => `
    <div style="padding:10px 12px;border-radius:10px;background:${n.unread ? 'var(--surface-2)' : 'transparent'};margin-block-end:4px;border-inline-start:3px solid ${n.unread ? 'var(--primary)' : 'transparent'}">
      <div style="font-size:13px;font-weight:700">${n.titleAr}</div>
      <div style="font-size:11px;color:var(--muted);margin-top:2px">${n.descAr}</div>
      <div style="font-size:10px;color:var(--disabled);margin-top:4px">${n.timeAr}</div>
    </div>
  `).join('');

  return `
    <div class="topbar-start">
      <a href="index.html" class="mobile-brand-only">
        <img src="../assets/img/logo-dark.png" alt="هزازي سبورت" class="brand-logo-dark">
        <img src="../assets/img/logo-light.png" alt="هزازي سبورت" class="brand-logo-light">
      </a>
      <button type="button" class="global-search-trigger" id="btn-cmd-palette" aria-label="بحث شامل">
        ${icon('search', 18)}
        <span>${t('searchPlaceholder')}</span>
        <kbd class="global-search-kbd">Ctrl + K</kbd>
      </button>
    </div>

    <div class="topbar-actions">
      <button type="button" class="topbar-icon-btn" id="btn-shortcuts-help" title="${t('shortcuts')}">
        ${icon('keyboard', 18)}
      </button>

      <button type="button" class="topbar-icon-btn" id="btn-lang-toggle" title="تبديل اللغة (RTL / LTR)">
        ${icon('globe', 17)}
        <span>${lang === 'ar' ? 'EN' : 'عربي'}</span>
      </button>

      <button type="button" class="topbar-icon-btn" id="btn-theme-toggle" title="تبديل الوضع الداكن/الفاتح">
        ${icon(isDark ? 'sun' : 'moon', 18)}
      </button>

      <div class="dropdown" id="notif-dropdown">
        <button type="button" class="topbar-icon-btn ${unreadCount ? 'bell-shake' : ''}" id="btn-notif-bell" aria-label="الإشعارات">
          ${icon('bell', 18)}
          ${unreadCount > 0 ? `<span class="notif-count-badge" id="notif-badge">${unreadCount}</span>` : ''}
        </button>
        <div class="dropdown-menu" style="width:330px;padding:12px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-block-end:10px">
            <strong style="font-size:14px">${t('notifications')}</strong>
            <button type="button" id="btn-mark-all-read" style="font-size:11px;color:var(--primary);font-weight:700">تحديد الكل كمقروء</button>
          </div>
          <div id="notif-list-body" style="max-height:280px;overflow-y:auto">
            ${notifItems}
          </div>
        </div>
      </div>

      <div class="dropdown" id="user-dropdown">
        <button type="button" class="topbar-icon-btn" id="btn-user-menu" style="padding-inline:6px;gap:8px">
          <span class="avatar" style="width:28px;height:28px;font-size:11px">${user.initials || 'أه'}</span>
        </button>
        <div class="dropdown-menu" style="width:240px">
          <div style="padding:10px 12px;border-block-end:1px solid var(--border);margin-block-end:4px">
            <div style="font-weight:700;font-size:13px">${pick(user, 'name')}</div>
            <div style="font-size:11px;color:var(--muted)" class="num">${user.email}</div>
          </div>
          <button type="button" class="dropdown-item" id="btn-toggle-motion">
            ${icon('zap', 16)}
            <span>${t('reducedMotion')}</span>
          </button>
          <button type="button" class="dropdown-item" id="btn-reset-demo">
            ${icon('refresh-cw', 16)}
            <span>${t('resetDemo')}</span>
          </button>
          <a href="login.html" class="dropdown-item danger" id="btn-logout">
            ${icon('log-out', 16)}
            <span>${t('logout')}</span>
          </a>
        </div>
      </div>
    </div>
  `;
}

function buildBreadcrumbHtml(breadcrumbs = []) {
  const trail = [
    `<a href="index.html">هزازي سبورت</a>`,
    ...breadcrumbs.map((b, idx) => {
      const isLast = idx === breadcrumbs.length - 1;
      if (isLast || !b.href) {
        return `<span class="breadcrumb-current">${b.label}</span>`;
      }
      return `<a href="${b.href}">${b.label}</a>`;
    })
  ].join(`<span class="breadcrumb-sep">/</span>`);

  return `
    <nav aria-label="مسار التنقل">
      <div class="breadcrumb-list">${trail}</div>
    </nav>
    <div style="font-size:11px;color:var(--muted);display:flex;align-items:center;gap:6px">
      <span class="live-dot" style="background:var(--success);animation:none"></span>
      <span>الوضع التجريبي النشط (Mock Layer)</span>
    </div>
  `;
}

function buildMobileNavHtml(activeId) {
  const tabs = [
    { id: 'dashboard', label: 'الرئيسية', icon: 'layout-dashboard', href: 'index.html' },
    { id: 'matches', label: 'المباريات', icon: 'calendar', href: 'matches.html' },
    { id: 'match-detail', label: 'تفاصيل', icon: 'trophy', href: 'match-detail.html?id=m-101' },
    { id: 'cmd', label: 'بحث', icon: 'search', href: '#search' },
    { id: 'more', label: 'المزيد', icon: 'more-horizontal', href: '#more' }
  ];

  return tabs.map((tb) => `
    <a href="${tb.href}" class="mobile-nav-btn ${tb.id === activeId ? 'active' : ''}" data-mobile-action="${tb.id}">
      ${icon(tb.icon, 20)}
      <span>${tb.label}</span>
    </a>
  `).join('');
}

function positionActiveIndicator() {
  const indicator = document.getElementById('nav-active-indicator');
  const activeItem = document.querySelector('.sidebar-nav .nav-item.active');
  const nav = document.getElementById('sidebar-nav');
  if (!indicator || !activeItem || !nav) return;

  const top = activeItem.offsetTop + (activeItem.offsetHeight - 28) / 2;
  indicator.style.transform = `translateY(${top}px)`;
}

function bindShellEvents(activeId, notifications) {
  // #9 Sidebar Collapse (260px -> 76px)
  document.getElementById('btn-sidebar-collapse')?.addEventListener('click', () => {
    const collapsed = document.body.classList.toggle('sidebar-collapsed');
    storage.set('sidebar_collapsed', collapsed);
    setTimeout(positionActiveIndicator, 310);
  });

  // الصفحات القادمة في المراحل 3-7 تعرض نافذة توضيحية أنيقة بدلاً من رابط مكسور
  document.querySelectorAll('[data-upcoming-stage]').forEach((link) => {
    link.addEventListener('click', (e) => {
      e.preventDefault();
      const stage = link.dataset.upcomingStage;
      const title = link.dataset.upcomingTitle;
      const desc = link.dataset.upcomingDesc;
      openModal({
        title: `${title} — المرحلة ${stage} من خطة التنفيذ`,
        maxWidth: '480px',
        bodyHtml: `
          <div style="display:flex;flex-direction:column;gap:12px">
            <span class="badge badge-teal" style="align-self:flex-start">مدرجة ضمن المرحلة ${stage}</span>
            <p style="color:var(--muted);line-height:1.75">${desc}</p>
            <div style="padding:12px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border);font-size:12px;color:var(--muted)">
              تم في هذه الدفعة بناء <strong>المرحلة 1 و 2 بالكامل</strong> (نظام التصميم، القالب، الدخول، الرئيسية، إدارة المباريات، وتفاصيل المباراة). أخبرني فور مراجعتها لنبدأ المرحلة التالية مباشرة.
            </div>
          </div>
        `,
        footerHtml: `<button type="button" class="btn btn-primary" data-close-modal>حسناً، فهمت</button>`
      });
    });
  });

  // تبديل الوضع الداكن/الفاتح مع الدائرة المتوسعة (#27)
  const themeBtn = document.getElementById('btn-theme-toggle');
  themeBtn?.addEventListener('click', (e) => {
    const next = toggleTheme(e);
    themeBtn.innerHTML = icon(next === 'dark' ? 'sun' : 'moon', 18);
    showToast(
      next === 'dark' ? 'تم تفعيل الوضع الداكن' : 'تم تفعيل الوضع الفاتح',
      'تُحفظ تفضيلات المظهر تلقائياً على جهازك',
      'info',
      2600
    );
  });

  // تبديل اللغة RTL / LTR
  document.getElementById('btn-lang-toggle')?.addEventListener('click', () => {
    toggleLang();
    window.location.reload();
  });

  // القوائم المنسدلة (الإشعارات + حساب المستخدم)
  const setupDropdown = (wrapId, triggerId) => {
    const wrap = document.getElementById(wrapId);
    const btn = document.getElementById(triggerId);
    if (!wrap || !btn) return;
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      document.querySelectorAll('.dropdown.open').forEach((d) => {
        if (d !== wrap) d.classList.remove('open');
      });
      wrap.classList.toggle('open');
    });
  };
  setupDropdown('notif-dropdown', 'btn-notif-bell');
  setupDropdown('user-dropdown', 'btn-user-menu');

  document.addEventListener('click', (e) => {
    if (!e.target.closest('.dropdown')) {
      document.querySelectorAll('.dropdown.open').forEach((d) => d.classList.remove('open'));
    }
    if (document.body.classList.contains('mobile-drawer-open') && !e.target.closest('.sidebar') && !e.target.closest('[data-mobile-action="more"]')) {
      document.body.classList.remove('mobile-drawer-open');
    }
  });

  // تحديد الإشعارات كمقروءة
  document.getElementById('btn-mark-all-read')?.addEventListener('click', () => {
    const updated = notifications.map((n) => ({ ...n, unread: false }));
    storage.set('notifications_list', updated);
    document.getElementById('notif-badge')?.remove();
    const listBody = document.getElementById('notif-list-body');
    if (listBody) {
      listBody.querySelectorAll('div[style*="border-inline-start"]').forEach((item) => {
        item.style.background = 'transparent';
        item.style.borderInlineStartColor = 'transparent';
      });
    }
    showToast('تم تحديث الإشعارات', 'تم تحديد جميع الإشعارات كمقروءة', 'success', 2500);
  });

  // تقليل الحركة
  document.getElementById('btn-toggle-motion')?.addEventListener('click', () => {
    const enabled = toggleReducedMotion();
    showToast(
      enabled ? 'تم تفعيل وضع تقليل الحركة' : 'تم استعادة الحركات الكاملة',
      enabled ? 'تم إيقاف الحركات الكبيرة احتراماً لتفضيلك' : 'نظام الحركة التفاعلي نشط الآن',
      'info'
    );
  });

  // إعادة ضبط البيانات التجريبية
  document.getElementById('btn-reset-demo')?.addEventListener('click', async () => {
    await api.resetMockData();
    storage.remove('notifications_list');
    storage.remove('dashboard_widget_order');
    showToast('تمت استعادة البيانات الأصلية', 'سيتم تحديث الصفحة الآن...', 'success', 1800);
    setTimeout(() => window.location.reload(), 700);
  });

  // البحث الشامل Ctrl+K
  document.getElementById('btn-cmd-palette')?.addEventListener('click', openCommandPalette);
  document.getElementById('btn-shortcuts-help')?.addEventListener('click', openShortcutsCatalog);

  // أزرار الشريط السفلي للموبايل
  document.querySelectorAll('[data-mobile-action]').forEach((btn) => {
    const act = btn.dataset.mobileAction;
    if (act === 'cmd') {
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        openCommandPalette();
      });
    } else if (act === 'more') {
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        document.body.classList.toggle('mobile-drawer-open');
      });
    }
  });

  // اختصارات لوحة المفاتيح الشاملة (Ctrl+K و ?)
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      openCommandPalette();
    } else if (e.key === '?' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) {
      e.preventDefault();
      openShortcutsCatalog();
    }
  });
}

/** شريط الأوامر والبحث الفوري (Ctrl + K) */
async function openCommandPalette() {
  const [matches, teams] = await Promise.all([api.getMatches(), api.getTeams()]);

  const backdrop = document.createElement('div');
  backdrop.className = 'overlay-backdrop';
  backdrop.style.alignItems = 'flex-start';
  backdrop.style.paddingTop = '10vh';

  backdrop.innerHTML = `
    <div class="cmd-palette" role="dialog" aria-label="البحث الشامل">
      <div class="cmd-input-row">
        ${icon('search', 20)}
        <input type="text" id="cmd-search-input" placeholder="ابحث عن مباراة، فريق، أو انتقل لصفحة..." autocomplete="off">
        <button type="button" class="btn btn-ghost btn-sm" data-close-cmd>ESC</button>
      </div>
      <div class="cmd-results" id="cmd-results"></div>
    </div>
  `;

  const close = () => backdrop.remove();
  backdrop.addEventListener('click', (e) => {
    if (e.target === backdrop || e.target.closest('[data-close-cmd]')) close();
  });

  document.body.appendChild(backdrop);
  const input = backdrop.querySelector('#cmd-search-input');
  const resultsEl = backdrop.querySelector('#cmd-results');
  input.focus();

  const quickCommands = [
    { label: 'الانتقال إلى: الرئيسية (Dashboard)', sub: 'صفحة', href: 'index.html' },
    { label: 'الانتقال إلى: إدارة المباريات', sub: 'صفحة', href: 'matches.html' },
    { label: 'الانتقال إلى: تفاصيل قمة الهلال والنصر', sub: 'مباراة مباشرة', href: 'match-detail.html?id=m-101' },
    { label: 'الانتقال إلى: صفحة تسجيل الدخول', sub: 'معاينة', href: 'login.html' }
  ];

  function renderList(q = '') {
    const term = q.trim().toLowerCase();
    const matchedMatches = matches
      .filter((m) => !term || m.homeTeamAr.includes(term) || m.awayTeamAr.includes(term) || m.homeTeamEn.toLowerCase().includes(term) || m.awayTeamEn.toLowerCase().includes(term))
      .slice(0, 5)
      .map((m) => ({
        label: `${m.homeTeamAr} × ${m.awayTeamAr}`,
        sub: `${m.leagueNameAr} · ${m.date}`,
        href: `match-detail.html?id=${m.id}`
      }));

    const matchedTeams = term
      ? teams
          .filter((tm) => tm.nameAr.includes(term) || tm.nameEn.toLowerCase().includes(term))
          .slice(0, 3)
          .map((tm) => ({
            label: `فريق: ${tm.nameAr} (${tm.nameEn})`,
            sub: tm.stadiumAr,
            href: `matches.html?team=${tm.id}`
          }))
      : [];

    const items = [...quickCommands.filter((c) => !term || c.label.toLowerCase().includes(term)), ...matchedMatches, ...matchedTeams];

    if (!items.length) {
      resultsEl.innerHTML = `<div style="padding:24px;text-align:center;color:var(--muted)">لا توجد نتائج مطابقة لـ «${q}»</div>`;
      return;
    }

    resultsEl.innerHTML = items.map((it) => `
      <a href="${it.href}" class="cmd-item">
        <span style="font-weight:700;font-size:13px">${it.label}</span>
        <span class="badge badge-finished">${it.sub}</span>
      </a>
    `).join('');
  }

  renderList('');
  input.addEventListener('input', (e) => renderList(e.target.value));
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') close();
    if (e.key === 'Enter') {
      const first = resultsEl.querySelector('.cmd-item');
      if (first) window.location.href = first.getAttribute('href');
    }
  });
}

/** كتالوج اختصارات لوحة المفاتيح (القسم 8.2 رقم 11 — يظهر بضغط ?) */
function openShortcutsCatalog() {
  const rows = [
    ['Ctrl + K', 'فتح شريط البحث والأوامر السريع من أي مكان'],
    ['?', 'إظهار كتالوج اختصارات لوحة المفاتيح'],
    ['N', 'إضافة مباراة جديدة يدوياً (داخل صفحة المباريات)'],
    ['ESC', 'إغلاق أي نافذة منبثقة أو لوحة جانبية مفتوحة']
  ].map(([k, desc]) => `
    <div style="display:flex;align-items:center;justify-content:space-between;padding:10px 0;border-block-end:1px solid var(--border-subtle)">
      <span style="font-size:13px">${desc}</span>
      <kbd class="global-search-kbd" style="margin:0">${k}</kbd>
    </div>
  `).join('');

  openModal({
    title: 'اختصارات لوحة المفاتيح',
    maxWidth: '460px',
    bodyHtml: `<div>${rows}</div>`,
    footerHtml: `<button type="button" class="btn btn-secondary" data-close-modal>إغلاق</button>`
  });
}
