import { mountAdminShell } from '../core/shell.js';
import { showToast } from '../core/toast.js';
import { openDrawer } from '../core/modal.js';
import { api } from '../services/api.js';

let adsData = null;

async function initAds() {
  await mountAdminShell({ activeId: 'ads', breadcrumbs: [{ label: 'الإعلانات' }] });
  adsData = await api.getAds();

  document.getElementById('btn-kill-all-ads')?.addEventListener('click', async () => {
    adsData.globalEnabled = !adsData.globalEnabled;
    await api.saveAds(adsData);
    render();
    showToast(
      adsData.globalEnabled ? 'تمت إعادة تفعيل الإعلانات في الموقع ✔' : '⛔ تم إيقاف جميع الإعلانات فوراً في الموقع بالكامل',
      '',
      adsData.globalEnabled ? 'success' : 'warning'
    );
  });

  document.getElementById('btn-add-ad')?.addEventListener('click', () => openAdDrawer('leaderboard'));
  render();
}

function render() {
  const killBtn = document.getElementById('btn-kill-all-ads');
  if (killBtn) {
    killBtn.textContent = adsData.globalEnabled ? '⛔ إيقاف كل الإعلانات بضغطة واحدة' : '▶ إعادة تفعيل جميع الإعلانات';
    killBtn.className = adsData.globalEnabled ? 'btn btn-danger' : 'btn btn-primary';
  }

  const totalRev = adsData.items.reduce((s, a) => s + (a.revenue || 0), 0);
  const totalImp = adsData.items.reduce((s, a) => s + (a.impressions || 0), 0);
  const totalClk = adsData.items.reduce((s, a) => s + (a.clicks || 0), 0);
  const avgCtr = totalImp ? ((totalClk / totalImp) * 100).toFixed(2) : '0.00';

  const root = document.getElementById('ads-root');
  root.innerHTML = `
    <!-- ملخص الأداء -->
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:var(--sp-4)">
      <div class="stat-card" data-tint="gold"><div class="stat-label">الإيراد التقديري</div><div class="stat-value num">$${totalRev.toLocaleString('en-US')}</div></div>
      <div class="stat-card" data-tint="teal"><div class="stat-label">مرات الظهور</div><div class="stat-value num">${(totalImp / 1000).toFixed(0)}K</div></div>
      <div class="stat-card" data-tint="blue"><div class="stat-label">إجمالي النقرات</div><div class="stat-value num">${totalClk.toLocaleString('en-US')}</div></div>
      <div class="stat-card" data-tint="green"><div class="stat-label">متوسط نسبة النقر (CTR)</div><div class="stat-value num">${avgCtr}%</div></div>
    </div>

    <!-- خريطة مواضع الإعلانات البصرية (Visual Site Placement Map) -->
    <section class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">خريطة مواضع الإعلانات البصرية (اضغط على أي موضع لإضافة إعلان)</h3>
          <p class="card-subtitle">مخطط مصغّر لهيكل الموقع العام يوضح جميع المواضع الثمانية المتاحة</p>
        </div>
        <span class="badge ${adsData.globalEnabled ? 'badge-success' : 'badge-cancelled'}">${adsData.globalEnabled ? 'الإعلانات نشطة' : 'الإعلانات متوقفة عالمياً'}</span>
      </div>

      <div style="padding:16px;border-radius:16px;background:var(--bg);border:1px solid var(--border);display:flex;flex-direction:column;gap:12px;max-width:780px;margin-inline:auto">
        <button type="button" class="btn btn-secondary" data-zone="leaderboard" style="border-style:dashed;border-color:var(--primary);height:54px">
          📢 أعلى الصفحة (Leaderboard 728×90) — نشط
        </button>
        <div style="display:grid;grid-template-columns:2fr 1fr;gap:12px">
          <div style="display:flex;flex-direction:column;gap:10px">
            <button type="button" class="btn btn-secondary" data-zone="between-matches" style="border-style:dashed;height:48px">⚽ بين المباريات في القائمة</button>
            <button type="button" class="btn btn-secondary" data-zone="in-article" style="border-style:dashed;border-color:var(--gold);height:48px">📰 داخل الخبر (بعد الفقرة n)</button>
            <button type="button" class="btn btn-secondary" data-zone="below-article" style="border-style:dashed;height:48px">▶ أسفل الخبر (فيديو / بانر)</button>
          </div>
          <button type="button" class="btn btn-secondary" data-zone="sidebar" style="border-style:dashed;border-color:var(--accent);height:100%;white-space:normal">
            📌 الشريط الجانبي<br>(300×250 / 300×600)
          </button>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px">
          <button type="button" class="btn btn-secondary btn-sm" data-zone="mobile-sticky" style="border-style:dashed">📱 شريط ثابت أسفل الموبايل</button>
          <button type="button" class="btn btn-secondary btn-sm" data-zone="interstitial" style="border-style:dashed">🪟 نافذة منبثقة (Interstitial)</button>
          <button type="button" class="btn btn-secondary btn-sm" data-zone="background" style="border-style:dashed">🎨 خلفية الصفحة (Skin)</button>
        </div>
      </div>
    </section>

    <!-- جدول الوحدات الإعلانية -->
    <section class="card">
      <div class="card-header"><h3 class="card-title">الوحدات الإعلانية وتقارير الأداء (CTR & A/B)</h3></div>
      <div class="table-wrap">
        <table class="data-table responsive-cards">
          <thead><tr><th>الإعلان</th><th>الشبكة / النوع</th><th>الموضع</th><th>الظهور</th><th>CTR</th><th>اختبار A/B</th><th>الإيراد</th><th>الحالة</th></tr></thead>
          <tbody>
            ${adsData.items.map((a) => {
              const ctr = a.impressions ? ((a.clicks / a.impressions) * 100).toFixed(2) : '0.00';
              return `
                <tr>
                  <td data-label="الإعلان"><strong>${a.name}</strong><div style="font-size:11px;color:var(--muted)">${a.countries}</div></td>
                  <td data-label="النوع"><span class="badge badge-teal">${a.type}</span></td>
                  <td data-label="الموضع" style="font-size:12px">${a.placementAr}</td>
                  <td data-label="الظهور" class="num">${a.impressions.toLocaleString('en-US')}</td>
                  <td data-label="CTR"><span class="badge badge-success num">${ctr}%</span></td>
                  <td data-label="A/B">${a.abTest ? '<span class="badge badge-gold">A/B نشط</span>' : '<span style="color:var(--disabled);font-size:12px">عادي</span>'}</td>
                  <td data-label="الإيراد" class="score-num">$${a.revenue}</td>
                  <td data-label="الحالة">
                    <label class="toggle-switch"><input type="checkbox" data-ad-toggle="${a.id}" ${a.active ? 'checked' : ''}><span class="toggle-track"><span class="toggle-thumb"></span></span></label>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </section>

    <!-- ads.txt ولافتة موافقة الكوكيز -->
    <div style="display:grid;grid-template-columns:1.4fr 1fr;gap:var(--sp-6)" class="ads-bottom-grid">
      <section class="card">
        <div class="card-header">
          <h3 class="card-title">ملف ads.txt (قابل للتعديل مباشرة)</h3>
          <button type="button" class="btn btn-primary btn-sm" id="btn-save-adstxt">حفظ ملف ads.txt</button>
        </div>
        <textarea class="textarea num" id="txt-ads-txt" dir="ltr" style="min-height:110px;font-family:monospace;font-size:12px">${adsData.adsTxt}</textarea>
      </section>

      <section class="card">
        <div class="card-header"><h3 class="card-title">لافتة موافقة الكوكيز (Cookie Consent)</h3></div>
        <p style="font-size:12px;color:var(--muted);margin-bottom:14px">الالتزام بسياسات الخصوصية (GDPR / AdSense Consent) عند عرض الإعلانات المخصصة وجمع عناوين IP.</p>
        <label style="display:flex;align-items:center;justify-content:space-between;padding:12px;border-radius:12px;background:var(--surface-2)">
          <strong style="font-size:13px">تفعيل لافتة موافقة الكوكيز في الموقع العام</strong>
          <span class="toggle-switch"><input type="checkbox" id="chk-cookie-consent" ${adsData.cookieConsentEnabled ? 'checked' : ''}><span class="toggle-track"><span class="toggle-thumb"></span></span></span>
        </label>
      </section>
    </div>
  `;

  root.querySelectorAll('[data-zone]').forEach((b) => b.addEventListener('click', () => openAdDrawer(b.dataset.zone)));
  root.querySelectorAll('[data-ad-toggle]').forEach((chk) => {
    chk.addEventListener('change', async () => {
      const ad = adsData.items.find((x) => x.id === chk.dataset.adToggle);
      if (ad) ad.active = chk.checked;
      await api.saveAds(adsData);
      showToast(ad.active ? 'تم تفعيل الإعلان ✔' : 'تم إيقاف الإعلان', '', 'info', 2000);
    });
  });
  document.getElementById('btn-save-adstxt')?.addEventListener('click', async () => {
    adsData.adsTxt = document.getElementById('txt-ads-txt').value;
    await api.saveAds(adsData);
    showToast('تم حفظ ملف ads.txt بنجاح ✔', '', 'success');
  });
  document.getElementById('chk-cookie-consent')?.addEventListener('change', async (e) => {
    adsData.cookieConsentEnabled = e.target.checked;
    await api.saveAds(adsData);
    showToast('تم تحديث إعدادات لافتة الكوكيز ✔', '', 'info');
  });
}

function openAdDrawer(placement = 'leaderboard') {
  openDrawer({
    title: 'إضافة وحدة إعلانية جديدة',
    bodyHtml: `
      <div style="display:flex;flex-direction:column;gap:12px">
        <div class="form-group"><label class="form-label">اسم الإعلان</label><input class="input" id="nad-name" placeholder="مثال: راعي قمة الدوري"></div>
        <div class="form-group"><label class="form-label">النوع / الشبكة</label>
          <select class="select" id="nad-type">
            <option>Google AdSense</option><option>Google Ad Manager</option><option>فيديو / YouTube</option>
            <option>Alibaba / أفلييت</option><option>بانر مخصص</option><option>كود HTML مخصص</option>
          </select>
        </div>
        <div class="form-group"><label class="form-label">الموضع</label>
          <select class="select" id="nad-place">
            <option value="leaderboard" ${placement === 'leaderboard' ? 'selected' : ''}>أعلى الصفحة (Leaderboard)</option>
            <option value="sidebar" ${placement === 'sidebar' ? 'selected' : ''}>الشريط الجانبي</option>
            <option value="in-article" ${placement === 'in-article' ? 'selected' : ''}>داخل الخبر</option>
            <option value="below-article" ${placement === 'below-article' ? 'selected' : ''}>أسفل الخبر</option>
            <option value="between-matches" ${placement === 'between-matches' ? 'selected' : ''}>بين المباريات</option>
            <option value="mobile-sticky" ${placement === 'mobile-sticky' ? 'selected' : ''}>شريط ثابت أسفل الموبايل</option>
            <option value="interstitial" ${placement === 'interstitial' ? 'selected' : ''}>نافذة منبثقة (Interstitial)</option>
            <option value="background" ${placement === 'background' ? 'selected' : ''}>خلفية الصفحة</option>
          </select>
        </div>
        <div class="form-group"><label class="form-label">كود الإعلان أو رابط الصورة</label><textarea class="textarea num" dir="ltr" id="nad-code" placeholder="<script>...</script>"></textarea></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
          <div class="form-group"><label class="form-label">تاريخ البدء</label><input type="date" class="input num" value="2026-11-30"></div>
          <div class="form-group"><label class="form-label">تاريخ الانتهاء</label><input type="date" class="input num" value="2026-12-31"></div>
        </div>
        <label style="display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:700">
          <span>تفعيل مقارنة A/B Testing</span>
          <span class="toggle-switch"><input type="checkbox" id="nad-ab"><span class="toggle-track"><span class="toggle-thumb"></span></span></span>
        </label>
      </div>
    `,
    footerHtml: `<button type="button" class="btn btn-secondary" data-close-drawer>إلغاء</button><button type="button" class="btn btn-primary" id="btn-save-nad">حفظ وتفعيل</button>`,
    onMount(dEl, close) {
      dEl.querySelector('#btn-save-nad').addEventListener('click', async () => {
        const placeSel = dEl.querySelector('#nad-place');
        adsData.items.unshift({
          id: `ad-${Date.now().toString().slice(-4)}`,
          name: dEl.querySelector('#nad-name').value.trim() || 'وحدة إعلانية جديدة',
          type: dEl.querySelector('#nad-type').value,
          placement: placeSel.value,
          placementAr: placeSel.options[placeSel.selectedIndex].text,
          devices: ['desktop', 'mobile'],
          pages: 'الكل',
          countries: 'الكل',
          active: true,
          abTest: dEl.querySelector('#nad-ab').checked,
          impressions: 0, clicks: 0, revenue: 0
        });
        await api.saveAds(adsData);
        close();
        render();
        showToast('تمت إضافة الإعلان وتفعيله في الموضع المحدد ✔', '', 'success');
      });
    }
  });
}

initAds();
