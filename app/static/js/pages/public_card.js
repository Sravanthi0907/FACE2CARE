// public_card.js — First responder public emergency summary view
import { publicApi } from '../api.js';
import { escHtml } from '../ui.js';

const root = document.getElementById('public-card-root');
const token = root?.dataset.token || window.location.pathname.split('/').filter(Boolean).pop();

async function init() {
  if (!token) return;

  try {
    const res = await publicApi.getCard(token);
    const p = res.card || res;

    document.getElementById('pub-blood').textContent = p.blood_group || 'Unknown';
    document.getElementById('pub-name').textContent = p.full_name || 'Patient';
    document.getElementById('pub-meta').textContent = `Gender: ${p.gender || '—'} • Age: ${p.age || '—'}`;

    const allEl = document.getElementById('pub-allergies');
    const allergies = p.allergies || [];
    allEl.innerHTML = allergies.length > 0
      ? allergies.map(a => `<span class="badge badge--danger">${escHtml(a)}</span>`).join('')
      : '<span style="color:var(--ink-3); font-size:0.875rem;">None Reported</span>';

    const condEl = document.getElementById('pub-conditions');
    const conditions = p.conditions || [];
    condEl.innerHTML = conditions.length > 0
      ? conditions.map(c => `<span class="badge badge--neutral">${escHtml(c)}</span>`).join('')
      : '<span style="color:var(--ink-3); font-size:0.875rem;">None Reported</span>';

    const contactEl = document.getElementById('pub-contact');
    const contacts = p.emergency_contacts || [];
    if (contacts.length > 0) {
      contactEl.innerHTML = `
        <strong>${escHtml(contacts[0].name)}</strong><br>
        <a href="tel:${escHtml(contacts[0].phone)}" style="color:var(--primary); font-weight:700;">
          📞 ${escHtml(contacts[0].phone)}
        </a>
      `;
    } else {
      contactEl.textContent = 'None on file';
    }
  } catch (err) {
    document.querySelector('.public-card-container').innerHTML = `
      <div class="card" style="text-align: center; padding: var(--space-8) var(--space-4);">
        <h2 style="color: var(--danger); font-size: 1.25rem; margin-bottom: var(--space-2);">Invalid or Disabled QR Card</h2>
        <p style="color: var(--ink-2); font-size: 0.875rem; margin-bottom: var(--space-4);">
          This emergency token has been revoked by the patient or has expired.
        </p>
        <a href="/" class="btn btn--secondary">Go to FACE2CARE Home</a>
      </div>
    `;
  }
}

init();
