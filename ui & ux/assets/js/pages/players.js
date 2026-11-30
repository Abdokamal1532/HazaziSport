import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { showToast } from '../core/toast.js';
import { openDrawer, openModal } from '../core/modal.js';
import { renderRadarChart } from '../components/chart.js';
import { exportToCsv } from '../components/table.js';
import { api } from '../services/api.js';

let players = [];
let viewMode = 'cards';

async function initPlayers() {
  await mountAdminShell({ activeId: 'players', breadcrumbs: [{ label: 'اللاعبون' }] });
  players = await api.getPlayers();

  document.querySelectorAll('[data-pview]').forEach((b) => {
    b.addEventListener('click', () => {
      document.querySelectorAll('[data-pview]').forEach((x) => x.classList.remove('active'));
      b.classList.add('active');
      viewMode = b.dataset.pview;
      render();
    });
  });

  ['p-search', 'p-pos', 'p-star'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', render);
    document.getElementById(id)?.addEventListener('change', render);
  });

  document.getElementById('btn-export-players')?.addEventListener('click', () => {
    const list = getFiltered();
    exportToCsv('hazazi-players.csv', ['الاسم', 'الفريق', 'المركز', 'الرقم', 'العمر', 'الأهداف', 'التقييم'],
      list.map((p) => [p.nameAr, p.teamAr, p.pos, p.number, p.age, p.stats.goals, p.stats.rating]));
    showToast('تم تصدير قائمة اللاعبين CSV ✔', '', 'success');
  });

  render();
}

function getFiltered() {
  const q = (document.getElementById('p-search')?.value || '').trim().toLowerCase();
  const pos = document.getElementById('p-pos')?.value || 'all';
  const star = document.getElementById('p-star')?.value || 'all';

  return players.filter((p) => {
    if (pos !== 'all' && p.pos !== pos) return false;
    if (star === 'star' && !p.isStar) return false;
    if (q && !`${p.nameAr} ${p.nameEn} ${p.teamAr} ${p.nationalityAr}`.toLowerCase().includes(q)) return false;
    return true;
  });
}

function render() {
  const list = getFiltered();
  const box = document.getElementById('players-container');

  if (viewMode === 'table') {
    box.innerHTML = `
      <div class="table-wrap">
        <table class="data-table responsive-cards">
          <thead><tr><th>اللاعب</th><th>الفريق</th><th>المركز</th><th>الرقم</th><th>الجنسية</th><th>العمر</th><th>الأهداف</th><th>التقييم</th><th>إجراء</th></tr></thead>
          <tbody>
            ${list.slice(0, 30).map((p) => `
              <tr>
                <td data-label="اللاعب"><strong>${p.isStar ? '★ ' : ''}${p.nameAr}</strong></td>
                <td data-label="الفريق">${p.teamAr}</td>
                <td data-label="المركز"><span class="badge badge-teal num">${p.pos}</span></td>
                <td data-label="الرقم" class="score-num">#${p.number}</td>
                <td data-label="الجنسية">${p.flag} ${p.nationalityAr}</td>
                <td data-label="العمر" class="num">${p.age}</td>
                <td data-label="الأهداف" class="score-num">${p.stats.goals}</td>
                <td data-label="التقييم"><span class="badge badge-gold num">⭐ ${p.stats.rating}</span></td>
                <td data-label="إجراء"><button type="button" class="btn btn-secondary btn-sm" data-open-player="${p.id}">الملف</button></td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    `;
  } else {
    box.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:var(--sp-4)">
        ${list.slice(0, 24).map((p) => `
          <article class="card card-hover" style="padding:var(--sp-4);position:relative;overflow:hidden;background:linear-gradient(155deg,${p.teamColor}22,var(--surface) 60%)">
            <span class="score-num" style="position:absolute;top:-8px;inset-inline-end:12px;font-size:84px;opacity:0.08;pointer-events:none">${p.number}</span>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px">
              <span class="badge badge-teal num">${p.pos} · #${p.number}</span>
              <button type="button" data-star-player="${p.id}" style="color:${p.isStar ? 'var(--gold)' : 'var(--disabled)'}">${icon('star', 17)}</button>
            </div>
            <div style="display:flex;align-items:center;gap:12px;margin-bottom:12px">
              <img src="${p.photo || '../assets/img/photos/player-portrait.jpg'}" alt="${p.nameAr}" loading="lazy" style="width:52px;height:52px;border-radius:50%;object-fit:cover;border:2px solid var(--primary);flex-shrink:0">
              <div style="min-width:0">
                <h3 style="font-size:16px;font-weight:800;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${p.nameAr}</h3>
                <div style="font-size:12px;color:var(--muted)">${p.flag} ${p.teamAr} · ${p.age} سنة</div>
              </div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;text-align:center;margin-bottom:12px">
              <div style="padding:6px;border-radius:8px;background:var(--surface-2)"><div class="score-num" style="color:var(--primary)">${p.stats.goals}</div><div style="font-size:10px;color:var(--muted)">أهداف</div></div>
              <div style="padding:6px;border-radius:8px;background:var(--surface-2)"><div class="score-num">${p.stats.assists}</div><div style="font-size:10px;color:var(--muted)">صناعة</div></div>
              <div style="padding:6px;border-radius:8px;background:var(--surface-2)"><div class="score-num" style="color:var(--gold)">${p.stats.rating}</div><div style="font-size:10px;color:var(--muted)">تقييم</div></div>
            </div>
            <button type="button" class="btn btn-secondary btn-sm" style="width:100%" data-open-player="${p.id}">فتح ملف اللاعب والرادار</button>
          </article>
        `).join('')}
      </div>
    `;
  }

  box.querySelectorAll('[data-open-player]').forEach((b) => {
    b.addEventListener('click', () => openPlayerDrawer(players.find((x) => x.id === b.dataset.openPlayer)));
  });

  box.querySelectorAll('[data-star-player]').forEach((b) => {
    b.addEventListener('click', async () => {
      const p = players.find((x) => x.id === b.dataset.starPlayer);
      if (!p) return;
      p.isStar = !p.isStar;
      await api.savePlayers(players);
      render();
      showToast(p.isStar ? `تم تثبيت ${p.nameAr} كنجم ★` : 'تمت إزالة التثبيت', '', 'info', 2000);
    });
  });
}

