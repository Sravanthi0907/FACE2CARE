// doctor_patient_checkup.js — Clean, Minimal Single-Page Doctor Consultation & Medical History
import { clinicalApi } from '../api.js';
import { toastError, toastSuccess, escHtml, formatDate, formatTime } from '../ui.js';
import { searchMedications, searchSymptoms, analyzeSymptoms } from '../med_ai.js';

const rootEl = document.getElementById('checkup-root');
const patientId = rootEl?.dataset.patientId || window.location.pathname.split('/').filter(Boolean)[2];

let currentPatient = null;
let currentMedications = [];
let currentEntries = [];
let allergiesList = [];
let stagedSymptoms = [];
let stagedMedicines = [];

// ============================================================================
// 1. DATA LOADING
// ============================================================================

async function loadCheckupRecord() {
  if (!patientId || patientId === 'undefined' || isNaN(parseInt(patientId, 10))) {
    toastError('No valid patient ID specified.');
    setTimeout(() => { window.location.href = '/doctor/'; }, 1000);
    return;
  }

  try {
    const res = await clinicalApi.openRecord({
      patient_id: parseInt(patientId, 10),
      verification_type: 'verified',
      reason: 'Attending physician checkup & consultation',
      method: 'directory'
    });

    currentPatient = res.patient;
    currentMedications = res.medications || [];
    currentEntries = res.entries || [];
    allergiesList = Array.isArray(res.patient.allergies) ? [...res.patient.allergies] : [];

    renderPage();
  } catch (err) {
    toastError(err.message || 'Failed to load patient record.');
  }
}

// ============================================================================
// 2. MASTER RENDER DISPATCHER
// ============================================================================

function renderPage() {
  const p = currentPatient;
  if (!p) return;

  // 1. Identity Header
  const nameEl = document.getElementById('patient-name');
  if (nameEl) nameEl.textContent = p.full_name || 'Patient Consultation';

  const idEl = document.getElementById('meta-patient-id');
  if (idEl) idEl.textContent = p.patient_code || `P-${p.user_id || patientId}`;

  const dobEl = document.getElementById('meta-dob-age');
  const ageStr = p.age ? (String(p.age).includes('yr') ? p.age : `${p.age} yrs`) : '—';
  if (dobEl) dobEl.textContent = p.dob ? `${p.dob} (${ageStr})` : 'Unknown';

  const genderEl = document.getElementById('meta-gender');
  if (genderEl) genderEl.textContent = p.gender ? (p.gender === 'M' ? 'Male' : p.gender === 'F' ? 'Female' : p.gender) : 'Unknown';

  const phoneEl = document.getElementById('meta-phone');
  if (phoneEl) phoneEl.textContent = p.phone || '—';

  const thumbContainer = document.getElementById('patient-thumb-container');
  if (thumbContainer && p.thumb_url) {
    thumbContainer.innerHTML = `<img src="${p.thumb_url}" alt="Patient" style="width:100%; height:100%; object-fit:cover;" onerror="this.onerror=null; this.src='/static/img/logo.svg';">`;
  }

  // 2. Top Critical Information Cards
  renderCriticalCards();

  // 3. Left Column: Previous Consultations & Medical History
  renderPreviousConsultations();
}

// ============================================================================
// 3. TOP SECTION: TWO CRITICAL INFORMATION CARDS
// ============================================================================

function renderCriticalCards() {
  const p = currentPatient;
  if (!p) return;

  // Card 1: Blood Group
  const bgEl = document.getElementById('card-blood-group');
  const bgSub = document.getElementById('card-blood-group-sub');
  if (bgEl) {
    const bg = p.blood_group;
    if (bg && bg !== 'Unknown') {
      bgEl.textContent = bg;
      bgEl.style.color = '#DC2626';
      if (bgSub) bgSub.textContent = 'Confirmed for Transfusions';
    } else {
      bgEl.textContent = 'Not recorded';
      bgEl.style.color = 'var(--ink-3)';
      bgEl.style.fontSize = '1.35rem';
      if (bgSub) bgSub.textContent = 'Awaiting laboratory confirmation';
    }
  }

  // Card 2: Severe Allergies
  const allEl = document.getElementById('card-allergies-list');
  if (allEl) {
    if (allergiesList.length === 0) {
      allEl.innerHTML = '<span style="font-size: 1.15rem; color: var(--ink-3); font-weight: 600;">Not recorded</span>';
    } else {
      allEl.innerHTML = allergiesList.map(a => {
        const name = typeof a === 'object' ? a.name : a;
        const sev = typeof a === 'object' ? (a.severity || 'Mild') : 'Mild';
        const isSevere = sev.toLowerCase().includes('severe');
        return `
          <span class="badge ${isSevere ? 'badge--danger' : 'badge--warning'}" style="font-size: 0.8125rem; font-weight: 700; padding: 4px 10px; border-radius: 6px;">
            ${escHtml(name)} ${sev ? `(${escHtml(sev)})` : ''}
          </span>
        `;
      }).join('');
    }
  }

  // Card 3: Next of Kin Emergency Contacts
  const contactEl = document.getElementById('card-contact-list');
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
}

