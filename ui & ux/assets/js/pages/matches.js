/**
 * هزازي سبورت — منطق صفحة إدارة المباريات (Matches Manager)
 * يدعم: عرض الجدول / الكروت / التقويم، فلاتر التاريخ والنطاق المخصص والدوري والفريق والحالة والمصدر،
 * التحديد المتعدد والإجراءات الجماعية، إخفاء الأعمدة، تصدير CSV، إضافة وتعديل يدوياً بـ Drawer،
 * وحماية السجلات المعدّلة يدوياً من الاستبدال عند الجلب التلقائي.
 */

import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { t, pick } from '../core/i18n.js';
import { showToast, launchConfetti } from '../core/toast.js';
import { confirmDialog, openDrawer } from '../core/modal.js';
import { exportToCsv, renderPagination } from '../components/table.js';
import { api } from '../services/api.js';

let matches = [];
let leagues = [];
let teams = [];

const state = {
  view: 'table', // 'table' | 'cards' | 'calendar'
  dateFilter: 'all', // 'all' | 'today' | 'yesterday' | 'tomorrow' | 'custom'
  dateFrom: '',
  dateTo: '',
  leagueId: 'all',
  teamId: 'all',
  status: 'all',
  source: 'all',
  search: '',
  sortBy: 'date',
  sortDir: 'asc',
  page: 1,
  pageSize: 10,
  selectedIds: new Set(),
  highlightedId: null,
  visibleCols: {
    league: true,
    match: true,
    datetime: true,
    status: true,
    source: true,
    updated: true
  }
};

async function initMatchesPage() {
  await mountAdminShell({
    activeId: 'matches',
    breadcrumbs: [{ label: 'إدارة المباريات' }]
  });

  [matches, leagues, teams] = await Promise.all([
    api.getMatches(),
    api.getLeagues(),
    api.getTeams()
  ]);

  // دعم تمرير فلتر فريق من رابط البحث الشامل ?team=...
  const urlParams = new URLSearchParams(window.location.search);
  if (urlParams.get('team')) {
    state.teamId = urlParams.get('team');
  }

  populateFilterSelects();
  bindToolbarEvents();
  renderAll();

  // اختصار لوحة المفاتيح N لإضافة مباراة يدوياً
  document.addEventListener('keydown', (e) => {
    if (e.key.toLowerCase() === 'n' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) {
      e.preventDefault();
      openMatchDrawer(null);
    }
  });
}

function getReferenceDates() {
  const now = new Date();
  const fmt = (d) => d.toISOString().slice(0, 10);
  // مطابقة التاريخ مع تواريخ الـ Mock المولدة
  const liveSample = matches.find((m) => m.status === 'live');
  const todayStr = liveSample ? liveSample.date : fmt(now);
  const baseDate = new Date(`${todayStr}T12:00:00`);
  const yest = new Date(baseDate);
  yest.setDate(baseDate.getDate() - 1);
  const tom = new Date(baseDate);
  tom.setDate(baseDate.getDate() + 1);
  return {
    today: todayStr,
    yesterday: fmt(yest),
    tomorrow: fmt(tom)
  };
}

function populateFilterSelects() {
  const leagueSel = document.getElementById('flt-league');
  const teamSel = document.getElementById('flt-team');

  if (leagueSel) {
    leagueSel.innerHTML =
      `<option value="all">كل الدوريات (${leagues.length})</option>` +
      leagues.map((l) => `<option value="${l.id}">${l.flag} ${pick(l, 'name')}</option>`).join('');
  }
  if (teamSel) {
    teamSel.innerHTML =
      `<option value="all">كل الفرق (${teams.length})</option>` +
      teams.map((tm) => `<option value="${tm.id}" ${state.teamId === tm.id ? 'selected' : ''}>${pick(tm, 'name')}</option>`).join('');
  }
}

