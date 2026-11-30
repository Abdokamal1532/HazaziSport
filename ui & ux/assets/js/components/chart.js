/**
 * هزازي سبورت — الرسوم البيانية التفاعلية الخفيفة (SVG Charts + #14 Chart Draw-In + #21 Progress Ring)
 */

/** رسم مصغّر Sparkline لآخر 7 أيام داخل الكروت الإحصائية */
export function renderSparkline(values = [], color = '#19D3C5') {
  if (!values.length) return '';
  const w = 150;
  const h = 34;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;

  const pts = values.map((v, idx) => {
    const x = (idx / Math.max(1, values.length - 1)) * (w - 8) + 4;
    const y = h - 5 - ((v - min) / span) * (h - 10);
    return [x, y];
  });

  const lineD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
  const areaD = `${lineD} L${pts[pts.length - 1][0].toFixed(1)},${h} L${pts[0][0].toFixed(1)},${h} Z`;
  const gradId = `spk-${Math.random().toString(36).slice(2, 8)}`;
  const last = pts[pts.length - 1];

  return `
    <svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${color}" stop-opacity="0.32"/>
          <stop offset="100%" stop-color="${color}" stop-opacity="0"/>
        </linearGradient>
      </defs>
      <path d="${areaD}" fill="url(#${gradId})"/>
      <path d="${lineD}" fill="none" stroke="${color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" class="chart-draw-line" style="--dash-len:320"/>
      <circle cx="${last[0].toFixed(1)}" cy="${last[1].toFixed(1)}" r="3.2" fill="${color}"/>
    </svg>
  `;
}