// ============================================================================
// 4. LEFT COLUMN: PREVIOUS CONSULTATIONS & MEDICAL HISTORY
// ============================================================================

function renderPreviousConsultations() {
  const container = document.getElementById('previous-consultations-container');
  const countEl = document.getElementById('history-total-count');
  if (countEl) countEl.textContent = `${currentEntries.length} record(s)`;
  if (!container) return;

  if (currentEntries.length === 0) {
    container.innerHTML = `
      <div style="padding: 32px 16px; text-align: center; color: var(--ink-3); background: var(--surface-2); border-radius: 12px;">
        <div style="font-weight: 700; font-size: 0.9375rem; color: var(--ink-2); margin-bottom: 4px;">No Previous Consultations</div>
        <div style="font-size: 0.8125rem;">No historical records found for this patient.</div>
      </div>
    `;
    return;
  }

  container.innerHTML = currentEntries.map((e, idx) => {
    const details = e.details || {};
    const vitals = e.vitals || {};
    const hasVitals = vitals.bp || vitals.pulse || vitals.temp || vitals.spo2;
    const complaint = e.chief_complaint || details.chief_complaint || e.content || 'Clinical Consultation';
    const diagnosis = e.final_diagnosis || details.final_diagnosis || e.preliminary_diagnosis || details.preliminary_diagnosis || details.diagnosis || '';
    const prescriptions = e.prescriptions || details.prescriptions || [];

    return `
      <div style="padding: 16px 18px; background: var(--surface-2); border: 1px solid var(--line); border-radius: 12px;">
        
        <!-- Header -->
        <div style="display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 8px; flex-wrap: wrap; gap: 4px;">
          <div>
            <strong style="color: var(--ink); font-size: 0.9375rem;">Dr. ${escHtml(e.author_name || 'Attending Physician')}</strong>
            <span style="font-size: 0.8125rem; color: var(--ink-3); margin-left: 4px;">&bull; ${escHtml(e.author_hospital || 'Clinic')}</span>
          </div>
          <span style="font-size: 0.75rem; color: var(--ink-3);">
            ${formatDate(e.created_at)} ${formatTime(e.created_at)}
          </span>
        </div>

        <!-- Notes / Complaint -->
        <div style="font-size: 0.9375rem; color: var(--ink); line-height: 1.5; margin-bottom: 8px;">
          ${escHtml(complaint)}
        </div>

        ${diagnosis && diagnosis !== complaint ? `
          <div style="margin-bottom: 8px;">
            <span class="badge badge--primary" style="font-size: 0.75rem; padding: 2px 8px;">${escHtml(diagnosis)}</span>
          </div>
        ` : ''}

        <!-- Vitals -->
        ${hasVitals ? `
          <div style="display: flex; flex-wrap: wrap; gap: 10px; padding: 6px 10px; background: var(--surface); border: 1px solid var(--line); border-radius: 6px; margin-bottom: 8px; font-size: 0.75rem; color: var(--ink-2);">
            ${vitals.bp ? `<span>BP: <strong>${escHtml(vitals.bp)}</strong></span>` : ''}
            ${vitals.pulse ? `<span>HR: <strong>${escHtml(vitals.pulse)} bpm</strong></span>` : ''}
            ${vitals.spo2 ? `<span>SpO2: <strong>${escHtml(vitals.spo2)}%</strong></span>` : ''}
            ${vitals.temp ? `<span>Temp: <strong>${escHtml(vitals.temp)}°F</strong></span>` : ''}
          </div>
        ` : ''}

        <!-- Prescribed Medications -->
        ${prescriptions.length > 0 ? `
          <div style="display: flex; flex-direction: column; gap: 4px; padding-top: 6px; border-top: 1px dashed var(--line);">
            ${prescriptions.map(m => {
      const name = typeof m === 'object' ? `${m.name || ''} ${m.strength || ''}`.trim() : m;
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

// Toggle Complete Notes Accordion
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.btn-toggle-cons');
  if (!btn) return;
  const idx = btn.dataset.idx;
  const expandEl = document.getElementById(`cons-expand-${idx}`);
  if (expandEl) {
    const isHidden = expandEl.style.display === 'none';
    expandEl.style.display = isHidden ? 'block' : 'none';
    btn.innerHTML = isHidden ? 'Hide Notes &uarr;' : 'View Complete Notes &darr;';
  }
});

// ============================================================================
// 4A. SYMPTOMS & CLINICAL NOTES MANAGEMENT (N-SYMPTOMS AUTOCOMPLETE)
// ============================================================================

let currentSymptomSuggestions = [];
let activeSymptomSuggestionIndex = -1;

function addSymptomDirectly(symptomName) {
  if (!symptomName || !symptomName.trim()) return false;
  const name = symptomName.trim();

  const alreadyExists = stagedSymptoms.some(s => s.toLowerCase() === name.toLowerCase());
  if (alreadyExists) {
    toastError(`"${name}" is already in the symptoms list.`);
    return false;
  }

  stagedSymptoms.push(name);
  renderStagedSymptoms();
  triggerAiRecommendations();
  toastSuccess(`Added symptom: ${name}`);
  return true;
}

function addSymptomFromInput() {
  const input = document.getElementById('input-symptom-name');
  const val = input?.value.trim();
  if (!val) {
    toastError('Please type or select a symptom.');
    input?.focus();
    return;
  }

  addSymptomDirectly(val);
  if (input) input.value = '';
  closeSymptomAutocomplete();
  input?.focus();
}

document.getElementById('btn-add-symptom-item')?.addEventListener('click', addSymptomFromInput);

function renderStagedSymptoms() {
  const container = document.getElementById('staged-symptoms-list');
  const countEl = document.getElementById('staged-symptoms-count');
  if (countEl) countEl.textContent = `${stagedSymptoms.length} symptom${stagedSymptoms.length === 1 ? '' : 's'} added`;
  if (!container) return;

  if (stagedSymptoms.length === 0) {
    container.innerHTML = `
      <div style="padding: 8px 12px; width: 100%; background: var(--surface-2); border-radius: var(--radius-btn); border: 1px dashed var(--line); font-size: 0.8125rem; color: var(--ink-3); text-align: center;" id="no-symptoms-placeholder">
        No symptoms added yet. Type a symptom above or select from suggestions.
      </div>
    `;
    return;
  }

  container.innerHTML = stagedSymptoms.map((sym, idx) => `
    <span class="badge" style="display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 20px; font-size: 0.8125rem; font-weight: 700; background: #EFF6FF; color: var(--primary); border: 1px solid #BFDBFE;">
      <span style="color: var(--primary); font-size: 0.9rem;">&bull;</span>
      <span>${escHtml(sym)}</span>
      <button type="button" class="btn-remove-staged-symptom" data-idx="${idx}" style="background: none; border: none; color: #DC2626; cursor: pointer; font-size: 1.1rem; line-height: 1; padding: 0 2px; font-weight: 800; display: inline-flex; align-items: center;" title="Remove symptom">&times;</button>
    </span>
  `).join('');
}

// Remove Staged Symptom
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.btn-remove-staged-symptom');
  if (!btn) return;
  const idx = parseInt(btn.dataset.idx, 10);
  if (isNaN(idx) || idx < 0 || idx >= stagedSymptoms.length) return;

  stagedSymptoms.splice(idx, 1);
  renderStagedSymptoms();
  triggerAiRecommendations();
});

function closeSymptomAutocomplete() {
  const dropdown = document.getElementById('symptom-autocomplete-dropdown');
  if (dropdown) dropdown.style.display = 'none';
  activeSymptomSuggestionIndex = -1;
}

function renderSymptomAutocomplete(suggestions, query) {
  const dropdown = document.getElementById('symptom-autocomplete-dropdown');
  if (!dropdown) return;

  if (!suggestions || suggestions.length === 0) {
    dropdown.innerHTML = `
      <div style="padding: 10px 14px; font-size: 0.8125rem; color: var(--ink-3); text-align: center;">
        No standard symptoms starting with "<strong>${escHtml(query)}</strong>". Press + Add or Enter to add custom symptom.
      </div>
    `;
    dropdown.style.display = 'block';
    return;
  }

  currentSymptomSuggestions = suggestions;
  dropdown.innerHTML = suggestions.map((s, idx) => `
    <div class="symptom-suggestion-item" data-idx="${idx}" style="padding: 8px 12px; border-radius: 8px; cursor: pointer; display: flex; align-items: center; justify-content: space-between; gap: 10px; transition: background 0.15s ease;">
      <div style="flex: 1; min-width: 0;">
        <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
          <strong style="color: var(--ink); font-size: 0.875rem;">
            ${highlightMatch(s.name, query)}
          </strong>
          <span class="badge badge--neutral" style="font-size: 0.6875rem; padding: 1px 6px;">${escHtml(s.category || 'Clinical')}</span>
        </div>
      </div>
      <button type="button" class="btn btn--secondary btn--sm btn-select-symptom-quick" data-idx="${idx}" style="font-size: 0.75rem; padding: 4px 10px; font-weight: 700; white-space: nowrap; flex-shrink: 0;">
        + Add
      </button>
    </div>
  `).join('');

  dropdown.style.display = 'block';
  activeSymptomSuggestionIndex = -1;
}

function initSymptomAutocomplete() {
  const symInput = document.getElementById('input-symptom-name');
  const dropdown = document.getElementById('symptom-autocomplete-dropdown');
  if (!symInput || !dropdown) return;

  symInput.addEventListener('input', () => {
    const q = symInput.value;
    if (!q || q.trim().length === 0) {
      closeSymptomAutocomplete();
      return;
    }
    const results = searchSymptoms(q);
    renderSymptomAutocomplete(results, q);
  });

  symInput.addEventListener('keydown', (e) => {
    const items = dropdown.querySelectorAll('.symptom-suggestion-item');
    if (dropdown.style.display === 'block' && items.length > 0) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        activeSymptomSuggestionIndex = (activeSymptomSuggestionIndex + 1) % items.length;
        updateActiveSuggestion(items, activeSymptomSuggestionIndex);
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        activeSymptomSuggestionIndex = (activeSymptomSuggestionIndex - 1 + items.length) % items.length;
        updateActiveSuggestion(items, activeSymptomSuggestionIndex);
        return;
      }
      if (e.key === 'Enter') {
        if (activeSymptomSuggestionIndex >= 0 && currentSymptomSuggestions[activeSymptomSuggestionIndex]) {
          e.preventDefault();
          const selected = currentSymptomSuggestions[activeSymptomSuggestionIndex];
          addSymptomDirectly(selected.name);
          symInput.value = '';
          closeSymptomAutocomplete();
          symInput.focus();
          return;
        }
      }
      if (e.key === 'Escape') {
        closeSymptomAutocomplete();
        return;
      }
    }

    if (e.key === 'Enter') {
      e.preventDefault();
      addSymptomFromInput();
    }
  });

  dropdown.addEventListener('click', (e) => {
    const item = e.target.closest('.symptom-suggestion-item');
    if (!item) return;
    const idx = parseInt(item.dataset.idx, 10);
    if (isNaN(idx) || !currentSymptomSuggestions[idx]) return;

    const selected = currentSymptomSuggestions[idx];
    addSymptomDirectly(selected.name);
    symInput.value = '';
    closeSymptomAutocomplete();
    symInput.focus();
  });

  dropdown.addEventListener('mousemove', (e) => {
    const item = e.target.closest('.symptom-suggestion-item');
    if (!item) return;
    const idx = parseInt(item.dataset.idx, 10);
    if (!isNaN(idx) && idx !== activeSymptomSuggestionIndex) {
      activeSymptomSuggestionIndex = idx;
      const items = dropdown.querySelectorAll('.symptom-suggestion-item');
      updateActiveSuggestion(items, activeSymptomSuggestionIndex);
    }
  });

  document.addEventListener('click', (e) => {
    if (!e.target.closest('#input-symptom-name') && !e.target.closest('#symptom-autocomplete-dropdown')) {
      closeSymptomAutocomplete();
    }
  });
}

