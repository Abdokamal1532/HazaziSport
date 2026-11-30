/**
 * هزازي سبورت — منطق صفحة تسجيل الدخول (Login + 5 Failed Attempts Lockout + 2FA + Circle Portal)
 */

import { initTheme, getTheme, toggleTheme } from '../core/theme.js';
import { initLang, getLang, toggleLang } from '../core/i18n.js';
import { icon } from '../core/icons.js';
import { showToast, initGlobalMicroInteractions } from '../core/toast.js';
import { openModal } from '../core/modal.js';
import { storage } from '../services/storage.js';

initTheme();
initLang();
initGlobalMicroInteractions();

let failedAttempts = 0;
let lockoutSeconds = 0;
let lockoutTimer = null;

const loginForm = document.getElementById('login-form');
const stepCredentials = document.getElementById('step-credentials');
const step2fa = document.getElementById('step-2fa');
const emailInput = document.getElementById('login-email');
const pwdInput = document.getElementById('login-password');
const emailErr = document.getElementById('err-email');
const pwdErr = document.getElementById('err-password');
const lockoutBox = document.getElementById('lockout-box');
const lockoutCountEl = document.getElementById('lockout-countdown');
const submitBtn = document.getElementById('btn-login-submit');
const require2faCheck = document.getElementById('chk-enable-2fa');

// أزرار الشريط العلوي (الوضع واللغة)
const themeBtn = document.getElementById('login-theme-btn');
if (themeBtn) {
  themeBtn.innerHTML = icon(getTheme() === 'dark' ? 'sun' : 'moon', 18);
  themeBtn.addEventListener('click', (e) => {
    const next = toggleTheme(e);
    themeBtn.innerHTML = icon(next === 'dark' ? 'sun' : 'moon', 18);
  });
}

document.getElementById('login-lang-btn')?.addEventListener('click', () => {
  toggleLang();
  window.location.reload();
});

// إظهار / إخفاء كلمة المرور
const pwdToggle = document.getElementById('btn-toggle-pwd');
pwdToggle?.addEventListener('click', () => {
  const isPwd = pwdInput.type === 'password';
  pwdInput.type = isPwd ? 'text' : 'password';
  pwdToggle.innerHTML = icon(isPwd ? 'eye-off' : 'eye', 18);
});

// تعبئة سريعة للتجربة
document.getElementById('btn-fill-demo')?.addEventListener('click', () => {
  emailInput.value = 'admin@hazazisport.com';
  pwdInput.value = 'Hazazi@2026';
  clearErrors();
  showToast('تمت تعبئة بيانات المدير التجريبية', 'اضغط تسجيل الدخول للمتابعة', 'info', 2200);
});

// محاكاة محاولة خاطئة لاختبار القفل المؤقت بسهولة
document.getElementById('btn-test-fail')?.addEventListener('click', () => {
  emailInput.value = 'admin@hazazisport.com';
  pwdInput.value = 'wrong-pass';
  loginForm.requestSubmit();
});

// نسيت كلمة المرور
document.getElementById('btn-forgot-pwd')?.addEventListener('click', (e) => {
  e.preventDefault();
  openModal({
    title: 'استعادة كلمة المرور',
    maxWidth: '430px',
    bodyHtml: `
      <div class="form-group">
        <label class="form-label">أدخل البريد الإلكتروني المسجّل للإدارة</label>
        <input type="email" class="input" id="reset-email-input" value="${emailInput.value || 'admin@hazazisport.com'}" placeholder="name@hazazisport.com">
      </div>
    `,
    footerHtml: `
      <button type="button" class="btn btn-secondary" data-close-modal>إلغاء</button>
      <button type="button" class="btn btn-primary" id="btn-send-reset">إرسال رابط الاستعادة</button>
    `,
    onMount(modalEl, close) {
      modalEl.querySelector('#btn-send-reset').addEventListener('click', () => {
        close();
        showToast('تم إرسال رابط إعادة التعيين', 'تحقّق من بريدك الإلكتروني خلال دقائق', 'success');
      });
    }
  });
});

function clearErrors() {
  emailErr.textContent = '';
  pwdErr.textContent = '';
  emailInput.classList.remove('has-error', 'shake-error');
  pwdInput.classList.remove('has-error', 'shake-error');
}

function triggerFieldError(inputEl, errEl, msg) {
  errEl.textContent = msg;
  inputEl.classList.remove('shake-error');
  void inputEl.offsetWidth;
  inputEl.classList.add('has-error', 'shake-error');
}

function startLockout(seconds = 30) {
  lockoutSeconds = seconds;
  lockoutBox.style.display = 'flex';
  submitBtn.disabled = true;
  lockoutCountEl.textContent = `${lockoutSeconds}s`;

  clearInterval(lockoutTimer);
  lockoutTimer = setInterval(() => {
    lockoutSeconds -= 1;
    lockoutCountEl.textContent = `${lockoutSeconds}s`;
    if (lockoutSeconds <= 0) {
      clearInterval(lockoutTimer);
      failedAttempts = 0;
      lockoutBox.style.display = 'none';
      submitBtn.disabled = false;
      clearErrors();
      showToast('انتهت فترة القفل المؤقت', 'يمكنك المحاولة مجدداً الآن', 'info');
    }
  }, 1000);
}

