// patient_record.js — Read-only clinical chart & patient correction submissions
import { patientApi } from '../api.js';
import { escHtml, toastError, toastSuccess, showDialog, formatDate, formatTime } from '../ui.js';

async function init() {
  try {
    const data = await patientApi.getRecord();
    const p = data.profile || data || {};
    const entries = data.entries || [];

    // Critical Parameters
    document.getElementById('rec-blood-group').textContent = p.blood_group || data.blood_group || 'Unknown';

    const allergiesEl = document.getElementById('rec-allergies');
    const allergies = p.allergies || data.allergies || [];
    allergiesEl.innerHTML = allergies.length > 0
      ? allergies.map(a => `<span class="badge badge--danger">${escHtml(a)}</span>`).join('')
      : '<span style="color:var(--ink-3); font-size:0.875rem;">None Reported</span>';

    const condEl = document.getElementById('rec-conditions');
    const conditions = p.conditions || data.conditions || [];
    condEl.innerHTML = conditions.length > 0
      ? conditions.map(c => `<span class="badge badge--neutral">${escHtml(c)}</span>`).join('')
      : '<span style="color:var(--ink-3); font-size:0.875rem;">None Reported</span>';

    // Entries Feed
    const entriesEl = document.getElementById('rec-entries-list');
    if (entries.length === 0) {
      entriesEl.innerHTML = '<div style="color:var(--ink-3); font-size:0.875rem;">No hospital clinical notes recorded yet.</div>';
    } else {
      entriesEl.innerHTML = entries.map(e => {
        let vitals = {};
        try {
          vitals = typeof e.vitals_json === 'string' ? JSON.parse(e.vitals_json || '{}') : (e.vitals_json || e.vitals || {});
        } catch {
          vitals = e.vitals || {};
        }
        if (!vitals.bp && !vitals.pulse && !vitals.temp && !vitals.spo2 && e.details && e.details.vitals) {
          vitals = e.details.vitals;
        }
        const hasVitals = vitals.bp || vitals.pulse || vitals.temp || vitals.spo2;
        const details = e.details || {};
        const prescriptions = e.prescriptions || details.prescriptions || [];
        const textContent = (e.content || e.notes || e.chief_complaint || details.chief_complaint || '').trim();
        const hasMedInText = textContent.includes('Prescribed Medications:');

        return `
          <div class="card" style="margin: 0; padding: var(--space-4); background: var(--surface-2); border: 1px solid var(--line); border-radius: var(--radius-card);">
            <div style="display: flex; justify-content: space-between; align-items: baseline; margin-bottom: var(--space-2); flex-wrap: wrap; gap: 4px;">
              <div>
                <strong style="color: var(--ink);">Dr. ${escHtml(e.author_name || 'Emergency Physician')}</strong>
                ${e.author_hospital ? `<span style="font-size: 0.8125rem; color: var(--ink-3); margin-left: 6px;">&bull; ${escHtml(e.author_hospital)}</span>` : ''}
              </div>
              <span style="font-size: 0.75rem; color: var(--ink-3);">${formatDate(e.created_at)} ${formatTime(e.created_at)}</span>
            </div>
            ${hasVitals ? `
              <div style="display: flex; flex-wrap: wrap; gap: var(--space-3); font-size: 0.8125rem; font-family: var(--font-mono); margin-bottom: var(--space-2); color: var(--ink-2); background: var(--surface); padding: 6px 10px; border-radius: 6px; border: 1px solid var(--line);">
                ${vitals.bp ? `<span>BP: <strong>${escHtml(vitals.bp)}</strong></span>` : ''}
                ${vitals.pulse ? `<span>HR: <strong>${escHtml(vitals.pulse)} bpm</strong></span>` : ''}
                ${vitals.spo2 ? `<span>SpO2: <strong>${escHtml(vitals.spo2)}%</strong></span>` : ''}
                ${vitals.temp ? `<span>Temp: <strong>${escHtml(vitals.temp)}°F</strong></span>` : ''}
              </div>
            ` : ''}
            ${textContent ? `<p style="margin: 0; font-size: 0.875rem; color: var(--ink-2); line-height: 1.6; white-space: pre-wrap;">${escHtml(textContent)}</p>` : ''}
            ${prescriptions.length > 0 && !hasMedInText ? `
              <div style="margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--line);">
                <strong style="font-size: 0.8125rem; color: var(--ink-2); display: block; margin-bottom: 4px;">Prescribed Medications:</strong>
                ${prescriptions.map(m => {
                  const name = typeof m === 'object' ? `${m.name || ''} ${m.dose || m.dosage || m.strength || ''} ${m.frequency || ''} ${m.instructions || ''}`.trim() : m;
                  return `<div style="font-size: 0.875rem; color: var(--ink); margin-left: 4px; line-height: 1.5;">• ${escHtml(name)}</div>`;
                }).join('')}
              </div>
            ` : ''}
          </div>
        `;
      }).join('');
    }

  } catch (err) {
    toastError(err.message || 'Failed to load medical record.');
  }
}

// Request Data Correction Dialog
document.getElementById('btn-request-correction')?.addEventListener('click', () => {
  showDialog({
    title: 'Report Medical Data Correction',
    body: `
      <p style="font-size:0.875rem; color:var(--ink-2); margin-bottom:var(--space-3);">
        To safeguard medical integrity, modifications to clinical fields (allergies, blood group) must be reviewed by an attending physician.
      </p>
      <div class="form-group">
        <label class="form-label" for="cor-field">Field to Correct</label>
        <select id="cor-field" class="form-select">
          <option value="allergies">Severe Drug Allergies</option>
          <option value="blood_group">Blood Group</option>
          <option value="conditions">Chronic Medical Conditions</option>
          <option value="medications">Regular Medications</option>
        </select>
      </div>
      <div class="form-group">
        <label class="form-label" for="cor-val">Proposed Correction</label>
        <input type="text" id="cor-val" class="form-input" placeholder="e.g. Remove Penicillin allergy (re-tested negative)" required>
      </div>
      <div class="form-group" style="margin-bottom:0;">
        <label class="form-label" for="cor-reason">Clinical Explanation / Proof</label>
        <textarea id="cor-reason" class="form-textarea" rows="2" placeholder="e.g. Allergy test conducted at City Hospital last month" required></textarea>
      </div>
    `,
    actions: [
      { id: 'cancel', label: 'Cancel', className: 'btn--ghost' },
      {
        id: 'submit',
        label: 'Submit Request',
        className: 'btn--primary',
        handler: async () => {
          const field = document.getElementById('cor-field')?.value;
          const proposed = document.getElementById('cor-val')?.value.trim();
          const reason = document.getElementById('cor-reason')?.value.trim();

          if (!proposed || !reason) {
            toastError('Please provide both the proposed value and the reason.');
            return;
          }

          try {
            await patientApi.submitCorrection({
              field_name: field,
              proposed_value: proposed,
              reason: reason
            });
            toastSuccess('Correction submitted. A doctor will review your request.');
          } catch (err) {
            toastError(err.message || 'Submission failed.');
          }
        }
      }
    ]
  });
});

init();