// ============================================================================
// 5. RIGHT COLUMN: CURRENT CONSULTATION & STRUCTURED PRESCRIPTION STAGING
// ============================================================================

// Add a medicine directly with standard clinical sig/dosage
function addPrescriptionDirectly(medName, defaultSig) {
  const fullDesc = defaultSig ? `${medName} — ${defaultSig}` : medName;

  // Check if medicine already staged to avoid accidental duplicates
  const alreadyExists = stagedMedicines.some(m => {
    const n = typeof m === 'object' ? (m.name || '') : m;
    return n.toLowerCase().includes(medName.toLowerCase()) || medName.toLowerCase().includes(n.toLowerCase());
  });

  if (alreadyExists) {
    toastError(`${medName} is already added to prescriptions.`);
    return false;
  }

  stagedMedicines.push({
    name: fullDesc,
    route: 'Oral'
  });

  renderStagedMedicines();
  toastSuccess(`Added ${medName} to prescriptions.`);
  return true;
}

// Add Medicine from custom input field
function addMedicineFromInput() {
  const nameInput = document.getElementById('rx-name');
  const name = nameInput?.value.trim();

  if (!name) {
    toastError('Please enter a medicine name.');
    nameInput?.focus();
    return;
  }

  addPrescriptionDirectly(name, '');
  if (nameInput) nameInput.value = '';
  closeAutocomplete();
  nameInput?.focus();
}

