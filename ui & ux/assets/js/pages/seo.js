import { mountAdminShell } from '../core/shell.js';
import { showToast } from '../core/toast.js';
import { renderProgressRing } from '../components/chart.js';
import { api } from '../services/api.js';

let sys = null;

async function initSeo() {
  await mountAdminShell({ activeId: 'seo', breadcrumbs: [{ label: 'السيو ومحركات البحث' }] });
  sys = await api.getSystemData();

  document.getElementById('btn-gen-sitemap')?.addEventListener('click', () => {
    showToast('تم توليد وإرسال sitemap.xml إلى Google ✔', 'يشمل 32 مباراة و32 فريقاً و12 خبراً محدثاً', 'success');
  });
  document.getElementById('btn-run-seo-audit')?.addEventListener('click', () => {
    showToast('اكتمل فحص صفحات الموقع — الدرجة الحالية 88/100 ✔', 'تم رصد 3 تحسينات مقترحة في الأسفل', 'info');
  });

  render();
}

function render() {
  const s = sys.seo;
  const root = document.getElementById('seo-root');
  root.innerHTML = `
    <!-- مؤشرات Google Search Console + درجة فاحص السيو -->
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:var(--sp-4)">
      <div class="stat-card" data-tint="teal"><div class="stat-label">النقرات (Search Console)</div><div class="stat-value num">${(s.clicks / 1000).toFixed(1)}K</div></div>
      <div class="stat-card" data-tint="blue"><div class="stat-label">مرات الظهور</div><div class="stat-value num">${(s.impressions / 1000000).toFixed(2)}M</div></div>
      <div class="stat-card" data-tint="gold"><div class="stat-label">متوسط الترتيب</div><div class="stat-value num">${s.avgPosition}</div></div>
      <div class="stat-card" data-tint="green"><div class="stat-label">نسبة النقر (CTR)</div><div class="stat-value num">${s.ctr}</div></div>
    </div>

    <div style="display:grid;grid-template-columns:1.3fr 1fr;gap:var(--sp-6)">
      <!-- أهم الكلمات المفتاحية -->
      <section class="card">
        <div class="card-header"><h3 class="card-title">أهم الكلمات المفتاحية المتصدرة</h3></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>الكلمة المفتاحية</th><th>النقرات</th><th>الترتيب</th><th>CTR</th></tr></thead>
            <tbody>
              ${s.topKeywords.map((k) => `
                <tr>
                  <td><strong>${k.kw}</strong></td>
                  <td class="num">${k.clicks.toLocaleString('en-US')}</td>
                  <td><span class="badge badge-teal num">#${k.pos}</span></td>
                  <td class="num" style="color:var(--success);font-weight:700">${k.ctr}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </section>

      <!-- فاحص السيو -->
      <section class="card">
        <div class="card-header"><h3 class="card-title">فاحص السيو التلقائي (SEO Auditor)</h3></div>
        <div style="display:flex;align-items:center;gap:16px;margin-bottom:14px">
          ${renderProgressRing(s.score, 74)}
          <div>
            <strong style="font-size:16px">صحة السيو ممتازة (${s.score}/100)</strong>
            <div style="font-size:12px;color:var(--muted)">Schema.org مفعّلة: SportsEvent, NewsArticle, SportsTeam, Person</div>
          </div>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${s.issues.map((is) => `
            <div style="padding:10px 12px;border-radius:10px;background:var(--surface-2);border-inline-start:3px solid var(--${is.severity});font-size:12px">
              <strong class="num" dir="ltr">${is.page}</strong>
              <div style="color:var(--muted);margin-top:2px">${is.issue}</div>
            </div>
          `).join('')}
        </div>
      </section>
    </div>

    <!-- robots.txt + أكواد التتبع Head/Body -->
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-6)">
      <section class="card" style="display:flex;flex-direction:column;gap:12px">
        <div class="card-header"><h3 class="card-title">ملف robots.txt وإعادة التوجيه 301</h3></div>
        <textarea class="textarea num" dir="ltr" style="font-family:monospace;font-size:12px">User-agent: *&#10;Allow: /&#10;Disallow: /admin/&#10;Sitemap: https://hazazisport.com/sitemap.xml</textarea>
        <button type="button" class="btn btn-primary btn-sm" style="align-self:flex-start" id="btn-save-robots">حفظ robots.txt</button>
      </section>
      <section class="card" style="display:flex;flex-direction:column;gap:12px">
        <div class="card-header"><h3 class="card-title">كود التحقق من الملكية وأكواد Head/Body</h3></div>
        <input class="input num" dir="ltr" value='<meta name="google-site-verification" content="hz_9823410982" />'>
        <textarea class="textarea num" dir="ltr" style="font-family:monospace;font-size:12px" placeholder="<!-- Google Tag Manager / Meta Pixel Head Scripts -->"></textarea>
        <button type="button" class="btn btn-primary btn-sm" style="align-self:flex-start" id="btn-save-scripts">حفظ أكواد التتبع</button>
      </section>
    </div>
  `;

  document.getElementById('btn-save-robots')?.addEventListener('click', () => showToast('تم حفظ robots.txt بنجاح ✔', '', 'success'));
  document.getElementById('btn-save-scripts')?.addEventListener('click', () => showToast('تم حفظ أكواد التحقق والتتبع ✔', '', 'success'));
}

initSeo();
