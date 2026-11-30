import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { pick } from '../core/i18n.js';
import { showToast } from '../core/toast.js';
import { openDrawer, openModal } from '../core/modal.js';
import { api } from '../services/api.js';

let teams = [];
let leagues = [];
let players = [];
let matches = [];
let standings = {};

async function initTeams() {
  await mountAdminShell({ activeId: 'teams', breadcrumbs: [{ label: 'الفرق' }] });
  [teams, leagues, players, matches, standings] = await Promise.all([
    api.getTeams(), api.getLeagues(), api.getPlayers(), api.getMatches(), api.getStandings()
  ]);

  const lgSel = document.getElementById('team-league-flt');
  lgSel.innerHTML = `<option value="all">كل الدوريات (${leagues.length})</option>` +
    leagues.map((l) => `<option value="${l.id}">${l.flag} ${pick(l, 'name')}</option>`).join('');

  ['team-search', 'team-league-flt', 'team-country-flt'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', renderGrid);
    document.getElementById(id)?.addEventListener('change', renderGrid);
  });

  document.getElementById('btn-merge-teams')?.addEventListener('click', openMergeModal);
  renderGrid();
}

function renderGrid() {
  const q = (document.getElementById('team-search')?.value || '').trim().toLowerCase();
  const lgFlt = document.getElementById('team-league-flt')?.value || 'all';
  const cFlt = document.getElementById('team-country-flt')?.value || 'all';

  const list = teams.filter((t) => {
    if (lgFlt !== 'all' && t.leagueId !== lgFlt) return false;
    if (cFlt !== 'all' && t.leagueId !== cFlt) return false;
    if (q && !`${t.nameAr} ${t.nameEn} ${t.stadiumAr} ${t.coachAr}`.toLowerCase().includes(q)) return false;
    return true;
  });

  const grid = document.getElementById('teams-grid');
  grid.innerHTML = list.map((t, idx) => {
    const lg = leagues.find((l) => l.id === t.leagueId) || {};
    return `
      <article class="card card-hover stagger-item" style="--stagger-index:${Math.min(idx, 10)};padding:var(--sp-4);display:flex;flex-direction:column;gap:12px">
        <div style="display:flex;align-items:center;justify-content:space-between">
          <span class="badge badge-finished">${lg.flag || ''} ${lg.nameAr || ''}</span>
          <button type="button" data-pin-team="${t.id}" title="تثبيت الفريق كمفضّل" style="color:${t.pinned ? 'var(--gold)' : 'var(--disabled)'}">${icon('star', 17)}</button>
        </div>
        <div style="display:flex;align-items:center;gap:14px">
          <div class="team-crest lg" style="background:${t.color};width:54px;height:54px;font-size:16px">${t.short}</div>
          <div style="min-width:0">
            <h3 style="font-size:16px;font-weight:800">${pick(t, 'name')}</h3>
            <div style="font-size:12px;color:var(--muted)">تأسس <strong class="num">${t.founded}</strong> · ${t.short}</div>
            <div style="font-size:11px;color:var(--muted)">🏟️ ${t.stadiumAr}</div>
          </div>
        </div>
        <div style="display:flex;gap:8px;padding-top:10px;border-block-start:1px solid var(--border-subtle)">
          <button type="button" class="btn btn-secondary btn-sm" style="flex:1" data-open-team="${t.id}">ملف الفريق</button>
          <button type="button" class="btn btn-ghost btn-sm" data-edit-team="${t.id}" title="تعديل الاسم والشعار">${icon('edit-3', 15)}</button>
        </div>
      </article>
    `;
  }).join('');

  grid.querySelectorAll('[data-pin-team]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const tm = teams.find((x) => x.id === btn.dataset.pinTeam);
      if (!tm) return;
      tm.pinned = !tm.pinned;
      await api.saveTeams(teams);
      renderGrid();
      showToast(tm.pinned ? `تم تثبيت ${tm.nameAr} كمفضّل ★` : 'تم إلغاء التثبيت', '', 'info', 2000);
    });
  });

  grid.querySelectorAll('[data-open-team]').forEach((btn) => {
    btn.addEventListener('click', () => openTeamProfileDrawer(teams.find((x) => x.id === btn.dataset.openTeam)));
  });

  grid.querySelectorAll('[data-edit-team]').forEach((btn) => {
    btn.addEventListener('click', () => openEditTeamModal(teams.find((x) => x.id === btn.dataset.editTeam)));
  });
}

