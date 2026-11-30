import { mountAdminShell } from '../core/shell.js';
import { showToast } from '../core/toast.js';
import { renderVisitsChart, renderDonutChart } from '../components/chart.js';
import { exportToCsv } from '../components/table.js';
import { api } from '../services/api.js';

let dash = null;
let maskIp = true;
const blockedIps = new Set();

const visitorsSample = [
  { ip: '185.120.44.118', country: '🇸🇦 السعودية', device: 'iPhone · Safari', page: '/matches/hilal-vs-nassr', time: 'الآن', src: 'Google' },
  { ip: '197.54.18.204', country: '🇪🇬 مصر', device: 'Android · Chrome', page: '/matches/ahly-vs-zamalek', time: 'منذ دقيقة', src: 'مباشر' },
  { ip: '94.200.12.77', country: '🇦🇪 الإمارات', device: 'Windows · Edge', page: '/leagues/saudi-pro', time: 'منذ دقيقتين', src: 'X / Twitter' },
  { ip: '156.210.88.51', country: '🇰🇼 الكويت', device: 'macOS · Chrome', page: '/news/derby-riyadh', time: 'منذ 4 دقائق', src: 'تيليجرام' }
];

async function initAnalytics() {
  await mountAdminShell({ activeId: 'analytics', breadcrumbs: [{ label: 'التحليلات' }] });
  dash = await api.getDashboardOverview();

  document.getElementById('btn-export-an-csv')?.addEventListener('click', () => {
    exportToCsv('hazazi-analytics-90d.csv', ['التاريخ', 'الزوار', 'المشاهدات'], dash.visits90d.map((v) => [v.date, v.visitors, v.pageViews]));
    showToast('تم تصدير تقرير الزيارات (90 يوماً) CSV ✔', '', 'success');
  });

  document.getElementById('btn-sched-report')?.addEventListener('click', () => {
    showToast('تم تفعيل إرسال التقرير الأسبوعي التلقائي ✔', 'سيصل كل يوم أحد الساعة 9 صباحاً عبر البريد وتيليجرام', 'success');
  });

  render();
  setInterval(() => {
    const rt = document.getElementById('rt-active-num');
    if (rt) rt.textContent = (1280 + Math.floor(Math.random() * 90)).toLocaleString('en-US');
  }, 3000);
}

function fmtIp(ip) {
  if (!maskIp) return ip;
  const parts = ip.split('.');
  parts[3] = '***';
  return parts.join('.');
}

