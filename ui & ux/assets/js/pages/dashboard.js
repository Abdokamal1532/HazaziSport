/**
 * هزازي سبورت — منطق الصفحة الرئيسية للوحة التحكم (Dashboard Overview)
 * يشمل: Count-Up KPIs، Sparklines، رسم الزيارات (7/30/90 يوم)، رسم الدائرة،
 * مباريات اليوم مع محاكاة الهدف المباشر (Score Flip)، وترتيب الودجت بالسحب والإفلات.
 */

import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { getLang, pick } from '../core/i18n.js';
import { showToast, animateCountUp, launchConfetti } from '../core/toast.js';
import { openModal } from '../core/modal.js';
import { renderSparkline, renderVisitsChart, renderDonutChart, renderProgressRing } from '../components/chart.js';
import { api } from '../services/api.js';
import { storage } from '../services/storage.js';

const SPARK_COLORS = {
  teal: '#19D3C5',
  blue: '#3B82F6',
  live: '#FF4D5E',
  info: '#38BDF8',
  green: '#22C55E',
  gold: '#F5B93B'
};

let dashData = null;
let allMatches = [];
let allNews = [];
let currentRangeDays = 30;

async function initDashboard() {
  await mountAdminShell({
    activeId: 'dashboard',
    breadcrumbs: [{ label: 'الرئيسية (نظرة عامة)' }]
  });

  [dashData, allMatches, allNews] = await Promise.all([
    api.getDashboardOverview(),
    api.getMatches(),
    api.getNews()
  ]);

  renderKpis();
  renderChartsSection();
  renderTodayMatchesStrip();
  renderRecentNews();
  renderDraggableWidgets();
  bindHeaderButtons();
}

function renderKpis() {
  const grid = document.getElementById('kpi-grid');
  if (!grid || !dashData) return;

  grid.innerHTML = dashData.kpis.map((kpi, idx) => `
    <article class="stat-card card-hover stagger-item" data-tint="${kpi.tint}" style="--stagger-index:${idx}">
      <div class="stat-top">
        <span class="stat-icon">${icon(kpi.icon, 20)}</span>
        <span class="stat-trend ${kpi.trend}">
          ${kpi.id === 'liveMatches' ? '<span class="live-dot" style="width:6px;height:6px"></span>' : '↑'}
          ${kpi.delta}
        </span>
      </div>
      <div>
        <div class="stat-value" data-count-target="${kpi.value}" data-prefix="${kpi.prefix}" data-suffix="${kpi.suffix}">0</div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px">
          <span class="stat-label">${pick(kpi, 'label')}</span>
          ${kpi.id === 'adRevenue' ? `<button type="button" class="btn-ghost" id="btn-edit-revenue" title="تعديل تقديري يدوي" style="color:var(--gold);padding:2px">${icon('edit-3', 14)}</button>` : ''}
        </div>
      </div>
      <div class="stat-sparkline">
        ${renderSparkline(kpi.sparkline, SPARK_COLORS[kpi.tint] || '#19D3C5')}
      </div>
    </article>
  `).join('');

  grid.querySelectorAll('[data-count-target]').forEach((el) => {
    animateCountUp(el, Number(el.dataset.countTarget), {
      prefix: el.dataset.prefix || '',
      suffix: el.dataset.suffix || '',
      duration: 1200
    });
  });

  document.getElementById('btn-edit-revenue')?.addEventListener('click', openEditRevenueModal);
}

function openEditRevenueModal() {
  const revKpi = dashData.kpis.find((k) => k.id === 'adRevenue');
  openModal({
    title: 'تحديث إيرادات الإعلانات التقديرية',
    maxWidth: '420px',
    bodyHtml: `
      <div class="form-group">
        <label class="form-label">القيمة التقديرية بالدولار ($)</label>
        <input type="number" class="input num" id="inp-ad-rev" value="${revKpi?.value || 1840}" min="0" step="10">
      </div>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" data-close-modal>إلغاء</button>
      <button type="button" class="btn btn-primary" id="btn-save-rev">حفظ القيمة</button>
    `,
    onMount(modalEl, close) {
      modalEl.querySelector('#btn-save-rev').addEventListener('click', () => {
        const val = Number(modalEl.querySelector('#inp-ad-rev').value) || 0;
        if (revKpi) revKpi.value = val;
        storage.set('mock_dashboard_v1', dashData);
        close();
        renderKpis();
        showToast('تم تحديث الإيراد التقديري', `القيمة الجديدة: $${val.toLocaleString('en-US')}`, 'success');
      });
    }
  });
}

