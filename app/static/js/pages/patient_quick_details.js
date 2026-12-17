/**
 * patient_quick_details.js — Displays emergency essentials for identified patient:
 * Name, Blood Group (44pt), Emergency Contacts, Language, and Address.
 */
import { patientApi } from '../api.js';
import { toast } from '../ui.js';

const LANGUAGE_MAP = {
  en: 'English',
  hi: 'Hindi (हिंदी)',
  ta: 'Tamil (தமிழ்)',
  te: 'Telugu (తెలుగు)',
  ml: 'Malayalam (മലയാളം)',
  kn: 'Kannada (ಕನ್ನಡ)',
  mr: 'Marathi (मराठी)',
  bn: 'Bengali (বাংলা)',
  gu: 'Gujarati (ગુજરાતી)',
  pa: 'Punjabi (ਪੰਜਾਬੀ)'
};

async function loadDetails() {
  const loadingEl = document.getElementById('details-loading');
  const cardEl = document.getElementById('details-card');

  try {
    const res = await patientApi.getProfile();
    const p = res.data || res || {};

    // 1. Name & Demographics
    document.getElementById('patient-name').textContent = p.full_name || 'Patient';
    document.getElementById('patient-code').textContent = p.patient_code || '—';
    document.getElementById('patient-age').textContent = p.age || '—';
    
    let genderLabel = '—';
    if (p.gender === 'M') genderLabel = 'Male';
    else if (p.gender === 'F') genderLabel = 'Female';
    else if (p.gender) genderLabel = p.gender;
    document.getElementById('patient-gender').textContent = genderLabel;

    // 2. Blood Group
    const bgEl = document.getElementById('patient-blood-group');
    bgEl.textContent = p.blood_group || 'UNKNOWN';

    // 3. Emergency Contacts
    const contactsContainer = document.getElementById('emergency-contacts-list');
    contactsContainer.innerHTML = '';
    const contacts = Array.isArray(p.emergency_contacts) ? p.emergency_contacts : [];

    if (contacts.length === 0) {
      contactsContainer.innerHTML = `
        <div style="font-size: 0.875rem; color: var(--ink-3); margin-left: 28px;">
          No emergency contacts registered.
        </div>`;
    } else {
      contacts.forEach(c => {
        const item = document.createElement('div');
        item.style.cssText = 'margin-left: 28px; margin-bottom: 12px; padding: 12px 16px; background: var(--surface-2); border-radius: var(--radius-btn); border-left: 3px solid var(--primary); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px;';
        
        item.innerHTML = `
          <div>
            <strong style="font-size: 1rem; color: var(--ink);">${escapeHtml(c.name || 'Contact')}</strong>
            ${c.relation ? `<span class="badge badge--neutral" style="margin-left: 8px; font-size: 0.75rem;">${escapeHtml(c.relation)}</span>` : ''}
          </div>
          <div style="display: flex; align-items: center; gap: 8px;">
            <a href="tel:${escapeHtml(c.phone || '')}" class="btn btn--secondary btn--sm" style="font-weight: 700; color: var(--primary);">
              📞 ${escapeHtml(c.phone || 'No phone')}
            </a>
          </div>
        `;
        contactsContainer.appendChild(item);
      });
    }

    // 4. Language (if present)
    const langEl = document.getElementById('patient-language');
    if (langEl) {
      const langKey = (p.language || 'en').toLowerCase();
      langEl.textContent = LANGUAGE_MAP[langKey] || p.language || 'English';
    }

    // 5. Address
    document.getElementById('patient-address').textContent = p.address || 'No residential address on file.';

    // Reveal card
    if (loadingEl) loadingEl.hidden = true;
    if (cardEl) cardEl.hidden = false;

  } catch (err) {
    if (loadingEl) {
      loadingEl.innerHTML = `
        <div style="color: var(--danger); font-size: 1rem; margin-bottom: 12px;">
          Failed to load patient emergency details.
        </div>
        <a href="/patient/face-signin" class="btn btn--primary btn--sm">Retry Facial Scan</a>
      `;
    }
    toast('Error loading patient details', 'error');
  }
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

loadDetails();

