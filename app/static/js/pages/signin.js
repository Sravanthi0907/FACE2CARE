// signin.js — Multi-path sign-in handling
import { authApi } from '../api.js';
import { toastError, toastSuccess, toastWarning } from '../ui.js';

let verifiedUserId = null;
let verifiedUsername = null;
let currentChallenge = null;
let mediaStream = null;

// DOM Elements
const tabClinical = document.getElementById('tab-btn-clinical');
const tabAdmin = document.getElementById('tab-btn-admin');
const panelClinical = document.getElementById('panel-clinical');
const panelAdmin = document.getElementById('panel-admin');

const formUsername = document.getElementById('form-username');
const inputUsername = document.getElementById('input-username');
const sectionVerify = document.getElementById('section-verify');
const displayVerifiedUser = document.getElementById('display-verified-user');
const btnChangeUser = document.getElementById('btn-change-user');

const btnModeFace = document.getElementById('btn-mode-face');
const btnModePin = document.getElementById('btn-mode-pin');
const boxFaceLogin = document.getElementById('box-face-login');
const boxPinLogin = document.getElementById('box-pin-login');

const video = document.getElementById('login-video');
const canvas = document.getElementById('login-canvas');
const btnStartCam = document.getElementById('btn-start-camera');
const btnCaptureFace = document.getElementById('btn-capture-face');
const hintBar = document.getElementById('login-hint-bar');

const formPin = document.getElementById('form-pin-login');
const inputPin = document.getElementById('input-pin');
const formAdmin = document.getElementById('form-admin-login');

// Tab Switching
tabClinical?.addEventListener('click', () => {
  tabClinical.setAttribute('aria-selected', 'true');
  tabClinical.style.borderBottomColor = 'var(--primary)';
  tabClinical.style.color = 'var(--primary)';
  tabAdmin.setAttribute('aria-selected', 'false');
  tabAdmin.style.borderBottomColor = 'transparent';
  tabAdmin.style.color = 'var(--ink-2)';
  panelClinical.hidden = false;
  panelAdmin.hidden = true;
});

tabAdmin?.addEventListener('click', () => {
  tabAdmin.setAttribute('aria-selected', 'true');
  tabAdmin.style.borderBottomColor = 'var(--primary)';
  tabAdmin.style.color = 'var(--primary)';
  tabClinical.setAttribute('aria-selected', 'false');
  tabClinical.style.borderBottomColor = 'transparent';
  tabClinical.style.color = 'var(--ink-2)';
  panelAdmin.hidden = false;
  panelClinical.hidden = true;
  stopCamera();
});

// Step 1: Check Username
formUsername?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const username = inputUsername.value.trim().toLowerCase();
  if (!username) return;

  const btn = document.getElementById('btn-check-user');
  btn.disabled = true;
  btn.textContent = 'Verifying username...';

  try {
    const data = await authApi.signinCheckUsername(username);
    verifiedUserId = data.user_id;
    verifiedUsername = username;
    currentChallenge = data.challenge;

    if (displayVerifiedUser) displayVerifiedUser.textContent = username;
    formUsername.hidden = true;
    sectionVerify.hidden = false;

    if (data.is_admin && !data.has_face) {
      // Direct to admin tab
      tabAdmin.click();
      document.getElementById('input-admin-user').value = username;
      document.getElementById('input-admin-pass').focus();
    } else {
      toastSuccess(`Account found: ${username}`);
      if (currentChallenge && hintBar) {
        hintBar.textContent = `Live challenge: Please face camera, then turn slightly ${currentChallenge}`;
      }
    }
  } catch (err) {
    toastError(err.message || 'Username verification failed.');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Continue →';
  }
});

btnChangeUser?.addEventListener('click', () => {
  stopCamera();
  verifiedUserId = null;
  verifiedUsername = null;
  formUsername.hidden = false;
  sectionVerify.hidden = true;
  inputUsername.focus();
});

// Mode Toggle: Face vs PIN
btnModeFace?.addEventListener('click', () => {
  btnModeFace.className = 'btn btn--secondary btn--sm';
  btnModeFace.style.borderColor = 'var(--primary)';
  btnModeFace.style.color = 'var(--primary)';
  btnModeFace.style.fontWeight = '600';
  btnModePin.className = 'btn btn--ghost btn--sm';
  btnModePin.style.borderColor = 'transparent';
  btnModePin.style.color = 'var(--ink)';
  btnModePin.style.fontWeight = 'normal';
  boxFaceLogin.hidden = false;
  boxPinLogin.hidden = true;
});