/** رسم خطي مساحي كبير للزيارات (7 / 30 / 90 يوم) مع تلميحات تفاعلية عند المرور */
export function renderVisitsChart(container, dataSlice = []) {
  if (!container || !dataSlice.length) return;
  const w = 780;
  const h = 250;
  const padLeft = 48;
  const padRight = 18;
  const padTop = 20;
  const padBottom = 32;
  const innerW = w - padLeft - padRight;
  const innerH = h - padTop - padBottom;

  const vals = dataSlice.map((d) => d.visitors);
  const minVal = Math.floor((Math.min(...vals) * 0.9) / 1000) * 1000;
  const maxVal = Math.ceil((Math.max(...vals) * 1.06) / 1000) * 1000;
  const span = maxVal - minVal || 1;

  const coords = dataSlice.map((d, i) => {
    const x = padLeft + (i / Math.max(1, dataSlice.length - 1)) * innerW;
    const y = padTop + innerH - ((d.visitors - minVal) / span) * innerH;
    return { ...d, x, y };
  });

  const lineD = coords.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  const areaD = `${lineD} L${coords[coords.length - 1].x.toFixed(1)},${padTop + innerH} L${coords[0].x.toFixed(1)},${padTop + innerH} Z`;

  // خطوط الشبكة الأفقية (4 مستويات)
  const gridLines = [0, 0.33, 0.66, 1].map((t) => {
    const y = padTop + innerH * (1 - t);
    const val = Math.round((minVal + span * t) / 1000);
    return `
      <line x1="${padLeft}" y1="${y.toFixed(1)}" x2="${w - padRight}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-dasharray="4 4" stroke-width="1"/>
      <text x="${padLeft - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--muted)" font-size="11" font-family="Inter, sans-serif">${val}k</text>
    `;
  }).join('');

  // تسميات المحور الأفقي (6 علامات متباعدة)
  const step = Math.max(1, Math.floor((coords.length - 1) / 5));
  const xLabels = coords
    .filter((_, idx) => idx % step === 0 || idx === coords.length - 1)
    .map((p) => `<text x="${p.x.toFixed(1)}" y="${h - 8}" text-anchor="middle" fill="var(--muted)" font-size="11" font-family="Inter, sans-serif">${p.date}</text>`)
    .join('');

  container.innerHTML = `
    <div style="position:relative;width:100%">
      <svg viewBox="0 0 ${w} ${h}" width="100%" height="250" style="overflow:visible" dir="ltr">
        <defs>
          <linearGradient id="visitsAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#19D3C5" stop-opacity="0.32"/>
            <stop offset="100%" stop-color="#3B82F6" stop-opacity="0.0"/>
          </linearGradient>
          <linearGradient id="visitsStrokeGrad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="#19D3C5"/>
            <stop offset="100%" stop-color="#3B82F6"/>
          </linearGradient>
        </defs>
        ${gridLines}
        <path d="${areaD}" fill="url(#visitsAreaGrad)"/>
        <path d="${lineD}" fill="none" stroke="url(#visitsStrokeGrad)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" class="chart-draw-line" style="--dash-len:2200"/>
        ${xLabels}
        <line data-hover-line x1="0" y1="${padTop}" x2="0" y2="${padTop + innerH}" stroke="var(--primary)" stroke-width="1.5" stroke-dasharray="3 3" opacity="0"/>
        <circle data-hover-dot cx="0" cy="0" r="5.5" fill="var(--primary)" stroke="var(--surface)" stroke-width="2.5" opacity="0"/>
      </svg>
      <div data-chart-tooltip style="position:absolute;top:8px;inset-inline-end:12px;padding:6px 12px;border-radius:10px;background:var(--surface-2);border:1px solid var(--border);font-size:12px;opacity:0;pointer-events:none;transition:opacity 150ms ease"></div>
    </div>
  `;

  const svg = container.querySelector('svg');
  const hLine = container.querySelector('[data-hover-line]');
  const hDot = container.querySelector('[data-hover-dot]');
  const tip = container.querySelector('[data-chart-tooltip]');

  svg.addEventListener('mousemove', (e) => {
    const rect = svg.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * w;
    let nearest = coords[0];
    let bestDist = Infinity;
    for (const pt of coords) {
      const d = Math.abs(pt.x - relX);
      if (d < bestDist) {
        bestDist = d;
        nearest = pt;
      }
    }
    hLine.setAttribute('x1', nearest.x);
    hLine.setAttribute('x2', nearest.x);
    hLine.setAttribute('opacity', '0.75');
    hDot.setAttribute('cx', nearest.x);
    hDot.setAttribute('cy', nearest.y);
    hDot.setAttribute('opacity', '1');
    tip.style.opacity = '1';
    tip.innerHTML = `<strong class="num">${nearest.date}</strong> · <span style="color:var(--primary);font-weight:800" class="num">${nearest.visitors.toLocaleString('en-US')}</span> زائر · <span class="num">${nearest.pageViews.toLocaleString('en-US')}</span> مشاهدة`;
  });

  svg.addEventListener('mouseleave', () => {
    hLine.setAttribute('opacity', '0');
    hDot.setAttribute('opacity', '0');
    tip.style.opacity = '0';
  });
}

/** رسم دائري (Donut Chart) لمصادر الزيارات */
export function renderDonutChart(container, segments = [], lang = 'ar') {
  if (!container || !segments.length) return;
  const size = 176;
  const r = 64;
  const cx = size / 2;
  const cy = size / 2;
  const circum = 2 * Math.PI * r;

  let offsetAcc = 0;
  const circles = segments.map((seg) => {
    const len = (seg.pct / 100) * circum;
    const gap = 3;
    const strokeLen = Math.max(0, len - gap);
    const dashArray = `${strokeLen.toFixed(1)} ${(circum - strokeLen).toFixed(1)}`;
    const dashOffset = -offsetAcc;
    offsetAcc += len;
    return `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${seg.color}" stroke-width="18" stroke-dasharray="${dashArray}" stroke-dashoffset="${dashOffset.toFixed(1)}" stroke-linecap="round" transform="rotate(-90 ${cx} ${cy})"/>`;
  }).join('');

  const legend = segments.map((s) => `
    <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:6px 0;border-block-end:1px solid var(--border-subtle)">
      <span style="display:inline-flex;align-items:center;gap:8px;font-size:var(--fs-xs);font-weight:600">
        <span style="width:10px;height:10px;border-radius:50%;background:${s.color};display:inline-block"></span>
        ${lang === 'en' ? s.labelEn : s.labelAr}
      </span>
      <span class="num" style="font-weight:800;font-size:var(--fs-sm)">${s.pct}%</span>
    </div>
  `).join('');

  container.innerHTML = `
    <div style="display:flex;align-items:center;gap:var(--sp-6);flex-wrap:wrap;justify-content:center">
      <div style="position:relative;width:${size}px;height:${size}px;flex-shrink:0">
        <svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}">
          <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="var(--surface-2)" stroke-width="18"/>
          ${circles}
        </svg>
        <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center">
          <span class="score-num" style="font-size:22px;color:var(--text)">100%</span>
          <span style="font-size:11px;color:var(--muted)">${lang === 'en' ? 'Sources' : 'إجمالي المصادر'}</span>
        </div>
      </div>
      <div style="flex:1;min-width:180px;display:flex;flex-direction:column;gap:2px">
        ${legend}
      </div>
    </div>
  `;
}

