/**
 * هزازي سبورت — القالب العام لموقع الزوار (Navbar + Breaking Ticker + Favorites + Cookie Banner + Footer)
 */

import { icon } from './icons.js';
import { initTheme, getTheme, toggleTheme } from './theme.js';
import { initLang, getLang, toggleLang } from './i18n.js';
import { showToast, initGlobalMicroInteractions } from './toast.js';
import { storage } from '../services/storage.js';
import { api } from '../services/api.js';

export function getFavorites() {
  return storage.get('visitor_favorites', { teams: ['hilal', 'ahly-eg'], matches: ['m-101'] });
}

export function toggleFavTeam(teamId, teamName = '') {
  const fav = getFavorites();
  const exists = fav.teams.includes(teamId);
  fav.teams = exists ? fav.teams.filter((id) => id !== teamId) : [...fav.teams, teamId];
  storage.set('visitor_favorites', fav);
  showToast(exists ? `تم إلغاء متابعة ${teamName}` : `تمت متابعة ${teamName} بنجاح ★`, 'ستجدها في صفحة المفضلة', exists ? 'info' : 'success', 2400);
  updateFavBadge();
  return !exists;
}

export function toggleFavMatch(matchId) {
  const fav = getFavorites();
  const exists = fav.matches.includes(matchId);
  fav.matches = exists ? fav.matches.filter((id) => id !== matchId) : [...fav.matches, matchId];
  storage.set('visitor_favorites', fav);
  showToast(exists ? 'تمت إزالة المباراة من المفضلة' : 'تم حفظ المباراة في المفضلة ★', '', 'info', 2000);
  updateFavBadge();
  return !exists;
}

function updateFavBadge() {
  const fav = getFavorites();
  const el = document.getElementById('site-fav-count');
  if (el) el.textContent = fav.teams.length + fav.matches.length;
}

export async function mountSiteShell(activeNav = 'home') {
  initTheme();
  initLang();
  initGlobalMicroInteractions();

  const [news, ads] = await Promise.all([api.getNews(), api.getAds()]);
  const fav = getFavorites();
  const favTotal = fav.teams.length + fav.matches.length;
  const isDark = getTheme() === 'dark';

  const headerEl = document.getElementById('site-header');
  if (headerEl) {
    const navLinks = [
      ['home', 'الرئيسية', 'index.html'],
      ['matches', 'المباريات', 'matches.html'],
      ['league', 'الدوريات', 'league.html?id=saudi-pro'],
      ['news', 'الأخبار', 'news.html'],
      ['search', 'البحث', 'search.html'],
      ['favorites', `المفضلة (<span id="site-fav-count" class="num">${favTotal}</span>)`, 'favorites.html']
    ];

    headerEl.innerHTML = `
      <header class="site-navbar">
        <div class="site-nav-inner">
          <a href="index.html" style="display:inline-flex;align-items:center;gap:10px">
            <img src="../assets/img/logo-dark.png" alt="هزازي سبورت" class="brand-logo-dark" style="height:34px">
            <img src="../assets/img/logo-light.png" alt="هزازي سبورت" class="brand-logo-light" style="height:34px">
          </a>

          <nav class="site-nav-links" aria-label="التنقل الرئيسي">
            ${navLinks.map(([id, label, href]) => `<a href="${href}" class="site-nav-link ${id === activeNav ? 'active' : ''}">${label}</a>`).join('')}
          </nav>

          <div style="display:flex;align-items:center;gap:8px">
            <a href="search.html" class="topbar-icon-btn" title="البحث">${icon('search', 17)}</a>
            <button type="button" class="topbar-icon-btn" id="site-lang-btn">${getLang() === 'ar' ? 'EN' : 'عربي'}</button>
            <button type="button" class="topbar-icon-btn" id="site-theme-btn" aria-label="تبديل المظهر">${icon(isDark ? 'sun' : 'moon', 17)}</button>
            <a href="../admin/index.html" class="btn btn-primary btn-sm">لوحة التحكم</a>
          </div>
        </div>
      </header>
      <div class="breaking-ticker">
        <span class="ticker-label"><span class="live-dot" style="background:#fff"></span> عاجل</span>
        <div class="ticker-track">
          ${news.slice(0, 6).map((n) => `<a href="article.html?id=${n.id}" style="font-size:12px;font-weight:700">⚡ ${n.titleAr}</a>`).join('')}
          ${news.slice(0, 6).map((n) => `<a href="article.html?id=${n.id}" style="font-size:12px;font-weight:700">⚡ ${n.titleAr}</a>`).join('')}
        </div>
      </div>
    `;

    document.getElementById('site-theme-btn')?.addEventListener('click', (e) => {
      const next = toggleTheme(e);
      e.currentTarget.innerHTML = icon(next === 'dark' ? 'sun' : 'moon', 17);
    });
    document.getElementById('site-lang-btn')?.addEventListener('click', () => {
      toggleLang();
      window.location.reload();
    });
  }

  const footerEl = document.getElementById('site-footer');
  if (footerEl) {
    footerEl.innerHTML = `
      <footer class="site-footer">
        <div class="site-footer-inner">
          <div style="display:flex;align-items:center;gap:12px">
            <img src="../assets/img/logo-dark.png" alt="هزازي سبورت" class="brand-logo-dark" style="height:30px">
            <img src="../assets/img/logo-light.png" alt="هزازي سبورت" class="brand-logo-light" style="height:30px">
            <span style="font-size:12px;color:var(--muted)">© 2026 هزازي سبورت — جميع الحقوق محفوظة</span>
          </div>
          <div style="display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--muted);font-weight:600">
            <a href="pages.html?tab=about">من نحن</a>
            <a href="pages.html?tab=contact">اتصل بنا</a>
            <a href="pages.html?tab=privacy">الخصوصية</a>
            <a href="pages.html?tab=terms">الشروط</a>
            <a href="404.html">معاينة 404</a>
            <a href="maintenance.html">معاينة الصيانة</a>
          </div>
        </div>
      </footer>
    `;
  }

  // إظهار لافتة الكوكيز إذا كانت مفعّلة في الإعلانات ولم يوافق الزائر بعد
  if (ads?.cookieConsentEnabled && !storage.get('cookie_accepted', false)) {
    const cb = document.createElement('div');
    cb.className = 'cookie-banner';
    cb.innerHTML = `
      <span style="font-size:12px">🍪 يستخدم موقع <strong>هزازي سبورت</strong> ملفات تعريف الارتباط لتحسين تجربة النتائج المباشرة وتخصيص الإعلانات.</span>
      <button type="button" class="btn btn-primary btn-sm" id="btn-accept-cookies">موافق</button>
    `;
    document.body.appendChild(cb);
    cb.querySelector('#btn-accept-cookies').addEventListener('click', () => {
      storage.set('cookie_accepted', true);
      cb.remove();
    });
  }

  return { adsEnabled: ads?.globalEnabled !== false };
}

export function renderAdSlot(label = 'مساحة إعلانية (Leaderboard 728×90)', enabled = true) {
  if (!enabled) return '';
  return `
    <div class="ad-slot-banner" role="complementary" aria-label="إعلان">
      <div style="display:flex;align-items:center;gap:10px">
        <span class="badge badge-gold">إعلان مموّل</span>
        <strong style="font-size:13px">${label}</strong>
      </div>
      <span style="font-size:11px;color:var(--muted)">تُدار مركزياً من لوحة الإعلانات (Ads Manager)</span>
    </div>
  `;
}