function getFilteredMatches() {
  const refs = getReferenceDates();
  const q = state.search.trim().toLowerCase();

  return matches
    .filter((m) => {
      if (state.dateFilter === 'today' && m.date !== refs.today) return false;
      if (state.dateFilter === 'yesterday' && m.date !== refs.yesterday) return false;
      if (state.dateFilter === 'tomorrow' && m.date !== refs.tomorrow) return false;
      if (state.dateFilter === 'custom') {
        if (state.dateFrom && m.date < state.dateFrom) return false;
        if (state.dateTo && m.date > state.dateTo) return false;
      }
      if (state.leagueId !== 'all' && m.leagueId !== state.leagueId) return false;
      if (state.teamId !== 'all' && m.homeTeamId !== state.teamId && m.awayTeamId !== state.teamId) return false;
      if (state.status !== 'all' && m.status !== state.status) return false;
      if (state.source !== 'all' && m.source !== state.source) return false;
      if (q) {
        const hay = `${m.homeTeamAr} ${m.awayTeamAr} ${m.homeTeamEn} ${m.awayTeamEn} ${m.leagueNameAr} ${m.stadiumAr}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    })
    .sort((a, b) => {
      // المباريات المباشرة أولاً عند الترتيب الافتراضي
      if (state.sortBy === 'date') {
        const keyA = `${a.date} ${a.time}`;
        const keyB = `${b.date} ${b.time}`;
        return state.sortDir === 'asc' ? keyA.localeCompare(keyB) : keyB.localeCompare(keyA);
      }
      if (state.sortBy === 'status') {
        return state.sortDir === 'asc' ? a.status.localeCompare(b.status) : b.status.localeCompare(a.status);
      }
      return 0;
    });
}

function renderStatusBadge(m) {
  if (m.status === 'live') {
    return `<span class="badge badge-live"><span class="live-dot"></span> مباشر ${m.minute || 45}'</span>`;
  }
  const map = {
    upcoming: ['badge-upcoming', 'قادمة'],
    finished: ['badge-finished', 'انتهت'],
    postponed: ['badge-postponed', 'مؤجلة'],
    cancelled: ['badge-cancelled', 'ملغاة']
  };
  const [cls, lbl] = map[m.status] || ['badge-finished', m.status];
  return `<span class="badge ${cls}">${lbl}</span>`;
}

function renderSourceCell(m) {
  if (m.manualOverride || m.source === 'manual') {
    const locked = !m.allowApiOverwrite;
    return `
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
        <span class="manual-lock-pill" title="${locked ? 'محمية: لن تُستبدل عند الجلب التلقائي' : 'مسموح للـ API باستبدالها'}">
          ${icon('edit-3', 12)}
          <span>يدوي</span>
          <button type="button" data-toggle-lock="${m.id}" style="color:inherit;display:inline-flex;align-items:center" title="اضغط لتبديل سياسة الاستبدال">
            ${icon(locked ? 'lock' : 'unlock', 13)}
          </button>
        </span>
      </div>
    `;
  }
  return `<span class="badge badge-teal">API تلقائي</span>`;
}

function renderAll() {
  const filtered = getFilteredMatches();
  renderBulkBar();

  const summaryEl = document.getElementById('matches-count-summary');
  if (summaryEl) {
    const liveCnt = filtered.filter((m) => m.status === 'live').length;
    summaryEl.innerHTML = `إجمالي النتائج: <strong class="num">${filtered.length}</strong> مباراة · منها <strong class="num" style="color:var(--live)">${liveCnt}</strong> جارية الآن`;
  }

  const container = document.getElementById('matches-view-container');
  const pagContainer = document.getElementById('matches-pagination-container');
  if (!container) return;

  if (!filtered.length) {
    container.innerHTML = `
      <div class="card empty-state">
        <div class="empty-state-art empty-float">${icon('calendar', 34)}</div>
        <h3 style="font-size:18px;font-weight:800">لا توجد مباريات مطابقة للفلاتر الحالية</h3>
        <p style="color:var(--muted);font-size:13px">جرّب تغيير نطاق التاريخ أو الدوري أو أضف مباراة جديدة يدوياً.</p>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-clear-all-filters">مسح جميع الفلاتر</button>
      </div>
    `;
    if (pagContainer) pagContainer.innerHTML = '';
    document.getElementById('btn-clear-all-filters')?.addEventListener('click', resetFilters);
    return;
  }

  if (state.view === 'table') {
    const totalPages = Math.max(1, Math.ceil(filtered.length / state.pageSize));
    if (state.page > totalPages) state.page = totalPages;
    const pageSlice = filtered.slice((state.page - 1) * state.pageSize, state.page * state.pageSize);
    container.innerHTML = buildTableViewHtml(pageSlice);
    pagContainer.innerHTML = renderPagination({
      totalItems: filtered.length,
      page: state.page,
      pageSize: state.pageSize
    });
  } else if (state.view === 'cards') {
    container.innerHTML = buildCardsViewHtml(filtered);
    pagContainer.innerHTML = '';
  } else {
    container.innerHTML = buildCalendarViewHtml(filtered);
    pagContainer.innerHTML = '';
  }

  bindRowAndViewEvents();
}

function buildTableViewHtml(rows) {
  const c = state.visibleCols;
  const allChecked = rows.length > 0 && rows.every((r) => state.selectedIds.has(r.id));

  const trs = rows.map((m) => {
    const isLive = m.status === 'live';
    const isSelected = state.selectedIds.has(m.id);
    const isHighlighted = state.highlightedId === m.id;
    const scoreTxt = m.homeScore !== null && m.awayScore !== null ? `${m.homeScore} - ${m.awayScore}` : 'VS';

    return `
      <tr data-row-id="${m.id}" class="${isLive ? 'row-live' : ''} ${m.hidden ? 'row-hidden-site' : ''} ${isHighlighted ? 'row-highlight' : ''}">
        <td data-label="تحديد">
          <div style="display:flex;align-items:center;gap:8px">
            <input type="checkbox" class="checkbox row-select-chk" value="${m.id}" ${isSelected ? 'checked' : ''} aria-label="تحديد المباراة">
            <button type="button" data-toggle-featured="${m.id}" title="تثبيت كمباراة مميزة" style="color:${m.featured ? 'var(--gold)' : 'var(--disabled)'}">
              ${icon('star', 16)}
            </button>
          </div>
        </td>
        ${c.league ? `<td data-label="الدوري"><span style="font-weight:700;font-size:13px">${m.leagueFlag} ${pick(m, 'leagueName')}</span></td>` : ''}
        ${c.match ? `
          <td data-label="المباراة والنتيجة">
            <div class="match-teams-cell">
              <span class="team-crest" style="background:${m.homeColor};width:30px;height:30px;font-size:10px">${m.homeShort}</span>
              <a href="match-detail.html?id=${m.id}" style="font-weight:700;min-width:85px">${pick(m, 'homeTeam')}</a>
              <span class="match-score-pill">${scoreTxt}</span>
              <a href="match-detail.html?id=${m.id}" style="font-weight:700;min-width:85px">${pick(m, 'awayTeam')}</a>
              <span class="team-crest" style="background:${m.awayColor};width:30px;height:30px;font-size:10px">${m.awayShort}</span>
            </div>
          </td>
        ` : ''}
        ${c.datetime ? `
          <td data-label="التاريخ والوقت">
            <div class="num" style="font-weight:700;font-size:13px">${m.date}</div>
            <div class="num" style="font-size:11px;color:var(--muted)">${m.time} · ${pick(m, 'stadium')}</div>
          </td>
        ` : ''}
        ${c.status ? `<td data-label="الحالة">${renderStatusBadge(m)} ${m.hidden ? '<span class="badge badge-cancelled">مخفية</span>' : ''}</td>` : ''}
        ${c.source ? `<td data-label="المصدر">${renderSourceCell(m)}</td>` : ''}
        ${c.updated ? `<td data-label="آخر تحديث" style="font-size:12px;color:var(--muted)">${m.updatedAt}</td>` : ''}
        <td data-label="الإجراءات">
          <div style="display:flex;align-items:center;gap:4px">
            <a href="match-detail.html?id=${m.id}" class="btn btn-ghost btn-icon" title="عرض التفاصيل الكاملة">${icon('eye', 17)}</a>
            <button type="button" class="btn btn-ghost btn-icon" data-edit-match="${m.id}" title="تعديل المباراة">${icon('edit-3', 17)}</button>
            <button type="button" class="btn btn-ghost btn-icon" data-dup-match="${m.id}" title="تكرار المباراة">${icon('copy', 16)}</button>
            <button type="button" class="btn btn-ghost btn-icon" data-hide-match="${m.id}" title="${m.hidden ? 'إظهار في الموقع' : 'إخفاء من الموقع'}">${icon(m.hidden ? 'eye' : 'eye-off', 16)}</button>
            <button type="button" class="btn btn-ghost btn-icon" style="color:var(--danger)" data-del-match="${m.id}" title="حذف">${icon('trash-2', 16)}</button>
          </div>
        </td>
      </tr>
    `;
  }).join('');

  return `
    <div class="table-wrap">
      <table class="data-table responsive-cards">
        <thead>
          <tr>
            <th style="width:68px"><input type="checkbox" class="checkbox" id="chk-select-all" ${allChecked ? 'checked' : ''} aria-label="تحديد الكل"></th>
            ${c.league ? `<th>الدوري</th>` : ''}
            ${c.match ? `<th>الفريق المضيف × الضيف</th>` : ''}
            ${c.datetime ? `<th class="sortable" data-sort="date">التاريخ والوقت ⇅</th>` : ''}
            ${c.status ? `<th class="sortable" data-sort="status">الحالة ⇅</th>` : ''}
            ${c.source ? `<th>المصدر والحماية</th>` : ''}
            ${c.updated ? `<th>آخر تحديث</th>` : ''}
            <th>الإجراءات</th>
          </tr>
        </thead>
        <tbody>${trs}</tbody>
      </table>
    </div>
  `;
}

function buildCardsViewHtml(rows) {
  return `
    <div class="matches-cards-grid">
      ${rows.map((m) => {
        const scoreTxt = m.homeScore !== null && m.awayScore !== null ? `${m.homeScore} : ${m.awayScore}` : m.time;
        return `
          <article class="card card-hover" data-row-id="${m.id}" style="padding:var(--sp-4);display:flex;flex-direction:column;gap:var(--sp-3);${m.status === 'live' ? 'border-color:rgba(255,77,94,0.5)' : ''}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
              <span style="font-size:12px;color:var(--muted);font-weight:700">${m.leagueFlag} ${pick(m, 'leagueName')}</span>
              ${renderStatusBadge(m)}
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;padding-block:8px">
              <div style="display:flex;flex-direction:column;align-items:center;gap:6px;width:90px;text-align:center">
                <span class="team-crest" style="background:${m.homeColor}">${m.homeShort}</span>
                <strong style="font-size:13px">${pick(m, 'homeTeam')}</strong>
              </div>
              <div style="text-align:center">
                <div class="score-num" style="font-size:24px">${scoreTxt}</div>
                <div class="num" style="font-size:11px;color:var(--muted)">${m.date}</div>
              </div>
              <div style="display:flex;flex-direction:column;align-items:center;gap:6px;width:90px;text-align:center">
                <span class="team-crest" style="background:${m.awayColor}">${m.awayShort}</span>
                <strong style="font-size:13px">${pick(m, 'awayTeam')}</strong>
              </div>
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;padding-top:10px;border-block-start:1px solid var(--border-subtle)">
              ${renderSourceCell(m)}
              <div style="display:flex;gap:4px">
                <a href="match-detail.html?id=${m.id}" class="btn btn-secondary btn-sm">التفاصيل</a>
                <button type="button" class="btn btn-ghost btn-sm" data-edit-match="${m.id}">${icon('edit-3', 15)}</button>
              </div>
            </div>
          </article>
        `;
      }).join('')}
    </div>
  `;
}

function buildCalendarViewHtml(rows) {
  const byDate = new Map();
  rows.forEach((m) => {
    if (!byDate.has(m.date)) byDate.set(m.date, []);
    byDate.get(m.date).push(m);
  });

  const cols = Array.from(byDate.entries()).map(([dt, list]) => `
    <div class="calendar-day-col">
      <div style="display:flex;align-items:center;justify-content:space-between;padding-bottom:8px;border-block-end:1px solid var(--border)">
        <strong class="num" style="font-size:14px;color:var(--primary)">${dt}</strong>
        <span class="badge badge-finished num">${list.length} مباريات</span>
      </div>
      ${list.map((m) => `
        <a href="match-detail.html?id=${m.id}" style="padding:10px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border-subtle);display:flex;flex-direction:column;gap:6px">
          <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--muted)">
            <span>${m.leagueFlag} ${pick(m, 'leagueName')}</span>
            <span class="num">${m.time}</span>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;font-weight:700;font-size:13px">
            <span>${pick(m, 'homeTeam')} × ${pick(m, 'awayTeam')}</span>
            <span class="score-num" style="color:var(--primary)">${m.homeScore !== null ? `${m.homeScore}-${m.awayScore}` : '–'}</span>
          </div>
        </a>
      `).join('')}
    </div>
  `).join('');

  return `<div class="calendar-days-grid">${cols}</div>`;
}

function renderBulkBar() {
  const bar = document.getElementById('bulk-actions-bar');
  if (!bar) return;
  const count = state.selectedIds.size;
  if (count === 0) {
    bar.style.display = 'none';
    return;
  }
  bar.style.display = 'flex';
  document.getElementById('bulk-selected-count').textContent = count;
}

function bindToolbarEvents() {
  // أزرار تبديل العرض (جدول / كروت / تقويم)
  document.querySelectorAll('[data-view-mode]').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('[data-view-mode]').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      state.view = btn.dataset.viewMode;
      renderAll();
    });
  });

  // أزرار فلتر التاريخ السريع + النطاق المخصص
  const customRangeWrap = document.getElementById('custom-date-range');
  document.querySelectorAll('[data-date-pill]').forEach((pill) => {
    pill.addEventListener('click', () => {
      document.querySelectorAll('[data-date-pill]').forEach((p) => p.classList.remove('active'));
      pill.classList.add('active');
      state.dateFilter = pill.dataset.datePill;
      state.page = 1;
      if (customRangeWrap) {
        customRangeWrap.style.display = state.dateFilter === 'custom' ? 'flex' : 'none';
      }
      renderAll();
    });
  });

  document.getElementById('flt-date-from')?.addEventListener('change', (e) => {
    state.dateFrom = e.target.value;
    renderAll();
  });
  document.getElementById('flt-date-to')?.addEventListener('change', (e) => {
    state.dateTo = e.target.value;
    renderAll();
  });

  // القوائم والفلاتر النصية
  document.getElementById('flt-league')?.addEventListener('change', (e) => {
    state.leagueId = e.target.value;
    state.page = 1;
    renderAll();
  });
  document.getElementById('flt-team')?.addEventListener('change', (e) => {
    state.teamId = e.target.value;
    state.page = 1;
    renderAll();
  });
  document.getElementById('flt-status')?.addEventListener('change', (e) => {
    state.status = e.target.value;
    state.page = 1;
    renderAll();
  });
  document.getElementById('flt-source')?.addEventListener('change', (e) => {
    state.source = e.target.value;
    state.page = 1;
    renderAll();
  });
  document.getElementById('flt-search')?.addEventListener('input', (e) => {
    state.search = e.target.value;
    state.page = 1;
    renderAll();
  });

  // قائمة إخفاء/إظهار الأعمدة
  const colDrop = document.getElementById('cols-dropdown');
  document.getElementById('btn-cols-toggle')?.addEventListener('click', (e) => {
    e.stopPropagation();
    colDrop.classList.toggle('open');
  });
  document.querySelectorAll('[data-col-key]').forEach((chk) => {
    chk.addEventListener('change', () => {
      state.visibleCols[chk.dataset.colKey] = chk.checked;
      renderAll();
    });
  });

  // تصدير CSV
  document.getElementById('btn-export-csv')?.addEventListener('click', () => {
    const filtered = getFilteredMatches();
    exportToCsv(
      `hazazi-matches-${new Date().toISOString().slice(0, 10)}.csv`,
      ['المعرف', 'الدوري', 'الفريق المضيف', 'النتيجة', 'الفريق الضيف', 'التاريخ', 'الوقت', 'الحالة', 'المصدر'],
      filtered.map((m) => [
        m.id,
        m.leagueNameAr,
        m.homeTeamAr,
        m.homeScore !== null ? `${m.homeScore}-${m.awayScore}` : '-',
        m.awayTeamAr,
        m.date,
        m.time,
        t(`status_${m.status}`),
        m.manualOverride ? 'يدوي' : 'API'
      ])
    );
    showToast('تم تصدير ملف CSV بنجاح', `تم تصدير ${filtered.length} مباراة بتوافق كامل مع Excel`, 'success');
  });

  // زر إضافة مباراة يدوياً (Drawer)
  document.getElementById('btn-add-match-manual')?.addEventListener('click', () => openMatchDrawer(null));

  // الإجراءات الجماعية
  document.getElementById('btn-bulk-feature')?.addEventListener('click', async () => {
    for (const id of state.selectedIds) {
      await api.updateMatch(id, { featured: true });
    }
    matches = await api.getMatches();
    state.selectedIds.clear();
    renderAll();
    showToast('تم تثبيت المباريات المحددة كمميزة ★', '', 'success');
  });

  document.getElementById('btn-bulk-hide')?.addEventListener('click', async () => {
    for (const id of state.selectedIds) {
      await api.updateMatch(id, { hidden: true });
    }
    matches = await api.getMatches();
    state.selectedIds.clear();
    renderAll();
    showToast('تم إخفاء المباريات المحددة من الموقع العام', '', 'warning');
  });

  document.getElementById('btn-bulk-sync')?.addEventListener('click', async () => {
    const ids = Array.from(state.selectedIds);
    const res = await api.syncFromApi(ids);
    matches = res.matches;
    state.selectedIds.clear();
    renderAll();
    showToast(
      `اكتملت إعادة الجلب لـ ${res.syncedCount} مباراة`,
      res.protectedCount ? `لم يتم استبدال ${res.protectedCount} مباراة مقفلة يدوياً` : '',
      'success'
    );
  });

  document.getElementById('btn-bulk-delete')?.addEventListener('click', async () => {
    const count = state.selectedIds.size;
    const ok = await confirmDialog({
      title: `حذف ${count} مباريات محددة`,
      message: `سيتم حذف ${count} مباريات من الجدول. هل تود المتابعة؟`
    });
    if (!ok) return;
    matches = await api.deleteMatches(Array.from(state.selectedIds));
    state.selectedIds.clear();
    renderAll();
    showToast(`تم حذف ${count} مباريات`, '', 'info');
  });
}

