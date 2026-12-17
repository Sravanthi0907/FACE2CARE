// signin_doctor.js — Dedicated Emergency Doctor authentication
import { authApi } from '../api.js';
import { toastError, toastSuccess } from '../ui.js';

let verifiedUserId = null;
let verifiedUsername = null;
let currentChallenge = null;
let mediaStream = null;

const formCheck = document.getElementById('form-doctor-check');
const inputUser = document.getElementById('input-doctor-username');
const btnCheck = document.getElementById('btn-doctor-check');

const sectionVerify = document.getElementById('section-doctor-verify');
const displayUser = document.getElementById('display-doctor-user');
const btnChange = document.getElementById('btn-doctor-change-user');

const btnModePin = document.getElementById('btn-doctor-mode-pin');
const btnModeFace = document.getElementById('btn-doctor-mode-face');
const boxPin = document.getElementById('box-doctor-pin');
const boxFace = document.getElementById('box-doctor-face');

const formPin = document.getElementById('form-doctor-pin');
const inputPin = document.getElementById('input-doctor-pin');
const btnSubmitPin = document.getElementById('btn-doctor-submit-pin');

const video = document.getElementById('login-video');
const canvas = document.getElementById('login-canvas');
const btnStartCam = document.getElementById('btn-start-camera');
const btnCapture = document.getElementById('btn-capture-face');
const hintBar = document.getElementById('login-hint-bar');

// Step 1: Check Doctor Username or Phone
formCheck?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const identifier = inputUser.value.trim();
  if (!identifier) return;

  btnCheck.disabled = true;
  btnCheck.textContent = 'Verifying doctor account & approval...';

  try {
    const data = await authApi.signinCheckUsername(identifier, 'doctor');
    verifiedUserId = data.user_id;
    verifiedUsername = data.username || identifier;
    currentChallenge = data.challenge;

    if (displayUser) displayUser.textContent = verifiedUsername;
    formCheck.hidden = true;
    sectionVerify.hidden = false;
    inputPin?.focus();
    toastSuccess(`Doctor verified: Dr. ${verifiedUsername}`);
  } catch (err) {
    toastError(err.message || 'Doctor account verification failed.');
  } finally {
    btnCheck.disabled = false;
    btnCheck.textContent = 'Verify Doctor Account →';
  }
});

btnChange?.addEventListener('click', () => {
  stopCamera();
  verifiedUserId = null;
  verifiedUsername = null;
  formCheck.hidden = false;
  sectionVerify.hidden = true;
  inputUser.focus();
});

// Mode Switching: PIN vs Face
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

  boxPin.hidden = false;
  boxFace.hidden = true;
  inputPin?.focus();
});

btnModeFace?.addEventListener('click', () => {
  btnModeFace.className = 'btn btn--secondary btn--sm';
  btnModeFace.style.borderColor = 'var(--primary)';
  btnModeFace.style.color = 'var(--primary)';
  btnModeFace.style.fontWeight = '600';

  btnModePin.className = 'btn btn--ghost btn--sm';
  btnModePin.style.borderColor = 'transparent';
  btnModePin.style.color = 'var(--ink)';
  btnModePin.style.fontWeight = 'normal';

  boxFace.hidden = false;
  boxPin.hidden = true;
});

// Step 2A: PIN Sign-In
formPin?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const pin = inputPin.value.trim();
  if (pin.length !== 6) {
    toastError('Security PIN must be exactly 6 digits.');
    return;
  }

  btnSubmitPin.disabled = true;
  btnSubmitPin.textContent = 'Verifying credentials...';

  try {
    await authApi.signinPin(verifiedUserId, pin, 'doctor');
    toastSuccess('Doctor authenticated! Entering Trauma Bay...');
    setTimeout(() => {
      window.location.href = '/doctor/';
    }, 400);
  } catch (err) {
    toastError(err.message || 'Incorrect PIN or doctor not approved.');
    btnSubmitPin.disabled = false;
    btnSubmitPin.textContent = 'Authenticate & Enter Trauma Bay';
    inputPin.value = '';
    inputPin.focus();
  }
});

// Step 2B: Face Sign-In
btnStartCam?.addEventListener('click', async () => {
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } }
    });
    video.srcObject = mediaStream;
    await video.play();
    btnStartCam.hidden = true;
    btnCapture.disabled = false;
    if (hintBar) hintBar.textContent = `Hold steady and click Verify Face.`;
  } catch (err) {
    toastError('Camera access denied or unavailable. Please use 6-digit PIN.');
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
  if (btnCapture) btnCapture.disabled = true;
}

btnCapture?.addEventListener('click', async () => {
  if (!video || !video.videoWidth) return;
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(video, 0, 0);
  const dataUrl = canvas.toDataURL('image/jpeg', 0.85);

  btnCapture.disabled = true;
  btnCapture.textContent = 'Verifying Face...';

  try {
    await authApi.signinFace(verifiedUserId, dataUrl, true, 'doctor');
    stopCamera();
    toastSuccess('Doctor face verified! Entering Trauma Bay...');
    setTimeout(() => {
      window.location.href = '/doctor/';
    }, 400);
  } catch (err) {
    toastError(err.message || 'Face verification failed.');
    btnCapture.disabled = false;
    btnCapture.textContent = 'Verify Face';
  }
});