btnModePin?.addEventListener('click', () => {
  stopCamera();
  btnModePin.className = 'btn btn--secondary btn--sm';
  btnModePin.style.borderColor = 'var(--primary)';
  btnModePin.style.color = 'var(--primary)';
  btnModePin.style.fontWeight = '600';
  btnModeFace.className = 'btn btn--ghost btn--sm';
  btnModeFace.style.borderColor = 'transparent';
  btnModeFace.style.color = 'var(--ink)';
  btnModeFace.style.fontWeight = 'normal';
  boxPinLogin.hidden = false;
  boxFaceLogin.hidden = true;
  inputPin.focus();
});

// Camera controls
btnStartCam?.addEventListener('click', async () => {
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } }
    });
    video.srcObject = mediaStream;
    await video.play();
    btnStartCam.hidden = true;
    btnCaptureFace.disabled = false;
    if (hintBar) hintBar.textContent = `Looking good! Hold steady, turn slightly ${currentChallenge || 'ahead'}, and click Verify.`;
  } catch (err) {
    toastError('Camera access denied or unavailable. Please use PIN fallback.');
    btnModePin.click();
  }
});

function stopCamera() {
  if (mediaStream) {
    mediaStream.getTracks().forEach(t => t.stop());
    mediaStream = null;
  }
  if (video) video.srcObject = null;
  if (btnStartCam) btnStartCam.hidden = false;
  if (btnCaptureFace) btnCaptureFace.disabled = true;
}

// Face Verification Submit
btnCaptureFace?.addEventListener('click', async () => {
  if (!video || !video.videoWidth) return;
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(video, 0, 0);
  const dataUrl = canvas.toDataURL('image/jpeg', 0.85);

  btnCaptureFace.disabled = true;
  btnCaptureFace.textContent = 'Verifying Face...';

  try {
    const res = await authApi.signinFace(verifiedUserId, dataUrl, true);
    stopCamera();
    toastSuccess('Face verified successfully! Signing in...');
    handleLoginSuccess(res);
  } catch (err) {
    toastError(err.message || 'Face verification failed.');
    btnCaptureFace.disabled = false;
    btnCaptureFace.textContent = 'Verify Face';
  }
});

// PIN Sign-In Submit
formPin?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const pin = inputPin.value.trim();
  if (pin.length !== 6) {
    toastWarning('Please enter a 6-digit numeric PIN.');
    return;
  }

  const btn = document.getElementById('btn-submit-pin');
  btn.disabled = true;
  btn.textContent = 'Signing in...';

  try {
    const res = await authApi.signinPin(verifiedUserId, pin);
    toastSuccess('PIN accepted. Signing in...');
    handleLoginSuccess(res);
  } catch (err) {
    toastError(err.message || 'Incorrect PIN.');
    inputPin.value = '';
    inputPin.focus();
    btn.disabled = false;
    btn.textContent = 'Sign In with PIN';
  }
});

// Admin Sign-In Submit
formAdmin?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const u = document.getElementById('input-admin-user').value.trim();
  const p = document.getElementById('input-admin-pass').value;
  if (!u || !p) {
    toastWarning('Username and password are required.');
    return;
  }

  const btn = document.getElementById('btn-admin-submit');
  btn.disabled = true;
  btn.textContent = 'Signing in...';

  try {
    const res = await authApi.signinAdmin(u, p);
    toastSuccess('Admin sign-in successful.');
    window.location.href = '/admin/';
  } catch (err) {
    toastError(err.message || 'Invalid administrator credentials.');
    btn.disabled = false;
    btn.textContent = 'Sign In as Administrator';
  }
});

function handleLoginSuccess(res) {
  setTimeout(() => {
    if (res.is_dual_role) {
      window.location.href = '/role-chooser';
    } else if (res.active_role === 'doctor') {
      window.location.href = '/doctor/';
    } else if (res.active_role === 'admin') {
      window.location.href = '/admin/';
    } else {
      window.location.href = '/patient/';
    }
  }, 400);
}

// Quick Fill helper for testing
document.querySelectorAll('.quick-fill-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    const u = btn.dataset.user;
    const role = btn.dataset.role;
    const pin = btn.dataset.pin;

    if (role === 'admin') {
      tabAdmin.click();
      document.getElementById('input-admin-user').value = u;
      document.getElementById('input-admin-pass').value = 'Admin@123456';
      document.getElementById('input-admin-pass').focus();
    } else {
      tabClinical.click();
      inputUsername.value = u;
      formUsername.dispatchEvent(new Event('submit'));
      if (pin) {
        setTimeout(() => {
          btnModePin.click();
          inputPin.value = pin;
        }, 300);
      }
    }
  });
});