function bindRowAndViewEvents() {
  // تحديد الكل
  document.getElementById('chk-select-all')?.addEventListener('change', (e) => {
    const checks = document.querySelectorAll('.row-select-chk');
    checks.forEach((chk) => {
      chk.checked = e.target.checked;
      if (e.target.checked) state.selectedIds.add(chk.value);
      else state.selectedIds.delete(chk.value);
    });
    renderBulkBar();
  });

  document.querySelectorAll('.row-select-chk').forEach((chk) => {
    chk.addEventListener('change', () => {
      if (chk.checked) state.selectedIds.add(chk.value);
      else state.selectedIds.delete(chk.value);
      renderBulkBar();
    });
  });

  // الفرز حسب العمود
  document.querySelectorAll('[data-sort]').forEach((th) => {
    th.addEventListener('click', () => {
      const col = th.dataset.sort;
      if (state.sortBy === col) {
        state.sortDir = state.sortDir === 'asc' ? 'desc' : 'asc';
      } else {
        state.sortBy = col;
        state.sortDir = 'asc';
      }
      renderAll();
    });
  });

  // التصفح بين الصفحات
  document.querySelectorAll('[data-page]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.page = Number(btn.dataset.page);
      renderAll();
    });
  });

  // تثبيت مميزة ★
  document.querySelectorAll('[data-toggle-featured]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.dataset.toggleFeatured;
      const m = matches.find((x) => x.id === id);
      if (!m) return;
      await api.updateMatch(id, { featured: !m.featured });
      matches = await api.getMatches();
      renderAll();
      showToast(!m.featured ? 'تم تثبيت المباراة كمميزة ★' : 'تم إلغاء التمييز', '', 'info', 2000);
    });
  });

  // تبديل قفل الحماية للمعدّل يدوياً
  document.querySelectorAll('[data-toggle-lock]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.dataset.toggleLock;
      const m = matches.find((x) => x.id === id);
      if (!m) return;
      const nextAllow = !m.allowApiOverwrite;
      await api.updateMatch(id, { allowApiOverwrite: nextAllow });
      matches = await api.getMatches();
      renderAll();
      showToast(
        nextAllow ? 'تم السماح للـ API باستبدال هذه المباراة' : 'تم قفل المباراة — لن يستبدلها الجلب التلقائي 🔒',
        '',
        nextAllow ? 'warning' : 'success',
        2600
      );
    });
  });

  // تعديل في Drawer
  document.querySelectorAll('[data-edit-match]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const m = matches.find((x) => x.id === btn.dataset.editMatch);
      if (m) openMatchDrawer(m);
    });
  });

  // تكرار مباراة
  document.querySelectorAll('[data-dup-match]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const m = matches.find((x) => x.id === btn.dataset.dupMatch);
      if (!m) return;
      const created = await api.createMatch({
        leagueId: m.leagueId,
        homeTeamId: m.homeTeamId,
        awayTeamId: m.awayTeamId,
        date: m.date,
        time: m.time,
        status: 'upcoming',
        homeScore: '',
        awayScore: '',
        stadiumAr: m.stadiumAr,
        featured: false,
        allowApiOverwrite: false
      });
      matches = await api.getMatches();
      state.highlightedId = created.id;
      renderAll();
      showToast('تم تكرار المباراة في أعلى القائمة', 'يمكنك تعديل موعدها الآن', 'success');
    });
  });

  // إخفاء / إظهار
  document.querySelectorAll('[data-hide-match]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const m = matches.find((x) => x.id === btn.dataset.hideMatch);
      if (!m) return;
      await api.updateMatch(m.id, { hidden: !m.hidden });
      matches = await api.getMatches();
      renderAll();
      showToast(!m.hidden ? 'تم إخفاء المباراة من الموقع العام' : 'تمت إعادة إظهار المباراة للزوار', '', 'info', 2200);
    });
  });

  // حذف مع تأكيد وحركة #17 Delete Collapse
  document.querySelectorAll('[data-del-match]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const m = matches.find((x) => x.id === btn.dataset.delMatch);
      if (!m) return;
      const ok = await confirmDialog({
        title: 'تأكيد حذف المباراة',
        message: `هل تريد حذف مباراة «${m.homeTeamAr} × ${m.awayTeamAr}» نهائياً؟`
      });
      if (!ok) return;

      const rowEl = document.querySelector(`[data-row-id="${m.id}"]`);
      rowEl?.classList.add('delete-collapse');
      setTimeout(async () => {
        matches = await api.deleteMatches(m.id);
        renderAll();
        showToast('تم حذف المباراة بنجاح', '', 'info', 2200);
      }, 280);
    });
  });
}