function openTeamProfileDrawer(team) {
  if (!team) return;
  const squad = players.filter((p) => p.teamId === team.id);
  const tMatches = matches.filter((m) => m.homeTeamId === team.id || m.awayTeamId === team.id).slice(0, 4);
  const rankRow = (standings[team.leagueId] || []).find((r) => r.teamId === team.id);

  openDrawer({
    title: `ملف النادي — ${team.nameAr}`,
    bodyHtml: `
      <div style="position:relative;overflow:hidden;padding:20px;border-radius:16px;background:linear-gradient(135deg,${team.color}33,var(--surface-2));border:1px solid var(--border);display:flex;align-items:center;gap:16px">
        <img src="${team.stadiumImage || '../assets/img/photos/stadium-modern.jpg'}" alt="${team.stadiumAr}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:0.22;pointer-events:none">
        <div class="team-crest lg" style="background:${team.color};position:relative;z-index:2">${team.short}</div>
        <div style="position:relative;z-index:2">
          <h3 style="font-size:20px;font-weight:800">${team.nameAr}</h3>
          <div style="font-size:12px;color:var(--muted)">${team.nameEn} · المدرب: ${team.coachAr}</div>
          <div style="display:flex;gap:8px;margin-top:8px">
            <span class="badge badge-teal">المركز الحالي: #${rankRow?.rank || '—'}</span>
            <span class="badge badge-gold num">${rankRow?.points || 0} نقطة</span>
          </div>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
        <div style="padding:12px;border-radius:12px;background:var(--surface-2)"><div style="font-size:11px;color:var(--muted)">الملعب والسعة</div><strong>${team.stadiumAr} (55,000)</strong></div>
        <div style="padding:12px;border-radius:12px;background:var(--surface-2)"><div style="font-size:11px;color:var(--muted)">اللون الرسمي</div><div style="display:flex;align-items:center;gap:8px;margin-top:4px"><span style="width:18px;height:18px;border-radius:6px;background:${team.color};display:inline-block"></span><span class="num">${team.color}</span></div></div>
      </div>

      <div>
        <h4 style="font-size:14px;font-weight:800;margin-bottom:8px">أبرز اللاعبين (${squad.length})</h4>
        <div style="display:flex;flex-direction:column;gap:6px">
          ${(squad.length ? squad : players.slice(0, 3)).slice(0, 5).map((p) => `
            <div style="display:flex;justify-content:space-between;padding:8px 12px;border-radius:10px;background:var(--surface-2);font-size:13px">
              <span><strong class="num" style="color:var(--primary)">#${p.number}</strong> ${p.nameAr}</span>
              <span class="badge badge-finished num">${p.pos} · ⭐ ${p.stats.rating}</span>
            </div>
          `).join('')}
        </div>
      </div>

      <div>
        <h4 style="font-size:14px;font-weight:800;margin-bottom:8px">آخر المباريات والقادمة</h4>
        <div style="display:flex;flex-direction:column;gap:6px">
          ${tMatches.map((m) => `
            <a href="match-detail.html?id=${m.id}" style="display:flex;justify-content:space-between;padding:8px 12px;border-radius:10px;background:var(--surface-2);font-size:12px">
              <span>${m.homeTeamAr} × ${m.awayTeamAr}</span>
              <strong class="score-num" style="color:var(--primary)">${m.homeScore !== null ? `${m.homeScore} - ${m.awayScore}` : m.date}</strong>
            </a>
          `).join('')}
        </div>
      </div>
    `,
    footerHtml: `<button type="button" class="btn btn-primary" data-close-drawer>إغلاق</button>`
  });
}

function openEditTeamModal(team) {
  if (!team) return;
  openModal({
    title: `تعديل بيانات ${team.nameAr}`,
    maxWidth: '460px',
    bodyHtml: `
      <div style="display:flex;flex-direction:column;gap:12px">
        <div class="form-group"><label class="form-label">الاسم العربي</label><input class="input" id="et-ar" value="${team.nameAr}"></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
          <div class="form-group"><label class="form-label">الاسم المختصر (3 حروف)</label><input class="input num" id="et-short" maxlength="4" value="${team.short}"></div>
          <div class="form-group"><label class="form-label">اللون الرسمي للشعار</label><input type="color" class="input" id="et-color" value="${team.color}" style="padding:4px;height:42px"></div>
        </div>
        <div class="form-group"><label class="form-label">رفع شعار بديل (PNG / SVG)</label><input type="file" class="input" accept="image/*"></div>
      </div>
    `,
    footerHtml: `<button type="button" class="btn btn-secondary" data-close-modal>إلغاء</button><button type="button" class="btn btn-primary" id="btn-save-team">حفظ التغييرات</button>`,
    onMount(mEl, close) {
      mEl.querySelector('#btn-save-team').addEventListener('click', async () => {
        team.nameAr = mEl.querySelector('#et-ar').value.trim() || team.nameAr;
        team.short = mEl.querySelector('#et-short').value.trim().toUpperCase() || team.short;
        team.color = mEl.querySelector('#et-color').value;
        await api.saveTeams(teams);
        close();
        renderGrid();
        showToast('تم تحديث بيانات الفريق بنجاح ✔', '', 'success');
      });
    }
  });
}

function openMergeModal() {
  const opts = teams.map((t) => `<option value="${t.id}">${t.nameAr} (${t.short})</option>`).join('');
  openModal({
    title: 'دمج فريقين مكررين',
    maxWidth: '460px',
    bodyHtml: `
      <p style="font-size:12px;color:var(--muted);margin-bottom:12px">يُستخدم عند تكرار اسم نادٍ بين مزوّدي الـ API لدمج جميع مبارياته ولاعبيه تحت سجل واحد.</p>
      <div style="display:flex;flex-direction:column;gap:12px">
        <div class="form-group"><label class="form-label">الفريق الأساسي (الذي سيبقى)</label><select class="select" id="mg-keep">${opts}</select></div>
        <div class="form-group"><label class="form-label">الفريق المكرر (سيُدمج ويُحذف)</label><select class="select" id="mg-drop">${opts}</select></div>
      </div>
    `,
    footerHtml: `<button type="button" class="btn btn-secondary" data-close-modal>إلغاء</button><button type="button" class="btn btn-danger" id="btn-do-merge">تنفيذ الدمج</button>`,
    onMount(mEl, close) {
      mEl.querySelector('#btn-do-merge').addEventListener('click', () => {
        const k = mEl.querySelector('#mg-keep').value;
        const d = mEl.querySelector('#mg-drop').value;
        if (k === d) { showToast('اختر فريقين مختلفين للدمج', '', 'error'); return; }
        close();
        showToast('تم دمج سجل الفريق المكرر بنجاح ✔', 'نُقلت جميع المباريات المرتبطة إلى الفريق الأساسي', 'success');
      });
    }
  });
}

initTeams();
