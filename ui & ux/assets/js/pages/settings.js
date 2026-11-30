import { mountAdminShell } from '../core/shell.js';
import { showToast, launchConfetti } from '../core/toast.js';
import { bindSlidingTabs } from '../core/modal.js';
import { toggleReducedMotion } from '../core/theme.js';

let activeTab = 'general';
let homeSections = [
  { id: 'hero', label: 'الهيرو والخبر الأبرز + الكرات الضوئية', active: true },
  { id: 'ticker', label: 'شريط الأخبار العاجلة المتحرك', active: true },
  { id: 'live', label: 'المباريات المباشرة الآن (LIVE)', active: true },
  { id: 'today', label: 'مباريات اليوم (أمس / اليوم / غداً)', active: true },
  { id: 'news', label: 'شبكة أهم الأخبار الرياضية', active: true },
  { id: 'standings', label: 'ترتيب الدوريات المختصر والهدافون', active: true },
  { id: 'ads', label: 'المساحات الإعلانية المدمجة', active: true }
];

async function initSettings() {
  await mountAdminShell({ activeId: 'settings', breadcrumbs: [{ label: 'الإعدادات العامة' }] });
  bindSlidingTabs(document.getElementById('settings-tabs-nav'), (t) => { activeTab = t; render(); });
  document.getElementById('btn-save-all-settings')?.addEventListener('click', () => {
    launchConfetti();
    showToast('تم حفظ جميع إعدادات المنظومة بنجاح ✔', '', 'success');
  });
  render();
}

