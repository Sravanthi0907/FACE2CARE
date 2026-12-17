// doctor_patient_record.js — Trauma Bay Clinical Chart, Critical Strip & Interventions
import { clinicalApi } from '../api.js';
import { toastError, toastSuccess, toastWarning, escHtml, showDialog, formatDate, formatTime, initTagInput } from '../ui.js';

const rootEl = document.getElementById('record-root');
const patientId = rootEl?.dataset.patientId || window.location.pathname.split('/').filter(Boolean).pop();

let currentPatient = null;
let currentProfile = null;
let currentEntries = [];
let currentMedications = [];

async function loadRecord() {
  if (!patientId) {
    toastError('No patient ID specified.');
    return;
  }

  try {
    const res = await clinicalApi.openRecord({
      patient_id: parseInt(patientId, 10),
      verification_type: 'verified',
      reason: 'Attending emergency clinical management',
      method: 'directory'
    });

    currentPatient = res.patient;
    currentEntries = res.entries || [];
    currentMedications = res.medications || [];

    renderPatientView(res);
  } catch (err) {
    toastError(err.message || 'Failed to load patient record.');
  }
}

function renderPatientView(res) {
  const p = res.patient;

  // 1. Critical Patient Identity (Section 1)
  const nameEl = document.getElementById('patient-name');
  if (nameEl) nameEl.textContent = p.full_name || 'Patient Profile';

  const idEl = document.getElementById('meta-patient-id');
  if (idEl) idEl.textContent = p.patient_code || `P-${p.id}`;

  const dobEl = document.getElementById('meta-dob-age');
  if (dobEl) dobEl.textContent = p.dob ? `${p.dob} (${p.age || '—'} yrs)` : 'Unknown';

  const genderEl = document.getElementById('meta-gender');
  if (genderEl) genderEl.textContent = p.gender ? (p.gender === 'M' ? 'Male' : p.gender === 'F' ? 'Female' : p.gender) : 'Unknown';

  const phoneEl = document.getElementById('meta-phone');
  if (phoneEl) phoneEl.textContent = p.phone || 'Not Available';

  const addressEl = document.getElementById('meta-address');
  if (addressEl) addressEl.textContent = p.address || 'Emergency Trauma Unit';

  // Blood group 44pt display
  const bgEl = document.getElementById('cs-blood-group');
  if (bgEl) bgEl.textContent = p.blood_group || 'Unknown';

  const bgStatus = document.getElementById('blood-group-status');
  if (bgStatus) {
    bgStatus.textContent = p.blood_group_verified ? 'CLINICIAN VERIFIED' : 'PATIENT REPORTED';
  }

  const verBadge = document.getElementById('patient-verification-badge');
  if (verBadge) {
    verBadge.textContent = p.blood_group_verified ? 'Clinician-Verified' : 'Patient-Reported';
    verBadge.className = p.blood_group_verified ? 'badge badge--strong' : 'badge badge--neutral';
  }

  // 2. Critical Emergency Information (Section 2)
  const allergiesEl = document.getElementById('cs-allergies');
  if (allergiesEl) {
    const arr = p.allergies || [];
    if (arr.length === 0) {
      allergiesEl.innerHTML = '<span class="badge badge--neutral" style="font-size:0.8125rem;">None Reported / Unknown</span>';
    } else {
      allergiesEl.innerHTML = arr.map(a => `
        <span class="badge badge--danger" style="font-size: 0.8125rem; font-weight: 700;">
          <svg width="12" height="12"><use href="/static/img/icons.svg#alert-triangle"/></svg>
          ${escHtml(a)}
        </span>
      `).join('');
    }
  }

  const condEl = document.getElementById('cs-conditions');
  if (condEl) {
    const arr = p.conditions || [];
    if (arr.length === 0) {
      condEl.innerHTML = '<span class="badge badge--neutral" style="font-size:0.8125rem;">None Reported / Unknown</span>';
    } else {
      condEl.innerHTML = arr.map(c => `
        <span class="badge badge--neutral" style="font-size: 0.8125rem; font-weight: 600;">
          ${escHtml(c)}
        </span>
      `).join('');
    }
  }

  // Current critical medications summary
  const medSummaryEl = document.getElementById('cs-medications-summary');
  if (medSummaryEl) {
    if (currentMedications.length === 0) {
      medSummaryEl.innerHTML = '<span class="badge badge--neutral" style="font-size:0.8125rem;">None Listed / Unknown</span>';
    } else {
      medSummaryEl.innerHTML = currentMedications.map(m => `
        <span class="badge badge--neutral" style="font-size: 0.8125rem; font-weight: 600;">
          ${escHtml(m.name)} ${escHtml(m.dosage || '')}
        </span>
      `).join('');
    }
  }

  // Next of kin emergency contacts
  const contactEl = document.getElementById('cs-contact');
  if (contactEl) {
    const contacts = p.emergency_contacts || [];
    if (contacts.length > 0) {
      contactEl.innerHTML = contacts.map(c => `
        <div style="background: var(--surface-2); padding: 8px 14px; border-radius: var(--radius-btn); border: 1px solid var(--line);">
          <strong style="display:block; color:var(--ink); font-size: 0.875rem;">${escHtml(c.name)} (${escHtml(c.relation || 'Contact')})</strong>
          <a href="tel:${escHtml(c.phone)}" style="color:var(--primary); font-weight:700; text-decoration:none; font-size: 0.875rem;">
            📞 ${escHtml(c.phone)}
          </a>
        </div>
      `).join('');
    } else {
      contactEl.innerHTML = '<span class="badge badge--neutral">Not Available / None on File</span>';
    }
  }

  // 3. Additional Clinical Information (Section 3)
  renderMedications(currentMedications);
  renderEntries(currentEntries);
}