function renderChartsSection() {
  const lineContainer = document.getElementById('visits-chart-box');
  const donutContainer = document.getElementById('sources-chart-box');
  const slice = dashData.visits90d.slice(-currentRangeDays);
  renderVisitsChart(lineContainer, slice);
  renderDonutChart(donutContainer, dashData.trafficSources, getLang());

  document.querySelectorAll('[data-range-days]').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('[data-range-days]').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      currentRangeDays = Number(btn.dataset.rangeDays);
      const titleSpan = document.getElementById('visits-range-label');
      if (titleSpan) titleSpan.textContent = `${currentRangeDays} يوماً`;
      renderVisitsChart(lineContainer, dashData.visits90d.slice(-currentRangeDays));
    });
  });
}

function renderTodayMatchesStrip() {
  const strip = document.getElementById('today-matches-strip');
  if (!strip) return;

  const todayStr = allMatches.find((m) => m.status === 'live')?.date || allMatches[0]?.date;
  const todays = allMatches.filter((m) => m.date === todayStr);

  strip.innerHTML = todays.map((m) => {
    const isLive = m.status === 'live';
    const hasScore = m.homeScore !== null && m.awayScore !== null;
    const statusBadge = isLive
      ? `<span class="badge badge-live"><span class="live-dot"></span> ${m.minute}' LIVE</span>`
      : m.status === 'finished'
        ? `<span class="badge badge-finished">انتهت</span>`
        : m.status === 'postponed'
          ? `<span class="badge badge-postponed">مؤجلة</span>`
          : `<span class="badge badge-upcoming num">${m.time}</span>`;

    return `
      <a href="match-detail.html?id=${m.id}" class="mini-match-card card-hover ${isLive ? 'is-live' : ''}" data-mini-match="${m.id}">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span style="font-size:11px;color:var(--muted);font-weight:700">${m.leagueFlag} ${pick(m, 'leagueName')}</span>
          ${statusBadge}
        </div>
        <div class="mini-match-teams">
          <div class="mini-team-col">
            <span class="team-crest" style="background:${m.homeColor}">${m.homeShort}</span>
            <span class="mini-team-name">${pick(m, 'homeTeam')}</span>
          </div>
          <div class="mini-score-box">
            ${hasScore
              ? `<div class="score-num" style="font-size:22px"><span data-home-score="${m.id}">${m.homeScore}</span> : <span data-away-score="${m.id}">${m.awayScore}</span></div>`
              : `<div class="num" style="font-size:15px;font-weight:800;color:var(--muted)">VS</div>`
            }
            <span style="font-size:10px;color:var(--muted)">${pick(m, 'stadium')}</span>
          </div>
          <div class="mini-team-col">
            <span class="team-crest" style="background:${m.awayColor}">${m.awayShort}</span>
            <span class="mini-team-name">${pick(m, 'awayTeam')}</span>
          </div>
        </div>
      </a>
    `;
  }).join('');
}

function renderRecentNews() {
  const list = document.getElementById('recent-news-list');
  if (!list) return;

  const statusMap = {
    published: { label: 'منشور', cls: 'badge-success' },
    scheduled: { label: 'مجدول', cls: 'badge-upcoming' },
    draft: { label: 'مسودة', cls: 'badge-postponed' },
    archived: { label: 'مؤرشف', cls: 'badge-finished' }
  };

  list.innerHTML = allNews.slice(0, 5).map((item) => {
    const st = statusMap[item.status] || statusMap.published;
    return `
      <div class="recent-news-item">
        <div class="news-thumb" style="background:${item.gradient};overflow:hidden;padding:0">
          ${item.image ? `<img src="${item.image}" alt="${pick(item, 'title')}" loading="lazy" style="width:100%;height:100%;object-fit:cover">` : item.categoryAr.split(' ')[0]}
        </div>
        <div style="flex:1;min-width:0">
          <div style="font-weight:700;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${pick(item, 'title')}</div>
          <div style="font-size:11px;color:var(--muted);display:flex;align-items:center;gap:8px;margin-top:3px">
            <span>${item.authorAr}</span>
            <span>·</span>
            <span class="num">${item.views.toLocaleString('en-US')} مشاهدة</span>
          </div>
        </div>
        <span class="badge ${st.cls}">${st.label}</span>
      </div>
    `;
  }).join('');
}

/** الصف الرابع: 4 ودجت قابلة للسحب وإعادة الترتيب مع حفظ الترتيب لكل مستخدم */
function renderDraggableWidgets() {
  const container = document.getElementById('widgets-grid');
  if (!container) return;

  const defaultOrder = ['api-status', 'activity-feed', 'top-countries', 'top-pages'];
  const savedOrder = storage.get('dashboard_widget_order', defaultOrder);

  const widgetsMap = {
    'api-status': buildApiWidgetHtml(),
    'activity-feed': buildActivityWidgetHtml(),
    'top-countries': buildCountriesWidgetHtml(),
    'top-pages': buildTopPagesWidgetHtml()
  };

  container.innerHTML = savedOrder
    .filter((id) => widgetsMap[id])
    .map((id) => `
      <section class="card draggable-widget" draggable="true" data-widget-id="${id}">
        ${widgetsMap[id]}
      </section>
    `).join('');

  bindWidgetDragAndDrop(container);
  bindApiSyncButton();
}

