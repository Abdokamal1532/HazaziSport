/**
 * هزازي سبورت — دعم اللغة العربية (RTL) والإنجليزية (LTR)
 */

import { storage } from '../services/storage.js';

const LANG_KEY = 'lang';

const DICT = {
  ar: {
    brandBadge: 'لوحة التحكم',
    searchPlaceholder: 'ابحث عن مباراة، فريق، خبر أو أمر...',
    navMain: 'الرئيسية',
    navSports: 'المحتوى الرياضي',
    navEditorial: 'التحرير والإعلانات',
    navSystem: 'الإدارة والنظام',
    dashboard: 'الرئيسية',
    publicSite: 'عرض الموقع العام ↗',
    matches: 'إدارة المباريات',
    matchDetail: 'تفاصيل المباراة',
    teams: 'الفرق',
    leagues: 'الدوريات والترتيب',
    players: 'اللاعبون',
    apiCenter: 'مركز الجلب API',
    news: 'الأخبار',
    newsEditor: 'محرر الخبر',
    ads: 'الإعلانات',
    media: 'مكتبة الوسائط',
    users: 'المستخدمون والصلاحيات',
    logs: 'سجل العمليات',
    analytics: 'التحليلات',
    seo: 'السيو ومحركات البحث',
    integrations: 'التكاملات',
    notifications: 'الإشعارات',
    settings: 'الإعدادات العامة',
    more: 'المزيد',
    logout: 'تسجيل الخروج',
    resetDemo: 'إعادة ضبط البيانات التجريبية',
    reducedMotion: 'تقليل الحركة',
    shortcuts: 'اختصارات لوحة المفاتيح (?)',
    status_live: 'مباشر',
    status_upcoming: 'قادمة',
    status_finished: 'انتهت',
    status_postponed: 'مؤجلة',
    status_cancelled: 'ملغاة',
    source_api: 'API تلقائي',
    source_manual: 'يدوي'
  },
  en: {
    brandBadge: 'Admin Panel',
    searchPlaceholder: 'Search matches, teams, news, or commands...',
    navMain: 'Overview',
    navSports: 'Sports Data',
    navEditorial: 'Editorial & Ads',
    navSystem: 'System & Security',
    dashboard: 'Dashboard',
    publicSite: 'View Public Site ↗',
    matches: 'Matches Manager',
    matchDetail: 'Match Detail',
    teams: 'Teams',
    leagues: 'Leagues & Standings',
    players: 'Players',
    apiCenter: 'API Fetch Center',
    news: 'News Manager',
    newsEditor: 'News Editor',
    ads: 'Ads Manager',
    media: 'Media Library',
    users: 'Users & Roles',
    logs: 'Audit Logs',
    analytics: 'Analytics',
    seo: 'SEO & Search Console',
    integrations: 'Integrations',
    notifications: 'Notifications',
    settings: 'Settings',
    more: 'More',
    logout: 'Sign Out',
    resetDemo: 'Reset Mock Data',
    reducedMotion: 'Reduce Motion',
    shortcuts: 'Keyboard Shortcuts (?)',
    status_live: 'LIVE',
    status_upcoming: 'Upcoming',
    status_finished: 'Finished',
    status_postponed: 'Postponed',
    status_cancelled: 'Cancelled',
    source_api: 'Auto API',
    source_manual: 'Manual'
  }
};

export function getLang() {
  return storage.get(LANG_KEY, 'ar');
}

export function applyLang(lang) {
  const normalized = lang === 'en' ? 'en' : 'ar';
  document.documentElement.lang = normalized;
  document.documentElement.dir = normalized === 'ar' ? 'rtl' : 'ltr';
  storage.set(LANG_KEY, normalized);
  window.dispatchEvent(new CustomEvent('hazazi:lang-change', { detail: { lang: normalized } }));
}

export function initLang() {
  applyLang(getLang());
}

export function toggleLang() {
  const next = getLang() === 'ar' ? 'en' : 'ar';
  applyLang(next);
  return next;
}

export function t(key) {
  const lang = getLang();
  return DICT[lang]?.[key] ?? DICT.ar[key] ?? key;
}

/** اختيار الحقل حسب اللغة الحالية مثل pick(item, 'name') -> nameAr أو nameEn */
export function pick(obj, baseKey) {
  if (!obj) return '';
  const lang = getLang();
  const suffix = lang === 'en' ? 'En' : 'Ar';
  return obj[`${baseKey}${suffix}`] ?? obj[`${baseKey}Ar`] ?? obj[baseKey] ?? '';
}