function renderMedications(meds) {
  const container = document.getElementById('medications-list');
  if (!container) return;

  if (meds.length === 0) {
    container.innerHTML = '<div style="color: var(--ink-3); font-size: 0.875rem;">No active regular medications listed.</div>';
    return;
  }

  container.innerHTML = meds.map(m => `
    <div class="card" style="margin: 0; padding: var(--space-3); background: var(--surface); display: flex; align-items: center; justify-content: space-between; gap: var(--space-2);">
      <div>
        <strong style="color: var(--ink); font-size: 0.9375rem; display: block;">${escHtml(m.name)}</strong>
        <div style="font-size: 0.8125rem; color: var(--ink-2);">
          ${escHtml(m.dose || '')} ${escHtml(m.frequency || '')} &bull; ${escHtml(m.route || 'Oral')}
        </div>
      </div>
      <button type="button" class="btn btn--ghost btn--sm stop-med-btn" data-id="${m.id}" title="Discontinue Medication" style="color: var(--danger); font-size: 0.75rem;">
        Stop
      </button>
    </div>
  `).join('');
}

function renderEntries(entries) {
  const container = document.getElementById('entries-feed');
  if (!container) return;

  if (entries.length === 0) {
    container.innerHTML = '<div style="color: var(--ink-3); font-size: 0.875rem;">No clinical entries recorded yet.</div>';
    return;
  }

  container.innerHTML = entries.map(e => {
    let vitals = {};
    try {
      vitals = typeof e.vitals_json === 'string' ? JSON.parse(e.vitals_json || '{}') : (e.vitals_json || {});
    } catch {
      vitals = {};
    }

    const hasVitals = vitals.bp || vitals.pulse || vitals.temp || vitals.spo2;

    return `
      <div class="card" style="margin: 0; padding: var(--space-4); background: var(--surface);">
        <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: var(--space-2);">
          <div>
            <strong style="color: var(--ink); font-size: 0.9375rem;">Dr. ${escHtml(e.author_name || 'Emergency Attending')}</strong>
            <span style="font-size: 0.8125rem; color: var(--ink-3); margin-left: 6px;">
              ${escHtml(e.hospital || '')} ${e.department ? `(${escHtml(e.department)})` : ''}
            </span>
          </div>
          <span style="font-size: 0.8125rem; color: var(--ink-3);">
            ${formatDate(e.created_at)} ${formatTime(e.created_at)}
          </span>
        </div>

        ${hasVitals ? `
          <div style="display: flex; flex-wrap: wrap; gap: var(--space-3); padding: var(--space-2) var(--space-3); background: var(--surface-2); border-radius: var(--radius-btn); margin-bottom: var(--space-2); font-size: 0.8125rem; font-family: var(--font-mono);">
            ${vitals.bp ? `<div>BP: <strong>${escHtml(vitals.bp)}</strong></div>` : ''}
            ${vitals.pulse ? `<div>HR: <strong>${escHtml(vitals.pulse)} bpm</strong></div>` : ''}
            ${vitals.spo2 ? `<div>SpO2: <strong>${escHtml(vitals.spo2)}%</strong></div>` : ''}
            ${vitals.temp ? `<div>Temp: <strong>${escHtml(vitals.temp)}°F</strong></div>` : ''}
          </div>
        ` : ''}

        <p style="font-size: 0.9375rem; color: var(--ink-2); line-height: 1.5; margin: 0; white-space: pre-wrap;">${escHtml(e.content || e.notes || '')}</p>
      </div>
    `;
  }).join('');
}

