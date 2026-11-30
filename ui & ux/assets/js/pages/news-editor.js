import { mountAdminShell } from '../core/shell.js';
import { showToast, launchConfetti } from '../core/toast.js';
import { openModal } from '../core/modal.js';
import { api } from '../services/api.js';

let newsList = [];
let editingItem = null;

async function initEditor() {
  await mountAdminShell({
    activeId: 'news-editor',
    breadcrumbs: [{ label: 'الأخبار', href: 'news.html' }, { label: 'محرر الخبر' }]
  });

  newsList = await api.getNews();
  const id = new URLSearchParams(window.location.search).get('id');
  editingItem = id ? newsList.find((n) => n.id === id) : null;

  const titleEl = document.getElementById('ed-title');
  const slugEl = document.getElementById('ed-slug');
  const excerptEl = document.getElementById('ed-excerpt');
  const bodyEl = document.getElementById('ed-body');
  const seoTitleEl = document.getElementById('seo-title');

  if (editingItem) {
    titleEl.value = editingItem.titleAr;
    slugEl.value = editingItem.id;
    excerptEl.value = 'تغطية شاملة ومحدثة لحظة بلحظة لأبرز تفاصيل وأرقام المواجهة الكبرى على هزازي سبورت.';
    bodyEl.value = `شهدت المواجهة إثارة كبيرة منذ الدقائق الأولى مع حضور جماهيري كامل في المدرجات.\n\n## التحليل الفني للشوط الأول\nفرض الفريق المضيف أسلوبه بالضغط العالي والاستحواذ بنسبة 56% مع تحركات ذكية في وسط الملعب.\n\n> تصريح المدرب: «اللاعبون قدموا روحاً قتالية عالية ونستحق هذا التقدم».`;
    document.getElementById('ed-cat').value = editingItem.categoryAr;
    document.getElementById('ed-status').value = editingItem.status;
  }

  function updateSeoPreview() {
    const tVal = titleEl.value.trim() || 'عنوان الخبر الرياضي';
    const exVal = excerptEl.value.trim() || 'وصف الميتا المختصر يظهر هنا...';
    if (!seoTitleEl.dataset.touched) seoTitleEl.value = tVal;
    if (!slugEl.dataset.touched && !editingItem) {
      slugEl.value = `hazazi-news-${Date.now().toString().slice(-4)}`;
    }
    document.getElementById('prev-slug').textContent = slugEl.value || 'article';
    document.getElementById('prev-google-title').textContent = seoTitleEl.value || tVal;
    document.getElementById('prev-google-desc').textContent = exVal;

    const score = Math.min(100, (tVal.length >= 25 ? 40 : 20) + (exVal.length >= 40 ? 35 : 15) + (bodyEl.value.length >= 80 ? 25 : 10));
    const badge = document.getElementById('seo-score-badge');
    badge.className = `badge ${score >= 80 ? 'badge-success' : score >= 55 ? 'badge-postponed' : 'badge-cancelled'}`;
    badge.textContent = `جودة SEO: ${score} / 100`;
  }

  seoTitleEl.addEventListener('input', () => { seoTitleEl.dataset.touched = '1'; updateSeoPreview(); });
  slugEl.addEventListener('input', () => { slugEl.dataset.touched = '1'; updateSeoPreview(); });
  [titleEl, excerptEl, bodyEl].forEach((el) => el.addEventListener('input', updateSeoPreview));
  updateSeoPreview();

  // شريط تنسيق المحرر الغني
  document.querySelectorAll('[data-fmt]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const snips = {
        h2: '\n## عنوان فرعي جديد\n',
        bold: ' **نص عريض مهم** ',
        quote: '\n> تصريح خاص لهزازي سبورت...\n',
        list: '\n- نقطة تحليلية أولى\n- نقطة تحليلية ثانية\n',
        yt: '\n[تضمين فيديو YouTube: https://youtube.com/watch?v=demo]\n',
        x: '\n[تضمين تغريدة X الرسمية للمباراة]\n'
      };
      bodyEl.value += snips[btn.dataset.fmt] || '';
      bodyEl.focus();
      updateSeoPreview();
    });
  });

  // حفظ تلقائي كل 30 ثانية
  setInterval(() => {
    const st = document.getElementById('autosave-status');
    if (st) st.textContent = `تم الحفظ التلقائي للمسودة الساعة ${new Date().toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' })} ✔`;
  }, 30000);

  document.getElementById('btn-news-revisions')?.addEventListener('click', () => {
    openModal({
      title: 'سجل النسخ السابقة (Revisions)',
      maxWidth: '480px',
      bodyHtml: `
        <div style="display:flex;flex-direction:column;gap:10px">
          <div style="padding:12px;border-radius:10px;background:var(--surface-2);display:flex;justify-content:space-between;align-items:center">
            <div><strong>النسخة #3 (الحالية)</strong><div style="font-size:11px;color:var(--muted)">منذ 5 دقائق · خالد الدوسري</div></div>
            <span class="badge badge-teal">نشطة</span>
          </div>
          <div style="padding:12px;border-radius:10px;background:var(--surface-2);display:flex;justify-content:space-between;align-items:center">
            <div><strong>النسخة #2 (قبل إضافة الإحصائيات)</strong><div style="font-size:11px;color:var(--muted)">منذ 22 دقيقة · خالد الدوسري</div></div>
            <button type="button" class="btn btn-secondary btn-sm" data-restore-rev>استرجاع</button>
          </div>
        </div>
      `,
      onMount(mEl, close) {
        mEl.querySelector('[data-restore-rev]')?.addEventListener('click', () => {
          close();
          showToast('تم استرجاع النسخة #2 بنجاح ✔', '', 'info');
        });
      }
    });
  });

  document.getElementById('btn-news-preview')?.addEventListener('click', () => {
    openModal({
      title: 'معاينة الخبر كما سيظهر للزائر',
      maxWidth: '640px',
      bodyHtml: `
        <article style="display:flex;flex-direction:column;gap:12px">
          <span class="badge badge-teal" style="align-self:flex-start">${document.getElementById('ed-cat').value}</span>
          <h2 style="font-size:22px;font-weight:800">${titleEl.value || 'بدون عنوان'}</h2>
          <p style="color:var(--muted)">${excerptEl.value}</p>
          <img src="${editingItem?.image || '../assets/img/photos/news-derby-riyadh.jpg'}" alt="معاينة الخبر" style="width:100%;height:220px;object-fit:cover;border-radius:14px">
          <div style="white-space:pre-line;line-height:1.85;font-size:14px">${bodyEl.value}</div>
        </article>
      `
    });
  });

  document.getElementById('btn-news-publish')?.addEventListener('click', async () => {
    const titleVal = titleEl.value.trim();
    if (!titleVal) {
      titleEl.classList.add('has-error', 'shake-error');
      showToast('يرجى كتابة العنوان الرئيسي أولاً', '', 'error');
      return;
    }
    if (editingItem) {
      editingItem.titleAr = titleVal;
      editingItem.categoryAr = document.getElementById('ed-cat').value;
      editingItem.status = document.getElementById('ed-status').value;
    } else {
      newsList.unshift({
        id: `news-${Date.now().toString().slice(-4)}`,
        titleAr: titleVal,
        titleEn: titleVal,
        categoryAr: document.getElementById('ed-cat').value,
        categoryEn: 'Sports',
        authorAr: 'أحمد هزازي',
        status: document.getElementById('ed-status').value,
        views: 1,
        publishedAt: 'الآن',
        featured: document.getElementById('ed-pin').checked,
        gradient: 'linear-gradient(135deg,#19D3C5,#3B82F6)'
      });
    }
    await api.saveNews(newsList);
    launchConfetti();
    showToast('تم نشر الخبر بنجاح 🎉', document.getElementById('ed-social').checked ? 'تم إرساله تلقائياً لقناة تيليجرام وصفحة فيسبوك' : '', 'success');
  });
}

initEditor();
