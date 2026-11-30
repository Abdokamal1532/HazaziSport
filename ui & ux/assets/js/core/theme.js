/**
 * هزازي سبورت — إدارة الوضع الداكن/الفاتح مع حركة الانتشار الدائري (#27 Theme Switch Circle Reveal)
 */

import { storage } from '../services/storage.js';

const THEME_KEY = 'theme';
const REDUCED_MOTION_KEY = 'reduced_motion';

export function getTheme() {
  return storage.get(THEME_KEY, 'dark');
}

export function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  storage.set(THEME_KEY, theme);
  window.dispatchEvent(new CustomEvent('hazazi:theme-change', { detail: { theme } }));
}

export function initTheme() {
  const saved = getTheme();
  document.documentElement.setAttribute('data-theme', saved);

  const reduced = storage.get(REDUCED_MOTION_KEY, false);
  if (reduced) {
    document.documentElement.setAttribute('data-reduced-motion', 'true');
  }
}

/**
 * تبديل الوضع مع حركة الدائرة المتوسعة من زر الضغط (#27 Theme Switch Circle Reveal)
 */
export function toggleTheme(clickEvent = null) {
  const current = getTheme();
  const next = current === 'dark' ? 'light' : 'dark';

  const prefersReduced =
    window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
    document.documentElement.getAttribute('data-reduced-motion') === 'true';

  if (!clickEvent || prefersReduced) {
    applyTheme(next);
    return next;
  }

  const x = clickEvent.clientX ?? window.innerWidth / 2;
  const y = clickEvent.clientY ?? 32;
  const maxRadius = Math.hypot(
    Math.max(x, window.innerWidth - x),
    Math.max(y, window.innerHeight - y)
  );

  // استخدام View Transitions API إن توفرت لحركة دائرية فائقة النعومة
  if (document.startViewTransition) {
    const transition = document.startViewTransition(() => {
      applyTheme(next);
    });
    transition.ready.then(() => {
      document.documentElement.animate(
        {
          clipPath: [
            `circle(0px at ${x}px ${y}px)`,
            `circle(${maxRadius}px at ${x}px ${y}px)`
          ]
        },
        {
          duration: 520,
          easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
          pseudoElement: '::view-transition-new(root)'
        }
      );
    }).catch(() => {});
    return next;
  }

  // بديل متوافق لجميع المتصفحات
  const circle = document.createElement('div');
  circle.className = 'theme-reveal-circle';
  circle.style.left = `${x}px`;
  circle.style.top = `${y}px`;
  circle.style.width = `${maxRadius * 2}px`;
  circle.style.height = `${maxRadius * 2}px`;
  circle.style.background = next === 'light' ? '#F4F7FC' : '#0A1224';
  circle.style.opacity = '0.65';
  document.body.appendChild(circle);

  requestAnimationFrame(() => {
    circle.style.transform = 'translate(-50%, -50%) scale(1)';
    setTimeout(() => {
      applyTheme(next);
      circle.style.opacity = '0';
      setTimeout(() => circle.remove(), 350);
    }, 220);
  });

  return next;
}

export function toggleReducedMotion() {
  const current = document.documentElement.getAttribute('data-reduced-motion') === 'true';
  const next = !current;
  if (next) {
    document.documentElement.setAttribute('data-reduced-motion', 'true');
  } else {
    document.documentElement.removeAttribute('data-reduced-motion');
  }
  storage.set(REDUCED_MOTION_KEY, next);
  return next;
}