/** #21 Progress Ring — حلقة تقدم دائرية مع نسبة مئوية */
export function renderProgressRing(pct = 55, size = 64) {
  const r = (size - 10) / 2;
  const c = 2 * Math.PI * r;
  const clamped = Math.min(100, Math.max(0, pct));
  const offset = c - (clamped / 100) * c;
  const color = clamped >= 85 ? 'var(--danger)' : clamped >= 68 ? 'var(--warning)' : 'var(--primary)';

  return `
    <div class="progress-ring-wrap" style="width:${size}px;height:${size}px">
      <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
        <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="var(--surface-2)" stroke-width="6"/>
        <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${color}" stroke-width="6"
          stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}"
          stroke-linecap="round" transform="rotate(-90 ${size / 2} ${size / 2})"
          style="transition:stroke-dashoffset 600ms var(--ease)"/>
      </svg>
      <span class="progress-ring-label" style="color:${color}">${Math.round(clamped)}%</span>
    </div>
  `;
}

/** رسم رادار لمهارات اللاعب (6 محاور: السرعة، التسديد، التمرير، المراوغة، الدفاع، البدنية) */
export function renderRadarChart(radar = {}, color = '#19D3C5', size = 240) {
  const axes = [
    { key: 'pace', label: 'السرعة' },
    { key: 'shooting', label: 'التسديد' },
    { key: 'passing', label: 'التمرير' },
    { key: 'dribbling', label: 'المراوغة' },
    { key: 'defending', label: 'الدفاع' },
    { key: 'physical', label: 'البدنية' }
  ];
  const cx = size / 2;
  const cy = size / 2;
  const maxR = size * 0.34;

  const pt = (idx, pct) => {
    const ang = -Math.PI / 2 + (idx * 2 * Math.PI) / axes.length;
    const r = maxR * pct;
    return [cx + r * Math.cos(ang), cy + r * Math.sin(ang)];
  };

  const rings = [0.25, 0.5, 0.75, 1].map((lvl) => {
    const pts = axes.map((_, i) => pt(i, lvl).map((n) => n.toFixed(1)).join(',')).join(' ');
    return `<polygon points="${pts}" fill="none" stroke="var(--border)" stroke-width="1"/>`;
  }).join('');

  const spokes = axes.map((ax, i) => {
    const [x2, y2] = pt(i, 1);
    const [lx, ly] = pt(i, 1.24);
    const val = radar[ax.key] ?? 70;
    return `
      <line x1="${cx}" y1="${cy}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="var(--border)" stroke-width="1"/>
      <text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="middle" dominant-baseline="middle" fill="var(--muted)" font-size="11" font-weight="700">${ax.label} (${val})</text>
    `;
  }).join('');

  const dataPts = axes.map((ax, i) => pt(i, (radar[ax.key] ?? 70) / 100).map((n) => n.toFixed(1)).join(',')).join(' ');

  return `
    <svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" style="margin-inline:auto;overflow:visible">
      ${rings}
      ${spokes}
      <polygon points="${dataPts}" fill="${color}" fill-opacity="0.26" stroke="${color}" stroke-width="2.4" stroke-linejoin="round"/>
    </svg>
  `;
}
