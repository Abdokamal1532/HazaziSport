/* Enterprise Analytics Engine: XSS Escape, Safe Fetch, Toasts, Theme-Aware Charts, CountUp & World Map */

window.HazaziAnalytics = (() => {
  // 1. Strict XSS Escaping for ALL external API strings
  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // 2. Toast Notification Stack
  function toast(msg, type = "ok") {
    let stack = document.getElementById("anToastStack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "anToastStack";
      stack.className = "an-toast-stack";
      document.body.appendChild(stack);
    }
    const item = document.createElement("div");
    item.className = `an-toast ${type}`;
    item.textContent = msg;
    stack.appendChild(item);
    setTimeout(() => { item.style.opacity = "0"; setTimeout(() => item.remove(), 240); }, 3400);
  }

  // 3. Safe Fetch with try/catch & timeout (NEVER leaves skeletons hanging forever)
  async function safeFetch(url, timeoutMs = 30000) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const resp = await fetch(url, { signal: ctrl.signal });
      clearTimeout(timer);
      if (!resp.ok) {
        return { ok: false, error: `HTTP ${resp.status}: فشل الاتصال بالخادم` };
      }
      const data = await resp.json();
      return { ok: true, data };
    } catch (err) {
      clearTimeout(timer);
      const msg = err.name === "AbortError" ? "انتهت مهلة الاتصال بالخادم (Timeout)" : (err.message || "خطأ غير متوقع في الشبكة");
      return { ok: false, error: msg };
    }
  }

  // 4. Theme-Aware Chart.js Colors
  function isDark() {
    const root = document.documentElement;
    return root.getAttribute("data-theme") === "dark" || document.body.classList.contains("dark-mode") || document.body.classList.contains("dark");
  }

  function chartColors() {
    const dark = isDark();
    return {
      text: dark ? "#cbd5e1" : "#334155",
      muted: dark ? "#94a3b8" : "#64748b",
      grid: dark ? "rgba(148,163,184,0.12)" : "rgba(15,23,42,0.07)",
      tooltipBg: dark ? "#0f172a" : "#ffffff",
      tooltipText: dark ? "#f8fafc" : "#0f172a",
    };
  }

  function chartBaseOptions(extra = {}) {
    const c = chartColors();
    const isCircular = Boolean(extra.noScales);
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 700, easing: "easeOutQuart" },
      interaction: isCircular
        ? { mode: "nearest", intersect: true }
        : { mode: "index", intersect: false },
      hover: isCircular
        ? { mode: "nearest", intersect: true }
        : { mode: "index", intersect: false },
      elements: {
        point: { radius: 3, hoverRadius: 7, hoverBorderWidth: 3, hitRadius: 16 },
        line: { borderWidth: 2.5 },
      },
      plugins: {
        legend: { position: "bottom", labels: { color: c.text, usePointStyle: true, boxWidth: 10, font: { family: "IBM Plex Sans Arabic", size: 12, weight: 600 }, padding: 14 } },
        tooltip: {
          enabled: true,
          backgroundColor: c.tooltipBg,
          titleColor: c.tooltipText,
          bodyColor: c.tooltipText,
          borderColor: "#0ea5e9",
          borderWidth: 1.5,
          padding: 12,
          cornerRadius: 12,
          displayColors: true,
          boxPadding: 5,
          titleFont: { family: "IBM Plex Sans Arabic", size: 13, weight: 700 },
          bodyFont: { family: "IBM Plex Sans Arabic", size: 12, weight: 600 },
        },
      },
      scales: isCircular ? undefined : {
        x: { ticks: { color: c.muted, font: { family: "IBM Plex Sans Arabic", size: 11 } }, grid: { color: c.grid } },
        y: { ticks: { color: c.muted, font: { family: "IBM Plex Sans Arabic", size: 11 } }, grid: { color: c.grid }, beginAtZero: true },
      },
      ...extra,
    };
  }

  // 5. Animated CountUp (respects prefers-reduced-motion)
  function countUp(el, target, opts = {}) {
    if (!el) return;
    el.classList.remove("an-skel", "an-skel-num", "an-skel-sm");
    const suffix = opts.suffix || "";
    const prefix = opts.prefix || "";
    const decimals = opts.decimals || 0;
    const end = Number(target);
    if (Number.isNaN(end)) { el.textContent = `${prefix}${target}${suffix}`; return; }
    const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      el.textContent = prefix + (decimals ? end.toFixed(decimals) : Math.round(end).toLocaleString()) + suffix;
      return;
    }
    const dur = 620, t0 = performance.now();
    function frame(now) {
      const p = Math.min(1, (now - t0) / dur);
      const val = end * (1 - Math.pow(1 - p, 3));
      el.textContent = prefix + (decimals ? val.toFixed(decimals) : Math.round(val).toLocaleString()) + suffix;
      if (p < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  function setTextReady(el, text) {
    if (!el) return;
    el.classList.remove("an-skel", "an-skel-num", "an-skel-sm");
    el.textContent = text;
  }

  function showSkeletons(ids) {
    ids.forEach((id) => {
      const el = document.getElementById(id);
      if (el) { el.textContent = ""; el.classList.add("an-skel", "an-skel-num"); }
    });
  }

  function skelRowsHtml(n = 4) {
    return Array.from({ length: n }, () => '<div class="an-skel an-skel-row"></div>').join("");
  }

  function growthHtml(g) {
    if (!g) return "";
    const arrow = g.direction === "up" ? "▲" : g.direction === "down" ? "▼" : "•";
    return `<span class="an-growth ${esc(g.direction)}">${arrow} ${esc(g.abs_pct)}%</span> عن الفترة السابقة`;
  }

  function cardErrorHtml(msg, retryFnName) {
    return `<div class="an-alert-box"><div><div class="an-alert-title">تعذّر تحميل البيانات</div><div class="an-alert-msg">${esc(msg)}</div></div><button type="button" class="an-btn an-btn-primary" onclick="${retryFnName}()">إعادة المحاولة</button></div>`;
  }

  function wireTableSearch(inputId, tbodyId) {
    const inp = document.getElementById(inputId);
    if (!inp) return;
    inp.addEventListener("input", () => {
      const q = inp.value.trim().toLowerCase();
      document.querySelectorAll(`#${tbodyId} tr`).forEach((tr) => {
        tr.style.display = !q || tr.textContent.toLowerCase().includes(q) ? "" : "none";
      });
    });
  }

  function renderWorldMap(containerId, countries, onClickCountry) {
    const el = document.getElementById(containerId);
    if (!el || typeof jsVectorMap === "undefined") return;
    el.innerHTML = "";
    const values = {}, meta = {};
    (countries || []).forEach((c) => {
      const code = (c.code || "").toUpperCase();
      if (code.length === 2 && code !== "XX") { values[code] = c.count || 0; meta[code] = c; }
    });
    try {
      new jsVectorMap({
        selector: `#${containerId}`,
        map: "world",
        backgroundColor: "transparent",
        zoomButtons: true,
        zoomOnScroll: false,
        regionStyle: {
          initial: { fill: isDark() ? "rgba(148,163,184,0.22)" : "rgba(148,163,184,0.32)", stroke: "rgba(148,163,184,0.22)", strokeWidth: 0.6 },
          hover: { fill: "#0ea5e9", cursor: "pointer" },
        },
        series: { regions: [{ attribute: "fill", scale: ["#bae6fd", "#0284c7", "#4f46e5"], values }] },
        onRegionTooltipShow(_e, tooltip, code) {
          const info = meta[code];
          tooltip.text(info ? `${info.flag || ""} ${info.name}: ${info.count} (${info.pct || 0}%)` : `${tooltip.text()} — 0`);
        },
        onRegionClick(_e, code) { if (meta[code] && typeof onClickCountry === "function") onClickCountry(code); },
      });
    } catch (_e) {
      el.innerHTML = '<div class="an-unavailable">تعذّر تحميل الخريطة التفاعلية.</div>';
    }
  }

  return { esc, toast, safeFetch, isDark, chartColors, chartBaseOptions, countUp, setTextReady, showSkeletons, skelRowsHtml, growthHtml, cardErrorHtml, wireTableSearch, renderWorldMap };
})();