function openPlayerDrawer(p) {
  if (!p) return;
  openDrawer({
    title: `ملف اللاعب — ${p.nameAr}`,
    bodyHtml: `
      <div style="position:relative;overflow:hidden;padding:22px;border-radius:18px;background:linear-gradient(135deg,${p.teamColor}55,var(--surface-2));border:1px solid var(--border)">
        <span class="score-num" style="position:absolute;bottom:-18px;inset-inline-end:12px;font-size:120px;opacity:0.08;line-height:1">${p.number}</span>
        <div style="display:flex;align-items:center;gap:16px;margin-bottom:12px;position:relative;z-index:2">
          <img src="${p.photo || '../assets/img/photos/player-portrait.jpg'}" alt="${p.nameAr}" style="width:78px;height:78px;border-radius:18px;object-fit:cover;border:2px solid var(--primary);box-shadow:var(--shadow)">
          <div>
            <span class="badge badge-gold" style="margin-bottom:6px">${p.flag} ${p.nationalityAr} · ${p.pos}</span>
            <h2 style="font-size:22px;font-weight:800">${p.nameAr}</h2>
            <div style="font-size:13px;color:var(--muted)">${p.nameEn} · ${p.teamAr}</div>
          </div>
        </div>
        <div style="display:flex;gap:12px;margin-top:14px;flex-wrap:wrap;font-size:12px">
          <span>الطول: <strong>${p.height}</strong></span>
          <span>الوزن: <strong>${p.weight}</strong></span>
          <span>القدم: <strong>${p.foot}</strong></span>
          <span>القيمة السوقية: <strong class="num" style="color:var(--primary)">${p.marketValue}</strong></span>
        </div>
      </div>

      <div class="card" style="padding:var(--sp-4);text-align:center">
        <h4 style="font-size:14px;font-weight:800;margin-bottom:10px">رادار المهارات الفنية (Radar Chart)</h4>
        ${renderRadarChart(p.radar, '#19D3C5', 235)}
      </div>

      <div class="card" style="padding:var(--sp-4)">
        <h4 style="font-size:14px;font-weight:800;margin-bottom:10px">الملعب الحراري للتمركز (Heatmap)</h4>
        <div style="height:110px;border-radius:12px;background:radial-gradient(circle at 72% 45%, rgba(255,77,94,0.75), rgba(245,185,59,0.45) 35%, rgba(22,163,74,0.25) 70%), #0B2E1E;border:1.5px solid rgba(255,255,255,0.25);position:relative">
          <div style="position:absolute;inset-block:0;left:50%;width:1px;background:rgba(255,255,255,0.3)"></div>
        </div>
      </div>

      <div class="card" style="padding:var(--sp-4)">
        <h4 style="font-size:14px;font-weight:800;margin-bottom:8px">تاريخ الانتقالات</h4>
        ${p.transfers.map((tr) => `
          <div style="display:flex;justify-content:space-between;padding:8px 0;border-block-end:1px solid var(--border-subtle);font-size:12px">
            <span class="num">${tr.year}</span>
            <span>${tr.from} ← <strong>${tr.to}</strong></span>
            <span class="badge badge-teal num">${tr.fee}</span>
          </div>
        `).join('')}
      </div>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary btn-sm" id="btn-edit-player-fields">تعديل البيانات</button>
      <button type="button" class="btn btn-primary btn-sm" data-close-drawer>إغلاق</button>
    `,
    onMount(dEl, close) {
      dEl.querySelector('#btn-edit-player-fields').addEventListener('click', () => {
        close();
        openModal({
          title: `تعديل بيانات ${p.nameAr}`,
          maxWidth: '420px',
          bodyHtml: `
            <div style="display:flex;flex-direction:column;gap:10px">
              <div class="form-group"><label class="form-label">الاسم</label><input class="input" id="ep-name" value="${p.nameAr}"></div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
                <div class="form-group"><label class="form-label">الرقم</label><input type="number" class="input num" id="ep-num" value="${p.number}"></div>
                <div class="form-group"><label class="form-label">القيمة السوقية</label><input class="input num" id="ep-val" value="${p.marketValue}"></div>
              </div>
              <div class="form-group"><label class="form-label">صورة بديلة (قص تلقائي)</label><input type="file" class="input" accept="image/*"></div>
            </div>
          `,
          footerHtml: `<button type="button" class="btn btn-primary" id="btn-save-ep">حفظ</button>`,
          onMount(mEl, closeM) {
            mEl.querySelector('#btn-save-ep').addEventListener('click', async () => {
              p.nameAr = mEl.querySelector('#ep-name').value.trim() || p.nameAr;
              p.number = Number(mEl.querySelector('#ep-num').value) || p.number;
              p.marketValue = mEl.querySelector('#ep-val').value.trim() || p.marketValue;
              await api.savePlayers(players);
              closeM();
              render();
              showToast('تم تحديث ملف اللاعب ✔', '', 'success');
            });
          }
        });
      });
    }
  });
}

initPlayers();