function buildApiWidgetHtml() {
  const s = dashData.apiStatus;
  const pct = (s.usedQuota / s.dailyLimit) * 100;
  const remaining = s.dailyLimit - s.usedQuota;

  return `
    <div class="card-header">
      <div class="card-title">
        <span class="widget-drag-handle" title="اسحب لإعادة ترتيب الودجت">${icon('grip-vertical', 16)}</span>
        ${icon('cpu', 20)}
        <span>حالة الـ API والمزامنة</span>
      </div>
      <span class="badge badge-success">متصل · <span class="num">${s.latencyMs}ms</span></span>
    </div>

    <div style="display:flex;align-items:center;gap:var(--sp-4);padding:var(--sp-3);border-radius:var(--radius-sm);background:var(--surface-2);border:1px solid var(--border);margin-block-end:var(--sp-4)">
      ${renderProgressRing(pct, 66)}
      <div style="flex:1">
        <div style="font-weight:800;font-size:14px">${s.provider}</div>
        <div style="font-size:12px;color:var(--muted)">آخر جلب ناجح: <strong style="color:var(--text)">${pick(s, 'lastSync')}</strong></div>
        <div style="font-size:12px;color:var(--muted);margin-top:2px">المتبقي اليوم: <strong class="num" style="color:var(--primary)">${remaining.toLocaleString('en-US')}</strong> من <span class="num">${s.dailyLimit.toLocaleString('en-US')}</span> طلب</div>
      </div>
    </div>

    <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap">
      <span style="font-size:11px;color:var(--muted)">التعديلات اليدوية المقفلة محمية من الاستبدال</span>
      <button type="button" class="btn btn-primary btn-sm" id="btn-sync-api-now">
        ${icon('refresh-cw', 15)}
        <span>تحديث الآن</span>
      </button>
    </div>
  `;
}

function buildActivityWidgetHtml() {
  const items = dashData.activityFeed.map((act) => `
    <div class="activity-item">
      <span class="activity-dot"></span>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
        <strong style="font-size:13px">${act.userAr} <span style="font-weight:500;font-size:11px;color:var(--primary)">(${act.roleAr})</span></strong>
        <span style="font-size:11px;color:var(--disabled)">${act.timeAr}</span>
      </div>
      <p style="font-size:12px;color:var(--muted);margin-top:2px">${act.actionAr}</p>
    </div>
  `).join('');

  return `
    <div class="card-header">
      <div class="card-title">
        <span class="widget-drag-handle" title="اسحب لإعادة ترتيب الودجت">${icon('grip-vertical', 16)}</span>
        ${icon('file-clock', 20)}
        <span>آخر النشاطات (Activity Feed)</span>
      </div>
    </div>
    <div class="activity-timeline">${items}</div>
  `;
}

function buildCountriesWidgetHtml() {
  const rows = dashData.topCountries.map((c) => `
    <div style="display:flex;flex-direction:column;gap:5px">
      <div style="display:flex;align-items:center;justify-content:space-between;font-size:13px">
        <span style="font-weight:700">${c.flag} ${pick(c, 'name')}</span>
        <span class="num" style="color:var(--muted);font-size:12px">${c.visitors.toLocaleString('en-US')} (<strong style="color:var(--text)">${c.pct}%</strong>)</span>
      </div>
      <div class="progress-bar-track" style="height:6px">
        <div class="progress-bar-fill" style="width:${c.pct}%"></div>
      </div>
    </div>
  `).join('');

  return `
    <div class="card-header">
      <div class="card-title">
        <span class="widget-drag-handle" title="اسحب لإعادة ترتيب الودجت">${icon('grip-vertical', 16)}</span>
        ${icon('globe', 20)}
        <span>الدول الأكثر زيارة</span>
      </div>
    </div>
    <div style="display:flex;flex-direction:column;gap:12px">${rows}</div>
  `;
}