function resetFilters() {
  state.dateFilter = 'all';
  state.leagueId = 'all';
  state.teamId = 'all';
  state.status = 'all';
  state.source = 'all';
  state.search = '';
  document.getElementById('flt-league').value = 'all';
  document.getElementById('flt-team').value = 'all';
  document.getElementById('flt-status').value = 'all';
  document.getElementById('flt-source').value = 'all';
  document.getElementById('flt-search').value = '';
  document.querySelectorAll('[data-date-pill]').forEach((p) => p.classList.toggle('active', p.dataset.datePill === 'all'));
  renderAll();
}

/** فتح اللوحة الجانبية (#12 Drawer Slide) لإضافة أو تعديل مباراة يدوياً */
function openMatchDrawer(existing = null) {
  const isEdit = Boolean(existing);
  const refs = getReferenceDates();

  const leagueOpts = leagues.map((l) => `<option value="${l.id}" ${existing?.leagueId === l.id ? 'selected' : ''}>${l.flag} ${l.nameAr}</option>`).join('');
  const teamOptsHome = teams.map((tm) => `<option value="${tm.id}" ${existing?.homeTeamId === tm.id ? 'selected' : ''}>${tm.nameAr}</option>`).join('');
  const teamOptsAway = teams.map((tm, idx) => `<option value="${tm.id}" ${(existing ? existing.awayTeamId === tm.id : idx === 1) ? 'selected' : ''}>${tm.nameAr}</option>`).join('');

  openDrawer({
    title: isEdit ? `تعديل مباراة: ${existing.homeTeamAr} × ${existing.awayTeamAr}` : 'إضافة مباراة يدوياً',
    bodyHtml: `
      <form id="drawer-match-form" style="display:flex;flex-direction:column;gap:var(--sp-4)" novalidate>
        <div class="form-group">
          <label class="form-label">الدوري / البطولة</label>
          <select class="select" id="dm-league">${leagueOpts}</select>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-3)">
          <div class="form-group">
            <label class="form-label">الفريق المضيف</label>
            <select class="select" id="dm-home">${teamOptsHome}</select>
          </div>
          <div class="form-group">
            <label class="form-label">الفريق الضيف</label>
            <select class="select" id="dm-away">${teamOptsAway}</select>
          </div>
        </div>
        <div class="field-error" id="dm-teams-err" style="margin-top:-10px"></div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-3)">
          <div class="form-group">
            <label class="form-label">التاريخ</label>
            <input type="date" class="input num" id="dm-date" value="${existing?.date || refs.today}">
          </div>
          <div class="form-group">
            <label class="form-label">التوقيت</label>
            <input type="time" class="input num" id="dm-time" value="${existing?.time || '20:30'}">
          </div>
        </div>

        <div style="display:grid;grid-template-columns:1.2fr 0.9fr 0.9fr;gap:var(--sp-3)">
          <div class="form-group">
            <label class="form-label">حالة المباراة</label>
            <select class="select" id="dm-status">
              <option value="upcoming" ${existing?.status === 'upcoming' ? 'selected' : ''}>قادمة</option>
              <option value="live" ${existing?.status === 'live' ? 'selected' : ''}>مباشرة (LIVE)</option>
              <option value="finished" ${existing?.status === 'finished' ? 'selected' : ''}>انتهت</option>
              <option value="postponed" ${existing?.status === 'postponed' ? 'selected' : ''}>مؤجلة</option>
              <option value="cancelled" ${existing?.status === 'cancelled' ? 'selected' : ''}>ملغاة</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">أهداف المضيف</label>
            <input type="number" min="0" class="input num" id="dm-home-score" value="${existing?.homeScore ?? ''}" placeholder="–">
          </div>
          <div class="form-group">
            <label class="form-label">أهداف الضيف</label>
            <input type="number" min="0" class="input num" id="dm-away-score" value="${existing?.awayScore ?? ''}" placeholder="–">
          </div>
        </div>

        <div class="form-group">
          <label class="form-label">الملعب</label>
          <input type="text" class="input" id="dm-stadium" value="${existing?.stadiumAr || ''}" placeholder="مثال: استاد القاهرة الدولي">
        </div>

        <div style="padding:12px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border);display:flex;flex-direction:column;gap:12px">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px">
            <div>
              <div style="font-weight:700;font-size:13px">السماح بالاستبدال من الـ API</div>
              <div style="font-size:11px;color:var(--muted)">عند الإيقاف (الافتراضي)، يظهر قفل صغير يحمي تعديلك اليدوي</div>
            </div>
            <label class="toggle-switch">
              <input type="checkbox" id="dm-allow-api" ${existing?.allowApiOverwrite ? 'checked' : ''}>
              <span class="toggle-track"><span class="toggle-thumb"></span></span>
            </label>
          </div>

          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px">
            <span style="font-weight:700;font-size:13px">تثبيت كمباراة مميزة (Featured ★)</span>
            <label class="toggle-switch">
              <input type="checkbox" id="dm-featured" ${existing?.featured ? 'checked' : ''}>
              <span class="toggle-track"><span class="toggle-thumb"></span></span>
            </label>
          </div>
        </div>
      </form>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" data-close-drawer>إلغاء</button>
      <button type="button" class="btn btn-primary btn-gradient-shift" id="btn-save-drawer-match">${isEdit ? 'حفظ التعديلات' : 'إضافة المباراة'}</button>
    `,
    onMount(drawerEl, close) {
      drawerEl.querySelector('#btn-save-drawer-match').addEventListener('click', async () => {
        const homeId = drawerEl.querySelector('#dm-home').value;
        const awayId = drawerEl.querySelector('#dm-away').value;
        const errEl = drawerEl.querySelector('#dm-teams-err');

        if (homeId === awayId) {
          errEl.textContent = 'لا يمكن اختيار نفس الفريق كمضيف وضيف في آنٍ واحد';
          drawerEl.querySelector('#dm-away').classList.add('has-error', 'shake-error');
          return;
        }

        const payload = {
          leagueId: drawerEl.querySelector('#dm-league').value,
          homeTeamId: homeId,
          awayTeamId: awayId,
          date: drawerEl.querySelector('#dm-date').value,
          time: drawerEl.querySelector('#dm-time').value,
          status: drawerEl.querySelector('#dm-status').value,
          homeScore: drawerEl.querySelector('#dm-home-score').value,
          awayScore: drawerEl.querySelector('#dm-away-score').value,
          stadiumAr: drawerEl.querySelector('#dm-stadium').value.trim(),
          allowApiOverwrite: drawerEl.querySelector('#dm-allow-api').checked,
          featured: drawerEl.querySelector('#dm-featured').checked
        };

        if (isEdit) {
          const hTeam = teams.find((t) => t.id === homeId);
          const aTeam = teams.find((t) => t.id === awayId);
          const lg = leagues.find((l) => l.id === payload.leagueId);
          await api.updateMatch(
            existing.id,
            {
              leagueId: lg.id,
              leagueNameAr: lg.nameAr,
              leagueNameEn: lg.nameEn,
              leagueFlag: lg.flag,
              homeTeamId: hTeam.id,
              homeTeamAr: hTeam.nameAr,
              homeTeamEn: hTeam.nameEn,
              homeShort: hTeam.short,
              homeColor: hTeam.color,
              awayTeamId: aTeam.id,
              awayTeamAr: aTeam.nameAr,
              awayTeamEn: aTeam.nameEn,
              awayShort: aTeam.short,
              awayColor: aTeam.color,
              date: payload.date,
              time: payload.time,
              status: payload.status,
              homeScore: payload.homeScore !== '' ? Number(payload.homeScore) : null,
              awayScore: payload.awayScore !== '' ? Number(payload.awayScore) : null,
              stadiumAr: payload.stadiumAr || hTeam.stadiumAr,
              source: 'manual',
              manualOverride: true,
              allowApiOverwrite: payload.allowApiOverwrite,
              featured: payload.featured
            },
            {
              at: 'الآن',
              by: 'أحمد هزازي (يدوي)',
              fieldAr: 'بيانات المباراة والنتيجة',
              before: `${existing.homeScore ?? '-'} : ${existing.awayScore ?? '-'} (${t(`status_${existing.status}`)})`,
              after: `${payload.homeScore || '-'} : ${payload.awayScore || '-'} (${t(`status_${payload.status}`)})`
            }
          );
          state.highlightedId = existing.id;
          showToast('تم حفظ تعديل المباراة يدوياً ✎', 'تم تسجيل التغيير في سجل المباراة وحمايتها بقفل يدوي', 'success');
        } else {
          const created = await api.createMatch(payload);
          state.highlightedId = created.id;
          launchConfetti();
          showToast('تمت إضافة المباراة بنجاح ✔', `${created.homeTeamAr} × ${created.awayTeamAr}`, 'success');
        }

        matches = await api.getMatches();
        close();
        renderAll();
      });
    }
  });
}

initMatchesPage();
