// patient_face_signin.js — High-performance 1:N patient facial recognition & login
import { faceApi } from '../api.js';
import { toastError, toastSuccess, COPY } from '../ui.js';

let stream = null;
const currentFacingMode = 'user'; // Front camera default for patient self-signin
let isLoopRunning = false;
let checkInterval = null;
let consecutiveGoodFrames = 0;

const video = document.getElementById('scan-video');
const canvas = document.getElementById('scan-canvas');
const viewport = document.querySelector('.camera-viewport');
const statusText = document.getElementById('scan-status-text');
const statusDot = document.getElementById('scan-status-dot');
const hintEl = document.getElementById('scan-hint');
const btnTrigger = document.getElementById('btn-manual-trigger');
const btnUpload = document.getElementById('btn-upload-scan-file');
const fileInput = document.getElementById('scan-file-input');

function updateStatus(text, color) {
  if (statusText) statusText.textContent = text;
  if (statusDot) statusDot.style.background = color;
}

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
    video.style.transform = (currentFacingMode === 'user') ? 'scaleX(-1)' : 'none';
    await video.play();

    if (btnTrigger) btnTrigger.disabled = false;
    if (viewport) viewport.dataset.state = 'active';
    updateStatus('Searching for face...', 'var(--warning)');
    if (hintEl) hintEl.textContent = 'Align your face inside the viewfinder';

    startQualityLoop();
  } catch (err) {
    toastError(COPY.CAMERA_DENIED || 'Camera access denied or unavailable.');
    updateStatus('Camera Blocked', 'var(--danger)');
    if (hintEl) hintEl.textContent = 'Camera blocked or unavailable. Use "Upload Photo" or check browser permissions.';
    if (btnTrigger) btnTrigger.disabled = true;
  }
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
        updateStatus('Searching for face...', 'var(--warning)');
        if (hintEl) hintEl.textContent = 'Align your face inside the viewfinder';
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
      if (hintEl) hintEl.textContent = 'Face detected! Identifying record...';

      // Auto-trigger scan immediately on clean detection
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

async function triggerFullScan(overrideB64 = null) {
  if (!overrideB64 && !isLoopRunning && !video?.videoWidth) return;
  stopCamera();

  updateStatus('Matching Gallery...', 'var(--primary)');
  if (viewport) viewport.dataset.state = 'scanning';
  if (hintEl) hintEl.textContent = 'Comparing face against encrypted emergency records...';
  if (btnTrigger) btnTrigger.disabled = true;

  let fullB64 = overrideB64;
  if (!fullB64) {
    // Capture high-resolution full frame unmirrored
    const vw = video.videoWidth || 640;
    const vh = video.videoHeight || 480;
    canvas.width = vw;
    canvas.height = vh;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, vw, vh);
    fullB64 = canvas.toDataURL('image/jpeg', 0.92);
  }

  try {
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || '';
    const res = await fetch('/api/v1/auth/signin/face-identify', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRF-Token': csrfToken
      },
      body: JSON.stringify({ image: fullB64 })
    });

    const data = await res.json();

    if (res.ok && data.ok) {
      updateStatus(`Identified: ${data.data.full_name}`, 'var(--success)');
      if (hintEl) hintEl.textContent = `Match confirmed! Redirecting to your emergency details...`;
      toastSuccess(`Welcome, ${data.data.full_name}`);
      setTimeout(() => {
        window.location.href = data.data.redirect || '/patient/quick-details';
      }, 400);
    } else {
      const errMsg = data.error?.message || 'No matching enrolled patient found. Please enrol or try again.';
      toastError(errMsg);
      updateStatus('Match Failed', 'var(--danger)');
      if (hintEl) hintEl.textContent = errMsg;
      if (btnTrigger) btnTrigger.disabled = false;
      if (viewport) viewport.dataset.state = 'idle';

      // Auto-resume camera after 2.5 seconds so user can try again without refresh
      setTimeout(() => {
        if (!isLoopRunning && !document.hidden) {
          startCamera();
        }
      }, 2500);
    }
  } catch (err) {
    toastError(err.message || 'Face identification error.');
    updateStatus('Scan Error', 'var(--danger)');
    if (hintEl) hintEl.textContent = 'Network or server error. Click "Scan & Identify" to retry.';
    if (btnTrigger) btnTrigger.disabled = false;
    if (viewport) viewport.dataset.state = 'idle';

    setTimeout(() => {
      if (!isLoopRunning && !document.hidden) {
        startCamera();
      }
    }, 2500);
  }
}

// Upload Photo Handler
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
    triggerFullScan(b64);
  };
  reader.readAsDataURL(file);
});

// Manual Scan Trigger
btnTrigger?.addEventListener('click', () => triggerFullScan());

// Auto-start camera when page is loaded
window.addEventListener('DOMContentLoaded', () => {
  startCamera();
});

// Immediate start if DOM already loaded
if (document.readyState === 'complete' || document.readyState === 'interactive') {
  startCamera();
}

// Cleanup on unload or tab hidden
window.addEventListener('beforeunload', stopCamera);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopCamera();
  else if (!stream) startCamera();
});
