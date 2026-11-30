/**
 * هزازي سبورت — رسائل التنبيه (#13 Toast Slide + Progress) والـ Confetti (#25)
 * وموجات الأزرار (#5 Button Ripple) والعدّاد التصاعدي (#3 Count-Up)
 */

import { icon } from './icons.js';

let stackEl = null;

function ensureStack() {
  if (!stackEl || !document.body.contains(stackEl)) {
    stackEl = document.createElement('div');
    stackEl.className = 'toast-stack';
    stackEl.setAttribute('role', 'region');
    stackEl.setAttribute('aria-live', 'polite');
    document.body.appendChild(stackEl);
  }
  return stackEl;
}

export function showToast(title, desc = '', type = 'success', duration = 4000) {
  const container = ensureStack();
  const iconMap = {
    success: 'check',
    error: 'x',
    warning: 'alert-triangle',
    info: 'info'
  };

  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `
    <div class="toast-icon">${icon(iconMap[type] || 'info', 18)}</div>
    <div class="toast-content">
      <div class="toast-title">${title}</div>
      ${desc ? `<div class="toast-desc">${desc}</div>` : ''}
    </div>
    <button type="button" class="btn-ghost" style="padding:4px;border-radius:8px" aria-label="إغلاق">
      ${icon('x', 15)}
    </button>
    <div class="toast-progress" style="animation-duration:${duration}ms"></div>
  `;

  const remove = () => {
    el.style.opacity = '0';
    el.style.transform = 'translateY(-12px) scale(0.96)';
    el.style.transition = 'all 220ms cubic-bezier(.22,1,.36,1)';
    setTimeout(() => el.remove(), 220);
  };

  el.querySelector('button').addEventListener('click', remove);
  container.appendChild(el);
  setTimeout(remove, duration);
}

/** #25 Confetti — رشّة ألوان قصيرة 1.5 ثانية عند نجاح عملية كبيرة */
export function launchConfetti() {
  if (
    window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
    document.documentElement.getAttribute('data-reduced-motion') === 'true'
  ) {
    return;
  }

  const canvas = document.createElement('canvas');
  canvas.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:9998';
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;
  document.body.appendChild(canvas);

  const ctx = canvas.getContext('2d');
  const colors = ['#19D3C5', '#3B82F6', '#F5B93B', '#22C55E', '#FF4D5E'];
  const particles = Array.from({ length: 65 }, () => ({
    x: canvas.width * 0.5 + (Math.random() - 0.5) * 220,
    y: canvas.height * 0.28,
    vx: (Math.random() - 0.5) * 11,
    vy: -Math.random() * 9 - 3,
    size: Math.random() * 6 + 4,
    color: colors[Math.floor(Math.random() * colors.length)],
    rot: Math.random() * Math.PI,
    vr: (Math.random() - 0.5) * 0.25
  }));

  const start = performance.now();
  function frame(now) {
    const elapsed = now - start;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const alpha = Math.max(0, 1 - elapsed / 1500);

    for (const p of particles) {
      p.x += p.vx;
      p.y += p.vy;
      p.vy += 0.28;
      p.rot += p.vr;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.fillStyle = p.color;
      ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size * 0.65);
      ctx.restore();
    }

    if (elapsed < 1500) {
      requestAnimationFrame(frame);
    } else {
      canvas.remove();
    }
  }
  requestAnimationFrame(frame);
}

/** #3 Count-Up — العداد يصعد من 0 للرقم النهائي خلال 1.2 ثانية */
export function animateCountUp(el, targetValue, { prefix = '', suffix = '', duration = 1200 } = {}) {
  if (!el) return;
  const end = Number(targetValue) || 0;
  const prefersReduced =
    window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
    document.documentElement.getAttribute('data-reduced-motion') === 'true';

  if (prefersReduced) {
    el.textContent = `${prefix}${end.toLocaleString('en-US')}${suffix}`;
    return;
  }

  const startTime = performance.now();
  function tick(now) {
    const progress = Math.min(1, (now - startTime) / duration);
    // cubic-bezier-like easeOutQuart
    const eased = 1 - Math.pow(1 - progress, 4);
    const current = Math.round(end * eased);
    el.textContent = `${prefix}${current.toLocaleString('en-US')}${suffix}`;
    if (progress < 1) {
      requestAnimationFrame(tick);
    }
  }
  requestAnimationFrame(tick);
}

/** تفعيل موجة الضغط (#5 Button Ripple) ومراقب التمرير (IntersectionObserver) */
export function initGlobalMicroInteractions() {
  document.addEventListener('pointerdown', (e) => {
    const btn = e.target.closest('.btn');
    if (!btn || btn.disabled) return;
    const rect = btn.getBoundingClientRect();
    const wave = document.createElement('span');
    wave.className = 'ripple-wave';
    wave.style.left = `${e.clientX - rect.left}px`;
    wave.style.top = `${e.clientY - rect.top}px`;
    btn.appendChild(wave);
    setTimeout(() => wave.remove(), 520);
  });

  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible');
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.08 }
    );
    document.querySelectorAll('.reveal-on-scroll').forEach((el) => io.observe(el));
  }
}
