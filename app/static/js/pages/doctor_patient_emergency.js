// doctor_patient_emergency.js — Trauma Bay Emergency Health Summary (Read-Only)
import { clinicalApi } from '../api.js';
import { toastError, escHtml, formatDate, formatTime } from '../ui.js';

const rootEl = document.getElementById('emergency-root');
const patientId = rootEl?.dataset.patientId || window.location.pathname.split('/').filter(Boolean)[2];

async function loadEmergencyRecord() {
  if (!patientId || patientId === 'undefined' || isNaN(parseInt(patientId, 10))) {
    toastError('No valid patient ID specified.');
    setTimeout(() => { window.location.href = '/doctor/patients'; }, 1000);
    return;
  }

  try {
    const res = await clinicalApi.openRecord({
      patient_id: parseInt(patientId, 10),
      verification_type: 'verified',
      reason: 'Emergency trauma bay read-only assessment',
      method: 'er_scan'
    });

    renderEmergencyView(res);
  } catch (err) {
    toastError(err.message || 'Failed to load emergency record.');
  }
}

function renderEmergencyView(res) {
  const p = res.patient;
  const entries = res.entries || [];

  // 1. Patient Identity Header (Matches Checkup page)
  const nameEl = document.getElementById('patient-name');
  if (nameEl) nameEl.textContent = p.full_name || 'Patient Emergency Record';

  const idEl = document.getElementById('meta-patient-id');
  if (idEl) idEl.textContent = p.patient_code || `P-${p.user_id || patientId}`;

  const dobEl = document.getElementById('meta-dob-age');
  const cleanAge = p.age ? String(p.age).replace(/\s*yrs?|\s*years?/gi, '').trim() : '';
  const ageStr = cleanAge ? `${cleanAge} yrs` : '—';
  if (dobEl) dobEl.textContent = p.dob ? `${p.dob} (${ageStr})` : 'Unknown';

  const genderEl = document.getElementById('meta-gender');
  if (genderEl) genderEl.textContent = p.gender ? (p.gender === 'M' ? 'Male' : p.gender === 'F' ? 'Female' : p.gender) : 'Unknown';

  const phoneEl = document.getElementById('meta-phone');
  if (phoneEl) phoneEl.textContent = p.phone || '—';

  const addressEl = document.getElementById('meta-address');
  if (addressEl) addressEl.textContent = p.address || '—';

  // Thumbnail
  const thumbContainer = document.getElementById('patient-thumb-container');
  if (thumbContainer && p.thumb_url) {
    thumbContainer.innerHTML = `<img src="${p.thumb_url}" alt="Patient" style="width:100%; height:100%; object-fit:cover;" onerror="this.onerror=null; this.src='/static/img/logo.svg';">`;
  }

  // Card 1: Blood Group (Bold Red display matching Checkup)
  const bgEl = document.getElementById('cs-blood-group');
  if (bgEl) {
    const bg = p.blood_group;
    if (bg && bg !== 'Unknown') {
      bgEl.textContent = bg;
      bgEl.style.color = '#DC2626';
    } else {
      bgEl.textContent = 'Not recorded';
      bgEl.style.color = 'var(--ink-3)';
      bgEl.style.fontSize = '1.35rem';
    }
  }

  // Card 2: Severe Allergies (Color-coded badges matching Checkup)
  const allergiesEl = document.getElementById('cs-allergies');
  if (allergiesEl) {
    const arr = p.allergies || [];
    if (arr.length === 0) {
      allergiesEl.innerHTML = '<span style="font-size: 1.15rem; color: var(--ink-3); font-weight: 600;">Not recorded</span>';
    } else {
      allergiesEl.innerHTML = arr.map(a => {
        const name = typeof a === 'object' ? a.name : a;
        const sev = typeof a === 'object' ? (a.severity || 'Mild') : 'Mild';
        const isSevere = String(sev).toLowerCase().includes('severe');
        return `
          <span class="badge ${isSevere ? 'badge--danger' : 'badge--warning'}" style="font-size: 0.8125rem; font-weight: 700; padding: 4px 10px; border-radius: 6px;">
            ${escHtml(name)} ${sev ? `(${escHtml(sev)})` : ''}
          </span>
        `;
      }).join('');
    }
  }

  // Card 3: Next of Kin Emergency Contacts
  const contactEl = document.getElementById('cs-contact');
  if (contactEl) {
    const contacts = p.emergency_contacts || [];
    if (contacts.length > 0) {
      contactEl.innerHTML = contacts.map(c => `
        <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px;">
          <div>
            <strong style="color: var(--ink); font-size: 0.875rem;">${escHtml(c.name)}</strong>
            <span style="font-size: 0.75rem; color: var(--ink-3); margin-left: 4px;">(${escHtml(c.relation || 'Next of Kin')})</span>
          </div>
          <a href="tel:${escHtml(c.phone)}" class="btn btn--secondary btn--sm" style="font-size: 0.75rem; padding: 3px 8px; font-weight: 700; text-decoration: none; color: var(--primary);">
            📞 ${escHtml(c.phone)}
          </a>
        </div>
      `).join('');
    } else {
      contactEl.innerHTML = '<span style="color: var(--ink-3); font-size: 0.875rem; font-weight: 600;">None on File</span>';
    }
  }

  // Count badge
  const countEl = document.getElementById('emergency-entries-count');
  if (countEl) countEl.textContent = `${entries.length} record${entries.length === 1 ? '' : 's'}`;

  // 3. Clinical Timeline Feed (Structured identically to Checkup page history cards)
  renderEntries(entries);
}

