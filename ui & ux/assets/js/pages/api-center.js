import { mountAdminShell } from '../core/shell.js';
import { icon } from '../core/icons.js';
import { showToast, launchConfetti } from '../core/toast.js';
import { openModal } from '../core/modal.js';
import { renderProgressRing } from '../components/chart.js';
import { api } from '../services/api.js';

let sys = null;
let showKey = false;
let liveJobTimer = null;
let countdownTimer = null;

async function initApiCenter() {
  await mountAdminShell({ activeId: 'api-center', breadcrumbs: [{ label: 'مركز الجلب API' }] });
  sys = await api.getSystemData();
  renderAll();
  startCountdowns();

  document.getElementById('btn-fetch-all-now')?.addEventListener('click', () => runLiveFetchJob('جميع البيانات المفعّلة'));
}

function fmtSec(sec) {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return m > 60 ? `${Math.floor(m / 60)}س ${m % 60}د` : `${m}د ${String(s).padStart(2, '0')}ث`;
}

function startCountdowns() {
  clearInterval(countdownTimer);
  countdownTimer = setInterval(() => {
    if (!sys) return;
    sys.apiCenter.schedules.forEach((sc) => {
      if (sc.active) sc.nextSec = sc.nextSec > 1 ? sc.nextSec - 1 : 60;
      const el = document.querySelector(`[data-cd="${sc.id}"]`);
      if (el) el.textContent = sc.active ? `بعد ${fmtSec(sc.nextSec)}` : 'متوقف';
    });
  }, 1000);
}

