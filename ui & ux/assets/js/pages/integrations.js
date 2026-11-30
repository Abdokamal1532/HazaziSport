import { mountAdminShell } from '../core/shell.js';
import { showToast } from '../core/toast.js';

async function initIntegrations() {
  await mountAdminShell({ activeId: 'integrations', breadcrumbs: [{ label: 'التكاملات' }] });
  const root = document.getElementById('integrations-root');

  root.innerHTML = `
    <!-- 1. تيليجرام مع معاينة القالب -->
    <section class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">✈️ بوت تيليجرام (Telegram Bot)</h3>
          <p class="card-subtitle">آخر نشاط: منذ 5 دقائق · إرسال تلقائي للأهداف والأخبار العاجلة وتنبيهات الأمان</p>
        </div>
        <div style="display:flex;gap:8px;align-items:center">
          <span class="badge badge-success">● متصل</span>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-tg-test">إرسال رسالة اختبار</button>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:1.3fr 1fr;gap:var(--sp-6)">
        <div style="display:flex;flex-direction:column;gap:12px">
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
            <div class="form-group"><label class="form-label">Bot Token</label><input type="password" class="input num" value="789123456:AAH_HazaziSportBotDemo"></div>
            <div class="form-group"><label class="form-label">Chat ID / القناة</label><input class="input num" dir="ltr" value="@HazaziSportLive"></div>
          </div>
          <div class="form-group">
            <label class="form-label">قالب الرسالة (يدعم المتغيرات {title} و {score})</label>
            <textarea class="textarea" id="tg-tpl" style="min-height:80px">⚽ عاجل | {title}&#10;النتيجة الآن: {score}&#10;تابع التغطية المباشرة على هزازي سبورت 🔥</textarea>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;font-size:12px">
            ${['خبر جديد', 'بداية مباراة', 'هدف مباشر', 'نهاية مباراة', 'تعديل حساس', 'خطأ جلب API', 'مستخدم جديد', 'تنبيه أمان'].map((ev, i) => `
              <label style="display:inline-flex;align-items:center;gap:6px;padding:6px 10px;border-radius:8px;background:var(--surface-2)"><input type="checkbox" class="checkbox" ${i < 6 ? 'checked' : ''}> ${ev}</label>
            `).join('')}
          </div>
        </div>

        <!-- معاينة حية لرسالة تيليجرام -->
        <div style="padding:18px;border-radius:16px;background:var(--bg);border:1px solid var(--border);display:flex;flex-direction:column;justify-content:center">
          <div style="font-size:11px;color:var(--muted);margin-bottom:8px">معاينة فورية لشكل الرسالة في Telegram:</div>
          <div style="padding:14px;border-radius:14px 14px 4px 14px;background:#172A45;border:1px solid rgba(25,211,197,0.3);color:#F2F6FF;white-space:pre-line;font-size:13px;line-height:1.7" id="tg-preview"></div>
          <div style="font-size:10px;color:var(--muted);margin-top:6px;text-align:end" class="num">20:45 ✓✓</div>
        </div>
      </div>
    </section>

    <!-- 2. Meta + Webhooks + SMTP -->
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:var(--sp-6)">
      <section class="card" style="display:flex;flex-direction:column;gap:12px">
        <div class="card-header"><h3 class="card-title">📘 Meta Graph API</h3><span class="badge badge-success">متصل</span></div>
        <p style="font-size:12px;color:var(--muted)">النشر التلقائي على صفحتي فيسبوك وإنستجرام وقراءة إحصائيات الوصول والتفاعل.</p>
        <input class="input num" dir="ltr" value="Page ID: 10948271645012">
        <button type="button" class="btn btn-danger btn-sm" style="align-self:flex-start" data-toast-msg="تم فصل الربط مع Meta Graph API">قطع الاتصال</button>
      </section>

      <section class="card" style="display:flex;flex-direction:column;gap:12px">
        <div class="card-header"><h3 class="card-title">🔗 Webhooks</h3><span class="badge badge-teal">2 نشط</span></div>
        <p style="font-size:12px;color:var(--muted)">روابط تُستدعى تلقائياً عند تسجيل هدف أو نشر خبر جديد.</p>
        <input class="input num" dir="ltr" value="https://hooks.hazazisport.com/match-events">
        <button type="button" class="btn btn-secondary btn-sm" style="align-self:flex-start" data-toast-msg="تم إرسال Webhook تجريبي — استجابة 200 OK ✔">اختبار الاستدعاء</button>
      </section>

      <section class="card" style="display:flex;flex-direction:column;gap:12px">
        <div class="card-header"><h3 class="card-title">✉️ البريد الإلكتروني (SMTP)</h3><span class="badge badge-success">متصل</span></div>
        <p style="font-size:12px;color:var(--muted)">إرسال إشعارات الإدارة وروابط إعادة تعيين كلمات المرور.</p>
        <input class="input num" dir="ltr" value="smtp.hazazisport.com:587 (TLS)">
        <button type="button" class="btn btn-secondary btn-sm" style="align-self:flex-start" data-toast-msg="تم إرسال رسالة بريد اختبارية بنجاح ✔">إرسال بريد تجريبي</button>
      </section>
    </div>
  `;

  const tpl = document.getElementById('tg-tpl');
  const prev = document.getElementById('tg-preview');
  const syncPrev = () => {
    prev.textContent = tpl.value.replaceAll('{title}', 'الهلال يتقدم على النصر في ديربي الرياض').replaceAll('{score}', '2 - 1');
  };
  tpl.addEventListener('input', syncPrev);
  syncPrev();

  document.getElementById('btn-tg-test')?.addEventListener('click', () => {
    showToast('تم إرسال رسالة الاختبار إلى قناة @HazaziSportLive ✔', '', 'success');
  });
  root.querySelectorAll('[data-toast-msg]').forEach((b) => {
    b.addEventListener('click', () => showToast(b.dataset.toastMsg, '', 'info'));
  });
}

initIntegrations();