document.getElementById('btn-add-rx-item')?.addEventListener('click', addMedicineFromInput);

function renderStagedMedicines() {
  const container = document.getElementById('staged-prescriptions-list');
  const countEl = document.getElementById('staged-med-count');
  if (countEl) countEl.textContent = `${stagedMedicines.length} added`;
  if (!container) return;

  if (stagedMedicines.length === 0) {
    container.innerHTML = `
      <div style="padding: 8px 12px; background: var(--surface-2); border-radius: var(--radius-btn); border: 1px dashed var(--line); font-size: 0.8125rem; color: var(--ink-3); text-align: center;">
        No medicines added yet. Type a medicine above or choose from AI suggestions.
      </div>
    `;
    return;
  }

  container.innerHTML = stagedMedicines.map((m, idx) => {
    const medName = typeof m === 'object' ? (m.name || '') : m;
    return `
      <div style="padding: 6px 12px; background: var(--surface); border-radius: var(--radius-btn); border: 1px solid var(--line); font-size: 0.875rem; display: flex; align-items: center; justify-content: space-between; gap: var(--space-2);">
        <div style="display: flex; align-items: center; gap: 8px;">
          <svg width="14" height="14" style="color: var(--primary); flex-shrink: 0;"><use href="/static/img/icons.svg#pill"/></svg>
          <strong style="color: var(--ink); font-size: 0.875rem;">${escHtml(medName)}</strong>
        </div>
        <button type="button" class="btn btn--ghost btn--sm btn-remove-staged-med" data-idx="${idx}" style="font-size: 0.75rem; color: var(--danger); padding: 2px 6px;" title="Remove medicine">
          &times; Remove
        </button>
      </div>
    `;
  }).join('');
}

