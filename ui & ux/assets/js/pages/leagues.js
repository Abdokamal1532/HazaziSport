import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { showToast } from '../core/toast.js';
import { bindSlidingTabs, openModal } from '../core/modal.js';
import { api } from '../services/api.js';

let leagues = [];
let standings = {};
let players = [];
let matches = [];
let activeLeagueId = 'saudi-pro';
let activeTab = 'standings';

async function initLeagues() {
  await mountAdminShell({ activeId: 'leagues', breadcrumbs: [{ label: 'الدوريات والترتيب' }] });
  [leagues, standings, players, matches] = await Promise.all([
    api.getLeagues(), api.getStandings(), api.getPlayers(), api.getMatches()
  ]);

  renderLeagueCards();
  bindSlidingTabs(document.getElementById('league-tabs-nav'), (tab) => {
    activeTab = tab;
    renderTabContent();
  });
  renderTabContent();
}

function renderLeagueCards() {
  const wrap = document.getElementById('leagues-cards');
  wrap.innerHTML = leagues.map((lg) => `
    <article class="card card-hover" data-select-league="${lg.id}" style="padding:var(--sp-4);cursor:pointer;border-color:${lg.id === activeLeagueId ? 'var(--primary)' : 'var(--border)'}">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
        <span style="font-size:26px">${lg.flag}</span>
        <label class="toggle-switch" onclick="event.stopPropagation()">
          <input type="checkbox" data-toggle-lg="${lg.id}" ${lg.active ? 'checked' : ''}>
          <span class="toggle-track"><span class="toggle-thumb"></span></span>
        </label>
      </div>
      <h3 style="font-size:16px;font-weight:800">${lg.nameAr}</h3>
      <div style="font-size:12px;color:var(--muted);margin-top:4px">${lg.countryAr} · <span class="num">${lg.teamsCount}</span> فريقاً · موسم <span class="num">${lg.season}</span></div>
    </article>
  `).join('');

  wrap.querySelectorAll('[data-select-league]').forEach((card) => {
    card.addEventListener('click', () => {
      activeLeagueId = card.dataset.selectLeague;
      renderLeagueCards();
      renderTabContent();
    });
  });

  wrap.querySelectorAll('[data-toggle-lg]').forEach((chk) => {
    chk.addEventListener('change', async () => {
      const lg = leagues.find((l) => l.id === chk.dataset.toggleLg);
      if (!lg) return;
      lg.active = chk.checked;
      await api.saveLeagues(leagues);
      showToast(lg.active ? `تم تفعيل ${lg.nameAr} في الموقع` : `تم إخفاء ${lg.nameAr}`, '', 'info', 2200);
    });
  });
}