function buildTopPagesWidgetHtml() {
  const rows = dashData.topPages.map((p) => `
    <tr>
      <td>
        <div style="font-weight:700;font-size:13px">${p.titleAr}</div>
        <div class="num" style="font-size:11px;color:var(--muted)" dir="ltr">${p.path}</div>
      </td>
      <td class="num" style="font-weight:800">${p.views.toLocaleString('en-US')}</td>
      <td><span class="badge badge-teal num">${p.ctr}</span></td>
    </tr>
  `).join('');

  return `
    <div class="card-header">
      <div class="card-title">
        <span class="widget-drag-handle" title="اسحب لإعادة ترتيب الودجت">${icon('grip-vertical', 16)}</span>
        ${icon('bar-chart-3', 20)}
        <span>أكثر الصفحات مشاهدة</span>
      </div>
    </div>
    <div class="table-wrap" style="border-radius:12px">
      <table class="data-table">
        <thead>
          <tr>
            <th>الصفحة</th>
            <th>المشاهدات</th>
            <th>نسبة النقر</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

/** #28 Drag & Drop Lift — سحب وإفلات الودجت مع حفظ الترتيب */
function bindWidgetDragAndDrop(container) {
  let draggedEl = null;

  container.querySelectorAll('.draggable-widget').forEach((card) => {
    card.addEventListener('dragstart', (e) => {
      draggedEl = card;
      e.dataTransfer.effectAllowed = 'move';
      setTimeout(() => card.classList.add('is-dragging'), 0);
    });

    card.addEventListener('dragend', () => {
      card.classList.remove('is-dragging');
      container.querySelectorAll('.drag-over-target').forEach((el) => el.classList.remove('drag-over-target'));
      draggedEl = null;
    });

    card.addEventListener('dragover', (e) => {
      e.preventDefault();
      if (!draggedEl || draggedEl === card) return;
      card.classList.add('drag-over-target');
    });

    card.addEventListener('dragleave', () => {
      card.classList.remove('drag-over-target');
    });

    card.addEventListener('drop', (e) => {
      e.preventDefault();
      card.classList.remove('drag-over-target');
      if (!draggedEl || draggedEl === card) return;

      const all = Array.from(container.children);
      const fromIdx = all.indexOf(draggedEl);
      const toIdx = all.indexOf(card);
      if (fromIdx < toIdx) {
        card.after(draggedEl);
      } else {
        card.before(draggedEl);
      }

      const newOrder = Array.from(container.querySelectorAll('.draggable-widget')).map((w) => w.dataset.widgetId);
      storage.set('dashboard_widget_order', newOrder);
      showToast('تم حفظ ترتيب الودجت المفضل', 'سيبقى هذا الترتيب محفوظاً لحسابك', 'info', 2400);
    });
  });
}

function bindApiSyncButton() {
  const btn = document.getElementById('btn-sync-api-now');
  btn?.addEventListener('click', async () => {
    btn.classList.add('is-spinning');
    btn.disabled = true;
    const res = await api.syncFromApi();
    dashData = await api.getDashboardOverview();
    allMatches = res.matches;
    renderTodayMatchesStrip();
    renderDraggableWidgets();
    showToast(
      `تم جلب وتحديث ${res.syncedCount} مباراة بنجاح ✔`,
      `تمت حماية ${res.protectedCount} مباريات معدّلة يدوياً من الاستبدال`,
      'success'
    );
  });
}

function bindHeaderButtons() {
  // محاكاة هدف مباشر لتجربة حركة انقلاب النتيجة (#15 Score Flip + Goal Flash)
  document.getElementById('btn-sim-live-goal')?.addEventListener('click', async () => {
    const liveMatch = allMatches.find((m) => m.status === 'live');
    if (!liveMatch) return;
    const nextScore = (liveMatch.homeScore || 0) + 1;
    await api.updateMatch(liveMatch.id, { homeScore: nextScore });
    allMatches = await api.getMatches();

    const scoreSpan = document.querySelector(`[data-home-score="${liveMatch.id}"]`);
    const cardEl = document.querySelector(`[data-mini-match="${liveMatch.id}"]`);
    if (scoreSpan && cardEl) {
      scoreSpan.textContent = nextScore;
      scoreSpan.classList.remove('score-flip');
      cardEl.classList.remove('goal-flash');
      void scoreSpan.offsetWidth;
      scoreSpan.classList.add('score-flip');
      cardEl.classList.add('goal-flash');
    }
    launchConfetti();
    showToast(
      `هدف مباشر! ${liveMatch.homeTeamAr} ${nextScore} - ${liveMatch.awayScore} ${liveMatch.awayTeamAr}`,
      'تم تحديث لوحة النتائج بحركة Score Flip وإشعار فوري',
      'success'
    );
  });

  document.getElementById('btn-reset-widgets')?.addEventListener('click', () => {
    storage.remove('dashboard_widget_order');
    renderDraggableWidgets();
    showToast('تمت استعادة الترتيب الافتراضي للودجت', '', 'info', 2200);
  });
}

initDashboard();