// Remove Staged Medicine
document.addEventListener('click', (e) => {
  const btn = e.target.closest('.btn-remove-staged-med');
  if (!btn) return;
  const idx = parseInt(btn.dataset.idx, 10);
  if (isNaN(idx) || idx < 0 || idx >= stagedMedicines.length) return;

  stagedMedicines.splice(idx, 1);
  renderStagedMedicines();
});

// ============================================================================
// 5A. GOOGLE-STYLE AI MEDICATION AUTOCOMPLETE (KEYSTROKE RECOMMENDATIONS)
// ============================================================================

let currentSuggestions = [];
let activeSuggestionIndex = -1;

function highlightMatch(text, query) {
  if (!query) return escHtml(text);
  const q = query.trim().toLowerCase();
  const lower = text.toLowerCase();
  const idx = lower.indexOf(q);
  if (idx === -1) return escHtml(text);
  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + q.length);
  const after = text.slice(idx + q.length);
  return `${escHtml(before)}<span style="background: #FEF08A; color: #854D0E; font-weight: 800; border-radius: 2px; padding: 0 2px;">${escHtml(match)}</span>${escHtml(after)}`;
}

function closeAutocomplete() {
  const dropdown = document.getElementById('rx-autocomplete-dropdown');
  if (dropdown) dropdown.style.display = 'none';
  activeSuggestionIndex = -1;
}

function renderAutocomplete(suggestions, query) {
  const dropdown = document.getElementById('rx-autocomplete-dropdown');
  if (!dropdown) return;

  if (!suggestions || suggestions.length === 0) {
    dropdown.innerHTML = `
      <div style="padding: 10px 14px; font-size: 0.8125rem; color: var(--ink-3); text-align: center;">
        No standard medicines starting with "<strong>${escHtml(query)}</strong>". Press + Add or Enter to prescribe custom.
      </div>
    `;
    dropdown.style.display = 'block';
    return;
  }

  currentSuggestions = suggestions;
  dropdown.innerHTML = suggestions.map((s, idx) => `
    <div class="rx-suggestion-item" data-idx="${idx}" style="padding: 8px 12px; border-radius: 8px; cursor: pointer; display: flex; align-items: center; justify-content: space-between; gap: 10px; transition: background 0.15s ease;">
      <div style="flex: 1; min-width: 0;">
        <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
          <strong style="color: var(--ink); font-size: 0.875rem;">
            ${highlightMatch(s.name, query)}
          </strong>
          <span class="badge badge--neutral" style="font-size: 0.6875rem; padding: 1px 6px;">${escHtml(s.category || 'General')}</span>
        </div>
        <div style="font-size: 0.75rem; color: var(--ink-2); margin-top: 2px;">
          ${escHtml(s.defaultSig || '')}
        </div>
      </div>
      <button type="button" class="btn btn--secondary btn--sm btn-select-rx-quick" data-idx="${idx}" style="font-size: 0.75rem; padding: 4px 10px; font-weight: 700; white-space: nowrap; flex-shrink: 0;">
        + Add
      </button>
    </div>
  `).join('');

  dropdown.style.display = 'block';
  activeSuggestionIndex = -1;
}

