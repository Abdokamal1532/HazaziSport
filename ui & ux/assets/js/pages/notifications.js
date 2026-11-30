import { mountAdminShell } from '../core/shell.js';
import { showToast } from '../core/toast.js';
import { api } from '../services/api.js';
import { storage } from '../services/storage.js';

let list = [];
let filter = 'all';

async function initNotifications() {
  await mountAdminShell({ activeId: 'notifications', breadcrumbs: [{ label: 'الإشعارات' }] });
  const dash = await api.getDashboardOverview();
  list = storage.get('notifications_list', dash.notifications || []);

  document.getElementById('btn-notifs-read-all')?.addEventListener('click', () => {
    list.forEach((n) => { n.unread = false; });
    storage.set('notifications_list', list);
    render();
    showToast('تم تحديد جميع الإشعارات كمقروءة ✔', '', 'success');
  });

  render();
}

function render() {
  const shown = filter === 'unread' ? list.filter((n) => n.unread) : list;
  const root = document.getElementById('notifs-root');

  root.innerHTML = `
    <section class="card">
      <div class="card-header">
        <h3 class="card-title">إشعارات النظام</h3>
        <div class="segmented">
          <button type="button" class="seg-btn ${filter === 'all' ? 'active' : ''}" data-nf="all">الكل (${list.length})</button>
          <button type="button" class="seg-btn ${filter === 'unread' ? 'active' : ''}" data-nf="unread">غير مقروء (${list.filter((n) => n.unread).length})</button>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:10px">
        ${shown.map((n) => `
          <div style="padding:14px;border-radius:12px;background:${n.unread ? 'var(--surface-2)' : 'transparent'};border:1px solid var(--border);border-inline-start:4px solid ${n.unread ? 'var(--primary)' : 'var(--border)'};display:flex;justify-content:space-between;align-items:center;gap:10px">
            <div>
              <div style="font-weight:800;font-size:14px">${n.titleAr}</div>
              <div style="font-size:12px;color:var(--muted);margin-top:3px">${n.descAr}</div>
              <div style="font-size:11px;color:var(--disabled);margin-top:4px">${n.timeAr}</div>
            </div>
            <button type="button" class="btn btn-ghost btn-sm" data-toggle-read="${n.id}">${n.unread ? 'تحديد كمقروء' : 'مقروء ✔'}</button>
          </div>
        `).join('')}
      </div>
    </section>

    <section class="card">
      <div class="card-header"><h3 class="card-title">توجيه قنوات الإشعارات</h3></div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>الحدث</th><th>النظام</th><th>تيليجرام</th><th>البريد</th></tr></thead>
          <tbody>
            ${[
              ['خطأ في جلب API', true, true, true],
              ['اقتراب نفاد حصة API', true, true, true],
              ['مستخدم جديد / تغيير دور', true, true, false],
              ['تعليق جديد على خبر', true, false, false]
            ].map(([ev, a, b, c]) => `
              <tr>
                <td style="font-size:13px;font-weight:700">${ev}</td>
                <td><input type="checkbox" class="checkbox" ${a ? 'checked' : ''}></td>
                <td><input type="checkbox" class="checkbox" ${b ? 'checked' : ''}></td>
                <td><input type="checkbox" class="checkbox" ${c ? 'checked' : ''}></td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
      <button type="button" class="btn btn-primary btn-sm" style="margin-top:14px" id="btn-save-nchan">حفظ تفضيلات التنبيه</button>
    </section>
  `;

  root.querySelectorAll('[data-nf]').forEach((b) => b.addEventListener('click', () => { filter = b.dataset.nf; render(); }));
  root.querySelectorAll('[data-toggle-read]').forEach((b) => {
    b.addEventListener('click', () => {
      const item = list.find((x) => x.id === b.dataset.toggleRead);
      if (item) item.unread = !item.unread;
      storage.set('notifications_list', list);
      render();
    });
  });
  document.getElementById('btn-save-nchan')?.addEventListener('click', () => showToast('تم حفظ إعدادات قنوات الإشعارات ✔', '', 'success'));
}

initNotifications();
