// doctor_scan_result.js — Confidence-tiered candidate presentation & clinical opening
import { clinicalApi } from '../api.js';
import { escHtml, showDialog, toastError, COPY } from '../ui.js';

const raw = sessionStorage.getItem('scan_result');
let result = null;
try {
  result = raw ? JSON.parse(raw) : null;
} catch (e) {
  result = null;
}

const tierAlert = document.getElementById('match-tier-alert');
const tierIcon = document.getElementById('match-tier-icon');
const tierBadge = document.getElementById('match-tier-badge');
const tierMsg = document.getElementById('match-tier-message');
const container = document.getElementById('candidates-container');

if (!result) {
  if (tierAlert) {
    tierAlert.style.borderLeft = '4px solid var(--warning)';
    if (tierMsg) tierMsg.textContent = 'No active scan data found. Please run an emergency scan.';
  }
} else {
  renderResults(result);
}

function renderResults(data) {
  const matchType = data.match_type || 'NO_MATCH';
  const candidates = data.candidates || [];

  // 1. Configure Confidence Alert Box
  if (tierAlert && tierBadge && tierMsg) {
    if (matchType === 'STRONG') {
      tierAlert.style.borderLeft = '4px solid var(--success)';
      tierAlert.style.background = 'var(--success-soft)';
      tierBadge.innerHTML = '<span class="badge badge--strong">STRONG MATCH</span>';
      tierMsg.textContent = COPY.STRONG;
    } else if (matchType === 'POSSIBLE') {
      tierAlert.style.borderLeft = '4px solid var(--warning)';
      tierAlert.style.background = 'var(--warning-soft)';
      tierBadge.innerHTML = '<span class="badge badge--possible">POSSIBLE MATCH</span>';
      tierMsg.textContent = COPY.POSSIBLE;
    } else if (matchType === 'AMBIGUOUS') {
      tierAlert.style.borderLeft = '4px solid var(--warning)';
      tierAlert.style.background = 'var(--warning-soft)';
      tierBadge.innerHTML = '<span class="badge badge--ambiguous">AMBIGUOUS (MULTIPLE MATCHES)</span>';
      tierMsg.textContent = COPY.AMBIGUOUS;
    } else {
      tierAlert.style.borderLeft = '4px solid var(--line)';
      tierAlert.style.background = 'var(--surface-2)';
      tierBadge.innerHTML = '<span class="badge badge--neutral">NO MATCH FOUND</span>';
      tierMsg.textContent = COPY.NO_MATCH;
    }
  }

  // 2. Render Candidates
  if (candidates.length === 0) {
    container.innerHTML = `
      <div class="card" style="text-align: center; padding: var(--space-8) var(--space-4); color: var(--ink-2);">
        <svg width="48" height="48" style="color: var(--ink-3); margin-bottom: var(--space-2);"><use href="/static/img/icons.svg#face-id"/></svg>
        <h3 style="font-size: 1.125rem; font-weight: 600; color: var(--ink); margin-bottom: var(--space-1);">No Enrolled Patient Matched</h3>
        <p style="font-size: 0.875rem; max-width: 440px; margin: 0 auto;">
          The scanned facial features did not meet the safety thresholds against the enrolled database.
        </p>
      </div>
    `;
    return;
  }

  container.innerHTML = candidates.map(c => {
    const scorePct = Math.round((c.similarity || c.score || 0) * 100);
    const thumbUrl = c.thumb_file ? `/thumbs/${c.thumb_file}` : (c.thumb_url || null);
    const allergies = Array.isArray(c.allergies) ? c.allergies : (c.allergies ? [c.allergies] : []);
    const patientId = c.user_id || c.patient_id || c.id;

    return `
      <div class="card" style="padding: var(--space-5); display: flex; flex-wrap: wrap; gap: var(--space-4); align-items: flex-start; border: 1px solid var(--line); border-radius: var(--radius-card); background: var(--surface);">
        
        <!-- Thumbnail -->
        <div style="width: 108px; height: 108px; border-radius: var(--radius-card); overflow: hidden; background: var(--surface-2); border: 1px solid var(--line); flex-shrink: 0; display: flex; align-items: center; justify-content: center;">
          ${thumbUrl ? `
            <img src="${thumbUrl}" alt="Patient" style="width: 100%; height: 100%; object-fit: cover;" onerror="this.onerror=null; this.src='/static/img/logo.svg';">
          ` : `
            <svg width="48" height="48" style="color: var(--ink-3);"><use href="/static/img/icons.svg#person"/></svg>
          `}
        </div>

        <!-- Details -->
        <div style="flex: 1; min-width: 260px;">
          <div style="display: flex; align-items: center; justify-content: space-between; gap: var(--space-2); margin-bottom: var(--space-1); flex-wrap: wrap;">
            <div style="display: flex; align-items: center; gap: var(--space-2);">
              <h2 style="font-size: 1.3rem; font-weight: 700; color: var(--ink); margin: 0;">${escHtml(c.full_name)}</h2>
              <span class="badge badge--neutral" style="font-weight: 800; font-size: 0.875rem; letter-spacing: 0.05em;">
                ${escHtml(c.blood_group || 'Unknown')}
              </span>
            </div>
            <span class="badge badge--neutral" style="font-size: 0.8125rem; font-weight: 600;">
              ${scorePct}% Match
            </span>
          </div>

          <div style="font-size: 0.875rem; color: var(--ink-2); margin-bottom: var(--space-3); line-height: 1.5;">
            <strong>Code:</strong> <code>${escHtml(c.patient_code || `P-${patientId}`)}</code> &bull;
            <strong>Gender:</strong> ${escHtml(c.gender || '—')} &bull;
            <strong>DOB:</strong> ${escHtml(c.dob || '—')} ${c.age ? `(${escHtml(c.age)} yrs)` : ''}
          </div>

          <!-- Quick Allergies Strip -->
          <div style="margin-bottom: var(--space-4);">
            <strong style="font-size: 0.8125rem; color: var(--ink); display: block; margin-bottom: 4px;">Known Allergies:</strong>
            <div style="display: flex; flex-wrap: wrap; gap: 4px;">
              ${allergies.length > 0 ? allergies.map(a => `<span class="badge badge--danger" style="font-size: 0.75rem; font-weight: 600;">${escHtml(a)}</span>`).join('') : '<span style="font-size: 0.8125rem; color: var(--ink-3);">None Reported</span>'}
            </div>
          </div>

          <!-- Two Dedicated Action Buttons -->
          <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: var(--space-3); margin-top: var(--space-2);">
            
            <!-- Button 1: Emergency Trauma View (Read-Only) -->
            <button type="button" class="btn btn--danger btn-open-emergency" data-id="${patientId}" data-name="${escHtml(c.full_name)}" style="background: #DC2626; color: #FFFFFF; font-weight: 700; display: flex; align-items: center; justify-content: center; gap: 6px; padding: 10px 14px;">
              <svg width="18" height="18" aria-hidden="true"><use href="/static/img/icons.svg#alert-triangle"/></svg>
              Emergency (Read-Only)
            </button>

            <!-- Button 2: Personal Checkup & Consultation (Editable) -->
            <button type="button" class="btn btn--primary btn-open-checkup" data-id="${patientId}" data-name="${escHtml(c.full_name)}" style="display: flex; align-items: center; justify-content: center; gap: 6px; padding: 10px 14px;">
              <svg width="18" height="18" aria-hidden="true"><use href="/static/img/icons.svg#edit"/></svg>
              Personal Checkup &amp; Edit
            </button>

          </div>

        </div>

      </div>
    `;
  }).join('');
}