function initMedicineAutocomplete() {
  const rxInput = document.getElementById('rx-name');
  const dropdown = document.getElementById('rx-autocomplete-dropdown');
  if (!rxInput || !dropdown) return;

  rxInput.addEventListener('input', () => {
    const q = rxInput.value;
    if (!q || q.trim().length === 0) {
      closeAutocomplete();
      return;
    }
    const results = searchMedications(q);
    renderAutocomplete(results, q);
  });

  rxInput.addEventListener('keydown', (e) => {
    const items = dropdown.querySelectorAll('.rx-suggestion-item');
    if (dropdown.style.display === 'block' && items.length > 0) {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        activeSuggestionIndex = (activeSuggestionIndex + 1) % items.length;
        updateActiveSuggestion(items, activeSuggestionIndex);
        return;
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        activeSuggestionIndex = (activeSuggestionIndex - 1 + items.length) % items.length;
        updateActiveSuggestion(items, activeSuggestionIndex);
        return;
      }
      if (e.key === 'Enter') {
        if (activeSuggestionIndex >= 0 && currentSuggestions[activeSuggestionIndex]) {
          e.preventDefault();
          const selected = currentSuggestions[activeSuggestionIndex];
          addPrescriptionDirectly(selected.name, selected.defaultSig);
          rxInput.value = '';
          closeAutocomplete();
          rxInput.focus();
          return;
        }
      }
      if (e.key === 'Escape') {
        closeAutocomplete();
        return;
      }
    }

    if (e.key === 'Enter') {
      e.preventDefault();
      addMedicineFromInput();
    }
  });

  // Handle clicking on autocomplete item
  dropdown.addEventListener('click', (e) => {
    const item = e.target.closest('.rx-suggestion-item');
    if (!item) return;
    const idx = parseInt(item.dataset.idx, 10);
    if (isNaN(idx) || !currentSuggestions[idx]) return;

    const selected = currentSuggestions[idx];
    addPrescriptionDirectly(selected.name, selected.defaultSig);
    rxInput.value = '';
    closeAutocomplete();
    rxInput.focus();
  });

  // Mouse hover highlights suggestion item
  dropdown.addEventListener('mousemove', (e) => {
    const item = e.target.closest('.rx-suggestion-item');
    if (!item) return;
    const idx = parseInt(item.dataset.idx, 10);
    if (!isNaN(idx) && idx !== activeSuggestionIndex) {
      activeSuggestionIndex = idx;
      const items = dropdown.querySelectorAll('.rx-suggestion-item');
      updateActiveSuggestion(items, activeSuggestionIndex);
    }
  });

  // Close when clicking outside
  document.addEventListener('click', (e) => {
    if (!e.target.closest('#rx-name') && !e.target.closest('#rx-autocomplete-dropdown')) {
      closeAutocomplete();
    }
  });
}

function updateActiveSuggestion(items, activeIndex) {
  items.forEach((item, idx) => {
    if (idx === activeIndex) {
      item.style.background = '#EFF6FF';
      item.style.borderColor = 'var(--primary)';
      item.scrollIntoView({ block: 'nearest' });
    } else {
      item.style.background = 'transparent';
      item.style.borderColor = 'transparent';
    }
  });
}

// ============================================================================
// 5B. REAL-TIME AI SYMPTOMS ANALYZER & CLINICAL RECOMMENDATIONS
// ============================================================================

let symptomsDebounceTimer = null;

function triggerAiRecommendations() {
  const notes = document.getElementById('input-chief-complaint')?.value.trim() || '';
  const aiBox = document.getElementById('ai-symptoms-recommendations');
  const chipsContainer = document.getElementById('ai-suggested-chips');
  const adviceEl = document.getElementById('ai-clinical-advice');

  if (!aiBox || !chipsContainer) return;

  const combinedInput = [...stagedSymptoms, notes].filter(Boolean);
  if (combinedInput.length === 0) {
    aiBox.style.display = 'none';
    return;
  }

  const analysis = analyzeSymptoms(combinedInput);
  if (!analysis.medications || analysis.medications.length === 0) {
    aiBox.style.display = 'none';
    return;
  }

  chipsContainer.innerHTML = analysis.medications.map((m) => {
    const isAlreadyAdded = stagedMedicines.some(st => {
      const n = typeof st === 'object' ? (st.name || '') : st;
      return n.toLowerCase().includes(m.name.toLowerCase());
    });

    return `
      <button type="button" class="btn-ai-med-chip" data-name="${escHtml(m.name)}" data-sig="${escHtml(m.sig || '')}" style="display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; background: ${isAlreadyAdded ? '#DCFCE7' : '#FFFFFF'}; border: 1px solid ${isAlreadyAdded ? '#86EFAC' : '#BAE6FD'}; border-radius: 20px; font-size: 0.8125rem; font-weight: 700; color: ${isAlreadyAdded ? '#15803D' : '#0369A1'}; cursor: pointer; box-shadow: 0 1px 2px rgba(0,0,0,0.05); transition: all 0.15s ease;">
        <svg width="12" height="12" style="color: ${isAlreadyAdded ? '#16A34A' : '#0284C7'};"><use href="/static/img/icons.svg#pill"/></svg>
        <span>${isAlreadyAdded ? '✓ ' : '+ '}${escHtml(m.name)}</span>
        ${m.sig ? `<span style="font-size: 0.7rem; font-weight: 500; color: var(--ink-3);">(${escHtml(m.sig)})</span>` : ''}
      </button>
    `;
  }).join('');

  if (adviceEl) {
    if (analysis.advice && analysis.advice.length > 0) {
      adviceEl.textContent = 'Guidance: ' + analysis.advice.join(' ');
      adviceEl.style.display = 'block';
    } else {
      adviceEl.style.display = 'none';
    }
  }

  aiBox.style.display = 'block';
}

