/**
 * هزازي سبورت — خدمة التخزين المحلي الآمن (storage.js)
 * تحفظ تفضيلات المستخدم (الوضع، اللغة، ترتيب الودجت، التعديلات التجريبية على البيانات)
 */

const PREFIX = 'hazazi_sport_v1_';

export const storage = {
  get(key, fallback = null) {
    try {
      const raw = localStorage.getItem(PREFIX + key);
      return raw !== null ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  },

  set(key, value) {
    try {
      localStorage.setItem(PREFIX + key, JSON.stringify(value));
      return true;
    } catch {
      return false;
    }
  },

  remove(key) {
    try {
      localStorage.removeItem(PREFIX + key);
    } catch {
      /* ignore */
    }
  },

  /** استرجاع الجلسة الحالية للمستخدم في لوحة التحكم */
  getSession() {
    return this.get('session', {
      id: 'u-admin',
      nameAr: 'أحمد هزازي',
      nameEn: 'Ahmed Hazazi',
      email: 'admin@hazazisport.com',
      roleAr: 'مدير عام (Super Admin)',
      roleEn: 'Super Admin',
      initials: 'أه'
    });
  },

  setSession(user) {
    return this.set('session', user);
  },

  clearSession() {
    this.remove('session');
  }
};