// Seamless record opening handler for both Emergency and Checkup modes
async function openPatientMode(patientId, mode, patientName) {
  const isEmergency = (mode === 'emergency');
  const targetUrl = isEmergency ? `/doctor/patient/${patientId}/emergency` : `/doctor/patient/${patientId}/checkup`;
  const reason = isEmergency ? 'Emergency trauma bay read-only assessment' : 'Personal checkup and clinical examination';

  try {
    await clinicalApi.openRecord({
      patient_id: parseInt(patientId, 10),
      verification_type: 'verified',
      reason: reason,
      method: 'er_scan'
    });
  } catch (err) {
    // Non-blocking fallback: proceed directly to the page
    console.warn('openRecord notice:', err);
  }

  window.location.href = targetUrl;
}

// Click listener for Emergency & Checkup buttons
document.addEventListener('click', (e) => {
  const emergBtn = e.target.closest('.btn-open-emergency');
  if (emergBtn) {
    const id = emergBtn.dataset.id;
    const name = emergBtn.dataset.name;
    emergBtn.disabled = true;
    emergBtn.textContent = 'Opening Emergency View...';
    openPatientMode(id, 'emergency', name);
    return;
  }

  const checkupBtn = e.target.closest('.btn-open-checkup');
  if (checkupBtn) {
    const id = checkupBtn.dataset.id;
    const name = checkupBtn.dataset.name;
    checkupBtn.disabled = true;
    checkupBtn.textContent = 'Opening Checkup View...';
    openPatientMode(id, 'checkup', name);
    return;
  }
});