loginForm?.addEventListener('submit', (e) => {
  e.preventDefault();
  if (lockoutSeconds > 0) return;

  clearErrors();
  const userVal = emailInput.value.trim();
  const passVal = pwdInput.value.trim();

  let hasErr = false;
  if (!userVal || userVal.length < 3) {
    triggerFieldError(emailInput, emailErr, 'يرجى إدخال البريد الإلكتروني أو اسم المستخدم');
    hasErr = true;
  }
  if (!passVal || passVal.length < 6) {
    triggerFieldError(pwdInput, pwdErr, 'كلمة المرور يجب ألا تقل عن 6 أحرف');
    hasErr = true;
  }
  if (hasErr) return;

  // التحقق التجريبي: نقبل Hazazi@2026 أو admin123، وما عدا ذلك نعتبره محاولة فاشلة لعرض حالة القفل
  const validPass = passVal === 'Hazazi@2026' || passVal === 'admin123';
  if (!validPass) {
    failedAttempts += 1;
    const left = Math.max(0, 5 - failedAttempts);
    if (failedAttempts >= 5) {
      triggerFieldError(pwdInput, pwdErr, 'تم تجاوز الحد الأقصى للمحاولات الفاشلة (5 محاولات)');
      startLockout(30);
      showToast('تم قفل الدخول مؤقتاً لمدة 30 ثانية', 'حماية تلقائية بعد 5 محاولات فاشلة', 'error');
    } else {
      triggerFieldError(pwdInput, pwdErr, `بيانات الدخول غير صحيحة — متبقي ${left} محاولات قبل القفل المؤقت`);
    }
    return;
  }

  submitBtn.classList.add('is-loading');
  setTimeout(() => {
    submitBtn.classList.remove('is-loading');
    storage.setSession({
      id: 'u-admin',
      nameAr: 'أحمد هزازي',
      nameEn: 'Ahmed Hazazi',
      email: userVal.includes('@') ? userVal : `${userVal}@hazazisport.com`,
      roleAr: 'مدير عام (Super Admin)',
      roleEn: 'Super Admin',
      initials: 'أه'
    });

    if (require2faCheck?.checked) {
      stepCredentials.style.display = 'none';
      step2fa.style.display = 'flex';
      const firstOtp = step2fa.querySelector('.otp-input');
      firstOtp?.focus();
      showToast('تم إرسال رمز التحقق (2FA)', 'أدخل أي رمز مكوّن من 6 أرقام مثل 123456', 'info');
    } else {
      completeLoginWithPortal(submitBtn);
    }
  }, 420);
});

// منطق خانات التحقق بخطوتين (6 خانات OTP)
const otpInputs = Array.from(document.querySelectorAll('.otp-input'));
otpInputs.forEach((inp, idx) => {
  inp.addEventListener('input', (e) => {
    const val = e.target.value.replace(/\D/g, '');
    e.target.value = val.slice(-1);
    if (val && idx < otpInputs.length - 1) {
      otpInputs[idx + 1].focus();
    }
    const fullCode = otpInputs.map((i) => i.value).join('');
    if (fullCode.length === 6) {
      verify2faCode(fullCode);
    }
  });
  inp.addEventListener('keydown', (e) => {
    if (e.key === 'Backspace' && !inp.value && idx > 0) {
      otpInputs[idx - 1].focus();
    }
  });
});

document.getElementById('btn-verify-2fa')?.addEventListener('click', () => {
  const fullCode = otpInputs.map((i) => i.value).join('');
  verify2faCode(fullCode);
});

document.getElementById('btn-back-login')?.addEventListener('click', () => {
  step2fa.style.display = 'none';
  stepCredentials.style.display = 'flex';
});

function verify2faCode(code) {
  const err2fa = document.getElementById('err-2fa');
  if (code.length < 6) {
    err2fa.textContent = 'يرجى إدخال الرمز المكوّن من 6 أرقام كاملاً';
    return;
  }
  err2fa.textContent = '';
  completeLoginWithPortal(document.getElementById('btn-verify-2fa'));
}

/** انتقال دائري للوحة التحكم بعد نجاح الدخول */
function completeLoginWithPortal(anchorEl) {
  const rect = anchorEl.getBoundingClientRect();
  const x = rect.left + rect.width / 2;
  const y = rect.top + rect.height / 2;
  const radius = Math.hypot(window.innerWidth, window.innerHeight) * 1.15;

  const portal = document.createElement('div');
  portal.className = 'theme-reveal-circle';
  portal.style.left = `${x}px`;
  portal.style.top = `${y}px`;
  portal.style.width = `${radius * 2}px`;
  portal.style.height = `${radius * 2}px`;
  portal.style.background = 'linear-gradient(135deg, #19D3C5, #0A1224 70%)';
  document.body.appendChild(portal);

  requestAnimationFrame(() => {
    portal.style.transform = 'translate(-50%, -50%) scale(1)';
    setTimeout(() => {
      window.location.href = 'index.html';
    }, 420);
  });
}

// تأثير Parallax لطيف مع حركة الماوس في الجزء البصري الأيسر
const visualPane = document.getElementById('login-visual-pane');
const ballStage = document.getElementById('ball-3d-stage');
visualPane?.addEventListener('mousemove', (e) => {
  if (!ballStage) return;
  const r = visualPane.getBoundingClientRect();
  const dx = ((e.clientX - r.left) / r.width - 0.5) * 18;
  const dy = ((e.clientY - r.top) / r.height - 0.5) * 18;
  ballStage.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0)`;
});
