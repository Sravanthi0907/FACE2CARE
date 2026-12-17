// doctor_home.js — Doctor Trauma Dashboard & Instant Patient Directory Search
import { clinicalApi } from '../api.js';
import { debounce, escHtml, showDialog } from '../ui.js';

const searchInput = document.getElementById('input-search-patient');
const placeholderEl = document.getElementById('search-placeholder');
const resultsListEl = document.getElementById('search-results-list');

async function executeSearch(query) {
  if (!query || query.length < 2) {
    if (placeholderEl) {
      placeholderEl.textContent = 'Type at least 2 characters to search enrolled patients.';
      placeholderEl.hidden = false;
    }
    if (resultsListEl) {
      resultsListEl.innerHTML = '';
      resultsListEl.hidden = true;
    }
    return;
  }

  if (placeholderEl) {
    placeholderEl.textContent = 'Searching patient database...';
    placeholderEl.hidden = false;
  }

  try {
    const res = await clinicalApi.search(query);
    const patients = res.patients || [];

    if (patients.length === 0) {
      if (placeholderEl) {
        placeholderEl.textContent = `No patients found matching "${query}".`;
        placeholderEl.hidden = false;
      }
      if (resultsListEl) resultsListEl.hidden = true;
      return;
    }

    if (placeholderEl) placeholderEl.hidden = true;
    if (resultsListEl) {
      resultsListEl.hidden = false;
      resultsListEl.innerHTML = patients.map(p => {
        const patId = p.user_id || p.id || p.patient_id;
        return `
        <div class="card" style="margin: 0; padding: var(--space-4); display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-3); background: var(--surface); border: 1px solid var(--line);">
          <div>
            <div style="display: flex; align-items: center; gap: var(--space-2);">
              <strong style="font-size: 1.0625rem; color: var(--ink);">${escHtml(p.full_name)}</strong>
              <span class="badge badge--danger" style="font-size: 0.75rem; font-weight: 700;">${escHtml(p.blood_group || 'Unknown')}</span>
              ${p.is_unknown ? '<span class="badge badge--warning">Unidentified</span>' : ''}
            </div>
            <div style="font-size: 0.8125rem; color: var(--ink-2); margin-top: 4px;">
              Phone: ${escHtml(p.phone || p.phone_last4 || '—')} &bull; DOB: ${escHtml(p.dob || '—')} &bull; Aadhaar: ...${escHtml(p.aadhaar_last4 || '—')}
            </div>
          </div>
          <div style="display: flex; gap: var(--space-2); flex-wrap: wrap;">
            <a href="/doctor/patient/${patId}/emergency" class="btn btn--danger btn--sm" style="background: #DC2626; color: #FFFFFF; font-weight: 700; font-size: 0.8125rem; text-decoration: none;">
              🚨 Emergency (Read-Only)
            </a>
            <a href="/doctor/patient/${patId}/checkup" class="btn btn--primary btn--sm" style="font-size: 0.8125rem; text-decoration: none;">
              🩺 Checkup &amp; Edit &rarr;
            </a>
          </div>
        </div>
      `;
      }).join('');
    }
  } catch (err) {
    if (placeholderEl) {
      placeholderEl.textContent = 'Search failed: ' + (err.message || 'Unknown error');
      placeholderEl.hidden = false;
    }
  }
}

searchInput?.addEventListener('input', debounce((e) => {
  executeSearch(e.target.value.trim());
}, 250));

// Opening Record requires an explicit clinical reason confirmation dialog (audit logging requirement)
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.open-patient-btn');
  if (!btn) return;
  const patientId = btn.dataset.id;
  const patientName = btn.dataset.name;
  promptOpenRecord(patientId, patientName, 'manual_search');
});

function promptOpenRecord(patientId, patientName, method = 'manual_search') {
  showDialog({
    title: `Access Chart: ${patientName}`,
    body: `
      <p style="font-size: 0.875rem; color: var(--ink-2); margin-bottom: var(--space-3);">
        Under DPDP Act 2023, emergency access without direct patient consent requires an emergency medical reason. This view will be logged immutably.
      </p>
      <div class="form-group" style="margin-bottom:0;">
        <label class="form-label" for="diag-access-reason">Clinical Justification <span style="color:var(--danger)">*</span></label>
        <select id="diag-access-reason" class="form-select">
          <option value="trauma_resuscitation">Trauma Resuscitation / Unconscious</option>
          <option value="urgent_clinical_decision">Urgent Clinical Decision</option>
          <option value="scheduled_consultation">Attending Physician Consultation</option>
          <option value="other_clinical">Other Emergency Justification</option>
        </select>
      </div>
    `,
    actions: [
      { id: 'cancel', label: 'Cancel', className: 'btn--ghost' },
      {
        id: 'open',
        label: 'Confirm & View Chart',
        className: 'btn--primary',
        handler: () => {
          const reason = document.getElementById('diag-access-reason')?.value || 'trauma_resuscitation';
          window.location.href = `/doctor/patient/${patientId}?reason=${encodeURIComponent(reason)}&method=${method}`;
        }
      }
    ]
  });
}
