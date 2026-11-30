import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { showToast } from '../core/toast.js';
import { openModal, confirmDialog } from '../core/modal.js';
import { api } from '../services/api.js';

let sys = null;

async function initMedia() {
  await mountAdminShell({ activeId: 'media', breadcrumbs: [{ label: 'مكتبة الوسائط' }] });
  sys = await api.getSystemData();

  const dz = document.getElementById('media-dropzone');
  const finp = document.getElementById('media-file-input');
  dz.addEventListener('click', () => finp.click());
  dz.addEventListener('dragover', (e) => { e.preventDefault(); dz.classList.add('drag-over-target'); });
  dz.addEventListener('dragleave', () => dz.classList.remove('drag-over-target'));
  dz.addEventListener('drop', (e) => {
    e.preventDefault();
    dz.classList.remove('drag-over-target');
    handleMockUpload(e.dataTransfer.files);
  });
  finp.addEventListener('change', (e) => handleMockUpload(e.target.files));

  document.getElementById('med-search').addEventListener('input', renderGrid);
  document.getElementById('med-folder').addEventListener('change', renderGrid);
  renderGrid();
}

function handleMockUpload(files) {
  if (!files || !files.length) return;
  const barWrap = document.getElementById('upload-progress-box');
  const bar = document.getElementById('upload-bar');
  barWrap.style.display = 'block';
  bar.style.width = '20%';
  setTimeout(() => { bar.style.width = '70%'; }, 220);
  setTimeout(async () => {
    bar.style.width = '100%';
    Array.from(files).forEach((f) => {
      const baseName = f.name.replace(/\.[^.]+$/, '') + '.webp';
      sys.media.unshift({
        id: `med-${Date.now().toString().slice(-4)}`,
        name: baseName,
        folder: 'مباريات',
        tags: ['جديد', 'WebP'],
        size: `${Math.max(42, Math.round(f.size / 1024))} KB`,
        dims: '1280×720',
        uploader: 'أحمد هزازي',
        usedIn: '',
        gradient: 'linear-gradient(135deg,#19D3C5,#0A1224)'
      });
    });
    await api.saveSystemData(sys);
    barWrap.style.display = 'none';
    bar.style.width = '0%';
    renderGrid();
    showToast(`تم رفع وضغط ${files.length} ملف إلى WebP بنجاح ✔`, '', 'success');
  }, 600);
}

function renderGrid() {
  const q = document.getElementById('med-search').value.trim().toLowerCase();
  const fld = document.getElementById('med-folder').value;
  const items = sys.media.filter((m) => {
    if (fld !== 'all' && m.folder !== fld) return false;
    if (q && !`${m.name} ${m.tags.join(' ')}`.toLowerCase().includes(q)) return false;
    return true;
  });

  const grid = document.getElementById('media-grid');
  grid.innerHTML = items.map((m) => `
    <article class="card card-hover" style="padding:12px;display:flex;flex-direction:column;gap:10px">
      <div data-preview-med="${m.id}" style="position:relative;height:144px;border-radius:12px;background:${m.gradient};overflow:hidden;cursor:pointer;display:flex;align-items:flex-end;justify-content:space-between;padding:10px">
        ${m.image ? `<img src="${m.image}" alt="${m.name}" loading="lazy" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">` : ''}
        <span class="badge badge-finished num" style="position:relative;z-index:2;background:rgba(10,18,36,0.78);color:#fff">${m.dims}</span>
        <span class="badge badge-teal num" style="position:relative;z-index:2;background:rgba(10,18,36,0.78)">${m.size}</span>
      </div>
      <div>
        <div class="num" style="font-weight:700;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${m.name}</div>
        <div style="font-size:11px;color:var(--muted)">مجلد: ${m.folder} · رفع: ${m.uploader}</div>
        ${m.usedIn ? `<div style="font-size:11px;color:var(--primary);margin-top:2px">مستخدمة في: ${m.usedIn}</div>` : `<div style="font-size:11px;color:var(--disabled);margin-top:2px">غير مستخدمة حالياً</div>`}
      </div>
      <div style="display:flex;justify-content:space-between;gap:6px">
        <button type="button" class="btn btn-secondary btn-sm" style="flex:1" data-preview-med="${m.id}">معاينة وقص</button>
        <button type="button" class="btn btn-ghost btn-icon" style="color:var(--danger)" data-del-med="${m.id}" title="حذف">${icon('trash-2', 16)}</button>
      </div>
    </article>
  `).join('');

  grid.querySelectorAll('[data-preview-med]').forEach((el) => {
    el.addEventListener('click', () => {
      const m = sys.media.find((x) => x.id === el.dataset.previewMed);
      if (!m) return;
      openModal({
        title: `معاينة الوسائط — ${m.name}`,
        maxWidth: '540px',
        bodyHtml: `
          ${m.image ? `<img src="${m.image}" alt="${m.name}" style="width:100%;height:260px;object-fit:cover;border-radius:16px;margin-bottom:14px">` : `<div style="height:220px;border-radius:16px;background:${m.gradient};margin-bottom:14px"></div>`}
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:12px">
            <div>الحجم: <strong class="num">${m.size}</strong></div>
            <div>الأبعاد: <strong class="num">${m.dims}</strong></div>
            <div>رافع الملف: <strong>${m.uploader}</strong></div>
            <div>الاستخدام: <strong>${m.usedIn || 'لا يوجد'}</strong></div>
          </div>
        `,
        footerHtml: `<button class="btn btn-secondary btn-sm" data-close-modal>تدوير 90°</button><button class="btn btn-primary btn-sm" data-close-modal>حفظ وإغلاق</button>`
      });
    });
  });

  grid.querySelectorAll('[data-del-med]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const m = sys.media.find((x) => x.id === btn.dataset.delMed);
      if (!m) return;
      const msg = m.usedIn
        ? `⚠️ تحذير: هذه الصورة مستخدمة حالياً في «${m.usedIn}». حذفها سيؤثر على عرض المقال. هل تود المتابعة؟`
        : `هل تريد حذف الملف «${m.name}»؟`;
      const ok = await confirmDialog({ title: 'حذف ملف وسائط', message: msg });
      if (!ok) return;
      sys.media = sys.media.filter((x) => x.id !== m.id);
      await api.saveSystemData(sys);
      renderGrid();
      showToast('تم حذف الملف من مكتبة الوسائط', '', 'info');
    });
  });
}

initMedia();
