/* Enterprise GA4 Controller (Theme-Aware Charts, Heatmap, Safe Fetch & XSS-Escaped) */

(() => {
  const HA = window.HazaziAnalytics;
  const shell = document.getElementById("ga4Shell");
  if (!shell || !HA) return;

  const API_URL = shell.dataset.apiUrl, RT_URL = shell.dataset.rtUrl, CSV_URL = shell.dataset.csvUrl;
  let period = "30d", customStart = "", customEnd = "", lastData = null;
  const charts = { daily: null, chan: null, dev: null };
  const KPI_IDS = ["gRt", "gUsers", "gNewUsers", "gSess", "gViews", "gEng", "gDur", "gEvents"];

  function destroyCharts() { Object.keys(charts).forEach((k) => { if (charts[k]) { charts[k].destroy(); charts[k] = null; } }); }

  function renderHeatmap(rows) {
    const box = document.getElementById("ga4HeatmapBox");
    if (!rows || !rows.length) { box.innerHTML = '<div class="an-unavailable">لا توجد بيانات كافية.</div>'; return; }
    const maxV = Math.max(1, ...rows.flatMap((r) => r.slots));
    const hdrs = ["00–03", "03–06", "06–09", "09–12", "12–15", "15–18", "18–21", "21–24"];
    let html = '<div class="an-heatmap"><div class="an-hm-lbl">اليوم</div>' + hdrs.map((s) => `<div class="an-hm-lbl">${s}</div>`).join("");
    rows.forEach((r) => {
      html += `<div class="an-hm-lbl">${HA.esc(r.day)}</div>`;
      r.slots.forEach((val, idx) => {
        const a = val ? (0.16 + 0.8 * (val / maxV)).toFixed(2) : "0.06";
        const col = val && val / maxV > 0.55 ? "#fff" : "var(--an-text)";
        html += `<div class="an-hm-cell" style="background:rgba(99,102,241,${a});color:${col}" title="${HA.esc(r.day)} (${hdrs[idx]}): ${val} جلسة">${val || ""}</div>`;
      });
    });
    box.innerHTML = html + "</div>";
  }

  function renderCharts(d) {
    destroyCharts();
    charts.daily = new Chart(document.getElementById("ga4DailyChart"), {
      type: "line",
      data: {
        labels: (d.daily || []).map((x) => x.date),
        datasets: [
          { label: "المستخدمون (الحالي)", data: (d.daily || []).map((x) => x.users), borderColor: "#0ea5e9", backgroundColor: "rgba(14,165,233,0.14)", fill: true, tension: 0.35 },
          { label: "المشاهدات", data: (d.daily || []).map((x) => x.views), borderColor: "#10b981", tension: 0.35 },
          { label: "المستخدمون (الفترة السابقة)", data: (d.daily || []).map((x) => x.prev_users || 0), borderColor: "#94a3b8", borderDash: [5, 5], tension: 0.35 },
        ],
      },
      options: HA.chartBaseOptions(),
    });

    charts.chan = new Chart(document.getElementById("ga4ChanChart"), {
      type: "doughnut",
      data: {
        labels: (d.channels || []).map((c) => c.channel),
        datasets: [{ data: (d.channels || []).map((c) => c.sessions), backgroundColor: ["#0ea5e9", "#10b981", "#6366f1", "#f59e0b", "#ec4899", "#14b8a6"] }],
      },
      options: HA.chartBaseOptions({ noScales: true, cutout: "60%" }),
    });

    const techLabels = [...(d.devices || []).map((x) => x.device), ...(d.browsers || []).slice(0, 4).map((x) => x.name)];
    const techVals = [...(d.devices || []).map((x) => x.users), ...(d.browsers || []).slice(0, 4).map((x) => x.users)];
    charts.dev = new Chart(document.getElementById("ga4DevChart"), {
      type: "bar",
      data: { labels: techLabels, datasets: [{ label: "المستخدمون", data: techVals, backgroundColor: "#6366f1", borderRadius: 7 }] },
      options: HA.chartBaseOptions({ indexAxis: "y" }),
    });
  }

  async function loadGA4(refresh = false) {
    HA.showSkeletons(KPI_IDS);
    ["ga4SourceBox", "ga4CampBox", "ga4EventsBox"].forEach((id) => { document.getElementById(id).innerHTML = HA.skelRowsHtml(4); });

    const qs = customStart && customEnd ? `start_date=${customStart}&end_date=${customEnd}` : `period=${period}`;
    const csvEl = document.getElementById("anCsvBtn");
    if (csvEl) csvEl.href = `${CSV_URL}?kind=ga4&${qs}`;

    const [rtRes, dRes] = await Promise.all([
      HA.safeFetch(`${RT_URL}${refresh ? "?refresh=1" : ""}`),
      HA.safeFetch(`${API_URL}?${qs}${refresh ? "&refresh=1" : ""}`),
    ]);

    if (rtRes.ok && rtRes.data.connected) {
      HA.countUp(document.getElementById("gRt"), rtRes.data.active_users);
      document.getElementById("gRtSub").textContent = (rtRes.data.countries || []).slice(0, 2).map((c) => `${c.country} (${c.users})`).join(" · ") || "آخر 30 دقيقة";
    } else { HA.setTextReady(document.getElementById("gRt"), "—"); }

    const errBox = document.getElementById("ga4ErrorBox"), badge = document.getElementById("ga4StatusBadge");
    if (!dRes.ok || !dRes.data.connected) {
      badge.className = "an-badge an-badge-err"; badge.textContent = "خطأ في الاتصال";
      errBox.hidden = false;
      errBox.innerHTML = HA.cardErrorHtml((dRes.ok ? dRes.data.error : dRes.error) || "تعذّر الاتصال بـ GA4", "window.__retryGA4");
      KPI_IDS.forEach((id) => HA.setTextReady(document.getElementById(id), "—"));
      HA.toast("تعذّر تحميل بيانات GA4", "err");
      return;
    }

    const d = dRes.data;
    lastData = d;
    errBox.hidden = true;
    badge.className = "an-badge an-badge-ok"; badge.textContent = "متصل · GA4 Data API";
    document.getElementById("ga4DateBadge").textContent = `${d.start_date} ← ${d.end_date}`;
    const upd = document.getElementById("anLastUpdated");
    if (upd) upd.textContent = `آخر تحديث: ${d.fetched_at || "الآن"}`;

    const k = d.kpis, g = d.growth || {};
    HA.countUp(document.getElementById("gUsers"), k.active_users);
    document.getElementById("gUsersG").innerHTML = HA.growthHtml(g.users);
    HA.countUp(document.getElementById("gNewUsers"), k.new_users);
    document.getElementById("gRetSub").textContent = `عائدون: ${(k.returning_users || 0).toLocaleString()}`;
    HA.countUp(document.getElementById("gSess"), k.sessions);
    document.getElementById("gSessG").innerHTML = HA.growthHtml(g.sessions);
    HA.countUp(document.getElementById("gViews"), k.pageviews);
    document.getElementById("gViewsG").innerHTML = HA.growthHtml(g.pageviews);
    HA.countUp(document.getElementById("gEng"), k.engagement_rate, { decimals: 1, suffix: "%" });
    document.getElementById("gBounceSub").textContent = `معدل الارتداد: ${k.bounce_rate}%`;
    HA.setTextReady(document.getElementById("gDur"), k.avg_duration);
    HA.countUp(document.getElementById("gEvents"), k.events_count || 0);
    document.getElementById("gConvSub").textContent = `التحويلات: ${(k.conversions || 0).toLocaleString()}`;

    renderCharts(d);
    renderHeatmap(d.heatmap);

    document.getElementById("ga4SourceBox").innerHTML = (d.source_medium || []).map((s) =>
      `<div style="display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid var(--an-border);font-size:12.5px"><strong>${HA.esc(s.name)}</strong><span class="an-num">${s.sessions} جلسة · ${s.engagement}%</span></div>`
    ).join("") || '<div class="an-unavailable">لا توجد بيانات مصدر/وسيط.</div>';

    document.getElementById("ga4CampBox").innerHTML =
      (d.campaigns || []).slice(0, 5).map((c) => `<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--an-border);font-size:12.5px"><span>${HA.esc(c.name)}</span><strong class="an-num">${c.sessions}</strong></div>`).join("") +
      '<div style="margin-top:10px;display:flex;gap:5px;flex-wrap:wrap">' + (d.countries || []).slice(0, 6).map((c) => `<span class="an-badge an-badge-info">${HA.esc(c.country)}: ${c.users}</span>`).join("") + "</div>";

    document.getElementById("ga4EventsBox").innerHTML = (d.events || []).map((e) =>
      `<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--an-border);font-size:12.5px"><code>${HA.esc(e.event)}</code><strong class="an-num">${e.count.toLocaleString()}</strong></div>`
    ).join("") || '<div class="an-unavailable">لا توجد أحداث.</div>';

    document.getElementById("ga4PagesBody").innerHTML = (d.top_pages || []).map((p) =>
      `<tr><td style="direction:ltr;font-size:12px">${HA.esc(p.path)}</td><td class="an-num"><strong>${p.views}</strong></td><td class="an-num">${p.users}</td><td class="an-num">${HA.esc(p.avg_engagement)}</td></tr>`
    ).join("");
    document.getElementById("ga4LandingBody").innerHTML = (d.landing_pages || []).map((p) =>
      `<tr><td style="direction:ltr;font-size:12px">${HA.esc(p.path)}</td><td class="an-num"><strong>${p.sessions}</strong></td><td class="an-num">${p.users}</td><td class="an-num">${p.engagement}%</td></tr>`
    ).join("");

    HA.toast("تم تحديث بيانات GA4 بنجاح", "ok");
  }

  window.__retryGA4 = () => loadGA4(true);
  HA.wireTableSearch("ga4PageSearch", "ga4PagesBody");
  document.querySelectorAll("#anPeriodGroup .an-pbtn").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll("#anPeriodGroup .an-pbtn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active"); period = b.dataset.period; customStart = ""; customEnd = ""; loadGA4();
  }));
  document.getElementById("anApplyDates")?.addEventListener("click", () => {
    customStart = document.getElementById("anStartDate").value; customEnd = document.getElementById("anEndDate").value;
    if (customStart && customEnd) loadGA4();
  });
  document.getElementById("anRefreshBtn")?.addEventListener("click", () => loadGA4(true));
  document.getElementById("btn-theme-toggle")?.addEventListener("click", () => setTimeout(() => { if (lastData) renderCharts(lastData); }, 80));
  loadGA4();
})();
