/**
 * api.js — Centralised fetch wrapper for FACE2CARE API v1.
 *
 * Handles:
 * - CSRF token injection from meta tag or session
 * - Credentials inclusion
 * - Standard JSON envelope parsing ({ok: true, data: {...}} or {ok: false, error: {...}})
 * - Network error handling
 */

export class ApiError extends Error {
  constructor(code, message, status) {
    super(message);
    this.code = code;
    this.status = status;
    this.name = 'ApiError';
  }
}

function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.content : '';
}

export async function request(path, options = {}) {
  const { method = 'GET', body, headers = {} } = options;

  const reqHeaders = {
    'Accept': 'application/json',
    ...headers,
  };

  if (body !== undefined && !(body instanceof FormData)) {
    reqHeaders['Content-Type'] = 'application/json';
    reqHeaders['X-CSRF-Token'] = getCsrfToken();
  } else if (body instanceof FormData) {
    reqHeaders['X-CSRF-Token'] = getCsrfToken();
  }

  let res;
  try {
    res = await fetch(path, {
      method,
      headers: reqHeaders,
      body: body !== undefined && !(body instanceof FormData) ? JSON.stringify(body) : body,
      credentials: 'same-origin',
    });
  } catch (err) {
    throw new ApiError('NETWORK_ERROR', 'No connection. Scanning needs the server.', 0);
  }

  let jsonResp;
  try {
    jsonResp = await res.json();
  } catch {
    throw new ApiError('PARSE_ERROR', 'Invalid response from server.', res.status);
  }

  if (!res.ok || !jsonResp.ok) {
    const err = jsonResp.error || {};
    throw new ApiError(err.code || 'UNKNOWN', err.message || 'Request failed.', res.status);
  }

  return jsonResp.data;
}

export const api = {
  get: (path) => request(path, { method: 'GET' }),
  post: (path, body) => request(path, { method: 'POST', body }),
  put: (path, body) => request(path, { method: 'PUT', body }),
  del: (path) => request(path, { method: 'DELETE' }),
};

// ── Auth API ──────────────────────────────────────────────────────────────
export const authApi = {
  registerStep1: (data) => api.post('/api/v1/auth/register/step1', data),
  registerComplete: (data) => api.post('/api/v1/auth/register/complete', data),
  signinCheckUsername: (username, portal) => api.post('/api/v1/auth/signin/check-username', { username, portal }),
  signinFace: (userId, image, skipChallenge = false, portal) => api.post('/api/v1/auth/signin/face', { user_id: userId, image, skip_challenge: skipChallenge, portal }),
  signinPin: (userId, pin, portal) => api.post('/api/v1/auth/signin/pin', { user_id: userId, pin, portal }),
  signinAdmin: (username, password) => api.post('/api/v1/auth/signin/admin', { username, password }),
  switchRole: (role) => api.post('/api/v1/auth/switch-role', { role }),
  logout: () => api.post('/api/v1/auth/logout', {}),
  session: () => api.get('/api/v1/auth/session'),
};

// ── Face API ──────────────────────────────────────────────────────────────
export const faceApi = {
  quality: (image, mode = 'scan', pose = 'front') => api.post('/api/v1/face/quality', { image, mode, pose }),
  scan: (image) => api.post('/api/v1/face/scan', { image }),
};

// ── Clinical API ──────────────────────────────────────────────────────────
export const clinicalApi = {
  search: (query) => api.get(`/api/v1/clinical/search?q=${encodeURIComponent(query)}`),
  openRecord: (payload) => api.post('/api/v1/clinical/open-record', payload),
  addEntry: (patientId, payload) => api.post(`/api/v1/clinical/patient/${patientId}/entry`, payload),
  saveConsultation: (patientId, payload) => api.post(`/api/v1/clinical/patient/${patientId}/consultation`, payload),
  updateCriticalStrip: (patientId, payload) => api.post(`/api/v1/clinical/patient/${patientId}/critical-strip`, payload),
  addMedication: (patientId, payload) => api.post(`/api/v1/clinical/patient/${patientId}/medication`, payload),
  stopMedication: (patientId, medId) => api.post(`/api/v1/clinical/patient/${patientId}/medication/${medId}/stop`, {}),
  getEntryHistory: (patientId, entryId) => api.get(`/api/v1/clinical/patient/${patientId}/entry/${entryId}/history`),
  correctEntry: (patientId, entryId, payload) => api.post(`/api/v1/clinical/patient/${patientId}/entry/${entryId}/correct`, payload),
  getCorrections: (status = 'open') => api.get(`/api/v1/clinical/corrections?status=${status}`),
  resolveCorrection: (reqId, payload) => api.post(`/api/v1/clinical/corrections/${reqId}/resolve`, payload),
  createUnknown: (payload) => api.post('/api/v1/clinical/unknown', payload),
  mergeUnknown: (payload) => api.post('/api/v1/clinical/merge', payload),
};

// ── Patient API ───────────────────────────────────────────────────────────
export const patientApi = {
  getProfile: () => api.get('/api/v1/patient/profile'),
  updateProfile: (data) => api.put('/api/v1/patient/profile', data),
  getRecord: () => api.get('/api/v1/patient/record'),
  getAccessHistory: () => api.get('/api/v1/patient/access-history'),
  toggleConsent: (consentActive) => api.post('/api/v1/patient/consent', { consent_active: consentActive }),
  deleteFaceData: () => api.post('/api/v1/patient/delete-face', {}),
  exportData: () => api.get('/api/v1/patient/export'),
  deleteAccount: (confirmation) => api.post('/api/v1/patient/delete-account', { confirmation }),
  getReminders: () => api.get('/api/v1/patient/reminders'),
  createReminder: (data) => api.post('/api/v1/patient/reminders', data),
  updateReminder: (id, data) => api.put(`/api/v1/patient/reminders/${id}`, data),
  deleteReminder: (id) => api.del(`/api/v1/patient/reminders/${id}`),
  submitCorrection: (data) => api.post('/api/v1/patient/correction', data),
  getQrCard: () => api.get('/api/v1/patient/qr-card'),
  toggleQrCard: (enabled) => api.post('/api/v1/patient/qr-card/toggle', { enabled }),
  regenerateQrToken: () => api.post('/api/v1/patient/qr-card/regenerate', {}),
};

// ── Admin API ─────────────────────────────────────────────────────────────
export const adminApi = {
  getStats: () => api.get('/api/v1/admin/stats'),
  getPendingDoctors: () => api.get('/api/v1/admin/pending-doctors'),
  approveDoctor: (userId) => api.post(`/api/v1/admin/doctor/${userId}/approve`, {}),
  rejectDoctor: (userId, reason) => api.post(`/api/v1/admin/doctor/${userId}/reject`, { reason }),
  getAudit: (params = {}) => api.get(`/api/v1/admin/audit?${new URLSearchParams(params).toString()}`),
  getSettings: () => api.get('/api/v1/admin/settings'),
  updateSettings: (data) => api.post('/api/v1/admin/settings', data),
  resetSystem: (data) => api.post('/api/v1/admin/reset', data),
};

// ── Public API ────────────────────────────────────────────────────────────
export const publicApi = {
  getCard: (token) => api.get(`/api/v1/public/card/${token}`),
};