function renderTabContent() {
  const panel = document.getElementById('league-tab-panel');
  const rows = standings[activeLeagueId] || [];
  const lgPlayers = players.filter((p) => p.leagueId === activeLeagueId);

  if (activeTab === 'standings') {
    const zoneColor = { ucl: 'var(--accent)', uel: 'var(--warning)', rel: 'var(--danger)', mid: 'transparent' };
    panel.innerHTML = `
      <div class="card" style="padding:var(--sp-4)">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:14px">
          <div style="display:flex;gap:12px;font-size:12px;color:var(--muted);flex-wrap:wrap">
            <span><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:var(--accent)"></i> دوري الأبطال</span>
            <span><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:var(--warning)"></i> الدوري الأوروبي/الآسيوي</span>
            <span><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:var(--danger)"></i> منطقة الهبوط</span>
          </div>
          <span style="font-size:11px;color:var(--muted)">اضغط على أيقونة التعديل لتعديل النقاط يدوياً مع توثيق السبب</span>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>#</th><th>الفريق</th><th>لعب</th><th>فوز</th><th>تعادل</th><th>خسارة</th><th>له</th><th>عليه</th><th>الفارق</th><th>النقاط</th><th>آخر 5</th><th>تعديل</th></tr>
            </thead>
            <tbody>
              ${rows.map((r) => `
                <tr style="box-shadow:inset -4px 0 0 ${zoneColor[r.zone]}">
                  <td class="num" style="font-weight:800">
                    ${r.rank}
                    ${r.trend === 'up' ? '<span style="color:var(--success);font-size:11px">▲</span>' : r.trend === 'down' ? '<span style="color:var(--danger);font-size:11px">▼</span>' : ''}
                  </td>
                  <td><div style="display:flex;align-items:center;gap:10px"><span class="team-crest" style="background:${r.color};width:28px;height:28px;font-size:10px">${r.short}</span><strong>${r.teamAr}</strong></div></td>
                  <td class="num">${r.played}</td><td class="num">${r.won}</td><td class="num">${r.drawn}</td><td class="num">${r.lost}</td>
                  <td class="num">${r.gf}</td><td class="num">${r.ga}</td>
                  <td class="num" style="color:${r.gd >= 0 ? 'var(--success)' : 'var(--danger)'}">${r.gd > 0 ? '+' : ''}${r.gd}</td>
                  <td class="score-num" style="font-size:16px;color:var(--primary)">${r.points}</td>
                  <td><div style="display:flex;gap:4px">${r.form.map((f) => `<span class="form-circle ${f}" style="width:20px;height:20px;font-size:10px">${f === 'W' ? '✔' : f === 'L' ? '✖' : '–'}</span>`).join('')}</div></td>
                  <td><button type="button" class="btn btn-ghost btn-icon" data-edit-rank="${r.teamId}" title="تعديل يدوي مع سبب">${icon('edit-3', 15)}</button></td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    panel.querySelectorAll('[data-edit-rank]').forEach((btn) => {
      btn.addEventListener('click', () => openManualRankEdit(rows.find((r) => r.teamId === btn.dataset.editRank)));
    });
    return;
  }

  if (activeTab === 'scorers' || activeTab === 'assists' || activeTab === 'cards') {
    const key = activeTab === 'scorers' ? 'goals' : activeTab === 'assists' ? 'assists' : 'yellow';
    const colLabel = activeTab === 'scorers' ? 'الأهداف' : activeTab === 'assists' ? 'التمريرات الحاسمة' : 'البطاقات الصفراء';
    const sorted = [...lgPlayers].sort((a, b) => b.stats[key] - a.stats[key]).slice(0, 10);

    panel.innerHTML = `
      <div class="card" style="padding:var(--sp-4)">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>#</th><th>اللاعب</th><th>الفريق</th><th>المركز</th><th>المباريات</th><th>${colLabel}</th><th>التقييم</th></tr></thead>
            <tbody>
              ${sorted.map((p, i) => `
                <tr>
                  <td class="score-num">${i + 1}</td>
                  <td><strong>${p.flag} ${p.nameAr}</strong></td>
                  <td>${p.teamAr}</td>
                  <td><span class="badge badge-finished num">${p.pos}</span></td>
                  <td class="num">${p.stats.apps}</td>
                  <td class="score-num" style="font-size:17px;color:var(--primary)">${p.stats[key]}</td>
                  <td><span class="badge badge-gold num">⭐ ${p.stats.rating}</span></td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    return;
  }

  const lgMatches = matches.filter((m) => m.leagueId === activeLeagueId);
  panel.innerHTML = `
    <div class="card" style="padding:var(--sp-4);display:flex;flex-direction:column;gap:10px">
      ${lgMatches.map((m) => `
        <a href="match-detail.html?id=${m.id}" style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border-subtle)">
          <span class="num" style="font-size:12px;color:var(--muted)">${m.date} · ${m.time}</span>
          <strong style="font-size:14px">${m.homeTeamAr} × ${m.awayTeamAr}</strong>
          <span class="score-num" style="color:var(--primary)">${m.homeScore !== null ? `${m.homeScore} - ${m.awayScore}` : 'قادمة'}</span>
        </a>
      `).join('')}
    </div>
  `;
}

function openManualRankEdit(row) {
  if (!row) return;
  openModal({
    title: `تعديل الترتيب يدوياً — ${row.teamAr}`,
    maxWidth: '440px',
    bodyHtml: `
      <div style="display:flex;flex-direction:column;gap:12px">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
          <div class="form-group"><label class="form-label">النقاط</label><input type="number" class="input num" id="mr-pts" value="${row.points}"></div>
          <div class="form-group"><label class="form-label">فارق الأهداف</label><input type="number" class="input num" id="mr-gd" value="${row.gd}"></div>
        </div>
        <div class="form-group"><label class="form-label">سبب التعديل اليدوي (يُسجّل في سجل العمليات)</label><input type="text" class="input" id="mr-reason" placeholder="مثال: قرار لجنة الانضباط بخصم/إضافة نقاط"></div>
      </div>
    `,
    footerHtml: `<button type="button" class="btn btn-secondary" data-close-modal>إلغاء</button><button type="button" class="btn btn-primary" id="btn-save-rank">حفظ وإعادة الترتيب</button>`,
    onMount(mEl, close) {
      mEl.querySelector('#btn-save-rank').addEventListener('click', async () => {
        const oldPts = row.points;
        const newPts = Number(mEl.querySelector('#mr-pts').value);
        const newGd = Number(mEl.querySelector('#mr-gd').value);
        const reason = mEl.querySelector('#mr-reason').value.trim() || 'تعديل إداري يدوي';
        row.points = newPts;
        row.gd = newGd;
        standings[activeLeagueId].sort((a, b) => b.points - a.points || b.gd - a.gd);
        standings[activeLeagueId].forEach((r, i) => { r.rank = i + 1; });
        await api.saveStandings(standings);
        await api.appendAuditLog({ user: 'أحمد هزازي', actionKey: 'update', actionAr: 'تعديل ترتيب', section: 'الدوريات', target: row.teamAr, before: `${oldPts} نقطة`, after: `${newPts} نقطة (${reason})` });
        close();
        renderTabContent();
        showToast('تم تحديث جدول الترتيب وتوثيق السبب في السجل ✔', '', 'success');
      });
    }
  });
}

initLeagues();