function initSymptomsAIRecommendations() {
  const notesInput = document.getElementById('input-chief-complaint');
  if (notesInput) {
    notesInput.addEventListener('input', () => {
      clearTimeout(symptomsDebounceTimer);
      symptomsDebounceTimer = setTimeout(() => {
        triggerAiRecommendations();
      }, 150);
    });
  }

  // Handle clicking an AI recommendation chip
  const chipsContainer = document.getElementById('ai-suggested-chips');
  chipsContainer?.addEventListener('click', (e) => {
    const chip = e.target.closest('.btn-ai-med-chip');
    if (!chip) return;
    const name = chip.dataset.name;
    const sig = chip.dataset.sig;
    if (!name) return;

    const added = addPrescriptionDirectly(name, sig);
    if (added) {
      chip.style.background = '#DCFCE7';
      chip.style.borderColor = '#86EFAC';
      chip.style.color = '#15803D';
      const span = chip.querySelector('span');
      if (span) span.textContent = `✓ ${name}`;
    }
  });
}

// ============================================================================
// 6. SAVE CONSULTATION
// ============================================================================

document.getElementById('form-consultation-entry')?.addEventListener('submit', async (e) => {
  e.preventDefault();

  const notes = document.getElementById('input-chief-complaint')?.value.trim() || '';
  const symptomsText = stagedSymptoms.join(', ');
  let chiefComplaint = '';
  if (symptomsText && notes) {
    chiefComplaint = `Symptoms: ${symptomsText}. Notes: ${notes}`;
  } else if (symptomsText) {
    chiefComplaint = symptomsText;
  } else {
    chiefComplaint = notes;
  }

  if (!chiefComplaint) {
    toastError('Please document patient symptoms or consultation notes.');
    document.getElementById('input-symptom-name')?.focus();
    return;
  }

  // Collect all medicines from staged list + textarea
  const allMeds = [];
  stagedMedicines.forEach(m => {
    const name = typeof m === 'object' ? (m.name || '') : m;
    if (name.trim()) allMeds.push(typeof m === 'object' ? m : { name });
  });

  const rawTextMeds = document.getElementById('textarea-prescriptions')?.value.trim() || '';
  if (rawTextMeds) {
    rawTextMeds.split('\n').map(l => l.trim()).filter(Boolean).forEach(line => {
      if (!allMeds.some(m => (m.name || '').toLowerCase() === line.toLowerCase())) {
        allMeds.push({ name: line });
      }
    });
  }

  const diagnosis = document.getElementById('input-diagnosis')?.value?.trim() || chiefComplaint;
  const duration = document.getElementById('input-duration')?.value?.trim() || '';
  const examination = document.getElementById('textarea-examination')?.value?.trim() || '';
  const entryNotes = document.getElementById('textarea-note')?.value?.trim() || chiefComplaint;

  const bp = document.getElementById('input-bp')?.value.trim() || '';
  const pulse = document.getElementById('input-pulse')?.value.trim() || '';
  const spo2 = document.getElementById('input-spo2')?.value.trim() || '';
  const temp = document.getElementById('input-temp')?.value.trim() || '';

  const submitBtn = document.getElementById('btn-save-consultation');
  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = 'Saving Consultation...';
  }

  try {
    const payload = {
      consultation_type: 'Outpatient Consultation',
      chief_complaint: chiefComplaint,
      issues: chiefComplaint,
      duration: duration,
      examination: examination,
      final_diagnosis: diagnosis,
      preliminary_diagnosis: diagnosis,
      notes: entryNotes,
      vitals: { bp, pulse, spo2, temp },
      prescriptions: allMeds,
      medications: allMeds.map(m => m.name).join('\n')
    };

    const res = await clinicalApi.saveConsultation(patientId, payload);
    toastSuccess(res.message || 'Consultation saved and prescriptions issued successfully.');

    // Reset Form
    document.getElementById('form-consultation-entry').reset();
    stagedSymptoms = [];
    renderStagedSymptoms();
    stagedMedicines = [];
    renderStagedMedicines();
    closeAutocomplete();
    closeSymptomAutocomplete();
    const aiBox = document.getElementById('ai-symptoms-recommendations');
    if (aiBox) aiBox.style.display = 'none';

    // Reload Data (Immediately updates Left Column history and cards!)
    await loadCheckupRecord();
  } catch (err) {
    toastError(err.message || 'Failed to save consultation.');
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.innerHTML = `
        <svg width="18" height="18"><use href="/static/img/icons.svg#check"/></svg>
        Save Consultation
      `;
    }
  }
});

