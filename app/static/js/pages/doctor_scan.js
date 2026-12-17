// doctor_scan.js — High-performance ER face detection & gallery scanning loop
import { faceApi } from '../api.js';
import { toastError, COPY } from '../ui.js';

let stream = null;
let currentFacingMode = 'environment'; // Trauma bay doctors often point rear camera at patient
let isLoopRunning = false;
let checkInterval = null;
let consecutiveGoodFrames = 0;

const video = document.getElementById('scan-video');
const canvas = document.getElementById('scan-canvas');
const viewport = document.querySelector('.camera-viewport');
const statusText = document.getElementById('scan-status-text');
const statusDot = document.getElementById('scan-status-dot');
const hintEl = document.getElementById('scan-hint');
const btnStart = document.getElementById('btn-start-scan-cam');
const btnTrigger = document.getElementById('btn-manual-trigger');
const btnFlip = document.getElementById('btn-flip-cam');

async function startCamera() {
  try {
    if (stream) {
      stream.getTracks().forEach(t => t.stop());
    }

    stream = await navigator.mediaDevices.getUserMedia({
      video: {
        facingMode: currentFacingMode,
        width: { ideal: 640 },
        height: { ideal: 480 }
      }
    });

    video.srcObject = stream;
    // Mirror only if front-facing
    video.style.transform = (currentFacingMode === 'user') ? 'scaleX(-1)' : 'none';
    await video.play();

    btnStart.hidden = true;
    btnTrigger.disabled = false;
    if (viewport) viewport.dataset.state = 'active';
    updateStatus('Searching for face...', 'var(--warning)');

    startQualityLoop();
  } catch (err) {
    toastError(COPY.CAMERA_DENIED || 'Camera access denied or unavailable.');
    updateStatus('Camera Blocked', 'var(--danger)');
  }
}

function updateStatus(text, color) {
  if (statusText) statusText.textContent = text;
  if (statusDot) statusDot.style.background = color;
}

function startQualityLoop() {
  if (isLoopRunning) return;
  isLoopRunning = true;

  let inFlight = false;
  // Run quality check for rapid face detection
  checkInterval = setInterval(async () => {
    if (!video || !video.videoWidth || !isLoopRunning || inFlight) return;
    inFlight = true;

    // Use small 320px offscreen frame for rapid preview analysis
    canvas.width = 320;
    canvas.height = Math.round(320 * (video.videoHeight / video.videoWidth));
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const previewB64 = canvas.toDataURL('image/jpeg', 0.6);

    try {
      const q = await faceApi.quality(previewB64, 'scan', 'front');
      if (!isLoopRunning) return;

      if (!q.face_found) {
        consecutiveGoodFrames = 0;
        updateStatus('Searching...', 'var(--warning)');
        if (hintEl) hintEl.textContent = 'Align patient face inside frame';
        return;
      }

      const isOk = q.ready || (q.quality && q.quality.ok) || !q.low_reliability;
      if (!isOk && q.quality && !q.quality.ok) {
        consecutiveGoodFrames = 0;
        const reason = (q.quality && q.quality.reasons && q.quality.reasons[0]) || q.hint || 'Adjust lighting or angle';
        updateStatus('Adjust Position', 'var(--warning)');
        if (hintEl) hintEl.textContent = reason;
        return;
      }

      // Quality is acceptable
      consecutiveGoodFrames++;
      updateStatus('Face Locked', 'var(--success)');
      if (hintEl) hintEl.textContent = 'Hold steady... Auto-scanning patient';

      // Auto-trigger scan on clean detection
      if (consecutiveGoodFrames >= 1) {
        triggerFullScan();
      }
    } catch (err) {
      // Continue loop on network jitter
    } finally {
      inFlight = false;
    }
  }, 400);
}

function stopCamera() {
  isLoopRunning = false;
  if (checkInterval) {
    clearInterval(checkInterval);
    checkInterval = null;
  }
  if (stream) {
    stream.getTracks().forEach(t => t.stop());
    stream = null;
  }
}

async function triggerFullScan() {
  if (!isLoopRunning) return;
  stopCamera();

  updateStatus('Matching Gallery...', 'var(--primary)');
  if (viewport) viewport.dataset.state = 'scanning';
  if (hintEl) hintEl.textContent = 'Comparing face against encrypted templates...';
  btnTrigger.disabled = true;

  // Capture high-resolution full frame unmirrored
  const vw = video.videoWidth || 640;
  const vh = video.videoHeight || 480;
  canvas.width = vw;
  canvas.height = vh;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(video, 0, 0, vw, vh);
  const fullB64 = canvas.toDataURL('image/jpeg', 0.92);

  try {
    const scanResult = await faceApi.scan(fullB64);
    sessionStorage.setItem('scan_result', JSON.stringify(scanResult));
    window.location.href = '/doctor/scan-result';
  } catch (err) {
    toastError(err.message || 'Face scan failed.');
    btnStart.hidden = false;
    btnTrigger.disabled = true;
    updateStatus('Scan Failed', 'var(--danger)');
    if (hintEl) hintEl.textContent = 'Scan error. Click "Start Camera" to try again.';
  }
}

const btnUpload = document.getElementById('btn-upload-scan-file');
const fileInput = document.getElementById('scan-file-input');

btnUpload?.addEventListener('click', () => {
  fileInput?.click();
});

fileInput?.addEventListener('change', async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;

  stopCamera();
  updateStatus('Analyzing Photo...', 'var(--primary)');
  if (hintEl) hintEl.textContent = 'Processing uploaded photo with YuNet detector...';

  const reader = new FileReader();
  reader.onload = async (evt) => {
    const b64 = evt.target.result;
    try {
      const scanResult = await faceApi.scan(b64);
      sessionStorage.setItem('scan_result', JSON.stringify(scanResult));
      window.location.href = '/doctor/scan-result';
    } catch (err) {
      toastError(err.message || 'Face detection failed on uploaded image.');
      updateStatus('Scan Failed', 'var(--danger)');
      if (hintEl) hintEl.textContent = 'Could not find or match face in image. Please try another photo or start live camera.';
      btnStart.hidden = false;
    }
  };
  reader.readAsDataURL(file);
});

btnStart?.addEventListener('click', startCamera);
btnTrigger?.addEventListener('click', triggerFullScan);

btnFlip?.addEventListener('click', () => {
  currentFacingMode = (currentFacingMode === 'environment') ? 'user' : 'environment';
  startCamera();
});

// Auto-start camera if page loaded
window.addEventListener('DOMContentLoaded', () => {
  startCamera();
});

// Cleanup on unload or tab hidden
window.addEventListener('beforeunload', stopCamera);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopCamera();
});