function render() {
  const root = document.getElementById('analytics-root');
  const days = ['السبت', 'الأحد', 'الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة'];

  const heatmapRows = days.map((d, di) => {
    const cells = Array.from({ length: 12 }, (_, hi) => {
      const intensity = ((hi >= 7 && hi <= 10) || di >= 4) ? (0.45 + ((di + hi) % 5) * 0.12) : 0.14 + ((di + hi) % 3) * 0.08;
      return `<div title="${d} · الساعة ${hi * 2}:00" style="height:22px;border-radius:5px;background:rgba(25,211,197,${Math.min(0.95, intensity).toFixed(2)})"></div>`;
    }).join('');
    return `<div style="display:grid;grid-template-columns:64px repeat(12,1fr);gap:4px;align-items:center"><span style="font-size:11px;color:var(--muted)">${d}</span>${cells}</div>`;
  }).join('');

  root.innerHTML = `
    <!-- GA4 & Realtime KPIs -->
    <section class="card" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:14px">
      <div style="display:flex;align-items:center;gap:14px">
        <span class="live-dot" style="width:12px;height:12px"></span>
        <div>
          <div style="font-size:12px;color:var(--muted)">الزوار النشطون الآن (GA4 Realtime)</div>
          <div class="score-num" id="rt-active-num" style="font-size:28px;color:var(--primary)">1,342</div>
        </div>
      </div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <input class="input num" dir="ltr" value="G-HZ8899SPORT" style="width:180px;height:38px;min-height:38px" aria-label="GA4 Measurement ID">
        <span class="badge badge-success">GA4 متصل</span>
        <span class="badge badge-teal">Meta Pixel نشط</span>
      </div>
    </section>

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:var(--sp-4)">
      <div class="stat-card" data-tint="teal"><div class="stat-label">مستخدمون جدد / عائدون</div><div class="stat-value num">64% / 36%</div></div>
      <div class="stat-card" data-tint="blue"><div class="stat-label">متوسط مدة الجلسة</div><div class="stat-value num">04:18</div></div>
      <div class="stat-card" data-tint="green"><div class="stat-label">معدل الارتداد (Bounce)</div><div class="stat-value num">31.4%</div></div>
      <div class="stat-card" data-tint="gold"><div class="stat-label">وصول منشورات Meta</div><div class="stat-value num">182K</div></div>
    </div>

    <div style="display:grid;grid-template-columns:1.5fr 1fr;gap:var(--sp-6)" class="an-grid">
      <section class="card">
        <div class="card-header"><h3 class="card-title">نمو الزيارات والمقارنة (30 يوماً)</h3></div>
        <div id="an-line-chart"></div>
      </section>
      <section class="card">
        <div class="card-header"><h3 class="card-title">مصادر الزيارات</h3></div>
        <div id="an-donut-chart"></div>
      </section>
    </div>

    <!-- الخريطة الحرارية + قمع التحويل (Funnel) -->
    <div style="display:grid;grid-template-columns:1.3fr 1fr;gap:var(--sp-6)" class="an-grid">
      <section class="card">
        <div class="card-header"><h3 class="card-title">الخريطة الحرارية للأوقات الأكثر نشاطاً (الساعات × الأيام)</h3></div>
        <div style="display:flex;flex-direction:column;gap:5px">${heatmapRows}</div>
      </section>
      <section class="card">
        <div class="card-header"><h3 class="card-title">قمع التحويل (Funnel: من الزيارة لمشاهدة المباراة)</h3></div>
        <div style="display:flex;flex-direction:column;gap:12px">
          ${[
            ['زيارة الصفحة الرئيسية', '94,680', 100, 'var(--primary)'],
            ['فتح قائمة المباريات', '61,400', 65, 'var(--accent)'],
            ['الدخول لتفاصيل المباراة', '42,900', 45, 'var(--gold)'],
            ['متابعة البث المباشر / التوقعات', '26,150', 28, 'var(--success)']
          ].map(([lbl, cnt, pct, col]) => `
            <div>
              <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px"><span>${lbl}</span><strong class="num">${cnt} (${pct}%)</strong></div>
              <div class="progress-bar-track" style="height:10px"><div style="width:${pct}%;height:100%;background:${col};border-radius:999px"></div></div>
            </div>
          `).join('')}
        </div>
      </section>
    </div>

    <!-- التتبع الداخلي للزوار مع إخفاء آخر خانة IP وحظر بضغطة واحدة -->
    <section class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">التتبع الداخلي للزوار وحماية الخصوصية</h3>
          <p class="card-subtitle">إخفاء آخر خانة من عنوان IP تلقائياً مع إمكانية الحظر الفوري</p>
        </div>
        <label style="display:flex;align-items:center;gap:8px;font-size:12px;font-weight:700">
          <span>إخفاء آخر خانة IP</span>
          <span class="toggle-switch"><input type="checkbox" id="chk-mask-ip" ${maskIp ? 'checked' : ''}><span class="toggle-track"><span class="toggle-thumb"></span></span></span>
        </label>
      </div>
      <div class="table-wrap">
        <table class="data-table responsive-cards">
          <thead><tr><th>عنوان IP</th><th>الدولة</th><th>الجهاز</th><th>الصفحة</th><th>المصدر</th><th>حظر</th></tr></thead>
          <tbody>
            ${visitorsSample.map((v) => `
              <tr>
                <td data-label="IP" class="num">${fmtIp(v.ip)}</td>
                <td data-label="الدولة">${v.country}</td>
                <td data-label="الجهاز" style="font-size:12px">${v.device}</td>
                <td data-label="الصفحة" class="num" style="font-size:12px" dir="ltr">${v.page}</td>
                <td data-label="المصدر"><span class="badge badge-teal">${v.src}</span></td>
                <td data-label="حظر">
                  <button type="button" class="btn ${blockedIps.has(v.ip) ? 'btn-secondary' : 'btn-danger'} btn-sm" data-block-ip="${v.ip}">
                    ${blockedIps.has(v.ip) ? 'محظور ⛔' : 'حظر IP'}
                  </button>
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </section>
  `;

  renderVisitsChart(document.getElementById('an-line-chart'), dash.visits90d.slice(-30));
  renderDonutChart(document.getElementById('an-donut-chart'), dash.trafficSources, 'ar');

  document.getElementById('chk-mask-ip')?.addEventListener('change', (e) => { maskIp = e.target.checked; render(); });
  root.querySelectorAll('[data-block-ip]').forEach((b) => {
    b.addEventListener('click', () => {
      const ip = b.dataset.blockIp;
      if (blockedIps.has(ip)) blockedIps.delete(ip); else blockedIps.add(ip);
      render();
      showToast(blockedIps.has(ip) ? `تم حظر العنوان ${fmtIp(ip)} فوراً` : `تم فك حظر ${fmtIp(ip)}`, '', 'warning');
    });
  });
}

initAnalytics();
