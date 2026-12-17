// signin_admin.js — Dedicated Administrator authentication
import { authApi } from '../api.js';
import { toastError, toastSuccess } from '../ui.js';

const formAdmin = document.getElementById('form-admin-login');
const inputUser = document.getElementById('input-admin-user');
const inputPass = document.getElementById('input-admin-pass');
const btnSubmit = document.getElementById('btn-admin-submit');

formAdmin?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const username = inputUser.value.trim();
  const password = inputPass.value;

  if (!username || !password) {
    toastError('Both username and password are required.');
    return;
  }

  btnSubmit.disabled = true;
  btnSubmit.textContent = 'Authenticating Administrator...';

  try {
    await authApi.signinAdmin(username, password);
    toastSuccess('Administrator authenticated! Entering Admin Portal...');
    setTimeout(() => {
      window.location.href = '/admin/';
    }, 400);
  } catch (err) {
    toastError(err.message || 'Invalid administrator credentials.');
    btnSubmit.disabled = false;
    btnSubmit.textContent = 'Sign In as Administrator →';
    inputPass.value = '';
    inputPass.focus();
  }
});

