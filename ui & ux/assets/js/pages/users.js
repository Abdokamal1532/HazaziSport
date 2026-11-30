import { mountAdminShell } from '../core/shell.js';
import { showToast, launchConfetti } from '../core/toast.js';
import { bindSlidingTabs, openModal } from '../core/modal.js';
import { api } from '../services/api.js';

let data = null;
let tab = 'list';

async function initUsers() {
  await mountAdminShell({ activeId: 'users', breadcrumbs: [{ label: 'المستخدمون والصلاحيات' }] });
  data = await api.getUsersData();

  bindSlidingTabs(document.getElementById('users-tabs-nav'), (t) => {
    tab = t;
    render();
  });

  document.getElementById('btn-add-user-stepper')?.addEventListener('click', openStepperModal);
  render();
}

function render() {
  const panel = document.getElementById('users-tab-panel');

  if (tab === 'list') {
    panel.innerHTML = `
      <div class="table-wrap">
        <table class="data-table responsive-cards">
          <thead><tr><th>المستخدم</th><th>البريد الإلكتروني</th><th>الدور</th><th>الحالة</th><th>2FA</th><th>آخر دخول</th><th>الإجراءات</th></tr></thead>
          <tbody>
            ${data.users.map((u) => `
              <tr>
                <td data-label="المستخدم"><div style="display:flex;align-items:center;gap:10px"><span class="avatar">${u.initials}</span><strong>${u.nameAr}</strong></div></td>
                <td data-label="البريد" class="num" style="font-size:12px">${u.email}</td>
                <td data-label="الدور"><span class="badge badge-teal">${u.roleAr}</span></td>
                <td data-label="الحالة"><span class="badge ${u.status === 'active' ? 'badge-success' : 'badge-cancelled'}">${u.status === 'active' ? 'نشط' : 'موقوف'}</span></td>
                <td data-label="2FA">${u.twoFA ? '<span class="badge badge-gold">مفعّل 🔒</span>' : '<span style="color:var(--muted);font-size:12px">غير مفعّل</span>'}</td>
                <td data-label="آخر دخول" class="num" style="font-size:12px;color:var(--muted)">${u.lastLogin}</td>
                <td data-label="الإجراءات">
                  <div style="display:flex;gap:6px">
                    <button type="button" class="btn btn-secondary btn-sm" data-toggle-suspend="${u.id}">${u.status === 'active' ? 'إيقاف مؤقت' : 'تنشيط'}</button>
                    <button type="button" class="btn btn-ghost btn-sm" data-reset-pw="${u.id}">كلمة المرور</button>
                  </div>
                </td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    `;

    panel.querySelectorAll('[data-toggle-suspend]').forEach((b) => {
      b.addEventListener('click', async () => {
        const u = data.users.find((x) => x.id === b.dataset.toggleSuspend);
        if (!u) return;
        u.status = u.status === 'active' ? 'suspended' : 'active';
        await api.saveUsersData(data);
        render();
        showToast(u.status === 'active' ? `تم تنشيط حساب ${u.nameAr}` : `تم إيقاف حساب ${u.nameAr} مؤقتاً`, '', 'info');
      });
    });

    panel.querySelectorAll('[data-reset-pw]').forEach((b) => {
      b.addEventListener('click', () => {
        const u = data.users.find((x) => x.id === b.dataset.resetPw);
        openModal({
          title: `تغيير كلمة المرور — ${u.nameAr}`,
          maxWidth: '430px',
          bodyHtml: `
            <div style="display:flex;flex-direction:column;gap:12px">
              <div class="form-group">
                <label class="form-label">كلمة المرور الجديدة</label>
                <input type="password" class="input" id="pw-new" placeholder="أدخل كلمة مرور قوية...">
                <div class="progress-bar-track" style="margin-top:6px"><div class="progress-bar-fill" id="pw-strength" style="width:0%"></div></div>
                <div id="pw-strength-txt" style="font-size:11px;color:var(--muted)">قوة كلمة المرور: —</div>
              </div>
              <label style="display:flex;align-items:center;gap:8px;font-size:12px"><input type="checkbox" class="checkbox" checked> إجبار المستخدم على تغيير كلمة المرور عند أول دخول</label>
            </div>
          `,
          footerHtml: `<button class="btn btn-primary" id="btn-save-pw">حفظ وإرسال رابط التعيين</button>`,
          onMount(mEl, close) {
            const inp = mEl.querySelector('#pw-new');
            const bar = mEl.querySelector('#pw-strength');
            const txt = mEl.querySelector('#pw-strength-txt');
            inp.addEventListener('input', () => {
              const v = inp.value;
              const score = Math.min(100, v.length * 10 + (/[A-Z]/.test(v) ? 20 : 0) + (/\d/.test(v) ? 20 : 0) + (/[^A-Za-z0-9]/.test(v) ? 20 : 0));
              bar.style.width = `${score}%`;
              bar.className = `progress-bar-fill ${score < 45 ? 'danger' : score < 75 ? 'warn' : ''}`;
              txt.textContent = `قوة كلمة المرور: ${score < 45 ? 'ضعيفة' : score < 75 ? 'متوسطة' : 'قوية جداً ✔'}`;
            });
            mEl.querySelector('#btn-save-pw').addEventListener('click', () => { close(); showToast('تم تحديث كلمة المرور بنجاح ✔', '', 'success'); });
          }
        });
      });
    });
    return;
  }

  if (tab === 'matrix') {
    const cols = [['view', 'عرض'], ['add', 'إضافة'], ['edit', 'تعديل'], ['delete', 'حذف'], ['publish', 'نشر'], ['export', 'تصدير']];
    panel.innerHTML = `
      <div class="card">
        <div class="card-header"><h3 class="card-title">مصفوفة الصلاحيات التفاعلية (Permissions Matrix)</h3></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>القسم</th>${cols.map((c) => `<th>${c[1]}</th>`).join('')}</tr></thead>
            <tbody>
              ${data.matrix.map((row, rIdx) => `
                <tr>
                  <td><strong>${row.section}</strong></td>
                  ${cols.map(([k]) => `
                    <td>
                      <label class="toggle-switch">
                        <input type="checkbox" data-mx-r="${rIdx}" data-mx-k="${k}" ${row[k] ? 'checked' : ''}>
                        <span class="toggle-track"><span class="toggle-thumb"></span></span>
                      </label>
                    </td>
                  `).join('')}
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    panel.querySelectorAll('[data-mx-r]').forEach((chk) => {
      chk.addEventListener('change', async () => {
        data.matrix[Number(chk.dataset.mxR)][chk.dataset.mxK] = chk.checked;
        await api.saveUsersData(data);
        showToast('تم حفظ تحديث الصلاحية ✔', '', 'info', 1800);
      });
    });
    return;
  }

  panel.innerHTML = `
    <div style="display:grid;grid-template-columns:1.3fr 1fr;gap:var(--sp-6)">
      <section class="card">
        <div class="card-header"><h3 class="card-title">الجلسات النشطة الآن</h3></div>
        <div style="display:flex;flex-direction:column;gap:10px">
          ${data.users.filter((u) => u.status === 'active').map((u) => `
            <div style="padding:12px;border-radius:12px;background:var(--surface-2);display:flex;align-items:center;justify-content:space-between;gap:10px">
              <div>
                <strong>${u.nameAr}</strong> <span class="badge badge-teal" style="margin-inline-start:6px">${u.roleAr}</span>
                <div style="font-size:11px;color:var(--muted);margin-top:3px">${u.device} · ${u.lastLogin}</div>
              </div>
              <button type="button" class="btn btn-danger btn-sm" data-kill-sess="${u.nameAr}">إنهاء الجلسة</button>
            </div>
          `).join('')}
        </div>
      </section>
      <section class="card" style="display:flex;flex-direction:column;gap:14px">
        <h3 class="card-title">قواعد الأمان الإجبارية</h3>
        <label style="display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:700">
          <span>تفعيل 2FA إجبارياً للمدير العام والمحررين</span>
          <span class="toggle-switch"><input type="checkbox" checked><span class="toggle-track"><span class="toggle-thumb"></span></span></span>
        </label>
        <div class="form-group">
          <label class="form-label">قائمة عناوين IP المسموحة للإدارة (اختياري)</label>
          <textarea class="textarea num" dir="ltr" placeholder="185.120.44.12&#10;197.54.18.90"></textarea>
        </div>
        <button type="button" class="btn btn-primary btn-sm" id="btn-save-sec-rules">حفظ سياسة الأمان</button>
      </section>
    </div>
  `;
  panel.querySelectorAll('[data-kill-sess]').forEach((b) => {
    b.addEventListener('click', () => showToast(`تم إنهاء جلسة ${b.dataset.killSess} بنجاح`, '', 'warning'));
  });
  panel.querySelector('#btn-save-sec-rules')?.addEventListener('click', () => showToast('تم حفظ قواعد الأمان ✔', '', 'success'));
}

/** نموذج إضافة مستخدم بخطوات (Stepper: 1 البيانات -> 2 الدور -> 3 الصلاحيات -> 4 المراجعة) */
function openStepperModal() {
  let step = 1;
  const draft = { name: '', email: '', role: 'محرر أخبار', twoFA: true };

  openModal({
    title: 'إضافة مستخدم جديد (Stepper)',
    maxWidth: '520px',
    bodyHtml: `<div id="stepper-body"></div>`,
    onMount(mEl, close) {
      const body = mEl.querySelector('#stepper-body');

      function drawStep() {
        const stepsNav = ['1. البيانات', '2. الدور', '3. الصلاحيات', '4. المراجعة'].map((lbl, i) => `
          <span class="badge ${step === i + 1 ? 'badge-teal' : step > i + 1 ? 'badge-success' : 'badge-finished'}">${lbl}</span>
        `).join('');

        let inner = '';
        if (step === 1) {
          inner = `
            <div style="display:flex;flex-direction:column;gap:12px">
              <div class="form-group"><label class="form-label">الاسم الكامل</label><input class="input" id="st-name" value="${draft.name}" placeholder="مثال: عمر الفاروق"></div>
              <div class="form-group"><label class="form-label">البريد الإلكتروني</label><input type="email" class="input num" id="st-email" value="${draft.email}" placeholder="omar@hazazisport.com"></div>
            </div>`;
        } else if (step === 2) {
          const roles = ['مدير عام', 'مدير', 'محرر أخبار', 'مراقب محتوى', 'مسؤول إعلانات', 'مشاهد فقط'];
          inner = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">${roles.map((r) => `
            <label style="padding:10px;border-radius:10px;background:var(--surface-2);border:1px solid ${draft.role === r ? 'var(--primary)' : 'var(--border)'};cursor:pointer;font-size:13px;font-weight:700">
              <input type="radio" name="st_role" value="${r}" ${draft.role === r ? 'checked' : ''} style="accent-color:var(--primary)"> ${r}
            </label>`).join('')}</div>`;
        } else if (step === 3) {
          inner = `
            <label style="display:flex;justify-content:space-between;align-items:center;padding:12px;border-radius:12px;background:var(--surface-2)">
              <span>إلزام التحقق بخطوتين (2FA)</span>
              <span class="toggle-switch"><input type="checkbox" id="st-2fa" ${draft.twoFA ? 'checked' : ''}><span class="toggle-track"><span class="toggle-thumb"></span></span></span>
            </label>`;
        } else {
          inner = `
            <div style="padding:14px;border-radius:12px;background:var(--surface-2);line-height:1.9;font-size:13px">
              <div>الاسم: <strong>${draft.name || 'مستخدم جديد'}</strong></div>
              <div>البريد: <strong class="num">${draft.email || 'user@hazazisport.com'}</strong></div>
              <div>الدور: <span class="badge badge-teal">${draft.role}</span></div>
              <div>حماية 2FA: <strong>${draft.twoFA ? 'مفعّلة 🔒' : 'اختيارية'}</strong></div>
            </div>`;
        }

        body.innerHTML = `
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:18px">${stepsNav}</div>
          ${inner}
          <div style="display:flex;justify-content:space-between;margin-top:20px">
            <button type="button" class="btn btn-secondary btn-sm" id="st-prev" ${step === 1 ? 'disabled' : ''}>السابق</button>
            <button type="button" class="btn btn-primary btn-sm" id="st-next">${step === 4 ? 'إنشاء المستخدم ✔' : 'التالي ←'}</button>
          </div>
        `;

        body.querySelector('#st-prev')?.addEventListener('click', () => { step--; drawStep(); });
        body.querySelector('#st-next')?.addEventListener('click', async () => {
          if (step === 1) {
            draft.name = body.querySelector('#st-name').value.trim() || 'مستخدم جديد';
            draft.email = body.querySelector('#st-email').value.trim() || 'editor@hazazisport.com';
          } else if (step === 2) {
            draft.role = body.querySelector('input[name="st_role"]:checked')?.value || draft.role;
          } else if (step === 3) {
            draft.twoFA = body.querySelector('#st-2fa').checked;
          } else {
            data.users.unshift({
              id: `u-${Date.now().toString().slice(-4)}`,
              nameAr: draft.name, email: draft.email, role: draft.role, roleAr: draft.role,
              status: 'active', twoFA: draft.twoFA, lastLogin: 'لم يسجل بعد', createdAt: 'اليوم',
              initials: draft.name.slice(0, 2), device: 'جديد'
            });
            await api.saveUsersData(data);
            close();
            render();
            launchConfetti();
            showToast(`تم إنشاء حساب ${draft.name} بنجاح ✔`, '', 'success');
            return;
          }
          step++;
          drawStep();
        });
      }
      drawStep();
    }
  });
}

initUsers();
