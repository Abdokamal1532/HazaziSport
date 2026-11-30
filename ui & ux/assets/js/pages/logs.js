import { mountAdminShell } from '../core/shell.js';
import { showToast } from '../core/toast.js';
import { openModal } from '../core/modal.js';
import { exportToCsv, renderPagination } from '../components/table.js';
import { api } from '../services/api.js';

let logs = [];
let page = 1;
const pageSize = 15;

async function initLogs() {
  await mountAdminShell({ activeId: 'logs', breadcrumbs: [{ label: 'سجل العمليات' }] });
  logs = await api.getAuditLogs();

  ['lg-search', 'lg-action', 'lg-sec', 'lg-sens'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', () => { page = 1; render(); });
    document.getElementById(id)?.addEventListener('change', () => { page = 1; render(); });
  });

  document.getElementById('btn-export-logs')?.addEventListener('click', () => {
    const list = getFiltered();
    exportToCsv('hazazi-audit-logs.csv', ['الوقت', 'المستخدم', 'الإجراء', 'القسم', 'السجل', 'IP', 'قبل', 'بعد'],
      list.map((l) => [l.time, l.user, l.actionAr, l.section, l.target, l.ip, l.before, l.after]));
    showToast(`تم تصدير ${list.length} سجل عمليات بنجاح ✔`, '', 'success');
  });

  render();
}

function getFiltered() {
  const q = (document.getElementById('lg-search')?.value || '').trim().toLowerCase();
  const act = document.getElementById('lg-action')?.value || 'all';
  const sec = document.getElementById('lg-sec')?.value || 'all';
  const sens = document.getElementById('lg-sens')?.value || 'all';
  return logs.filter((l) => {
    if (act !== 'all' && l.actionKey !== act) return false;
    if (sec !== 'all' && l.section !== sec) return false;
    if (sens === 'sensitive' && !l.sensitive) return false;
    if (q && !`${l.user} ${l.actionAr} ${l.section} ${l.target} ${l.ip}`.toLowerCase().includes(q)) return false;
    return true;
  });
}

function render() {
  const list = getFiltered();
  const slice = list.slice((page - 1) * pageSize, page * pageSize);

  const box = document.getElementById('logs-table-box');
  box.innerHTML = `
    <div class="table-wrap">
      <table class="data-table responsive-cards">
        <thead><tr><th>الوقت</th><th>المستخدم</th><th>نوع الإجراء</th><th>القسم</th><th>السجل المتأثر</th><th>IP والجهاز</th><th>الفرق (Diff)</th></tr></thead>
        <tbody>
          ${slice.map((l) => `
            <tr style="${l.sensitive ? 'box-shadow:inset -3px 0 0 var(--danger)' : ''}">
              <td data-label="الوقت" class="num" style="font-size:12px;color:var(--muted)">${l.time}</td>
              <td data-label="المستخدم"><strong>${l.user}</strong></td>
              <td data-label="الإجراء">
                <span class="badge ${l.sensitive ? 'badge-cancelled' : 'badge-teal'}">${l.sensitive ? '⚠️ ' : ''}${l.actionAr}</span>
              </td>
              <td data-label="القسم">${l.section}</td>
              <td data-label="السجل" class="num" style="font-size:12px">${l.target}</td>
              <td data-label="IP والجهاز"><div class="num" style="font-size:12px">${l.ip}</div><div style="font-size:11px;color:var(--muted)">${l.device}</div></td>
              <td data-label="الفرق"><button type="button" class="btn btn-secondary btn-sm" data-diff-id="${l.id}">عرض الفرق</button></td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    </div>
  `;

  document.getElementById('logs-pag-box').innerHTML = renderPagination({ totalItems: list.length, page, pageSize });
  document.querySelectorAll('[data-page]').forEach((b) => b.addEventListener('click', () => { page = Number(b.dataset.page); render(); }));

  box.querySelectorAll('[data-diff-id]').forEach((b) => {
    b.addEventListener('click', () => {
      const l = logs.find((x) => x.id === b.dataset.diffId);
      if (!l) return;
      openModal({
        title: `عرض الفرق (Diff View) — ${l.actionAr}`,
        maxWidth: '580px',
        bodyHtml: `
          <div style="font-size:12px;color:var(--muted);margin-bottom:12px">${l.user} · ${l.time} · IP: <strong class="num">${l.ip}</strong></div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
            <div style="padding:14px;border-radius:12px;background:var(--danger-soft);border:1px solid rgba(239,68,68,0.35)">
              <div style="font-size:11px;font-weight:800;color:var(--danger);margin-bottom:6px">− قبل التعديل (Before)</div>
              <div style="font-size:13px">${l.before}</div>
            </div>
            <div style="padding:14px;border-radius:12px;background:var(--success-soft);border:1px solid rgba(34,197,94,0.35)">
              <div style="font-size:11px;font-weight:800;color:var(--success);margin-bottom:6px">+ بعد التعديل (After)</div>
              <div style="font-size:13px">${l.after}</div>
            </div>
          </div>
        `,
        footerHtml: `
          <button type="button" class="btn btn-secondary btn-sm" data-close-modal>إغلاق</button>
          <button type="button" class="btn btn-primary btn-sm" id="btn-restore-diff">استرجاع هذه النسخة</button>
        `,
        onMount(mEl, close) {
          mEl.querySelector('#btn-restore-diff').addEventListener('click', () => {
            close();
            showToast('تمت استعادة النسخة السابقة بنجاح ✔', 'تم توثيق عملية الاسترجاع في السجل', 'success');
          });
        }
      });
    });
  });
}

initLogs();
