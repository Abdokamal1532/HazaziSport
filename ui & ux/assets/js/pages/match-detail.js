/**
 * هزازي سبورت — منطق صفحة تفاصيل المباراة (Match Detail — 9 تبويبات تفاعلية + تحرير فوري Inline Edit)
 */

import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { t, pick } from '../core/i18n.js';
import { showToast, launchConfetti } from '../core/toast.js';
import { openModal, bindSlidingTabs } from '../core/modal.js';
import { api } from '../services/api.js';

let match = null;
let allMatches = [];
let allNews = [];
let activeTab = 'overview';
let lineupTeamSide = 'home'; // 'home' | 'away'
let inlineEditSection = null;

async function initMatchDetail() {
  const params = new URLSearchParams(window.location.search);
  const requestedId = params.get('id') || 'm-101';

  [allMatches, allNews] = await Promise.all([api.getMatches(), api.getNews()]);
  match = allMatches.find((m) => m.id === requestedId) || allMatches[0];

  await mountAdminShell({
    activeId: 'match-detail',
    breadcrumbs: [
      { label: 'إدارة المباريات', href: 'matches.html' },
      { label: `${match.homeTeamAr} × ${match.awayTeamAr}` }
    ]
  });

  populateQuickSwitcher();
  renderHeroHeader();
  bindSlidingTabs(document.getElementById('match-tabs-nav'), (tabId) => {
    activeTab = tabId;
    inlineEditSection = null;
    renderActiveTab();
  });
  renderActiveTab();
  bindTopDetailActions();
}

function populateQuickSwitcher() {
  const sel = document.getElementById('quick-match-select');
  if (!sel) return;
  sel.innerHTML = allMatches.slice(0, 14).map((m) => `
    <option value="${m.id}" ${m.id === match.id ? 'selected' : ''}>
      ${m.leagueFlag} ${m.homeTeamAr} × ${m.awayTeamAr} (${m.homeScore !== null ? `${m.homeScore}-${m.awayScore}` : m.time})
    </option>
  `).join('');

  sel.addEventListener('change', () => {
    window.location.href = `match-detail.html?id=${sel.value}`;
  });
}