// ============================================================================
// 7. SECTION MODALS: BLOOD GROUP & ALLERGIES
// ============================================================================

// Blood Group Modal
const bgModal = document.getElementById('modal-blood-group');
document.getElementById('btn-open-edit-bg')?.addEventListener('click', () => {
  const sel = document.getElementById('select-blood-group');
  if (sel && currentPatient) sel.value = currentPatient.blood_group || 'Unknown';
  bgModal?.showModal();
});

document.getElementById('form-edit-blood-group')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const bg = document.getElementById('select-blood-group')?.value || 'Unknown';
  const btn = document.getElementById('btn-save-blood-group');
  if (btn) btn.disabled = true;

  try {
    await clinicalApi.updateCriticalStrip(patientId, {
      blood_group: bg,
      reason: 'Doctor updated confirmed blood group'
    });
    toastSuccess(`Blood group updated to ${bg}.`);
    bgModal?.close();
    await loadCheckupRecord();
  } catch (err) {
    toastError(err.message || 'Failed to update blood group.');
  } finally {
    if (btn) btn.disabled = false;
  }
});

// Allergies Modal
const allergiesModal = document.getElementById('modal-allergies');
document.getElementById('btn-open-edit-allergies')?.addEventListener('click', () => {
  renderModalAllergies();
  allergiesModal?.showModal();
});

function renderModalAllergies() {
  const container = document.getElementById('allergies-modal-list');
  if (!container) return;

  if (allergiesList.length === 0) {
    container.innerHTML = '<span style="font-size:0.8125rem; color:var(--ink-3);">No allergies recorded.</span>';
    return;
  }

  container.innerHTML = allergiesList.map((a, idx) => {
    const name = typeof a === 'object' ? a.name : a;
    const sev = typeof a === 'object' ? (a.severity || 'Mild') : 'Mild';
    return `
      <div style="display:flex; justify-content:space-between; align-items:center; padding:6px 10px; background:var(--surface-2); border-radius:var(--radius-btn); border:1px solid var(--line); font-size:0.8125rem;">
        <div>
          <strong style="color:#DC2626;">${escHtml(name)}</strong>
          <span style="color:var(--ink-3); font-size:0.75rem;">(${escHtml(sev)})</span>
        </div>
        <button type="button" class="btn-remove-allergy-row" data-idx="${idx}" style="background:none; border:none; color:var(--danger); cursor:pointer; font-weight:700; font-size:1.1rem; line-height:1;" title="Remove allergy">&times;</button>
      </div>
    `;
  }).join('');
}

document.getElementById('form-add-allergy-modal')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const nameInput = document.getElementById('input-new-allergy');
  const sevInput = document.getElementById('select-allergy-severity');
  const name = nameInput?.value.trim();
  const severity = sevInput?.value || 'Mild';

  if (!name) return;

  allergiesList.push({ name, severity });

  try {
    await clinicalApi.updateCriticalStrip(patientId, {
      allergies: allergiesList,
      reason: `Added allergy: ${name} (${severity})`
    });
    toastSuccess(`Added allergy: ${name}.`);
    nameInput.value = '';
    renderModalAllergies();
    renderCriticalCards();
  } catch (err) {
    toastError(err.message || 'Failed to save allergy.');
  }
});

document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.btn-remove-allergy-row');
  if (!btn) return;
  const idx = parseInt(btn.dataset.idx, 10);
  if (isNaN(idx) || idx < 0 || idx >= allergiesList.length) return;

  const removed = allergiesList.splice(idx, 1)[0];
  const removedName = typeof removed === 'object' ? removed.name : removed;

  try {
    await clinicalApi.updateCriticalStrip(patientId, {
      allergies: allergiesList,
      reason: `Removed allergy: ${removedName}`
    });
    toastSuccess(`Removed allergy: ${removedName}.`);
    renderModalAllergies();
    renderCriticalCards();
  } catch (err) {
    toastError(err.message || 'Failed to remove allergy.');
  }
});

// Close Modal Buttons
document.querySelectorAll('.btn-close-modal').forEach(btn => {
  btn.addEventListener('click', () => {
    const modalId = btn.dataset.modal;
    const modal = document.getElementById(modalId);
    modal?.close();
  });
});

// Initialize on Load
loadCheckupRecord();
initSymptomAutocomplete();
initMedicineAutocomplete();
initSymptomsAIRecommendations();
