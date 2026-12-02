/* Flagship Meta & Instagram Analytics Controller (XSS-Safe, Paginated, Theme-Aware, Resilient) */

(() => {
  const HA = window.HazaziAnalytics;
  const shell = document.getElementById("metaShell");
  if (!shell || !HA) return;

  const API_URL = shell.dataset.apiUrl;
  const CSV_URL = shell.dataset.csvUrl;
  let period = "30d", customStart = "", customEnd = "", allPosts = [], page = 1;
  const PAGE_SIZE = 8;
  let lastPayload = null;
  const charts = { daily: null, reactions: null, types: null };

  const KPI_IDS = [
    "kFollowers", "kNewFollows", "kUnfollows", "kNetGrowth", "kReach", "kImpressions",
    "kPageViews", "kEngagements", "kClicks", "kVideoViews", "kAvgEr", "kNegFeedback",
  ];
  const TYPE_LABELS = { photo: "صورة", video: "فيديو", link: "رابط", text: "نص" };
  const setHtml = (id, html) => { const el = document.getElementById(id); if (el) el.innerHTML = html; };
  const setText = (id, txt) => { const el = document.getElementById(id); if (el) el.textContent = txt; };

  function destroyCharts() {
    Object.keys(charts).forEach((k) => { if (charts[k]) { charts[k].destroy(); charts[k] = null; } });
  }

  function renderHeatmap(rows) {
    const box = document.getElementById("metaHeatmapBox");
    if (!rows || !rows.length) {
      box.innerHTML = '<div class="an-unavailable">لا توجد بيانات كافية لبناء خريطة أوقات النشر بعد.</div>';
      return;
    }
    const maxV = Math.max(1, ...rows.flatMap((r) => r.slots));
    const slotHdrs = ["00–03", "03–06", "06–09", "09–12", "12–15", "15–18", "18–21", "21–24"];
    let html = '<div class="an-heatmap"><div class="an-hm-lbl">اليوم</div>' +
      slotHdrs.map((s) => `<div class="an-hm-lbl">${s}</div>`).join("");
    rows.forEach((r) => {
      html += `<div class="an-hm-lbl">${HA.esc(r.day)}</div>`;
      r.slots.forEach((val, idx) => {
        const alpha = val ? (0.18 + 0.78 * (val / maxV)).toFixed(2) : "0.06";
        const color = val && val / maxV > 0.55 ? "#fff" : "var(--an-text)";
        html += `<div class="an-hm-cell" style="background:rgba(14,165,233,${alpha});color:${color}" title="${HA.esc(r.day)} (${slotHdrs[idx]}): ${val} تفاعل">${val || ""}</div>`;
      });
    });
    box.innerHTML = html + "</div>";
  }

  function renderPostCards(containerId, list) {
    const el = document.getElementById(containerId);
    if (!list || !list.length) {
      el.innerHTML = '<div class="an-unavailable">لا توجد منشورات كافية في هذه الفترة.</div>';
      return;
    }
    el.innerHTML = list.map((p, i) => `
      <div class="an-step">
        <span class="an-step-num">${i + 1}</span>
        <div style="flex:1;min-width:0">
          <div style="font-weight:700;margin-bottom:3px">${HA.esc(p.message)}</div>
          <div class="an-kpi-sub">
            <span class="an-badge an-badge-info">${HA.esc(TYPE_LABELS[p.type] || p.type)}</span>
            <span class="an-num">${HA.esc(p.created_time)}</span>
            <span class="an-num">تفاعلات: <strong>${p.interactions}</strong></span>
            <span class="an-badge an-badge-ok an-num">${p.engagement_rate}%</span>
            ${p.permalink_url ? `<a href="${HA.esc(p.permalink_url)}" target="_blank" rel="noopener">فتح ↗</a>` : ""}
          </div>
        </div>
      </div>`).join("");
  }

  function renderPostsTable() {
    const q = (document.getElementById("postSearch").value || "").trim().toLowerCase();
    const tFilter = document.getElementById("postTypeFilter").value;
    const sortBy = document.getElementById("postSort").value;

    let rows = allPosts.filter((p) => {
      if (tFilter && p.type !== tFilter) return false;
      if (q && !(p.message || "").toLowerCase().includes(q)) return false;
      return true;
    });

    rows.sort((a, b) => {
      if (sortBy === "interactions") return b.interactions - a.interactions;
      if (sortBy === "er") return b.engagement_rate - a.engagement_rate;
      if (sortBy === "shares") return b.shares - a.shares;
      return String(b.created_time).localeCompare(String(a.created_time));
    });

    const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    if (page > totalPages) page = totalPages;
    const slice = rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

    const tbody = document.getElementById("metaPostsBody");
    tbody.innerHTML = slice.length ? slice.map((p) => `
      <tr>
        <td class="an-num">${HA.esc(p.created_time)}</td>
        <td><span class="an-badge an-badge-info">${HA.esc(TYPE_LABELS[p.type] || p.type)}</span></td>
        <td>${HA.esc(p.message)}</td>
        <td class="an-num"><strong>${p.reactions}</strong></td>
        <td class="an-num">${p.comments}</td>
        <td class="an-num">${p.shares}</td>
        <td><span class="an-badge an-badge-ok an-num">${p.engagement_rate}%</span></td>
        <td>${p.permalink_url ? `<a href="${HA.esc(p.permalink_url)}" target="_blank" rel="noopener" class="an-btn">فتح ↗</a>` : "—"}</td>
      </tr>`).join("") : '<tr><td colspan="8" style="text-align:center;color:var(--an-muted)">لا توجد منشورات مطابقة.</td></tr>';

    document.getElementById("metaPagerInfo").textContent = `صفحة ${page} من ${totalPages} (إجمالي ${rows.length} منشور)`;
    document.getElementById("btnPrevPage").disabled = page <= 1;
    document.getElementById("btnNextPage").disabled = page >= totalPages;
  }

  function renderCharts(d) {
    destroyCharts();
    const daily = d.daily || [];
    charts.daily = new Chart(document.getElementById("metaDailyChart"), {
      type: "line",
      data: {
        labels: daily.map((x) => x.date),
        datasets: [
          { label: "وصول الصفحة (Page Reach)", data: daily.map((x) => x.reach), borderColor: "#1877f2", backgroundColor: "rgba(24,119,242,0.14)", fill: true, tension: 0.35 },
          { label: "مشاهدات الصفحة (Page Views)", data: daily.map((x) => x.views || 0), borderColor: "#14b8a6", backgroundColor: "rgba(20,184,166,0.1)", fill: false, tension: 0.35 },
          { label: "وصول المنشورات (Post Reach)", data: daily.map((x) => x.post_reach || 0), borderColor: "#f59e0b", backgroundColor: "rgba(245,158,11,0.12)", fill: false, tension: 0.35 },
          { label: "مرات الظهور", data: daily.map((x) => x.impressions), borderColor: "#8b5cf6", tension: 0.35 },
          { label: "التفاعل", data: daily.map((x) => x.engagements), borderColor: "#10b981", tension: 0.35 },
        ],
      },
      options: HA.chartBaseOptions(),
    });

    const rx = d.reactions || {};
    charts.reactions = new Chart(document.getElementById("metaReactionsChart"), {
      type: "polarArea",
      data: {
        labels: ["إعجاب (Like)", "حب (Love)", "ضحك (Haha)", "واو (Wow)", "حزن (Sorry)", "غضب (Anger)"],
        datasets: [{
          data: [rx.like || 0, rx.love || 0, rx.haha || 0, rx.wow || 0, rx.sorry || 0, rx.anger || 0],
          backgroundColor: ["rgba(24,119,242,0.78)", "rgba(244,63,94,0.78)", "rgba(245,158,11,0.78)", "rgba(14,165,233,0.78)", "rgba(99,102,241,0.78)", "rgba(220,38,38,0.78)"],
        }],
      },
      options: HA.chartBaseOptions({ noScales: true }),
    });

    const pt = d.post_types || [];
    charts.types = new Chart(document.getElementById("metaTypesChart"), {
      type: "bar",
      data: {
        labels: pt.map((x) => `${x.label} (${x.count})`),
        datasets: [
          { label: "إجمالي التفاعلات", data: pt.map((x) => x.interactions), backgroundColor: "#0ea5e9", borderRadius: 8 },
          { label: "متوسط معدل التفاعل %", data: pt.map((x) => x.avg_er), backgroundColor: "#10b981", borderRadius: 8 },
        ],
      },
      options: HA.chartBaseOptions(),
    });
  }

  function renderAll(d) {
    lastPayload = d;
    const updEl = document.getElementById("anLastUpdated");
    if (updEl) updEl.textContent = `آخر تحديث: ${d.fetched_at || "الآن"}`;
    document.getElementById("metaDateBadge").textContent = `${d.start_date} ← ${d.end_date}`;

    const errBox = document.getElementById("metaErrorBox");
    const statusBadge = document.getElementById("metaStatusBadge");
    if (!d.connected) {
      if (statusBadge) { statusBadge.className = "an-badge an-badge-err"; statusBadge.textContent = "غير متصل / انتهى التوكن"; }
      if (errBox) { errBox.hidden = false; errBox.innerHTML = HA.cardErrorHtml(d.error || "تعذّر الاتصال بـ Meta Graph API", "window.__retryMeta"); }
      KPI_IDS.forEach((id) => HA.setTextReady(document.getElementById(id), "—"));
      setHtml("metaAudienceBox", '<div class="an-unavailable">بانتظار تجديد META_PAGE_ACCESS_TOKEN لعرض توزيع الجمهور.</div>');
      setHtml("metaHeatmapBox", '<div class="an-unavailable">بانتظار اتصال Meta لحساب أفضل أوقات النشر.</div>');
      setHtml("metaTop5", '<div class="an-unavailable">—</div>');
      setHtml("metaWorst5", '<div class="an-unavailable">—</div>');
      setHtml("igBox", '<div class="an-unavailable">سيتم فحص حساب Instagram تلقائياً فور اتصال Meta.</div>');
      setHtml("metaUnavailBox", '<div class="an-unavailable">حدّث META_PAGE_ACCESS_TOKEN في ملف .env بـ Long-Lived Page Token ثم اضغط «إعادة المحاولة».</div>');
      HA.toast("تعذّر الاتصال بـ Meta — تحقق من صلاحية التوكن", "err");
      return;
    }

    if (errBox) errBox.hidden = true;
    if (statusBadge) { statusBadge.className = "an-badge an-badge-ok"; statusBadge.textContent = "متصل · Graph API v21.0"; }
    if (d.page_name) setText("metaPageTitle", `${d.page_name} — تحليلات Meta & Instagram`);

    const k = d.kpis || {}, g = d.growth || {};
    HA.countUp(document.getElementById("kFollowers"), k.followers);
    document.getElementById("kFansSub").textContent = `المعجبون (Fans): ${(k.fans || 0).toLocaleString()}`;
    HA.countUp(document.getElementById("kNewFollows"), k.new_follows);
    HA.countUp(document.getElementById("kUnfollows"), k.unfollows);
    HA.countUp(document.getElementById("kNetGrowth"), k.net_growth, { prefix: k.net_growth > 0 ? "+" : "" });
    HA.countUp(document.getElementById("kReach"), k.reach);
    document.getElementById("kReachG").innerHTML = HA.growthHtml(g.reach);
    HA.countUp(document.getElementById("kImpressions"), k.impressions);
    document.getElementById("kImpressionsG").innerHTML = HA.growthHtml(g.impressions);
    HA.countUp(document.getElementById("kPageViews"), k.page_views);
    document.getElementById("kPageViewsG").innerHTML = HA.growthHtml(g.page_views);
    HA.countUp(document.getElementById("kEngagements"), k.engagements);
    document.getElementById("kEngagementsG").innerHTML = HA.growthHtml(g.engagements);
    HA.countUp(document.getElementById("kClicks"), k.action_clicks);
    HA.countUp(document.getElementById("kVideoViews"), k.video_views);
    HA.countUp(document.getElementById("kAvgEr"), k.avg_post_engagement, { decimals: 2, suffix: "%" });
    HA.countUp(document.getElementById("kNegFeedback"), k.negative_feedback);

    renderCharts(d);
    renderHeatmap(d.heatmap);

    const aud = d.audience || {};
    HA.renderWorldMap("metaWorldMap", aud.countries || []);
    const cList = (aud.countries || []).slice(0, 8).map((c) => `
      <div style="margin-bottom:8px">
        <div style="display:flex;justify-content:space-between;font-size:12.5px;font-weight:600;margin-bottom:3px">
          <span>${HA.esc(c.flag)} ${HA.esc(c.name)}</span><span class="an-num">${c.count.toLocaleString()} (${c.pct}%)</span>
        </div>
        <div class="an-bar-track"><div class="an-bar-fill" style="width:${Math.min(100, c.pct)}%"></div></div>
      </div>`).join("");
    const cityBadges = (aud.cities || []).slice(0, 8).map((ct) => `<span class="an-badge an-badge-muted">${HA.esc(ct.city)}: ${ct.count}</span>`).join(" ");
    document.getElementById("metaAudienceBox").innerHTML =
      (cList || '<div class="an-unavailable">لا توجد بيانات دول متاحة لهذه الصفحة.</div>') +
      (cityBadges ? `<div style="margin-top:12px;display:flex;gap:6px;flex-wrap:wrap">${cityBadges}</div>` : "") +
      `<div class="an-unavailable" style="margin-top:12px">${HA.esc(aud.demographics_note)}</div>`;

    renderPostCards("metaTop5", d.top_posts);
    renderPostCards("metaWorst5", d.worst_posts);
    allPosts = d.posts || [];
    page = 1;
    renderPostsTable();

    // Instagram (null-safe if section is commented out in template)
    const ig = d.instagram || {};
    const igBadge = document.getElementById("igStatusBadge");
    if (ig.linked) {
      if (igBadge) { igBadge.className = "an-badge an-badge-ok"; igBadge.textContent = `@${ig.username}`; }
      setHtml("igBox", `
        <div class="an-kpi-grid" style="margin-bottom:12px">
          <div class="an-kpi" style="--kpi-c:#e1306c"><div class="an-kpi-top"><span>متابعو IG</span></div><div class="an-kpi-val an-num">${ig.followers.toLocaleString()}</div></div>
          <div class="an-kpi" style="--kpi-c:#8b5cf6"><div class="an-kpi-top"><span>الوصول (Reach)</span></div><div class="an-kpi-val an-num">${ig.reach.toLocaleString()}</div></div>
          <div class="an-kpi" style="--kpi-c:#0ea5e9"><div class="an-kpi-top"><span>زيارات البروفايل</span></div><div class="an-kpi-val an-num">${ig.profile_views.toLocaleString()}</div></div>
          <div class="an-kpi" style="--kpi-c:#f59e0b"><div class="an-kpi-top"><span>Reels / فيديو</span></div><div class="an-kpi-val an-num">${ig.reels_count}</div></div>
        </div>` + (ig.media || []).slice(0, 5).map((m) => `<div class="an-step"><div style="flex:1"><strong>${HA.esc(m.type)}</strong> · ${HA.esc(m.caption)} <span class="an-num">(${m.likes} إعجاب · ${m.comments} تعليق)</span></div></div>`).join(""));
    } else {
      if (igBadge) { igBadge.className = "an-badge an-badge-muted"; igBadge.textContent = "غير مربوط"; }
      setHtml("igBox", `<div class="an-unavailable">${HA.esc(ig.note || "لا يوجد حساب Instagram Business مربوط بهذه الصفحة.")}</div>`);
    }

    // Unavailable metrics transparency (null-safe)
    const unav = d.unavailable_metrics || [];
    setHtml("metaUnavailBox", unav.length
      ? `<div class="an-unavailable">بعض المقاييس لم يُرجعها Graph API v21.0 لهذه الصفحة (موقوفة من Meta أو تتطلب صلاحية إضافية):<div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap">${unav.map((u) => `<span class="an-badge an-badge-warn">${HA.esc(u)}</span>`).join("")}</div></div>`
      : '<div class="an-badge an-badge-ok">جميع مقاييس Graph API v21.0 المتاحة تم سحبها بنجاح 100%.</div>');

    HA.toast("تم تحديث تحليلات Meta بنجاح", "ok");
  }

  async function loadMeta(refresh = false) {
    const grid = document.getElementById("metaKpiGrid");
    if (grid) grid.classList.add("is-loading");
    HA.showSkeletons(KPI_IDS);
    ["metaAudienceBox", "metaTop5", "metaWorst5", "igBox"].forEach((id) => {
      setHtml(id, HA.skelRowsHtml(3));
    });

    const qs = customStart && customEnd ? `start_date=${customStart}&end_date=${customEnd}` : `period=${period}`;
    const csvEl = document.getElementById("anCsvBtn");
    if (csvEl) csvEl.href = `${CSV_URL}?kind=meta&${qs}`;

    try {
      const res = await HA.safeFetch(`${API_URL}?${qs}${refresh ? "&refresh=1" : ""}`, 30000);
      grid.classList.remove("is-loading");
      if (!res.ok) {
        document.getElementById("metaErrorBox").hidden = false;
        document.getElementById("metaErrorBox").innerHTML = HA.cardErrorHtml(res.error, "window.__retryMeta");
        KPI_IDS.forEach((id) => HA.setTextReady(document.getElementById(id), "—"));
        HA.toast(res.error, "err");
        return;
      }
      renderAll(res.data);
    } catch (err) {
      grid.classList.remove("is-loading");
      document.getElementById("metaErrorBox").hidden = false;
      document.getElementById("metaErrorBox").innerHTML = HA.cardErrorHtml(err.message || "خطأ غير متوقع في عرض بيانات Meta", "window.__retryMeta");
      KPI_IDS.forEach((id) => HA.setTextReady(document.getElementById(id), "—"));
    }
  }

  window.__retryMeta = () => loadMeta(true);

  document.querySelectorAll("#anPeriodGroup .an-pbtn").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll("#anPeriodGroup .an-pbtn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active"); period = b.dataset.period; customStart = ""; customEnd = ""; loadMeta();
  }));
  document.getElementById("anApplyDates")?.addEventListener("click", () => {
    customStart = document.getElementById("anStartDate").value;
    customEnd = document.getElementById("anEndDate").value;
    if (customStart && customEnd) loadMeta();
  });
  document.getElementById("anRefreshBtn")?.addEventListener("click", () => loadMeta(true));
  document.getElementById("postSearch")?.addEventListener("input", () => { page = 1; renderPostsTable(); });
  document.getElementById("postTypeFilter")?.addEventListener("change", () => { page = 1; renderPostsTable(); });
  document.getElementById("postSort")?.addEventListener("change", () => { page = 1; renderPostsTable(); });
  document.getElementById("btnPrevPage")?.addEventListener("click", () => { if (page > 1) { page -= 1; renderPostsTable(); } });
  document.getElementById("btnNextPage")?.addEventListener("click", () => { page += 1; renderPostsTable(); });

  // Auto re-theme charts when dashboard Light/Dark mode toggles
  document.getElementById("btn-theme-toggle")?.addEventListener("click", () => {
    setTimeout(() => { if (lastPayload && lastPayload.connected) renderCharts(lastPayload); }, 80);
  });

  loadMeta();
})();
