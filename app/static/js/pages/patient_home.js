// patient_home.js — Patient Emergency Summary Dashboard
import { patientApi } from '../api.js';
import { escHtml, toastError } from '../ui.js';

async function init() {
  try {
    const data = await patientApi.getProfile();
    const p = data.profile || data || {};
    const u = data.user || data || {};

    // Welcome Name
    const welcomeEl = document.getElementById('pat-welcome-name');
    if (welcomeEl) welcomeEl.textContent = u.full_name || p.full_name || data.full_name || 'Patient';

    // Blood Group
    const bgEl = document.getElementById('pat-blood-group');
    if (bgEl) bgEl.textContent = p.blood_group || data.blood_group || 'Unknown';

    // Allergies
    const allEl = document.getElementById('pat-allergies-list');
    if (allEl) {
      const arr = p.allergies || data.allergies || [];
      if (arr.length === 0) {
        allEl.innerHTML = '<span style="color: var(--ink-3); font-size: 0.875rem;">None Reported</span>';
      } else {
        allEl.innerHTML = arr.map(a => `
          <span class="badge badge--danger" style="font-size: 0.8125rem; font-weight: 700; display: inline-flex; align-items: center; gap: 4px;">
            <svg width="12" height="12"><use href="/static/img/icons.svg#alert-triangle"/></svg>
            ${escHtml(a)}
          </span>
        `).join('');
      }
    }

    // Conditions
    const condEl = document.getElementById('pat-conditions-list');
    if (condEl) {
      const arr = p.conditions || data.conditions || [];
      if (arr.length === 0) {
        condEl.innerHTML = '<span style="color: var(--ink-3); font-size: 0.875rem;">None Reported</span>';
      } else {
        condEl.innerHTML = arr.map(c => `
          <span class="badge badge--neutral" style="font-size: 0.8125rem; font-weight: 600;">
            ${escHtml(c)}
          </span>
        `).join('');
      }
    }

    // Emergency Contact
    const contactEl = document.getElementById('pat-contact-info');
    if (contactEl) {
      const contacts = p.emergency_contacts || data.emergency_contacts || [];
      if (contacts.length > 0) {
        const c = contacts[0];
        contactEl.innerHTML = `
          <strong style="display:block; color:var(--ink);">${escHtml(c.name)} ${c.relation ? `(${escHtml(c.relation)})` : ''}</strong>
          <span style="color:var(--primary); font-weight:600;">${escHtml(c.phone)}</span>
        `;
      } else {
        contactEl.textContent = 'None on file';
      }
    }

  } catch (err) {
    toastError(err.message || 'Could not load your emergency profile.');
  }
}

init();