function renderEntries(entries) {
  const container = document.getElementById('entries-feed');
  if (!container) return;

  if (entries.length === 0) {
    container.innerHTML = '<div style="color: var(--ink-3); font-size: 0.875rem; text-align: center; padding: 32px 0;">No previous clinical entries recorded.</div>';
    return;
  }

  container.innerHTML = entries.map(e => {
    const vitals = e.vitals || {};
    const hasVitals = vitals.bp || vitals.pulse || vitals.temp || vitals.spo2;
    const details = e.details || {};
    const prescriptions = e.prescriptions || details.prescriptions || [];
    const textContent = (e.content || e.notes || e.chief_complaint || details.chief_complaint || '').trim();
    const hasMedInText = textContent.includes('Prescribed Medications:');

    return `
      <div class="consultation-card" style="padding: 16px 18px; background: var(--surface-2); border: 1px solid var(--line); border-radius: 12px; display: flex; flex-direction: column; gap: 10px;">
        
        <!-- Header: Doctor + Hospital + Date -->
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px;">
          <div style="display: flex; align-items: center; gap: 8px;">
            <div style="width: 28px; height: 28px; border-radius: 8px; background: var(--surface); border: 1px solid var(--line); display: flex; align-items: center; justify-content: center; color: var(--primary);">
              <svg width="15" height="15"><use href="/static/img/icons.svg#stethoscope"/></svg>
            </div>
            <div>
              <strong style="color: var(--ink); font-size: 0.875rem;">Dr. ${escHtml(e.author_name || 'Attending Physician')}</strong>
              <span style="font-size: 0.75rem; color: var(--ink-3); margin-left: 4px;">
                &bull; ${escHtml(e.author_hospital || e.hospital || 'Hospital')}
              </span>
            </div>
          </div>
          <span style="font-size: 0.75rem; font-weight: 600; color: var(--ink-3);">
            ${formatDate(e.created_at)} ${formatTime(e.created_at)}
          </span>
        </div>

        <!-- Vitals Strip -->
        ${hasVitals ? `
          <div style="display: flex; flex-wrap: wrap; gap: 12px; padding: 6px 12px; background: var(--surface); border: 1px solid var(--line); border-radius: 8px; font-size: 0.75rem; font-family: var(--font-mono); color: var(--ink-2);">
            ${vitals.bp ? `<div>BP: <strong style="color:var(--ink);">${escHtml(vitals.bp)}</strong></div>` : ''}
            ${vitals.pulse ? `<div>HR: <strong style="color:var(--ink);">${escHtml(vitals.pulse)} bpm</strong></div>` : ''}
            ${vitals.spo2 ? `<div>SpO2: <strong style="color:var(--ink);">${escHtml(vitals.spo2)}%</strong></div>` : ''}
            ${vitals.temp ? `<div>Temp: <strong style="color:var(--ink);">${escHtml(vitals.temp)}°F</strong></div>` : ''}
          </div>
        ` : ''}

        <!-- Clinical Notes / Complaints -->
        ${textContent ? `
          <div style="font-size: 0.875rem; color: var(--ink); line-height: 1.5; white-space: pre-wrap;">
            ${escHtml(textContent)}
          </div>
        ` : ''}

        <!-- Prescribed Medications -->
        ${prescriptions.length > 0 && !hasMedInText ? `
          <div style="padding-top: 8px; border-top: 1px dashed var(--line); display: flex; flex-direction: column; gap: 4px;">
            <span style="font-size: 0.75rem; font-weight: 700; color: var(--ink-2); text-transform: uppercase; letter-spacing: 0.04em;">
              Prescribed Medications:
            </span>
            ${prescriptions.map(m => {
              const name = typeof m === 'object' ? `${m.name || ''} ${m.dose || m.dosage || m.strength || ''} ${m.frequency || ''} ${m.instructions || ''}`.trim() : m;
              return `
                <div style="font-size: 0.8125rem; color: var(--ink-2); display: flex; align-items: center; gap: 6px;">
                  <span style="color: var(--primary); font-weight: 700;">&bull;</span>
                  <span style="color: var(--ink); font-weight: 600;">${escHtml(name)}</span>
                </div>
              `;
            }).join('')}
          </div>
        ` : ''}

      </div>
    `;
  }).join('');
}

// Initialize
loadEmergencyRecord();
