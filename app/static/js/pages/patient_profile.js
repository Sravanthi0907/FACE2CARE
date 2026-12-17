// patient_profile.js — Editable patient contact info and locked clinical parameters
import { patientApi } from '../api.js';
import { toastError, toastSuccess, escHtml } from '../ui.js';

let initialProfile = null;

async function loadProfile() {
  try {
    const data = await patientApi.getProfile();
    const u = data.user || data || {};
    const p = data.profile || data || {};
    initialProfile = p;

    // Locked demographics
    document.getElementById('pro-name').textContent = u.full_name || p.full_name || data.full_name || '—';
    const dob = u.dob || data.dob || '—';
    const gender = u.gender || data.gender || '—';
    document.getElementById('pro-dob-gender').textContent = `${dob} (${gender})`;
    const aadhaar = u.aadhaar_last4 || data.aadhaar_last4;
    document.getElementById('pro-aadhaar').textContent = aadhaar ? `...${aadhaar}` : '—';

    // Editable contacts
    document.getElementById('input-pro-phone').value = u.phone || data.phone || '';
    document.getElementById('input-pro-address').value = p.address || data.address || '';

    const contacts = p.emergency_contacts || data.emergency_contacts || [];
    if (contacts.length > 0) {
      document.getElementById('input-pro-ec-name').value = contacts[0].name || '';
      document.getElementById('input-pro-ec-relation').value = contacts[0].relation || '';
      document.getElementById('input-pro-ec-phone').value = contacts[0].phone || '';
    }
  } catch (err) {
    toastError(err.message || 'Failed to load profile.');
  }
}

document.getElementById('form-patient-profile')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const phone = document.getElementById('input-pro-phone').value.trim();
  const address = document.getElementById('input-pro-address').value.trim();
  const ecName = document.getElementById('input-pro-ec-name').value.trim();
  const ecRelation = document.getElementById('input-pro-ec-relation').value.trim();
  const ecPhone = document.getElementById('input-pro-ec-phone').value.trim();

  if (!phone || phone.length !== 10) {
    toastError('Please enter a valid 10-digit phone number.');
    return;
  }

  const btn = document.getElementById('btn-save-profile');
  btn.disabled = true;
  btn.textContent = 'Saving changes...';

  try {
    await patientApi.updateProfile({
      phone,
      address,
      emergency_contacts: [
        { name: ecName, relation: ecRelation, phone: ecPhone }
      ]
    });
    toastSuccess('Profile updated successfully.');
  } catch (err) {
    toastError(err.message || 'Failed to update profile.');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Save Profile Changes';
  }
});

loadProfile();
