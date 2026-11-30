/**
 * هزازي سبورت — طبقة البيانات المنفصلة (services/api.js)
 * كما نصّت القاعدة 9.2: كل الصفحات تقرأ من دوال هذه الطبقة وليس من JSON مباشرة،
 * ليصبح التبديل من البيانات التجريبية إلى الـ API الحقيقي بتغيير متغير واحد (USE_MOCK).
 */

import { storage } from './storage.js';

const API_CONFIG = {
  USE_MOCK: true,
  BASE_URL: '/api/v1',
  MOCK_BASE: new URL('../../../mock/', import.meta.url).href
};

async function fetchMockJson(filename) {
  const res = await fetch(`${API_CONFIG.MOCK_BASE}${filename}`);
  if (!res.ok) {
    throw new Error(`تعذّر تحميل الملف التجريبي: ${filename}`);
  }
  return res.json();
}

/** محاكاة تأخير لطيف عند العمليات التفاعلية */
const delay = (ms = 260) => new Promise((resolve) => setTimeout(resolve, ms));

export const api = {
  /** جلب قائمة الدوريات */
  async getLeagues() {
    if (!API_CONFIG.USE_MOCK) {
      const r = await fetch(`${API_CONFIG.BASE_URL}/leagues`);
      return r.json();
    }
    const cached = storage.get('mock_leagues');
    if (cached) return cached;
    const data = await fetchMockJson('leagues.json');
    storage.set('mock_leagues', data);
    return data;
  },

  /** جلب قائمة الفرق */
  async getTeams() {
    if (!API_CONFIG.USE_MOCK) {
      const r = await fetch(`${API_CONFIG.BASE_URL}/teams`);
      return r.json();
    }
    const cached = storage.get('mock_teams_v2');
    if (cached) return cached;
    const data = await fetchMockJson('teams.json');
    storage.set('mock_teams_v2', data);
    return data;
  },

  /** جلب كل المباريات (مع التعديلات المحفوظة محلياً) */
  async getMatches() {
    if (!API_CONFIG.USE_MOCK) {
      const r = await fetch(`${API_CONFIG.BASE_URL}/matches`);
      return r.json();
    }
    const cached = storage.get('mock_matches_v1');
    if (cached && Array.isArray(cached) && cached.length > 0) {
      return cached;
    }
    const data = await fetchMockJson('matches.json');
    storage.set('mock_matches_v1', data);
    return data;
  },

  /** جلب مباراة مفردة بالمعرّف */
  async getMatchById(matchId) {
    const matches = await this.getMatches();
    return matches.find((m) => m.id === matchId) || matches[0] || null;
  },

  /** إضافة مباراة جديدة يدوياً */
  async createMatch(payload) {
    await delay(300);
    const matches = await this.getMatches();
    const teams = await this.getTeams();
    const leagues = await this.getLeagues();

    const home = teams.find((t) => t.id === payload.homeTeamId) || teams[0];
    const away = teams.find((t) => t.id === payload.awayTeamId) || teams[1];
    const league = leagues.find((l) => l.id === payload.leagueId) || leagues[0];

    const baseTemplate = matches[0]?.detail || {};
    const newMatch = {
      id: `m-${Date.now().toString().slice(-5)}`,
      leagueId: league.id,
      leagueNameAr: league.nameAr,
      leagueNameEn: league.nameEn,
      leagueFlag: league.flag,
      homeTeamId: home.id,
      homeTeamAr: home.nameAr,
      homeTeamEn: home.nameEn,
      homeShort: home.short,
      homeColor: home.color,
      awayTeamId: away.id,
      awayTeamAr: away.nameAr,
      awayTeamEn: away.nameEn,
      awayShort: away.short,
      awayColor: away.color,
      date: payload.date,
      time: payload.time,
      status: payload.status || 'upcoming',
      minute: payload.status === 'live' ? Number(payload.minute || 1) : (payload.status === 'finished' ? 90 : null),
      homeScore: payload.homeScore !== '' && payload.homeScore !== null ? Number(payload.homeScore) : null,
      awayScore: payload.awayScore !== '' && payload.awayScore !== null ? Number(payload.awayScore) : null,
      stadiumAr: payload.stadiumAr || home.stadiumAr,
      stadiumEn: home.stadiumEn,
      source: 'manual',
      manualOverride: true,
      allowApiOverwrite: Boolean(payload.allowApiOverwrite),
      featured: Boolean(payload.featured),
      hidden: false,
      updatedAt: 'الآن (يدوي)',
      detail: structuredClone(baseTemplate)
    };

    const updated = [newMatch, ...matches];
    storage.set('mock_matches_v1', updated);
    return newMatch;
  },

  /** تعديل مباراة حالية مع تسجيل السجل في auditHistory */
  async updateMatch(matchId, patch, auditEntry = null) {
    await delay(220);
    const matches = await this.getMatches();
    const idx = matches.findIndex((m) => m.id === matchId);
    if (idx === -1) throw new Error('المباراة غير موجودة');

    const current = matches[idx];
    const nextDetail = patch.detail
      ? { ...current.detail, ...patch.detail }
      : { ...current.detail };

    if (auditEntry) {
      nextDetail.auditHistory = [auditEntry, ...(nextDetail.auditHistory || [])];
    }

    const updatedMatch = {
      ...current,
      ...patch,
      detail: nextDetail,
      updatedAt: 'الآن'
    };

    matches[idx] = updatedMatch;
    storage.set('mock_matches_v1', matches);
    return updatedMatch;
  },

  /** حذف مباراة أو مجموعة مباريات */
  async deleteMatches(ids) {
    await delay(220);
    const idSet = new Set(Array.isArray(ids) ? ids : [ids]);
    const matches = await this.getMatches();
    const remaining = matches.filter((m) => !idSet.has(m.id));
    storage.set('mock_matches_v1', remaining);
    return remaining;
  },

  /** إعادة جلب من الـ API (يحترم سياسة التعارض: لا يستبدل المعدّل يدوياً إلا إذا سُمح له) */
  async syncFromApi(targetIds = null) {
    await delay(850);
    const matches = await this.getMatches();
    let syncedCount = 0;
    let protectedCount = 0;

    const updated = matches.map((m) => {
      if (targetIds && !targetIds.includes(m.id)) return m;
      if (m.manualOverride && !m.allowApiOverwrite) {
        protectedCount += 1;
        return m;
      }
      syncedCount += 1;
      const nextMin = m.status === 'live' ? Math.min(90, (m.minute || 45) + 1) : m.minute;
      return {
        ...m,
        minute: nextMin,
        updatedAt: 'الآن (API)'
      };
    });

    storage.set('mock_matches_v1', updated);

    const dash = await this.getDashboardOverview();
    dash.apiStatus.usedQuota = Math.min(dash.apiStatus.dailyLimit, dash.apiStatus.usedQuota + Math.max(1, syncedCount));
    dash.apiStatus.lastSyncAr = 'الآن (محدَّث للتو)';
    dash.apiStatus.lastSyncEn = 'Just now';
    storage.set('mock_dashboard_v1', dash);

    return { syncedCount, protectedCount, matches: updated, apiStatus: dash.apiStatus };
  },

  /** جلب قائمة الأخبار */
  async getNews() {
    if (!API_CONFIG.USE_MOCK) {
      const r = await fetch(`${API_CONFIG.BASE_URL}/news`);
      return r.json();
    }
    const cached = storage.get('mock_news_v2');
    if (cached) return cached;
    const data = await fetchMockJson('news.json');
    storage.set('mock_news_v2', data);
    return data;
  },

  async saveNews(list) {
    storage.set('mock_news_v2', list);
    return list;
  },

  async saveTeams(list) {
    storage.set('mock_teams_v2', list);
    return list;
  },

  async saveLeagues(list) {
    storage.set('mock_leagues', list);
    return list;
  },

  /** جلب قائمة اللاعبين (60 لاعباً) */
  async getPlayers() {
    const cached = storage.get('mock_players_v2');
    if (cached) return cached;
    const data = await fetchMockJson('players.json');
    storage.set('mock_players_v2', data);
    return data;
  },

  async savePlayers(list) {
    storage.set('mock_players_v2', list);
    return list;
  },

  /** جلب جدول الترتيب للدوريات */
  async getStandings() {
    const cached = storage.get('mock_standings_v1');
    if (cached) return cached;
    const data = await fetchMockJson('standings.json');
    storage.set('mock_standings_v1', data);
    return data;
  },

  async saveStandings(data) {
    storage.set('mock_standings_v1', data);
    return data;
  },

  /** جلب بيانات الإعلانات */
  async getAds() {
    const cached = storage.get('mock_ads_v1');
    if (cached) return cached;
    const data = await fetchMockJson('ads.json');
    storage.set('mock_ads_v1', data);
    return data;
  },

  async saveAds(data) {
    storage.set('mock_ads_v1', data);
    return data;
  },

  /** جلب المستخدمين ومصفوفة الصلاحيات */
  async getUsersData() {
    const cached = storage.get('mock_users_v1');
    if (cached) return cached;
    const data = await fetchMockJson('users.json');
    storage.set('mock_users_v1', data);
    return data;
  },

  async saveUsersData(data) {
    storage.set('mock_users_v1', data);
    return data;
  },

  /** جلب سجل العمليات (100 سطر — للقراءة فقط من الواجهة) */
  async getAuditLogs() {
    const cached = storage.get('mock_logs_v1');
    if (cached) return cached;
    const data = await fetchMockJson('logs.json');
    storage.set('mock_logs_v1', data);
    return data;
  },

  async appendAuditLog(entry) {
    const logs = await this.getAuditLogs();
    const updated = [{ id: `log-${Date.now()}`, time: new Date().toISOString().slice(0, 16).replace('T', ' '), ip: '185.120.44.12', device: 'Chrome / Windows', sensitive: false, ...entry }, ...logs];
    storage.set('mock_logs_v1', updated);
    return updated;
  },

  /** جلب بيانات النظام (مركز API، الوسائط، السيو) */
  async getSystemData() {
    const cached = storage.get('mock_system_v2');
    if (cached) return cached;
    const data = await fetchMockJson('system.json');
    storage.set('mock_system_v2', data);
    return data;
  },

  async saveSystemData(data) {
    storage.set('mock_system_v2', data);
    return data;
  },

  /** جلب بيانات لوحة التحكم الرئيسية والتحليلات */
  async getDashboardOverview() {
    if (!API_CONFIG.USE_MOCK) {
      const r = await fetch(`${API_CONFIG.BASE_URL}/dashboard`);
      return r.json();
    }
    const cached = storage.get('mock_dashboard_v1');
    if (cached) return cached;
    const data = await fetchMockJson('analytics.json');
    storage.set('mock_dashboard_v1', data);
    return data;
  },

  /** إعادة ضبط البيانات التجريبية للحالة الأصلية */
  async resetMockData() {
    ['mock_matches_v1', 'mock_dashboard_v1', 'mock_leagues', 'mock_teams', 'mock_news_v1', 'mock_players_v1', 'mock_standings_v1', 'mock_ads_v1', 'mock_users_v1', 'mock_logs_v1', 'mock_system_v1'].forEach((k) => storage.remove(k));
    return true;
  }
};
