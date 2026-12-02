/* Enterprise Search Console Controller (Tiers, Movers, Sitemaps, Search Types & XSS-Safe) */

(() => {
  const HA = window.HazaziAnalytics;
  const shell = document.getElementById("gscShell");
  if (!shell || !HA) return;

  const API_URL = shell.dataset.apiUrl, CSV_URL = shell.dataset.csvUrl, REDIR_URL = shell.dataset.redirectUrl;
  let period = "90d", customStart = "", customEnd = "", lastData = null;
  const charts = { daily: null, tiers: null };
  const KPI_IDS = ["sClicks", "sImpr", "sCtr", "sPos", "sTop3", "sPage1", "sQuick", "sSitemaps"];

  function destroyCharts() { Object.keys(charts).forEach((k) => { if (charts[k]) { charts[k].destroy(); charts[k] = null; } }); }

  function renderCharts(d) {
    destroyCharts();
    charts.daily = new Chart(document.getElementById("gscDailyChart"), {
      type: "line",
      data: {
        labels: (d.daily || []).map((x) => x.date),
        datasets: [
          { label: "النقرات", data: (d.daily || []).map((x) => x.clicks), borderColor: "#0ea5e9", backgroundColor: "rgba(14,165,233,0.14)", fill: true, tension: 0.35 },
          { label: "مرات الظهور", data: (d.daily || []).map((x) => x.impressions), borderColor: "#6366f1", tension: 0.35 },
        ],
      },
      options: HA.chartBaseOptions(),
    });

    const tc = d.tier_counts || {};
    charts.tiers = new Chart(document.getElementById("gscTiersChart"), {
      type: "bar",
      data: {
        labels: ["Top 3", "الصفحة الأولى (4–10)", "فرص سريعة (11–20)", "أبعد من 20"],
        datasets: [{ label: "عدد الكلمات", data: [tc.top3 || 0, tc.page1 || 0, tc.quick_win || 0, tc.low || 0], backgroundColor: ["#10b981", "#0ea5e9", "#f59e0b", "#f43f5e"], borderRadius: 8 }],
      },
      options: HA.chartBaseOptions(),
    });
  }

  async function loadGSC(refresh = false) {
    HA.showSkeletons(KPI_IDS);
    ["gscRisingBox", "gscFallingBox", "gscSitemapsBox", "gscQuickBox", "gsc404Box"].forEach((id) => { document.getElementById(id).innerHTML = HA.skelRowsHtml(3); });

    const qs = customStart && customEnd ? `start_date=${customStart}&end_date=${customEnd}` : `period=${period}`;
    const csvEl = document.getElementById("anCsvBtn");
    if (csvEl) csvEl.href = `${CSV_URL}?kind=gsc&${qs}`;

    const res = await HA.safeFetch(`${API_URL}?${qs}${refresh ? "&refresh=1" : ""}`);
    const errBox = document.getElementById("gscErrorBox"), badge = document.getElementById("gscStatusBadge");

    if (res.ok) {
      const errs = res.data.error_pages || [];
      document.getElementById("gsc404Box").innerHTML = errs.length ? errs.map((e) => `
        <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--an-border)">
          <div><strong style="color:#e11d48">${e.status_code}</strong> <code>${HA.esc(e.path)}</code> <span class="an-num">(${e.hits})</span></div>
          ${e.has_redirect ? '<span class="an-badge an-badge-ok">محوّل ✔</span>' : `<a href="${REDIR_URL}?old_path=${encodeURIComponent(e.path)}" class="an-btn an-btn-primary">تحويل 301</a>`}
        </div>`).join("") : '<div class="an-badge an-badge-ok">لا توجد صفحات 404 في هذه الفترة!</div>';
    }

    if (!res.ok || !res.data.connected) {
      badge.className = "an-badge an-badge-err"; badge.textContent = "خطأ في الاتصال";
      errBox.hidden = false;
      errBox.innerHTML = HA.cardErrorHtml((res.ok ? res.data.error : res.error) || "تعذّر الاتصال بـ Search Console", "window.__retryGSC");
      KPI_IDS.forEach((id) => HA.setTextReady(document.getElementById(id), "—"));
      HA.toast("تعذّر تحميل بيانات Search Console", "err");
      return;
    }

    const d = res.data;
    lastData = d;
    errBox.hidden = true;
    badge.className = "an-badge an-badge-ok"; badge.textContent = "متصل · GSC Webmasters";
    document.getElementById("gscDateBadge").textContent = `${d.start_date} ← ${d.end_date}`;
    const upd = document.getElementById("anLastUpdated");
    if (upd) upd.textContent = `آخر تحديث: ${d.fetched_at || "الآن"}`;

    const k = d.kpis, g = d.growth || {}, tc = d.tier_counts || {};
    HA.countUp(document.getElementById("sClicks"), k.clicks);
    document.getElementById("sClicksG").innerHTML = HA.growthHtml(g.clicks);
    HA.countUp(document.getElementById("sImpr"), k.impressions);
    document.getElementById("sImprG").innerHTML = HA.growthHtml(g.impressions);
    HA.countUp(document.getElementById("sCtr"), k.ctr, { decimals: 2, suffix: "%" });
    HA.countUp(document.getElementById("sPos"), k.position, { decimals: 1, prefix: "#" });
    HA.countUp(document.getElementById("sTop3"), tc.top3 || 0);
    HA.countUp(document.getElementById("sPage1"), tc.page1 || 0);
    HA.countUp(document.getElementById("sQuick"), tc.quick_win || 0);
    HA.countUp(document.getElementById("sSitemaps"), (d.sitemaps || []).length);

    renderCharts(d);

    const renderMovers = (list, isUp) => list.length ? list.map((m) => `
      <div style="display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid var(--an-border);font-size:12.5px">
        <strong>${HA.esc(m.query)}</strong>
        <span class="an-badge ${isUp ? "an-badge-ok" : "an-badge-err"} an-num">${m.delta_clicks >= 0 ? "+" : ""}${m.delta_clicks} نقرة (#${m.position})</span>
      </div>`).join("") : '<div class="an-unavailable">لا توجد تغييرات ملحوظة مقارنة بالفترة السابقة.</div>';
    document.getElementById("gscRisingBox").innerHTML = renderMovers(d.rising || [], true);
    document.getElementById("gscFallingBox").innerHTML = renderMovers(d.falling || [], false);

    const stBadges = (d.search_types || []).map((st) => `<span class="an-badge an-badge-info">${HA.esc(st.label)}: ${st.clicks} نقرة / ${st.impressions} ظهور</span>`).join(" ");
    const smRows = (d.sitemaps || []).map((sm) => `
      <div style="padding:7px 0;border-bottom:1px solid var(--an-border);font-size:12px">
        <div style="direction:ltr"><code>${HA.esc(sm.path)}</code></div>
        <div class="an-kpi-sub">مُرسل: <strong>${sm.submitted}</strong> · مفهرس: <strong>${sm.indexed}</strong> · أخطاء: <strong>${sm.errors}</strong></div>
      </div>`).join("");
    document.getElementById("gscSitemapsBox").innerHTML =
      (stBadges ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">${stBadges}</div>` : "") +
      (smRows || '<div class="an-unavailable">لم يتم العثور على Sitemaps مسجّلة في GSC.</div>');

    const qRowHtml = (rows) => rows.map((q) => `<tr><td><a href="https://www.google.com/search?q=${encodeURIComponent(q.query)}" target="_blank" rel="noopener"><strong>${HA.esc(q.query)}</strong></a></td><td class="an-num">${q.clicks}</td><td class="an-num">${q.impressions}</td><td class="an-num">${q.ctr}%</td><td><span class="an-tier ${HA.esc(q.tier)}">#${q.position}</span></td></tr>`).join("");
    document.getElementById("gscQuickBox").innerHTML = (d.quick_wins || []).length ? `<div class="an-table-wrap"><table class="an-table"><thead><tr><th>الكلمة</th><th>النقرات</th><th>الظهور</th><th>CTR</th><th>الترتيب</th></tr></thead><tbody>${qRowHtml(d.quick_wins)}</tbody></table></div>` : '<div class="an-unavailable">لا توجد فرص سريعة في هذه الفترة.</div>';
    document.getElementById("gscQBody").innerHTML = qRowHtml(d.queries || []);
    document.getElementById("gscPBody").innerHTML = (d.pages || []).map((p) => `<tr><td style="direction:ltr;font-size:12px"><a href="${HA.esc(p.page)}" target="_blank" rel="noopener">${HA.esc(p.page)}</a></td><td class="an-num"><strong>${p.clicks}</strong></td><td class="an-num">${p.impressions}</td><td class="an-num">${p.ctr}%</td><td class="an-num">#${p.position}</td></tr>`).join("");

    HA.toast("تم تحديث بيانات Search Console بنجاح", "ok");
  }

  window.__retryGSC = () => loadGSC(true);
  HA.wireTableSearch("gscQSearch", "gscQBody");
  document.querySelectorAll("#anPeriodGroup .an-pbtn").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll("#anPeriodGroup .an-pbtn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active"); period = b.dataset.period; customStart = ""; customEnd = ""; loadGSC();
  }));
  document.getElementById("anApplyDates")?.addEventListener("click", () => {
    customStart = document.getElementById("anStartDate").value; customEnd = document.getElementById("anEndDate").value;
    if (customStart && customEnd) loadGSC();
  });
  document.getElementById("anRefreshBtn")?.addEventListener("click", () => loadGSC(true));
  document.getElementById("btn-theme-toggle")?.addEventListener("click", () => setTimeout(() => { if (lastData) renderCharts(lastData); }, 80));
  loadGSC();
})();