// Submit New Clinical Entry
document.getElementById('form-add-entry')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const content = document.getElementById('textarea-note').value.trim();
  if (!content) return;

  const bp = document.getElementById('input-bp').value.trim();
  const pulse = document.getElementById('input-pulse').value.trim();
  const spo2 = document.getElementById('input-spo2').value.trim();
  const temp = document.getElementById('input-temp').value.trim();

  const btn = document.getElementById('btn-submit-entry');
  btn.disabled = true;
  btn.textContent = 'Saving...';

  try {
    const payload = {
      entry_type: 'emergency_note',
      content: content,
      vitals: { bp, pulse, spo2, temp }
    };
    await clinicalApi.addEntry(patientId, payload);
    toastSuccess('Clinical note and vitals saved.');
    document.getElementById('form-add-entry').reset();
    await loadRecord();
  } catch (err) {
    toastError(err.message || 'Failed to save clinical note.');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Save Clinical Note';
  }
});

// Update Critical Strip Modal
document.getElementById('btn-edit-critical-strip')?.addEventListener('click', () => {
  if (!currentPatient) return;

  const currentBg = currentPatient.blood_group || 'Unknown';
  const currentAllergies = currentPatient.allergies || [];
  const currentConds = currentPatient.conditions || [];

  showDialog({
    title: 'Update Emergency Critical Strip',
    body: `
      <div class="form-group">
        <label class="form-label" for="dialog-bg">Blood Group</label>
        <select id="dialog-bg" class="form-select">
          ${['Unknown', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'].map(bg => `
            <option value="${bg}" ${bg === currentBg ? 'selected' : ''}>${bg}</option>
          `).join('')}
        </select>
      </div>
      <div class="form-group">
        <label class="form-label">Severe Drug Allergies</label>
        <div id="dialog-allergies-tags" class="tag-input-container"></div>
      </div>
      <div class="form-group">
        <label class="form-label">Critical Medical Conditions</label>
        <div id="dialog-conds-tags" class="tag-input-container"></div>
      </div>
      <div class="form-group" style="margin-bottom:0;">
        <label class="form-label" for="dialog-update-reason">Reason for Update (Audit)</label>
        <input type="text" id="dialog-update-reason" class="form-input" placeholder="e.g. Confirmed via laboratory cross-match" required>
      </div>
    `,
    actions: [
      { id: 'cancel', label: 'Cancel', className: 'btn--ghost' },
      {
        id: 'save',
        label: 'Update Critical Strip',
        className: 'btn--primary',
        handler: async () => {
          const bg = document.getElementById('dialog-bg')?.value;
          const reason = document.getElementById('dialog-update-reason')?.value.trim();
          if (!reason) {
            toastWarning('Reason for updating medical summary is mandatory.');
            return;
          }

          try {
            await clinicalApi.updateCriticalStrip(patientId, {
              blood_group: bg,
              allergies: allergiesHandler ? allergiesHandler.getTags() : currentAllergies,
              conditions: condsHandler ? condsHandler.getTags() : currentConds,
              reason: reason
            });
            toastSuccess('Critical strip updated.');
            await loadRecord();
          } catch (err) {
            toastError(err.message || 'Failed to update critical strip.');
          }
        }
      }
    ]
  });

  // Init tag inputs inside dialog after render
  const allEl = document.getElementById('dialog-allergies-tags');
  const condEl = document.getElementById('dialog-conds-tags');
  const allergiesHandler = allEl ? initTagInput(allEl, currentAllergies) : null;
  const condsHandler = condEl ? initTagInput(condEl, currentConds) : null;
});