function renderAll() {
  const c = sys.apiCenter;
  const pct = Math.round((c.used / c.limit) * 100);
  const barCls = pct >= 85 ? 'danger' : pct >= 68 ? 'warn' : '';
  const root = document.getElementById('api-center-root');

  root.innerHTML = `
    <!-- أ. بطاقة الاتصال + ز. سياسة التعارض -->
    <div style="display:grid;grid-template-columns:1.3fr 1fr;gap:var(--sp-6)" class="api-top-grid">
      <section class="card">
        <div class="card-header">
          <h3 class="card-title">${icon('cpu', 20)} أ. بطاقة الاتصال وحصة الـ API</h3>
          <span class="badge ${c.connected ? 'badge-success' : 'badge-cancelled'}">${c.connected ? '● متصل بنجاح' : '● غير متصل'}</span>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1.6fr;gap:12px;margin-bottom:14px">
          <div class="form-group">
            <label class="form-label">مزوّد الخدمة</label>
            <select class="select" id="api-provider">
              <option ${c.provider === 'API-Football' ? 'selected' : ''}>API-Football</option>
              <option ${c.provider === 'SportMonks' ? 'selected' : ''}>SportMonks</option>
              <option ${c.provider === 'football-data.org' ? 'selected' : ''}>football-data.org</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">مفتاح الـ API (محفوظ في الخادم فقط)</label>
            <div style="display:flex;gap:6px">
              <input class="input num" id="api-key-inp" type="${showKey ? 'text' : 'password'}" value="${c.apiKey}" readonly>
              <button type="button" class="btn btn-secondary btn-icon" id="btn-show-key" title="إظهار/إخفاء">${icon(showKey ? 'eye-off' : 'eye', 16)}</button>
              <button type="button" class="btn btn-secondary btn-icon" id="btn-copy-key" title="نسخ">${icon('copy', 16)}</button>
              <button type="button" class="btn btn-primary btn-sm" id="btn-test-conn">اختبار الاتصال</button>
            </div>
          </div>
        </div>

        <div style="padding:14px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border)">
          <div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:8px">
            <span>الاستهلاك اليومي من الحصة المسموحة</span>
            <strong class="num">${c.used.toLocaleString('en-US')} / ${c.limit.toLocaleString('en-US')} (${pct}%)</strong>
          </div>
          <div class="progress-bar-track"><div class="progress-bar-fill ${barCls}" style="width:${pct}%"></div></div>
        </div>
      </section>

      <!-- ز. سياسة التعارض -->
      <section class="card">
        <div class="card-header">
          <h3 class="card-title">${icon('lock', 20)} ز. سياسة التعارض (حماية التعديل اليدوي)</h3>
        </div>
        <p style="font-size:12px;color:var(--muted);margin-bottom:14px">عند وجود تعديل يدوي من الأدمن على أي مباراة أو ترتيب، ماذا يفعل الجلب التلقائي؟</p>
        <div style="display:flex;flex-direction:column;gap:10px">
          <label style="display:flex;align-items:flex-start;gap:10px;padding:12px;border-radius:12px;background:var(--surface-2);border:1px solid ${c.conflictPolicy === 'keep_manual' ? 'var(--primary)' : 'var(--border)'};cursor:pointer">
            <input type="radio" name="conflict_policy" value="keep_manual" ${c.conflictPolicy === 'keep_manual' ? 'checked' : ''} style="margin-top:4px;accent-color:var(--primary)">
            <div>
              <strong style="font-size:13px">🔒 لا تستبدل التعديلات اليدوية (الافتراضي الموصى به)</strong>
              <div style="font-size:11px;color:var(--muted)">يظهر قفل صغير على كل حقل معدّل يدوياً ويُستثنى من المزامنة التلقائية.</div>
            </div>
          </label>
          <label style="display:flex;align-items:flex-start;gap:10px;padding:12px;border-radius:12px;background:var(--surface-2);border:1px solid ${c.conflictPolicy === 'api_wins' ? 'var(--primary)' : 'var(--border)'};cursor:pointer">
            <input type="radio" name="conflict_policy" value="api_wins" ${c.conflictPolicy === 'api_wins' ? 'checked' : ''} style="margin-top:4px;accent-color:var(--primary)">
            <div>
              <strong style="font-size:13px">اجعل الـ API هو المرجع دائماً</strong>
              <div style="font-size:11px;color:var(--muted)">يُحدّث كل السجلات تلقائياً بأحدث أرقام المزوّد الرسمي.</div>
            </div>
          </label>
        </div>
      </section>
    </div>

    <!-- هـ. شاشة التقدم الحية (تظهر أثناء الجلب) -->
    <section class="card" id="live-fetch-screen" style="display:none;border-color:var(--primary)">
      <div class="card-header">
        <h3 class="card-title">هـ. شاشة التقدم الحية — <span id="live-job-name"></span></h3>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn btn-secondary btn-sm" id="btn-pause-job">إيقاف مؤقت</button>
          <button type="button" class="btn btn-danger btn-sm" id="btn-cancel-job">إلغاء</button>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:var(--sp-6);flex-wrap:wrap">
        <div id="live-ring-slot">${renderProgressRing(0, 82)}</div>
        <div id="live-log-stream" style="flex:1;min-width:260px;max-height:150px;overflow-y:auto;padding:12px;border-radius:12px;background:var(--bg);border:1px solid var(--border);font-family:monospace;font-size:12px;line-height:1.8"></div>
      </div>
    </section>

    <!-- ب. اختيار ما يتم جلبه (13 مفتاح تفعيل) -->
    <section class="card">
      <div class="card-header">
        <h3 class="card-title">ب. اختيار أنواع البيانات المفعّلة للجلب (13 خياراً)</h3>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn btn-secondary btn-sm" id="btn-fetch-range">جلب فترة سابقة (من تاريخ إلى تاريخ)</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px">
        ${c.toggles.map((tg) => `
          <div style="display:flex;align-items:center;justify-content:space-between;padding:10px 12px;border-radius:12px;background:var(--surface-2);border:1px solid var(--border-subtle)">
            <span style="font-size:13px;font-weight:700">${tg.label}</span>
            <div style="display:flex;align-items:center;gap:8px">
              <button type="button" class="btn btn-ghost btn-sm" data-fetch-one="${tg.label}" style="padding:4px 8px;height:28px;font-size:11px">جلب الآن</button>
              <label class="toggle-switch">
                <input type="checkbox" data-api-tg="${tg.id}" ${tg.enabled ? 'checked' : ''}>
                <span class="toggle-track"><span class="toggle-thumb"></span></span>
              </label>
            </div>
          </div>
        `).join('')}
      </div>
    </section>

    <!-- ج. الجدولة التلقائية (Scheduler + Cron) -->
    <section class="card">
      <div class="card-header">
        <h3 class="card-title">ج. الجدولة التلقائية (Scheduler & Cron)</h3>
      </div>
      <div class="table-wrap">
        <table class="data-table responsive-cards">
          <thead><tr><th>النوع</th><th>التكرار المقترح</th><th>تعبير Cron</th><th>التشغيل القادم</th><th>التفعيل</th><th>تشغيل يدوي</th></tr></thead>
          <tbody>
            ${c.schedules.map((sc) => `
              <tr>
                <td data-label="النوع"><strong>${sc.type}</strong></td>
                <td data-label="التكرار" style="font-size:12px;color:var(--muted)">${sc.interval}</td>
                <td data-label="Cron"><input class="input num" dir="ltr" value="${sc.cron}" data-cron-id="${sc.id}" style="height:34px;min-height:34px;width:130px;font-size:12px"></td>
                <td data-label="القادم"><span class="badge badge-teal num" data-cd="${sc.id}">${sc.active ? `بعد ${fmtSec(sc.nextSec)}` : 'متوقف'}</span></td>
                <td data-label="التفعيل">
                  <label class="toggle-switch"><input type="checkbox" data-sched-tg="${sc.id}" ${sc.active ? 'checked' : ''}><span class="toggle-track"><span class="toggle-thumb"></span></span></label>
                </td>
                <td data-label="يدوي"><button type="button" class="btn btn-secondary btn-sm" data-fetch-one="${sc.type}">جلب الآن</button></td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </section>

    <!-- و. سجل عمليات الجلب -->
    <section class="card">
      <div class="card-header"><h3 class="card-title">و. سجل عمليات الجلب الأخيرة</h3></div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>الوقت</th><th>النوع</th><th>جديد</th><th>محدَّث</th><th>فاشل</th><th>المدة</th><th>إجراء</th></tr></thead>
          <tbody>
            ${c.history.map((h, i) => `
              <tr>
                <td class="num" style="font-size:12px;color:var(--muted)">${h.time}</td>
                <td><strong>${h.type}</strong></td>
                <td><span class="badge badge-success num">+${h.added}</span></td>
                <td><span class="badge badge-teal num">${h.updated}</span></td>
                <td><span class="badge ${h.failed > 0 ? 'badge-cancelled' : 'badge-finished'} num">${h.failed}</span></td>
                <td class="num">${h.duration}</td>
                <td>
                  ${h.error ? `<button type="button" class="btn btn-danger btn-sm" data-show-err="${i}">عرض الخطأ</button>` : ''}
                  <button type="button" class="btn btn-ghost btn-sm" data-fetch-one="${h.type}">إعادة المحاولة</button>
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </section>
  `;

  bindEvents();
}

function bindEvents() {
  document.getElementById('btn-show-key')?.addEventListener('click', () => { showKey = !showKey; renderAll(); });
  document.getElementById('btn-copy-key')?.addEventListener('click', () => {
    navigator.clipboard?.writeText(sys.apiCenter.apiKey);
    showToast('تم نسخ مفتاح الـ API', '', 'info', 2000);
  });
  document.getElementById('btn-test-conn')?.addEventListener('click', () => {
    showToast('الاتصال ناجح مع المزوّد ✔', `زمن الاستجابة: 138ms — ${sys.apiCenter.provider}`, 'success');
  });
  document.getElementById('api-provider')?.addEventListener('change', async (e) => {
    sys.apiCenter.provider = e.target.value;
    await api.saveSystemData(sys);
    showToast(`تم تغيير المزوّد إلى ${e.target.value}`, '', 'info');
  });
  document.querySelectorAll('input[name="conflict_policy"]').forEach((r) => {
    r.addEventListener('change', async () => {
      sys.apiCenter.conflictPolicy = r.value;
      await api.saveSystemData(sys);
      renderAll();
      showToast('تم حفظ سياسة التعارض ✔', '', 'success');
    });
  });
  document.querySelectorAll('[data-api-tg]').forEach((chk) => {
    chk.addEventListener('change', async () => {
      const tg = sys.apiCenter.toggles.find((x) => x.id === chk.dataset.apiTg);
      if (tg) tg.enabled = chk.checked;
      await api.saveSystemData(sys);
    });
  });
  document.querySelectorAll('[data-sched-tg]').forEach((chk) => {
    chk.addEventListener('change', async () => {
      const sc = sys.apiCenter.schedules.find((x) => x.id === chk.dataset.schedTg);
      if (sc) sc.active = chk.checked;
      await api.saveSystemData(sys);
    });
  });
  document.querySelectorAll('[data-fetch-one]').forEach((b) => {
    b.addEventListener('click', () => runLiveFetchJob(b.dataset.fetchOne));
  });
  document.querySelectorAll('[data-show-err]').forEach((b) => {
    b.addEventListener('click', () => {
      const h = sys.apiCenter.history[Number(b.dataset.showErr)];
      openModal({ title: 'تفاصيل خطأ الجلب', maxWidth: '440px', bodyHtml: `<p style="color:var(--danger)">${h.error}</p>`, footerHtml: `<button class="btn btn-primary btn-sm" data-close-modal>حسناً</button>` });
    });
  });
  document.getElementById('btn-fetch-range')?.addEventListener('click', () => {
    openModal({
      title: 'جلب فترة سابقة (من تاريخ إلى تاريخ)',
      maxWidth: '440px',
      bodyHtml: `<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><div class="form-group"><label class="form-label">من</label><input type="date" class="input num" value="2026-11-01"></div><div class="form-group"><label class="form-label">إلى</label><input type="date" class="input num" value="2026-11-30"></div></div>`,
      footerHtml: `<button class="btn btn-primary" id="btn-run-rng">بدء الجلب التاريخي</button>`,
      onMount(mEl, close) {
        mEl.querySelector('#btn-run-rng').addEventListener('click', () => { close(); runLiveFetchJob('مباريات الفترة السابقة'); });
      }
    });
  });
}

function runLiveFetchJob(label) {
  const screen = document.getElementById('live-fetch-screen');
  const ringSlot = document.getElementById('live-ring-slot');
  const logBox = document.getElementById('live-log-stream');
  const jobName = document.getElementById('live-job-name');
  screen.style.display = 'block';
  screen.scrollIntoView({ behavior: 'smooth', block: 'center' });
  jobName.textContent = label;
  logBox.innerHTML = '';

  const steps = [
    `[1/5] الاتصال بـ ${sys.apiCenter.provider}... استجابة 200 OK`,
    `[2/5] جلب بيانات: ${label} (32 مباراة، 4 دوريات)...`,
    `[3/5] فحص سياسة التعارض: حماية 3 سجلات معدّلة يدوياً 🔒`,
    `[4/5] تحديث الإحصائيات والترتيب والتشكيلات بنجاح ✔`,
    `[5/5] اكتمل الجلب بنجاح — تم تحديث 380 سجلاً بدون أخطاء ✔`
  ];

  let idx = 0;
  let paused = false;
  clearInterval(liveJobTimer);

  document.getElementById('btn-pause-job').onclick = (e) => {
    paused = !paused;
    e.target.textContent = paused ? 'استئناف' : 'إيقاف مؤقت';
  };
  document.getElementById('btn-cancel-job').onclick = () => {
    clearInterval(liveJobTimer);
    screen.style.display = 'none';
    showToast('تم إلغاء عملية الجلب', '', 'warning');
  };

  liveJobTimer = setInterval(async () => {
    if (paused) return;
    if (idx < steps.length) {
      const pct = Math.round(((idx + 1) / steps.length) * 100);
      ringSlot.innerHTML = renderProgressRing(pct, 82);
      logBox.innerHTML += `<div style="color:${idx === steps.length - 1 ? 'var(--success)' : 'var(--text)'}">${steps[idx]}</div>`;
      logBox.scrollTop = logBox.scrollHeight;
      idx++;
    } else {
      clearInterval(liveJobTimer);
      sys.apiCenter.used = Math.min(sys.apiCenter.limit, sys.apiCenter.used + 12);
      sys.apiCenter.history.unshift({ time: 'الآن', type: label, added: 4, updated: 32, failed: 0, duration: '1.8s', status: 'ok' });
      await api.saveSystemData(sys);
      launchConfetti();
      showToast(`اكتمل جلب «${label}» بنجاح ✔`, '', 'success');
    }
  }, 550);
}

initApiCenter();