function render() {
  const panel = document.getElementById('settings-tab-panel');

  if (activeTab === 'general') {
    panel.innerHTML = `
      <div class="card" style="display:grid;grid-template-columns:1fr 1fr;gap:16px">
        <div class="form-group"><label class="form-label">اسم الموقع</label><input class="input" value="هزازي سبورت — Hazazi Sport"></div>
        <div class="form-group"><label class="form-label">اللغة الافتراضية</label><select class="select"><option>العربية (RTL)</option><option>English (LTR)</option></select></div>
        <div class="form-group"><label class="form-label">المنطقة الزمنية</label><select class="select"><option>Asia/Riyadh (GMT+3)</option><option>Africa/Cairo (GMT+2)</option><option>UTC</option></select></div>
        <div class="form-group"><label class="form-label">صيغة التاريخ</label><select class="select"><option>YYYY-MM-DD (2026-11-30)</option><option>DD/MM/YYYY</option></select></div>
        <div class="form-group">
          <label class="form-label">الشعار (الوضع الداكن والفاتح)</label>
          <div style="display:flex;gap:12px;align-items:center">
            <div style="padding:10px 14px;border-radius:10px;background:#0A1224;border:1px solid var(--border)"><img src="../assets/img/logo-dark.png" alt="Dark Logo" style="height:28px"></div>
            <div style="padding:10px 14px;border-radius:10px;background:#F4F7FC;border:1px solid var(--border)"><img src="../assets/img/logo-light.png" alt="Light Logo" style="height:28px"></div>
          </div>
        </div>
        <div class="form-group"><label class="form-label">أيقونة المتصفح (Favicon)</label><img src="../assets/img/favicon.png" alt="Favicon" style="width:42px;height:42px;border-radius:10px"></div>
      </div>
    `;
    return;
  }

  if (activeTab === 'appearance') {
    const presets = [
      { name: 'تركواز هزازي (الافتراضي)', hex: '#19D3C5' },
      { name: 'أزرق كهربائي', hex: '#3B82F6' },
      { name: 'أخضر الملاعب', hex: '#22C55E' },
      { name: 'ذهبي ملكي', hex: '#F5B93B' }
    ];
    panel.innerHTML = `
      <div class="card" style="display:flex;flex-direction:column;gap:16px">
        <h3 class="card-title">تخصيص لون العلامة التجارية (من ملف واحد tokens.css)</h3>
        <div style="display:flex;gap:12px;flex-wrap:wrap">
          ${presets.map((p) => `
            <button type="button" class="btn btn-secondary" data-brand-color="${p.hex}">
              <span style="width:16px;height:16px;border-radius:50%;background:${p.hex};display:inline-block"></span>
              <span>${p.name}</span>
            </button>
          `).join('')}
        </div>
        <label style="display:flex;justify-content:space-between;align-items:center;padding:12px;border-radius:12px;background:var(--surface-2)">
          <span>تفعيل وضع تقليل الحركة (Reduce Motion)</span>
          <span class="toggle-switch"><input type="checkbox" id="set-reduce-motion"><span class="toggle-track"><span class="toggle-thumb"></span></span></span>
        </label>
      </div>
    `;
    panel.querySelectorAll('[data-brand-color]').forEach((b) => {
      b.addEventListener('click', () => {
        document.documentElement.style.setProperty('--primary', b.dataset.brandColor);
        showToast('تم تطبيق لون الهوية على كامل النظام فوراً ✨', '', 'success', 2400);
      });
    });
    panel.querySelector('#set-reduce-motion')?.addEventListener('change', () => toggleReducedMotion());
    return;
  }

  if (activeTab === 'homepage') {
    panel.innerHTML = `
      <div class="card">
        <div class="card-header"><h3 class="card-title">ترتيب أقسام الصفحة الرئيسية للموقع العام (اسحب وأفلت أو أعد الترتيب)</h3></div>
        <div id="home-sec-list" style="display:flex;flex-direction:column;gap:8px">
          ${homeSections.map((s, idx) => `
            <div draggable="true" data-sec-idx="${idx}" style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border);cursor:grab">
              <span style="font-weight:700">☰ ${idx + 1}. ${s.label}</span>
              <label class="toggle-switch"><input type="checkbox" ${s.active ? 'checked' : ''} data-sec-tg="${idx}"><span class="toggle-track"><span class="toggle-thumb"></span></span></label>
            </div>
          `).join('')}
        </div>
      </div>
    `;
    let dragIdx = null;
    panel.querySelectorAll('[data-sec-idx]').forEach((el) => {
      el.addEventListener('dragstart', () => { dragIdx = Number(el.dataset.secIdx); el.classList.add('is-dragging'); });
      el.addEventListener('dragend', () => el.classList.remove('is-dragging'));
      el.addEventListener('dragover', (e) => e.preventDefault());
      el.addEventListener('drop', () => {
        const dropIdx = Number(el.dataset.secIdx);
        if (dragIdx === null || dragIdx === dropIdx) return;
        const [moved] = homeSections.splice(dragIdx, 1);
        homeSections.splice(dropIdx, 0, moved);
        render();
        showToast('تم حفظ ترتيب أقسام الرئيسية ✔', '', 'info', 2000);
      });
    });
    return;
  }

  if (activeTab === 'maintenance') {
    panel.innerHTML = `
      <div class="card" style="display:flex;flex-direction:column;gap:14px">
        <label style="display:flex;justify-content:space-between;align-items:center;padding:14px;border-radius:12px;background:var(--warning-soft);border:1px solid rgba(245,158,11,0.35)">
          <div><strong>تفعيل وضع الصيانة للموقع العام</strong><div style="font-size:12px;color:var(--muted)">سيظهر للزوار صفحة الصيانة المتحركة مع استمرار عمل لوحة التحكم</div></div>
          <span class="toggle-switch"><input type="checkbox" id="chk-maint"><span class="toggle-track"><span class="toggle-thumb"></span></span></span>
        </label>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <a href="../site/maintenance.html" class="btn btn-secondary btn-sm">معاينة صفحة الصيانة ↗</a>
          <button type="button" class="btn btn-primary btn-sm" id="btn-clear-cache">🧹 مسح الكاش المؤقت (Cache Flush)</button>
        </div>
      </div>
    `;
    panel.querySelector('#btn-clear-cache')?.addEventListener('click', () => showToast('تم مسح الكاش المؤقت بنجاح ✔', 'الاستجابة الآن بأحدث البيانات', 'success'));
    return;
  }

  if (activeTab === 'backup') {
    panel.innerHTML = `
      <div class="card" style="display:flex;flex-direction:column;gap:14px">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
          <div><h3 class="card-title">النسخ الاحتياطي التلقائي اليومي</h3><p class="card-subtitle">آخر نسخة: اليوم 03:00 فجراً (42.8 MB)</p></div>
          <button type="button" class="btn btn-primary btn-sm" id="btn-create-bk">+ إنشاء نسخة احتياطية الآن</button>
        </div>
        <div style="padding:12px;border-radius:12px;background:var(--surface-2);display:flex;justify-content:space-between;align-items:center">
          <span class="num">hazazi_backup_2026_11_30.sql.gz</span>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-restore-bk">استعادة</button>
        </div>
      </div>
    `;
    panel.querySelector('#btn-create-bk')?.addEventListener('click', () => showToast('تم إنشاء نسخة احتياطية مشفّرة بنجاح ✔', '', 'success'));
    panel.querySelector('#btn-restore-bk')?.addEventListener('click', () => showToast('النسخة جاهزة للاستعادة', '', 'info'));
    return;
  }

  if (activeTab === 'security') {
    panel.innerHTML = `
      <div class="card" style="display:grid;grid-template-columns:1fr 1fr;gap:14px">
        <div class="form-group"><label class="form-label">مدة الجلسة قبل الخروج التلقائي (دقيقة)</label><input type="number" class="input num" value="60"></div>
        <div class="form-group"><label class="form-label">الحد الأقصى لمحاولات الدخول الفاشلة</label><input type="number" class="input num" value="5"></div>
        <div class="form-group"><label class="form-label">حماية CSRF و XSS وتنقية المحرر الغني</label><span class="badge badge-success">مفعّلة إجبارياً 🔒</span></div>
      </div>
    `;
    return;
  }

  panel.innerHTML = `
    <div class="card" style="display:flex;flex-direction:column;gap:12px">
      <div class="form-group"><label class="form-label">سياسة الخصوصية</label><textarea class="textarea">يلتزم موقع هزازي سبورت بحماية بيانات الزوار وإخفاء عناوين IP تلقائياً وفق أعلى معايير الخصوصية...</textarea></div>
      <div class="form-group"><label class="form-label">الشروط والأحكام وسياسة الكوكيز</label><textarea class="textarea">باستخدامك لموقع هزازي سبورت فإنك توافق على سياسة استخدام الكوكيز لتحسين تجربة المباريات المباشرة...</textarea></div>
    </div>
  `;
}

initSettings();
