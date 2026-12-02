/* Enterprise Site Health Controller: PageSpeed (Lab + CrUX + History) & Full Clarity Charts */

(() => {
  const HA = window.HazaziAnalytics;
  const shell = document.getElementById("healthShell");
  if (!shell || !HA) return;

  const PSI_URL = shell.dataset.psiUrl, CLARITY_URL = shell.dataset.clarityUrl;
  const charts = { hist: null, dev: null, br: null, os: null };
  const CLARITY_KPIS = ["cSess", "cUsers", "cScroll", "cRage", "cDead", "cQuick", "cExc", "cErr"];
  let lastClarity = null, lastPsi = null;

  function gaugeColor(s) { return s >= 90 ? "#10b981" : (s >= 50 ? "#f59e0b" : "#f43f5e"); }

  function renderDeviceBlock(title, obj) {
    if (!obj) return "";
    const crux = obj.crux && obj.crux.available
      ? `<div style="margin-top:12px"><span class="an-badge an-badge-info">CrUX الميداني (${HA.esc(obj.crux.overall)})</span>
         <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">
           <span class="an-badge an-badge-muted an-num">LCP: ${HA.esc(obj.crux.lcp)}</span>
           <span class="an-badge an-badge-muted an-num">INP: ${HA.esc(obj.crux.inp)}</span>
           <span class="an-badge an-badge-muted an-num">CLS: ${HA.esc(obj.crux.cls)}</span>
           <span class="an-badge an-badge-muted an-num">TTFB: ${HA.esc(obj.crux.ttfb)}</span>
         </div></div>`
      : '<div class="an-unavailable" style="margin-top:10px">بيانات CrUX الميدانية غير متوفرة بعد (تتطلب حجم زيارات Chrome كافياً آخر 28 يوماً).</div>';

    const opps = (obj.opportunities || []).length
      ? '<div style="margin-top:12px"><strong style="font-size:12.5px">أهم فرص التسريع:</strong>' +
        obj.opportunities.map((o) => `<div style="display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid var(--an-border);font-size:12px"><span>${HA.esc(o.title)}</span><strong class="an-num" style="color:#d97706">${HA.esc(o.savings)}</strong></div>`).join("") + "</div>"
      : "";

    return `<div class="an-card">
      <h3 class="an-card-title" style="margin-bottom:14px">${HA.esc(title)}</h3>
      <div class="an-gauges">
        <div><div class="an-gauge-ring an-num" style="--g-c:${gaugeColor(obj.performance)}">${obj.performance}</div><small>الأداء</small></div>
        <div><div class="an-gauge-ring an-num" style="--g-c:${gaugeColor(obj.seo)}">${obj.seo}</div><small>SEO</small></div>
        <div><div class="an-gauge-ring an-num" style="--g-c:${gaugeColor(obj.accessibility)}">${obj.accessibility}</div><small>الوصول</small></div>
        <div><div class="an-gauge-ring an-num" style="--g-c:${gaugeColor(obj.best_practices)}">${obj.best_practices}</div><small>الممارسات</small></div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:14px">
        <span class="an-badge an-badge-info an-num">Lab LCP: ${HA.esc(obj.vitals.lcp)}</span>
        <span class="an-badge an-badge-info an-num">FCP: ${HA.esc(obj.vitals.fcp)}</span>
        <span class="an-badge an-badge-info an-num">CLS: ${HA.esc(obj.vitals.cls)}</span>
        <span class="an-badge an-badge-info an-num">TBT: ${HA.esc(obj.vitals.tbt)}</span>
      </div>
      ${crux}${opps}
    </div>`;
  }

  function renderHistoryChart(history) {
    const card = document.getElementById("psiHistCard");
    if (!history || history.length < 1) { card.hidden = true; return; }
    card.hidden = false;
    if (charts.hist) charts.hist.destroy();
    charts.hist = new Chart(document.getElementById("psiHistChart"), {
      type: "line",
      data: {
        labels: history.map((h) => h.date),
        datasets: [
          { label: "أداء الجوال", data: history.map((h) => h.mobile_perf), borderColor: "#0ea5e9", tension: 0.3 },
          { label: "أداء الكمبيوتر", data: history.map((h) => h.desktop_perf), borderColor: "#10b981", tension: 0.3 },
        ],
      },
      options: HA.chartBaseOptions(),
    });
  }

  async function runPsi() {
    const box = document.getElementById("psiContainer");
    const target = document.getElementById("psiUrl").value.trim();
    box.className = "";
    box.innerHTML = HA.skelRowsHtml(4);
    const res = await HA.safeFetch(`${PSI_URL}?url=${encodeURIComponent(target)}&refresh=1`, 40000);
    if (!res.ok || !res.data.connected) {
      box.innerHTML = HA.cardErrorHtml((res.ok ? res.data.error : res.error) || "فشل فحص PageSpeed", "window.__retryPsi");
      HA.toast("فشل فحص PageSpeed Insights", "err");
      return;
    }
    lastPsi = res.data;
    box.innerHTML = `<div class="an-grid-equal">${renderDeviceBlock("الجوال (Mobile)", res.data.mobile)}${renderDeviceBlock("الكمبيوتر (Desktop)", res.data.desktop)}</div>`;
    renderHistoryChart(res.data.history);
    HA.toast("تم إكمال فحص PageSpeed وحفظه في السجل التاريخي", "ok");
  }

  function renderClarityCharts(b) {
    ["dev", "br", "os"].forEach((k) => { if (charts[k]) { charts[k].destroy(); charts[k] = null; } });
    const devs = b.devices || [], brs = b.browsers || [], oss = b.os_list || [];
    charts.dev = new Chart(document.getElementById("cDevChart"), {
      type: "doughnut",
      data: { labels: devs.map((x) => x.name), datasets: [{ data: devs.map((x) => x.count), backgroundColor: ["#0ea5e9", "#6366f1", "#10b981", "#f59e0b"] }] },
      options: HA.chartBaseOptions({ noScales: true, cutout: "58%" }),
    });
    charts.br = new Chart(document.getElementById("cBrChart"), {
      type: "bar",
      data: { labels: brs.map((x) => x.name), datasets: [{ label: "الجلسات", data: brs.map((x) => x.count), backgroundColor: "#6366f1", borderRadius: 7 }] },
      options: HA.chartBaseOptions({ indexAxis: "y" }),
    });
    charts.os = new Chart(document.getElementById("cOsChart"), {
      type: "bar",
      data: { labels: oss.map((x) => x.name), datasets: [{ label: "الجلسات", data: oss.map((x) => x.count), backgroundColor: "#14b8a6", borderRadius: 7 }] },
      options: HA.chartBaseOptions({ indexAxis: "y" }),
    });
  }

  async function loadClarity(refresh = false) {
    HA.showSkeletons(CLARITY_KPIS);
    const errBox = document.getElementById("clarityErrBox");
    const res = await HA.safeFetch(`${CLARITY_URL}${refresh ? "?refresh=1" : ""}`);
    if (!res.ok || !res.data.connected) {
      errBox.hidden = false;
      errBox.innerHTML = HA.cardErrorHtml((res.ok ? res.data.error : res.error) || "تعذّر الاتصال بـ Clarity", "window.__retryClarity");
      CLARITY_KPIS.forEach((id) => HA.setTextReady(document.getElementById(id), "—"));
      return;
    }
    errBox.hidden = true;
    lastClarity = res.data;
    const m = res.data.metrics, b = res.data.breakdowns || {};
    HA.countUp(document.getElementById("cSess"), m.sessions);
    HA.countUp(document.getElementById("cUsers"), m.distinct_users);
    HA.countUp(document.getElementById("cScroll"), m.scroll_depth, { decimals: 1, suffix: "%" });
    HA.countUp(document.getElementById("cRage"), m.rage_clicks);
    HA.countUp(document.getElementById("cDead"), m.dead_clicks);
    HA.countUp(document.getElementById("cQuick"), m.quickbacks);
    HA.countUp(document.getElementById("cExc"), m.excessive_scroll || 0);
    HA.countUp(document.getElementById("cErr"), m.script_errors || 0);
    renderClarityCharts(b);
    document.getElementById("cPagesBody").innerHTML = (b.popular_pages || []).length
      ? b.popular_pages.map((p) => `<tr><td style="direction:ltr;font-size:12px"><a href="${HA.esc(p.url)}" target="_blank" rel="noopener">${HA.esc(p.url)}</a></td><td class="an-num"><strong>${p.visits}</strong></td></tr>`).join("")
      : '<tr><td colspan="2" style="text-align:center;color:var(--an-muted)">لا توجد صفحات مسجّلة في Clarity بعد.</td></tr>';
  }

  window.__retryPsi = runPsi;
  window.__retryClarity = () => loadClarity(true);
  document.getElementById("btnRunPsi")?.addEventListener("click", runPsi);
  document.querySelectorAll(".psi-preset").forEach((b) => b.addEventListener("click", () => { document.getElementById("psiUrl").value = b.dataset.url; runPsi(); }));
  document.getElementById("btnClarityRefresh")?.addEventListener("click", () => loadClarity(true));
  document.getElementById("btn-theme-toggle")?.addEventListener("click", () => setTimeout(() => {
    if (lastClarity) renderClarityCharts(lastClarity.breakdowns || {});
    if (lastPsi) renderHistoryChart(lastPsi.history);
  }, 80));
  loadClarity();
})();