// Add Medication Modal
document.getElementById('btn-add-med-modal')?.addEventListener('click', () => {
  showDialog({
    title: 'Prescribe / Add Medication',
    body: `
      <div class="form-group">
        <label class="form-label" for="med-name">Medication Name</label>
        <input type="text" id="med-name" class="form-input" placeholder="e.g. Cefazolin or Epinephrine" required>
      </div>
      <div style="display:grid; grid-template-columns: 1fr 1fr; gap:var(--space-2);">
        <div class="form-group">
          <label class="form-label" for="med-dose">Dose</label>
          <input type="text" id="med-dose" class="form-input" placeholder="e.g. 1g or 0.3mg" required>
        </div>
        <div class="form-group">
          <label class="form-label" for="med-freq">Frequency</label>
          <input type="text" id="med-freq" class="form-input" placeholder="e.g. Stat or Q8H" required>
        </div>
      </div>
      <div class="form-group" style="margin-bottom:0;">
        <label class="form-label" for="med-route">Route</label>
        <select id="med-route" class="form-select">
          <option value="IV" selected>Intravenous (IV)</option>
          <option value="IM">Intramuscular (IM)</option>
          <option value="Oral">Oral</option>
          <option value="Subcutaneous">Subcutaneous</option>
          <option value="Inhalation">Inhalation</option>
        </select>
      </div>
    `,
    actions: [
      { id: 'cancel', label: 'Cancel', className: 'btn--ghost' },
      {
        id: 'save',
        label: 'Add Medication',
        className: 'btn--primary',
        handler: async () => {
          const name = document.getElementById('med-name')?.value.trim();
          const dose = document.getElementById('med-dose')?.value.trim();
          const freq = document.getElementById('med-freq')?.value.trim();
          const route = document.getElementById('med-route')?.value;

          if (!name || !dose) {
            toastWarning('Medication name and dose are required.');
            return;
          }

          try {
            await clinicalApi.addMedication(patientId, { name, dose, frequency: freq, route });
            toastSuccess('Medication added.');
            await loadRecord();
          } catch (err) {
            toastError(err.message || 'Failed to add medication.');
          }
        }
      }
    ]
  });
});

// Discontinue Medication
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.stop-med-btn');
  if (!btn) return;
  const medId = btn.dataset.id;

  if (confirm('Are you sure you want to discontinue this medication?')) {
    try {
      await clinicalApi.stopMedication(patientId, medId);
      toastSuccess('Medication discontinued.');
      await loadRecord();
    } catch (err) {
      toastError(err.message || 'Failed to stop medication.');
    }
  }
});

// Print Record
document.getElementById('btn-print-record')?.addEventListener('click', () => {
  window.print();
});

// Initialize on page load
loadRecord();