function renderHeroHeader() {
  const hero = document.getElementById('match-hero-card');
  if (!hero || !match) return;

  const d = match.detail || {};
  const isLive = match.status === 'live';
  const scoreStr = match.homeScore !== null && match.awayScore !== null
    ? `<span id="hero-h-score">${match.homeScore}</span> <span style="opacity:0.45">:</span> <span id="hero-a-score">${match.awayScore}</span>`
    : `<span style="font-size:1.6rem">${match.time}</span>`;

  hero.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
        <span class="badge badge-teal">${match.leagueFlag} ${pick(match, 'leagueName')} · ${d.roundAr || 'الجولة 14'}</span>
        ${match.manualOverride
          ? `<span class="badge badge-gold">✎ معدّلة يدوياً ${!match.allowApiOverwrite ? '· 🔒 محمية من الاستبدال' : ''}</span>`
          : `<span class="badge badge-finished">مصدر: API تلقائي</span>`
        }
      </div>
      <div style="display:flex;align-items:center;gap:8px">
        ${isLive
          ? `<span class="badge badge-live"><span class="live-dot"></span> الدقيقة ${match.minute || 75}' LIVE</span>`
          : `<span class="badge badge-upcoming">${t(`status_${match.status}`)}</span>`
        }
      </div>
    </div>

    <div class="match-hero-scoreboard">
      <div class="hero-team-block">
        <div class="team-crest lg" style="background:${match.homeColor}">${match.homeShort}</div>
        <div>
          <h2 style="font-size:clamp(1.1rem,2.4vw,1.5rem);font-weight:800">${pick(match, 'homeTeam')}</h2>
          <span style="font-size:12px;color:var(--muted)">المضيف · المدرب: ${d.homeCoachAr || '—'}</span>
        </div>
      </div>

      <div class="hero-score-center">
        <div class="hero-score-digits">${scoreStr}</div>
        <span class="num" style="font-size:12px;color:var(--muted)">${match.date} · ${match.time}</span>
      </div>

      <div class="hero-team-block">
        <div class="team-crest lg" style="background:${match.awayColor}">${match.awayShort}</div>
        <div>
          <h2 style="font-size:clamp(1.1rem,2.4vw,1.5rem);font-weight:800">${pick(match, 'awayTeam')}</h2>
          <span style="font-size:12px;color:var(--muted)">الضيف · المدرب: ${d.awayCoachAr || '—'}</span>
        </div>
      </div>
    </div>

    <div class="match-meta-strip">
      <span>🏟️ الملعب: <strong style="color:var(--text)">${pick(match, 'stadium')}</strong></span>
      <span>⚖️ الحكم: <strong style="color:var(--text)">${d.refereeAr || '—'}</strong></span>
      <span>👥 الحضور الجماهيري: <strong class="num" style="color:var(--text)">${d.attendance || '—'}</strong></span>
      <span>🌤️ الطقس: <strong style="color:var(--text)">${d.weatherAr || '—'}</strong></span>
    </div>
  `;
}

function bindTopDetailActions() {
  const syncBtn = document.getElementById('btn-sync-single-match');
  syncBtn?.addEventListener('click', async () => {
    syncBtn.classList.add('is-spinning');
    syncBtn.disabled = true;
    const res = await api.syncFromApi([match.id]);
    syncBtn.classList.remove('is-spinning');
    syncBtn.disabled = false;
    match = await api.getMatchById(match.id);
    renderHeroHeader();
    renderActiveTab();

    if (res.protectedCount > 0) {
      showToast(
        'المباراة محمية بقفل التعديل اليدوي 🔒',
        'لم يتم استبدال بياناتك اليدوية. يمكنك فتح القفل من قسم نظرة عامة إذا أردت.',
        'warning',
        4200
      );
    } else {
      showToast('تمت إعادة جلب بيانات هذه المباراة من الـ API ✔', '', 'success');
    }
  });
}

function renderActiveTab() {
  const panel = document.getElementById('match-tab-panel');
  if (!panel || !match) return;

  const renderers = {
    overview: renderOverviewTab,
    lineups: renderLineupsTab,
    subs: renderSubsTab,
    events: renderEventsTab,
    stats: renderStatsTab,
    h2h: renderH2HTab,
    predictions: renderPredictionsTab,
    related: renderRelatedTab,
    audit: renderAuditTab
  };

  (renderers[activeTab] || renderOverviewTab)(panel);
}

/* ==========================================================================
   التبويب 1: نظرة عامة + التحرير في نفس المكان (Inline Edit)
   ========================================================================== */
function renderOverviewTab(panel) {
  const d = match.detail;
  const isEditing = inlineEditSection === 'overview';

  panel.innerHTML = `
    <div style="display:grid;grid-template-columns:1.3fr 1fr;gap:var(--sp-6)" class="detail-two-col">
      <section class="card">
        <div class="card-header">
          <h3 class="card-title">بيانات المباراة الأساسية والنتيجة</h3>
          <button type="button" class="btn ${isEditing ? 'btn-ghost' : 'btn-secondary'} btn-sm" id="btn-inline-overview">
            ${icon('edit-3', 14)}
            <span>${isEditing ? 'إلغاء التحرير' : 'تعديل في نفس المكان'}</span>
          </button>
        </div>

        ${isEditing ? `
          <form id="inline-overview-form" style="display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-4)">
            <div class="form-group">
              <label class="form-label">أهداف ${match.homeTeamAr}</label>
              <input type="number" min="0" class="input num" id="ov-hs" value="${match.homeScore ?? 0}">
            </div>
            <div class="form-group">
              <label class="form-label">أهداف ${match.awayTeamAr}</label>
              <input type="number" min="0" class="input num" id="ov-as" value="${match.awayScore ?? 0}">
            </div>
            <div class="form-group">
              <label class="form-label">الحالة</label>
              <select class="select" id="ov-status">
                <option value="live" ${match.status === 'live' ? 'selected' : ''}>مباشرة الآن (LIVE)</option>
                <option value="upcoming" ${match.status === 'upcoming' ? 'selected' : ''}>قادمة</option>
                <option value="finished" ${match.status === 'finished' ? 'selected' : ''}>انتهت</option>
                <option value="postponed" ${match.status === 'postponed' ? 'selected' : ''}>مؤجلة</option>
              </select>
            </div>
            <div class="form-group">
              <label class="form-label">الدقيقة الحالية</label>
              <input type="number" min="1" max="125" class="input num" id="ov-min" value="${match.minute || 76}">
            </div>
            <div class="form-group">
              <label class="form-label">الملعب</label>
              <input type="text" class="input" id="ov-stadium" value="${match.stadiumAr}">
            </div>
            <div class="form-group">
              <label class="form-label">حكم الساحة</label>
              <input type="text" class="input" id="ov-ref" value="${d.refereeAr || ''}">
            </div>
            <div style="grid-column:1 / -1;display:flex;align-items:center;justify-content:space-between;padding:10px 12px;border-radius:10px;background:var(--surface-2)">
              <span style="font-size:12px;font-weight:700">السماح للـ API باستبدال هذا التعديل اليدوي لاحقاً</span>
              <label class="toggle-switch">
                <input type="checkbox" id="ov-allow-api" ${match.allowApiOverwrite ? 'checked' : ''}>
                <span class="toggle-track"><span class="toggle-thumb"></span></span>
              </label>
            </div>
            <div style="grid-column:1 / -1;display:flex;justify-content:flex-end;gap:8px">
              <button type="submit" class="btn btn-primary btn-sm">حفظ التعديلات الفورية</button>
            </div>
          </form>
        ` : `
          <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:var(--sp-4)">
            <div style="padding:14px;border-radius:12px;background:var(--surface-2)">
              <div style="font-size:11px;color:var(--muted)">النتيجة المعتمدة</div>
              <div class="score-num" style="font-size:24px;margin-top:4px">${match.homeScore ?? '–'} : ${match.awayScore ?? '–'}</div>
            </div>
            <div style="padding:14px;border-radius:12px;background:var(--surface-2)">
              <div style="font-size:11px;color:var(--muted)">خطة اللعب</div>
              <div class="num" style="font-size:18px;font-weight:800;margin-top:6px">${d.homeFormation} ضد ${d.awayFormation}</div>
            </div>
            <div style="padding:14px;border-radius:12px;background:var(--surface-2)">
              <div style="font-size:11px;color:var(--muted)">حكم الساحة</div>
              <div style="font-size:14px;font-weight:700;margin-top:6px">${d.refereeAr}</div>
            </div>
            <div style="padding:14px;border-radius:12px;background:var(--surface-2)">
              <div style="font-size:11px;color:var(--muted)">سياسة التعارض مع الـ API</div>
              <div style="font-size:13px;font-weight:700;color:${match.allowApiOverwrite ? 'var(--info)' : 'var(--gold)'};margin-top:6px">
                ${match.allowApiOverwrite ? 'الـ API هو المرجع' : '🔒 التعديل اليدوي محمي'}
              </div>
            </div>
          </div>
        `}
      </section>

      <section class="card">
        <div class="card-header">
          <h3 class="card-title">ملخص أبرز أحداث اللقاء</h3>
        </div>
        <div style="display:flex;flex-direction:column;gap:10px">
          ${(d.events || []).slice(0, 5).map((ev) => `
            <div style="display:flex;align-items:center;justify-content:space-between;padding:10px 12px;border-radius:10px;background:var(--surface-2)">
              <div style="display:flex;align-items:center;gap:10px">
                <span class="badge badge-teal num">${ev.minute}'</span>
                <div>
                  <div style="font-weight:700;font-size:13px">${eventEmoji(ev.type)} ${ev.playerAr}</div>
                  <div style="font-size:11px;color:var(--muted)">${ev.noteAr}</div>
                </div>
              </div>
              <span style="font-size:11px;font-weight:700;color:var(--muted)">${ev.team === 'home' ? match.homeTeamAr : match.awayTeamAr}</span>
            </div>
          `).join('')}
        </div>
      </section>
    </div>
  `;

  document.getElementById('btn-inline-overview')?.addEventListener('click', () => {
    inlineEditSection = isEditing ? null : 'overview';
    renderOverviewTab(panel);
  });

  document.getElementById('inline-overview-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const hs = Number(document.getElementById('ov-hs').value);
    const as_ = Number(document.getElementById('ov-as').value);
    const st = document.getElementById('ov-status').value;
    const min = Number(document.getElementById('ov-min').value);
    const stad = document.getElementById('ov-stadium').value.trim();
    const ref = document.getElementById('ov-ref').value.trim();
    const allow = document.getElementById('ov-allow-api').checked;

    match = await api.updateMatch(
      match.id,
      {
        homeScore: hs,
        awayScore: as_,
        status: st,
        minute: min,
        stadiumAr: stad,
        source: 'manual',
        manualOverride: true,
        allowApiOverwrite: allow,
        detail: { ...d, refereeAr: ref }
      },
      {
        at: 'الآن',
        by: 'أحمد هزازي (Inline Edit)',
        fieldAr: 'نظرة عامة والنتيجة',
        before: `${match.homeScore ?? '-'} - ${match.awayScore ?? '-'} · ${match.stadiumAr}`,
        after: `${hs} - ${as_} · ${stad}`
      }
    );

    inlineEditSection = null;
    renderHeroHeader();
    renderOverviewTab(panel);
    showToast('تم حفظ التعديلات في نفس المكان ✔', 'أُضيف السجل تلقائياً في تبويب السجل', 'success');
  });
}

/* ==========================================================================
   التبويب 2: التشكيلة (Lineups) — ملعب كرة قدم تفاعلي + بطاقة اللاعب + الاحتياط
   ========================================================================== */
function renderLineupsTab(panel) {
  const d = match.detail;
  const isHome = lineupTeamSide === 'home';
  const players = isHome ? d.homeLineup : d.awayLineup;
  const bench = isHome ? d.homeBench : d.awayBench;
  const shirtColor = isHome ? match.homeColor : match.awayColor;
  const formation = isHome ? d.homeFormation : d.awayFormation;
  const coach = isHome ? d.homeCoachAr : d.awayCoachAr;

  const nodesHtml = (players || []).map((p, i) => `
    <button type="button" class="pitch-player-node" data-player-idx="${i}" style="left:${p.x}%;top:${p.y}%">
      <div class="pitch-player-shirt" style="background:${shirtColor}">
        ${p.num}
        ${p.goals > 0 ? `<span style="position:absolute;top:-6px;right:-6px;font-size:11px">⚽</span>` : ''}
        ${p.cards?.includes('yellow') ? `<span style="position:absolute;bottom:-4px;left:-5px;width:8px;height:11px;background:#FACC15;border-radius:2px"></span>` : ''}
      </div>
      <span class="pitch-player-label">${p.nameAr}</span>
    </button>
  `).join('');

  panel.innerHTML = `
    <div style="display:grid;grid-template-columns:1.25fr 1fr;gap:var(--sp-6)" class="detail-two-col">
      <section class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">رسم التشكيلة على الملعب (${formation})</h3>
            <p class="card-subtitle">اضغط على أي لاعب فوق أرضية الملعب لعرض بطاقته التفصيلية وتقييمه</p>
          </div>
          <div class="segmented">
            <button type="button" class="seg-btn ${isHome ? 'active' : ''}" data-lineup-side="home">${match.homeTeamAr} (${d.homeFormation})</button>
            <button type="button" class="seg-btn ${!isHome ? 'active' : ''}" data-lineup-side="away">${match.awayTeamAr} (${d.awayFormation})</button>
          </div>
        </div>

        <div class="football-pitch">
          <div class="pitch-lines">
            <div class="pitch-box-top"></div>
            <div class="pitch-midline"></div>
            <div class="pitch-center-circle"></div>
            <div class="pitch-box-bottom"></div>
          </div>
          ${nodesHtml}
        </div>
      </section>

      <section style="display:flex;flex-direction:column;gap:var(--sp-6)">
        <div class="card">
          <div class="card-header">
            <h3 class="card-title">المدير الفني والخطة</h3>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;padding:12px;border-radius:12px;background:var(--surface-2)">
            <div>
              <div style="font-size:11px;color:var(--muted)">المدرب</div>
              <div style="font-size:16px;font-weight:800">${coach}</div>
            </div>
            <span class="badge badge-teal num" style="font-size:14px">${formation}</span>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h3 class="card-title">مقاعد البدلاء (الاحتياط)</h3>
          </div>
          <div style="display:flex;flex-direction:column;gap:8px">
            ${(bench || []).map((b) => `
              <div style="display:flex;align-items:center;justify-content:space-between;padding:9px 12px;border-radius:10px;background:var(--surface-2)">
                <div style="display:flex;align-items:center;gap:10px">
                  <span class="team-crest num" style="width:28px;height:28px;font-size:11px;background:${shirtColor}">${b.num}</span>
                  <strong style="font-size:13px">${b.nameAr}</strong>
                </div>
                <span class="badge badge-finished num">${b.pos}</span>
              </div>
            `).join('')}
          </div>
        </div>
      </section>
    </div>
  `;

  panel.querySelectorAll('[data-lineup-side]').forEach((btn) => {
    btn.addEventListener('click', () => {
      lineupTeamSide = btn.dataset.lineupSide;
      renderLineupsTab(panel);
    });
  });

  panel.querySelectorAll('[data-player-idx]').forEach((node) => {
    node.addEventListener('click', () => {
      const p = players[Number(node.dataset.playerIdx)];
      if (!p) return;
      openModal({
        title: `بطاقة اللاعب — ${p.nameAr}`,
        maxWidth: '400px',
        bodyHtml: `
          <div style="display:flex;align-items:center;gap:16px;padding:14px;border-radius:14px;background:var(--surface-2);margin-bottom:14px">
            <div class="team-crest lg num" style="background:${shirtColor}">${p.num}</div>
            <div>
              <div style="font-size:18px;font-weight:800">${p.nameAr}</div>
              <div style="font-size:12px;color:var(--muted)">${p.nameEn} · المركز: <strong class="num">${p.pos}</strong></div>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;text-align:center">
            <div style="padding:10px;border-radius:10px;background:var(--surface-2)">
              <div style="font-size:11px;color:var(--muted)">التقييم</div>
              <div class="score-num" style="font-size:20px;color:var(--primary)">${p.rating}</div>
            </div>
            <div style="padding:10px;border-radius:10px;background:var(--surface-2)">
              <div style="font-size:11px;color:var(--muted)">الأهداف</div>
              <div class="score-num" style="font-size:20px">${p.goals}</div>
            </div>
            <div style="padding:10px;border-radius:10px;background:var(--surface-2)">
              <div style="font-size:11px;color:var(--muted)">البطاقات</div>
              <div style="font-size:16px;font-weight:700">${p.cards?.length ? '🟨 1' : 'نظيف'}</div>
            </div>
          </div>
        `,
        footerHtml: `<button type="button" class="btn btn-primary btn-sm" data-close-modal>إغلاق</button>`
      });
    });
  });
}

/* ==========================================================================
   التبويب 3: تغييرات التشكيلة (الدقيقة + الساعة الفعلية للتغيير)
   ========================================================================== */
function renderSubsTab(panel) {
  const subs = match.detail.substitutions || [];

  panel.innerHTML = `
    <section class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">الخط الزمني لتغييرات التشكيلة</h3>
          <p class="card-subtitle">يوضّح الدقيقة داخل المباراة مع الساعة الفعلية لحدوث التبديل</p>
        </div>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-add-sub">+ تسجيل تبديل يدوياً</button>
      </div>

      <div class="activity-timeline">
        ${subs.map((s) => `
          <div class="activity-item" style="padding:14px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border-subtle)">
            <span class="activity-dot"></span>
            <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">
              <div style="display:flex;align-items:center;gap:8px">
                <span class="badge badge-teal num">الدقيقة ${s.minute}'</span>
                <span class="badge badge-finished num">🕒 الساعة الفعلية ${s.clock}</span>
                <strong>${s.team === 'home' ? match.homeTeamAr : match.awayTeamAr}</strong>
              </div>
              <span style="font-size:12px;color:var(--muted)">${s.reasonAr}</span>
            </div>
            <div style="margin-top:10px;display:flex;align-items:center;gap:14px;font-size:14px;font-weight:700">
              <span style="color:var(--success)">⬆ دخل: ${s.inAr}</span>
              <span style="color:var(--muted)">⇄</span>
              <span style="color:var(--danger)">⬇ خرج: ${s.outAr}</span>
            </div>
          </div>
        `).join('')}
      </div>
    </section>
  `;

  document.getElementById('btn-add-sub')?.addEventListener('click', () => {
    openModal({
      title: 'إضافة تبديل جديد للتشكيلة',
      maxWidth: '440px',
      bodyHtml: `
        <div style="display:flex;flex-direction:column;gap:12px">
          <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">
            <div class="form-group"><label class="form-label">الفريق</label>
              <select class="select" id="sub-team"><option value="home">${match.homeTeamAr}</option><option value="away">${match.awayTeamAr}</option></select>
            </div>
            <div class="form-group"><label class="form-label">الدقيقة</label><input type="number" class="input num" id="sub-min" value="79"></div>
            <div class="form-group"><label class="form-label">الساعة الفعلية</label><input type="time" class="input num" id="sub-clock" value="21:36"></div>
          </div>
          <div class="form-group"><label class="form-label">اللاعب الداخل ⬆</label><input type="text" class="input" id="sub-in" placeholder="اسم اللاعب البديل"></div>
          <div class="form-group"><label class="form-label">اللاعب الخارج ⬇</label><input type="text" class="input" id="sub-out" placeholder="اسم اللاعب المستبدل"></div>
        </div>
      `,
      footerHtml: `<button type="button" class="btn btn-primary" id="btn-save-sub">حفظ التبديل</button>`,
      onMount(mEl, close) {
        mEl.querySelector('#btn-save-sub').addEventListener('click', async () => {
          const inAr = mEl.querySelector('#sub-in').value.trim() || 'لاعب بديل';
          const outAr = mEl.querySelector('#sub-out').value.trim() || 'لاعب أساسي';
          const nextSubs = [
            ...subs,
            {
              minute: Number(mEl.querySelector('#sub-min').value) || 80,
              clock: mEl.querySelector('#sub-clock').value || '21:40',
              team: mEl.querySelector('#sub-team').value,
              inAr,
              outAr,
              reasonAr: 'تبديل مضاف يدوياً'
            }
          ];
          match = await api.updateMatch(
            match.id,
            { source: 'manual', manualOverride: true, detail: { ...match.detail, substitutions: nextSubs } },
            { at: 'الآن', by: 'أحمد هزازي', fieldAr: 'تغييرات التشكيلة', before: `${subs.length} تبديلات`, after: `إضافة تبديل: ${inAr} بدل ${outAr}` }
          );
          close();
          renderSubsTab(panel);
          showToast('تم تسجيل التبديل في الخط الزمني', '', 'success');
        });
      }
    });
  });
}

/* ==========================================================================
   التبويب 4: الأحداث (أهداف، بطاقات، ركلات جزاء، VAR بخط زمني أفقي)
   ========================================================================== */
function eventEmoji(type) {
  const m = { goal: '⚽', penalty_goal: '🥅', yellow: '🟨', red: '🟥', sub: '⇄', var: '📺' };
  return m[type] || '•';
}

function renderEventsTab(panel) {
  const evs = match.detail.events || [];

  const pins = evs.map((ev) => {
    const pct = Math.min(96, Math.max(4, (ev.minute / 90) * 100));
    return `
      <div class="horiz-event-pin" style="left:${pct}%" title="${ev.minute}' — ${ev.playerAr} (${ev.noteAr})">
        ${eventEmoji(ev.type)}
      </div>
    `;
  }).join('');

  panel.innerHTML = `
    <section class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">الخط الزمني الأفقي وتفاصيل الأحداث</h3>
          <p class="card-subtitle">الأهداف، البطاقات الملونة، التبديلات، ركلات الجزاء ومراجعات VAR</p>
        </div>
        <button type="button" class="btn btn-primary btn-sm" id="btn-add-event">+ إضافة حدث مباشر</button>
      </div>

      <div class="horiz-events-track" dir="ltr">
        <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--muted)" class="num">
          <span>0' البداية</span>
          <span>45' استراحة الشوطين</span>
          <span>90' النهاية</span>
        </div>
        <div class="horiz-bar-line">${pins}</div>
      </div>

      <div style="display:flex;flex-direction:column;gap:10px">
        ${evs.map((ev) => `
          <div style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border-subtle)">
            <div style="display:flex;align-items:center;gap:12px">
              <span class="score-num" style="font-size:16px;color:var(--primary);min-width:36px">${ev.minute}'</span>
              <span style="font-size:20px">${eventEmoji(ev.type)}</span>
              <div>
                <div style="font-weight:800;font-size:14px">${ev.playerAr} ${ev.assistAr ? `<span style="font-weight:500;font-size:12px;color:var(--muted)">(صناعة: ${ev.assistAr})</span>` : ''}</div>
                <div style="font-size:12px;color:var(--muted)">${ev.noteAr}</div>
              </div>
            </div>
            <span class="badge ${ev.team === 'home' ? 'badge-teal' : 'badge-gold'}">${ev.team === 'home' ? match.homeTeamAr : match.awayTeamAr}</span>
          </div>
        `).join('')}
      </div>
    </section>
  `;

  document.getElementById('btn-add-event')?.addEventListener('click', () => {
    openModal({
      title: 'تسجيل حدث جديد في المباراة',
      maxWidth: '440px',
      bodyHtml: `
        <div style="display:flex;flex-direction:column;gap:12px">
          <div style="display:grid;grid-template-columns:1fr 1fr 0.8fr;gap:8px">
            <div class="form-group"><label class="form-label">النوع</label>
              <select class="select" id="ev-type">
                <option value="goal">⚽ هدف</option>
                <option value="penalty_goal">🥅 هدف ركلة جزاء</option>
                <option value="yellow">🟨 بطاقة صفراء</option>
                <option value="red">🟥 بطاقة حمراء</option>
                <option value="var">📺 قرار VAR</option>
              </select>
            </div>
            <div class="form-group"><label class="form-label">الفريق</label>
              <select class="select" id="ev-team"><option value="home">${match.homeTeamAr}</option><option value="away">${match.awayTeamAr}</option></select>
            </div>
            <div class="form-group"><label class="form-label">الدقيقة</label><input type="number" class="input num" id="ev-min" value="82"></div>
          </div>
          <div class="form-group"><label class="form-label">اسم اللاعب</label><input type="text" class="input" id="ev-player" placeholder="مثال: سالم الدوسري"></div>
          <div class="form-group"><label class="form-label">وصف مختصر</label><input type="text" class="input" id="ev-note" placeholder="مثال: تسديدة مقوسة رائعة"></div>
        </div>
      `,
      footerHtml: `<button type="button" class="btn btn-primary" id="btn-save-ev">إضافة الحدث</button>`,
      onMount(mEl, close) {
        mEl.querySelector('#btn-save-ev').addEventListener('click', async () => {
          const tp = mEl.querySelector('#ev-type').value;
          const tm = mEl.querySelector('#ev-team').value;
          const playerAr = mEl.querySelector('#ev-player').value.trim() || 'لاعب الفريق';
          const nextEvs = [
            ...evs,
            {
              minute: Number(mEl.querySelector('#ev-min').value) || 85,
              type: tp,
              team: tm,
              playerAr,
              assistAr: '',
              noteAr: mEl.querySelector('#ev-note').value.trim() || 'حدث مضاف يدوياً'
            }
          ];

          const scorePatch = {};
          if (tp === 'goal' || tp === 'penalty_goal') {
            if (tm === 'home') scorePatch.homeScore = (match.homeScore || 0) + 1;
            else scorePatch.awayScore = (match.awayScore || 0) + 1;
            launchConfetti();
          }

          match = await api.updateMatch(
            match.id,
            { ...scorePatch, source: 'manual', manualOverride: true, detail: { ...match.detail, events: nextEvs } },
            { at: 'الآن', by: 'أحمد هزازي', fieldAr: 'أحداث المباراة', before: `${evs.length} أحداث`, after: `${eventEmoji(tp)} ${playerAr}` }
          );
          close();
          renderHeroHeader();
          renderEventsTab(panel);
          showToast('تمت إضافة الحدث وتحديث المباراة ✔', '', 'success');
        });
      }
    });
  });
}

/* ==========================================================================
   التبويب 5: الإحصائيات المتقابلة + التحرير المباشر (Inline Edit)
   ========================================================================== */
function renderStatsTab(panel) {
  const stats = match.detail.stats || [];
  const isEditing = inlineEditSection === 'stats';

  panel.innerHTML = `
    <section class="card">
      <div class="card-header">
        <h3 class="card-title">مقارنة الإحصائيات المتقابلة</h3>
        <button type="button" class="btn ${isEditing ? 'btn-ghost' : 'btn-secondary'} btn-sm" id="btn-edit-stats-inline">
          ${icon('edit-3', 14)}
          <span>${isEditing ? 'إلغاء' : 'تعديل الأرقام في نفس المكان'}</span>
        </button>
      </div>

      ${isEditing ? `
        <form id="stats-inline-form" style="display:flex;flex-direction:column;gap:12px">
          ${stats.map((s, idx) => `
            <div style="display:grid;grid-template-columns:100px 1fr 100px;align-items:center;gap:12px">
              <input type="number" min="0" class="input num" data-stat-h="${idx}" value="${s.home}" style="text-align:center">
              <div style="text-align:center;font-weight:700">${s.labelAr}</div>
              <input type="number" min="0" class="input num" data-stat-a="${idx}" value="${s.away}" style="text-align:center">
            </div>
          `).join('')}
          <div style="display:flex;justify-content:flex-end;margin-top:8px">
            <button type="submit" class="btn btn-primary btn-sm">حفظ الإحصائيات</button>
          </div>
        </form>
      ` : `
        <div style="display:flex;flex-direction:column;gap:10px">
          ${stats.map((s) => {
            const total = (s.home + s.away) || 1;
            const hPct = Math.round((s.home / total) * 100);
            const aPct = 100 - hPct;
            return `
              <div class="stat-compare-row">
                <div style="display:flex;align-items:center;justify-content:space-between;font-size:14px">
                  <strong class="score-num" style="color:var(--primary)">${s.home}</strong>
                  <span style="font-weight:700;color:var(--muted)">${pick(s, 'label')}</span>
                  <strong class="score-num" style="color:var(--accent)">${s.away}</strong>
                </div>
                <div class="stat-dual-bar">
                  <div style="width:${hPct}%;background:var(--primary);border-radius:999px;transition:width 600ms var(--ease)"></div>
                  <div style="width:${aPct}%;background:var(--accent);border-radius:999px;transition:width 600ms var(--ease)"></div>
                </div>
              </div>
            `;
          }).join('')}
        </div>
      `}
    </section>
  `;

  document.getElementById('btn-edit-stats-inline')?.addEventListener('click', () => {
    inlineEditSection = isEditing ? null : 'stats';
    renderStatsTab(panel);
  });

  document.getElementById('stats-inline-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const nextStats = stats.map((s, idx) => ({
      ...s,
      home: Number(panel.querySelector(`[data-stat-h="${idx}"]`).value) || 0,
      away: Number(panel.querySelector(`[data-stat-a="${idx}"]`).value) || 0
    }));
    match = await api.updateMatch(
      match.id,
      { source: 'manual', manualOverride: true, detail: { ...match.detail, stats: nextStats } },
      { at: 'الآن', by: 'أحمد هزازي (Inline Edit)', fieldAr: 'إحصائيات المباراة', before: `استحواذ ${stats[0]?.home}%`, after: `استحواذ ${nextStats[0]?.home}%` }
    );
    inlineEditSection = null;
    renderStatsTab(panel);
    showToast('تم تحديث إحصائيات المباراة يدوياً ✔', '', 'success');
  });
}

/* ==========================================================================
   التبويب 6: المواجهات السابقة (H2H) وآخر 5 مباريات بدوائر ملونة (✔ ✖ –)
   ========================================================================== */
function renderFormCircles(arr = []) {
  const sym = { W: '✔', L: '✖', D: '–' };
  return arr.map((r) => `<span class="form-circle ${r}">${sym[r] || '–'}</span>`).join('');
}

function renderH2HTab(panel) {
  const h = match.detail.h2h;

  panel.innerHTML = `
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-6)" class="detail-two-col">
      <section class="card">
        <div class="card-header"><h3 class="card-title">تاريخ المواجهات المباشرة (H2H)</h3></div>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;text-align:center;margin-block-end:var(--sp-6)">
          <div style="padding:14px;border-radius:12px;background:var(--primary-soft)">
            <div class="score-num" style="font-size:28px;color:var(--primary)">${h.homeWins}</div>
            <div style="font-size:12px;font-weight:700">فوز ${match.homeTeamAr}</div>
          </div>
          <div style="padding:14px;border-radius:12px;background:var(--surface-2)">
            <div class="score-num" style="font-size:28px">${h.draws}</div>
            <div style="font-size:12px;color:var(--muted)">تعادل</div>
          </div>
          <div style="padding:14px;border-radius:12px;background:var(--accent-soft)">
            <div class="score-num" style="font-size:28px;color:var(--accent)">${h.awayWins}</div>
            <div style="font-size:12px;font-weight:700">فوز ${match.awayTeamAr}</div>
          </div>
        </div>

        <div style="display:flex;flex-direction:column;gap:8px">
          ${h.lastMeetings.map((m) => `
            <div style="display:flex;align-items:center;justify-content:space-between;padding:10px 14px;border-radius:10px;background:var(--surface-2)">
              <span class="num" style="font-size:12px;color:var(--muted)">${m.date} · ${m.comp}</span>
              <span class="score-num" style="font-size:15px">${match.homeTeamAr} ${m.score} ${match.awayTeamAr}</span>
            </div>
          `).join('')}
        </div>
      </section>

      <section class="card">
        <div class="card-header"><h3 class="card-title">سلسلة آخر 5 مباريات لكل فريق</h3></div>
        <div style="display:flex;flex-direction:column;gap:20px">
          <div style="padding:16px;border-radius:14px;background:var(--surface-2);display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px">
            <strong>${match.homeTeamAr}</strong>
            <div style="display:flex;gap:8px">${renderFormCircles(h.homeForm)}</div>
          </div>
          <div style="padding:16px;border-radius:14px;background:var(--surface-2);display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px">
            <strong>${match.awayTeamAr}</strong>
            <div style="display:flex;gap:8px">${renderFormCircles(h.awayForm)}</div>
          </div>
        </div>
      </section>
    </div>
  `;
}

/* ==========================================================================
   التبويب 7: التوقعات وأرقام الاحتمالات
   ========================================================================== */
function renderPredictionsTab(panel) {
  const p = match.detail.predictions;
  panel.innerHTML = `
    <section class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">توقعات الجمهور ونسب الاحتمالات</h3>
          <p class="card-subtitle">إجمالي الأصوات المشاركة: <strong class="num">${p.votesTotal.toLocaleString('en-US')}</strong> صوت</p>
        </div>
      </div>

      <div class="stat-dual-bar" style="height:18px;margin-block:14px">
        <div style="width:${p.homeWinPct}%;background:var(--primary)"></div>
        <div style="width:${p.drawPct}%;background:var(--gold)"></div>
        <div style="width:${p.awayWinPct}%;background:var(--accent)"></div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:var(--sp-4);margin-top:var(--sp-4);text-align:center">
        <div style="padding:18px;border-radius:14px;background:var(--surface-2);border:1px solid var(--border)">
          <div style="font-size:13px;color:var(--muted)">فوز ${match.homeTeamAr}</div>
          <div class="score-num" style="font-size:28px;color:var(--primary);margin-block:4px">${p.homeWinPct}%</div>
          <span class="badge badge-teal num">معامل: ${p.oddsHome}</span>
        </div>
        <div style="padding:18px;border-radius:14px;background:var(--surface-2);border:1px solid var(--border)">
          <div style="font-size:13px;color:var(--muted)">التعادل</div>
          <div class="score-num" style="font-size:28px;color:var(--gold);margin-block:4px">${p.drawPct}%</div>
          <span class="badge badge-gold num">معامل: ${p.oddsDraw}</span>
        </div>
        <div style="padding:18px;border-radius:14px;background:var(--surface-2);border:1px solid var(--border)">
          <div style="font-size:13px;color:var(--muted)">فوز ${match.awayTeamAr}</div>
          <div class="score-num" style="font-size:28px;color:var(--accent);margin-block:4px">${p.awayWinPct}%</div>
          <span class="badge badge-upcoming num">معامل: ${p.oddsAway}</span>
        </div>
      </div>
    </section>
  `;
}

/* ==========================================================================
   التبويب 8: المحتوى المرتبط (الأخبار + روابط البث)
   ========================================================================== */
function renderRelatedTab(panel) {
  const rel = match.detail.relatedContent || { streams: [], newsIds: [] };
  const linkedNews = allNews.slice(0, 3);

  panel.innerHTML = `
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-6)" class="detail-two-col">
      <section class="card">
        <div class="card-header"><h3 class="card-title">روابط البث والتغطية الحية</h3></div>
        <div style="display:flex;flex-direction:column;gap:10px">
          ${rel.streams.map((st) => `
            <div style="padding:12px 14px;border-radius:12px;background:var(--surface-2);display:flex;align-items:center;justify-content:space-between;gap:10px">
              <div>
                <div style="font-weight:700;font-size:13px">${st.titleAr}</div>
                <div class="num" style="font-size:11px;color:var(--muted)" dir="ltr">${st.url}</div>
              </div>
              <span class="badge badge-success">${st.status}</span>
            </div>
          `).join('')}
        </div>
      </section>

      <section class="card">
        <div class="card-header"><h3 class="card-title">الأخبار المرتبطة بالمباراة</h3></div>
        <div style="display:flex;flex-direction:column;gap:10px">
          ${linkedNews.map((n) => `
            <div style="padding:12px;border-radius:12px;background:var(--surface-2);display:flex;align-items:center;justify-content:space-between;gap:10px">
              <div>
                <div style="font-weight:700;font-size:13px">${n.titleAr}</div>
                <div style="font-size:11px;color:var(--muted)">${n.authorAr} · <span class="num">${n.views.toLocaleString('en-US')}</span> مشاهدة</div>
              </div>
              <span class="badge badge-teal">${n.categoryAr}</span>
            </div>
          `).join('')}
        </div>
      </section>
    </div>
  `;
}

/* ==========================================================================
   التبويب 9: السجل (كل تعديلات هذه المباراة — قبل / بعد)
   ========================================================================== */
function renderAuditTab(panel) {
  const logs = match.detail.auditHistory || [];

  panel.innerHTML = `
    <section class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">سجل تعديلات المباراة (Audit Diff — قبل / بعد)</h3>
          <p class="card-subtitle">سجل شفاف للقراءة فقط يوثّق كل تعديل يدوي أو مزامنة تلقائية</p>
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>التوقيت</th>
              <th>المستخدم / المصدر</th>
              <th>القسم المعدَّل</th>
              <th>القيمة السابقة (قبل)</th>
              <th>القيمة الجديدة (بعد)</th>
            </tr>
          </thead>
          <tbody>
            ${logs.map((lg) => `
              <tr>
                <td class="num" style="font-size:12px;color:var(--muted)">${lg.at}</td>
                <td style="font-weight:700">${lg.by}</td>
                <td>${lg.fieldAr}</td>
                <td><span class="badge badge-cancelled">${lg.before}</span></td>
                <td><span class="badge badge-success">${lg.after}</span></td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </section>
  `;
}

initMatchDetail();
