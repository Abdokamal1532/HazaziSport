import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { showToast } from '../core/toast.js';
import { confirmDialog } from '../core/modal.js';
import { exportToCsv } from '../components/table.js';
import { api } from '../services/api.js';

let news = [];

async function initNews() {
  await mountAdminShell({ activeId: 'news', breadcrumbs: [{ label: 'الأخبار' }] });
  news = await api.getNews();

  ['nw-search', 'nw-cat', 'nw-status'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', render);
    document.getElementById(id)?.addEventListener('change', render);
  });

  document.getElementById('btn-export-news')?.addEventListener('click', () => {
    const list = getFiltered();
    exportToCsv('hazazi-news.csv', ['العنوان', 'التصنيف', 'الكاتب', 'الحالة', 'المشاهدات', 'التاريخ'],
      list.map((n) => [n.titleAr, n.categoryAr, n.authorAr, n.status, n.views, n.publishedAt]));
    showToast('تم تصدير جدول الأخبار CSV ✔', '', 'success');
  });

  render();
}

function getFiltered() {
  const q = (document.getElementById('nw-search')?.value || '').trim().toLowerCase();
  const cat = document.getElementById('nw-cat')?.value || 'all';
  const st = document.getElementById('nw-status')?.value || 'all';
  return news.filter((n) => {
    if (cat !== 'all' && n.categoryAr !== cat) return false;
    if (st !== 'all' && n.status !== st) return false;
    if (q && !`${n.titleAr} ${n.authorAr} ${n.categoryAr}`.toLowerCase().includes(q)) return false;
    return true;
  });
}

function render() {
  const list = getFiltered();
  const stMap = {
    published: ['badge-success', 'منشور'],
    scheduled: ['badge-upcoming', 'مجدول'],
    draft: ['badge-postponed', 'مسودة'],
    archived: ['badge-finished', 'مؤرشف']
  };

  const box = document.getElementById('news-table-box');
  box.innerHTML = `
    <div class="table-wrap">
      <table class="data-table responsive-cards">
        <thead><tr><th>الخبر</th><th>التصنيف</th><th>الكاتب</th><th>الحالة</th><th>المشاهدات</th><th>تاريخ النشر</th><th>الإجراءات</th></tr></thead>
        <tbody>
          ${list.map((n) => {
            const [cls, lbl] = stMap[n.status] || stMap.published;
            return `
              <tr data-nrow="${n.id}">
                <td data-label="الخبر">
                  <div style="display:flex;align-items:center;gap:12px">
                    <div style="width:64px;height:44px;border-radius:8px;background:${n.gradient};overflow:hidden;flex-shrink:0">
                      ${n.image ? `<img src="${n.image}" alt="${n.titleAr}" loading="lazy" style="width:100%;height:100%;object-fit:cover">` : ''}
                    </div>
                    <div>
                      <a href="news-editor.html?id=${n.id}" style="font-weight:700;font-size:13px">${n.featured ? '★ ' : ''}${n.titleAr}</a>
                    </div>
                  </div>
                </td>
                <td data-label="التصنيف"><span class="badge badge-teal">${n.categoryAr}</span></td>
                <td data-label="الكاتب" style="font-size:13px">${n.authorAr}</td>
                <td data-label="الحالة"><span class="badge ${cls}">${lbl}</span></td>
                <td data-label="المشاهدات" class="score-num">${(n.views || 0).toLocaleString('en-US')}</td>
                <td data-label="التاريخ" class="num" style="font-size:12px;color:var(--muted)">${n.publishedAt}</td>
                <td data-label="الإجراءات">
                  <div style="display:flex;gap:4px">
                    <a href="news-editor.html?id=${n.id}" class="btn btn-ghost btn-icon" title="تحرير">${icon('edit-3', 16)}</a>
                    <a href="../site/article.html?id=${n.id}" class="btn btn-ghost btn-icon" title="معاينة في الموقع">${icon('eye', 16)}</a>
                    <button type="button" class="btn btn-ghost btn-icon" style="color:var(--danger)" data-del-news="${n.id}" title="حذف">${icon('trash-2', 16)}</button>
                  </div>
                </td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    </div>
  `;

  box.querySelectorAll('[data-del-news]').forEach((b) => {
    b.addEventListener('click', async () => {
      const ok = await confirmDialog({ title: 'حذف الخبر', message: 'هل تريد حذف هذا الخبر؟' });
      if (!ok) return;
      news = news.filter((x) => x.id !== b.dataset.delNews);
      await api.saveNews(news);
      render();
      showToast('تم حذف الخبر', '', 'info');
    });
  });
}

initNews();
