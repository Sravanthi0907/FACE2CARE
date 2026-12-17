// register.js — Comprehensive multi-step registration & 5-pose face enrolment
import { authApi, faceApi } from '../api.js';
import { toastError, toastSuccess, toastWarning, initTagInput } from '../ui.js';

const pathname = window.location.pathname;

// ============================================================================
// STEP 1: Account Info
// ============================================================================
if (pathname === '/register' || pathname.endsWith('register_step1.html')) {
  const form1 = document.getElementById('form-step1');
  const selectRole = document.getElementById('select-role');
  const doctorFields = document.getElementById('doctor-fields');
  const btn = document.getElementById('btn-next-step1');

  const updateRoleUI = () => {
    const isDoctor = selectRole?.value === 'doctor';
    if (doctorFields) doctorFields.hidden = !isDoctor;
    if (btn) {
      btn.textContent = isDoctor ? 'Proceed to Face Verification →' : 'Proceed to Step 2 (Medical Profile) →';
    }
    const stepMed = document.getElementById('step-indicator-med-profile');
    const stepDiv = document.getElementById('step-divider-med-profile');
    const stepNumFace = document.getElementById('step-num-face');
    if (stepMed) stepMed.style.display = isDoctor ? 'none' : 'flex';
    if (stepDiv) stepDiv.style.display = isDoctor ? 'none' : 'block';
    if (stepNumFace) stepNumFace.textContent = isDoctor ? '2' : '3';
  };

  // Check URL query parameters for ?role=doctor
  const urlParams = new URLSearchParams(window.location.search);
  if (urlParams.get('role') === 'doctor' && selectRole) {
    selectRole.value = 'doctor';
  }
  updateRoleUI();

  selectRole?.addEventListener('change', updateRoleUI);

  form1?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const role = selectRole.value;
    const fullName = document.getElementById('input-fullname').value.trim();
    const username = document.getElementById('input-username').value.trim().toLowerCase();
    const phone = document.getElementById('input-phone').value.trim();
    const dob = document.getElementById('input-dob').value;
    const gender = document.getElementById('select-gender').value;
    const aadhaar = document.getElementById('input-aadhaar').value.trim();
    const pin = document.getElementById('input-pin').value.trim();
    const pinConfirm = document.getElementById('input-pin-confirm').value.trim();

    if (pin.length !== 6 || !/^\d{6}$/.test(pin)) {
      toastWarning('PIN must be exactly 6 digits.');
      return;
    }
    if (pin !== pinConfirm) {
      toastError('PIN and confirmation PIN do not match.');
      return;
    }

    const accountData = {
      role,
      full_name: fullName,
      username,
      phone,
      dob,
      gender,
      pin,
      pin_confirm: pinConfirm,
      aadhaar,
    };

    if (role === 'doctor') {
      accountData.licence_no = document.getElementById('input-licence').value.trim();
      accountData.hospital = document.getElementById('input-hospital').value.trim();
      accountData.department = document.getElementById('input-dept').value.trim();
    }

    btn.disabled = true;
    btn.textContent = 'Validating credentials...';

    try {
      await authApi.registerStep1(accountData);
      sessionStorage.setItem('f2c_reg_account', JSON.stringify(accountData));
      if (role === 'doctor') {
        sessionStorage.setItem('f2c_reg_profile', JSON.stringify({}));
        window.location.href = '/register/step3';
      } else {
        window.location.href = '/register/step2';
      }
    } catch (err) {
      toastError(err.message || 'Validation failed. Check inputs.');
    } finally {
      btn.disabled = false;
      btn.textContent = (role === 'doctor') ? 'Proceed to Face Verification →' : 'Proceed to Step 2 (Medical Profile) →';
    }
  });
}

// ============================================================================
// STEP 2: Emergency Medical Profile (Patients only)
// ============================================================================
if (pathname.includes('/register/step2')) {
  // If doctor lands on Step 2, bypass immediately to face verification
  const rawAccount = sessionStorage.getItem('f2c_reg_account');
  const account = rawAccount ? JSON.parse(rawAccount) : null;
  if (account && account.role === 'doctor') {
    sessionStorage.setItem('f2c_reg_profile', JSON.stringify({}));
    window.location.href = '/register/step3';
  }

  const form2 = document.getElementById('form-step2');
  const allergiesEl = document.getElementById('tag-allergies');
  const conditionsEl = document.getElementById('tag-conditions');
  const medicationsEl = document.getElementById('tag-medications');

  const allergiesInput = allergiesEl ? initTagInput(allergiesEl, ['None Known']) : null;
  const conditionsInput = conditionsEl ? initTagInput(conditionsEl, []) : null;
  const medicationsInput = medicationsEl ? initTagInput(medicationsEl, []) : null;

  form2?.addEventListener('submit', (e) => {
    e.preventDefault();
    const bloodGroup = document.getElementById('select-blood-group').value;
    const ecName = document.getElementById('input-ec-name').value.trim();
    const ecRelation = document.getElementById('input-ec-relation').value.trim();
    const ecPhone = document.getElementById('input-ec-phone').value.trim();
    const allowQr = document.getElementById('check-qr-enabled')?.checked ?? true;

    if (!ecName || !ecPhone) {
      toastWarning('Primary emergency contact name and phone are required.');
      return;
    }

    const profileData = {
      blood_group: bloodGroup,
      allergies: allergiesInput ? allergiesInput.getTags() : [],
      conditions: conditionsInput ? conditionsInput.getTags() : [],
      medications: medicationsInput ? medicationsInput.getTags() : [],
      emergency_contacts: [
        { name: ecName, relation: ecRelation, phone: ecPhone }
      ],
      allow_qr_card: allowQr,
    };

    sessionStorage.setItem('f2c_reg_profile', JSON.stringify(profileData));
    window.location.href = '/register/step3';
  });
}

// ============================================================================
// STEP 3: 5-Pose Face Enrolment
// ============================================================================
if (pathname.includes('/register/step3')) {
  // Update step progress indicator if doctor
  const rawAccount = sessionStorage.getItem('f2c_reg_account');
  const account = rawAccount ? JSON.parse(rawAccount) : null;
  if (account && account.role === 'doctor') {
    const medDiv = document.getElementById('step3-div-med');
    const medItem = document.getElementById('step3-item-med');
    const numFace = document.getElementById('step3-num-face');
    if (medDiv) medDiv.style.display = 'none';
    if (medItem) medItem.style.display = 'none';
    if (numFace) numFace.textContent = '2';
  }
  const POSES = ['front', 'slight_left', 'slight_right', 'slight_up', 'slight_down'];
  const POSE_LABELS = {
    front: 'Look straight at the camera',
    slight_left: 'Turn head slightly to your LEFT',
    slight_right: 'Turn head slightly to your RIGHT',
    slight_up: 'Tilt head slightly UPWARD',
    slight_down: 'Tilt head slightly DOWNWARD',
  };

  let currentPoseIndex = 0;
  const capturedFrames = {};
  let mediaStream = null;

  const video = document.getElementById('enrol-video');
  const canvas = document.getElementById('enrol-canvas');
  const hintBar = document.getElementById('enrol-hint-bar');
  const btnStartCam = document.getElementById('btn-start-enrol-cam');
  const btnCapturePose = document.getElementById('btn-capture-pose');
  const btnRetake = document.getElementById('btn-retake-enrol');
  const btnComplete = document.getElementById('btn-complete-enrol');
  const checkConsent = document.getElementById('check-consent');

  btnStartCam?.addEventListener('click', async () => {
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } }
      });
      video.srcObject = mediaStream;
      await video.play();
      btnStartCam.hidden = true;
      btnCapturePose.disabled = false;
      updatePoseUi();
    } catch (err) {
      toastError('Camera access denied or unavailable. Camera is required for face enrolment.');
    }
  });

  function updatePoseUi() {
    const currentPose = POSES[currentPoseIndex];
    if (hintBar) hintBar.textContent = `Pose ${currentPoseIndex + 1} of 5: ${POSE_LABELS[currentPose]}`;

    document.querySelectorAll('.pose-step-box').forEach((box) => {
      const p = box.dataset.pose;
      const statusSpan = box.querySelector('.pose-status');
      if (capturedFrames[p]) {
        box.style.borderColor = 'var(--success)';
        box.style.background = 'var(--success-soft)';
        if (statusSpan) {
          statusSpan.textContent = '✓ Done';
          statusSpan.style.color = 'var(--success)';
        }
      } else if (p === currentPose) {
        box.style.borderColor = 'var(--primary)';
        box.style.background = 'var(--primary-soft)';
        if (statusSpan) {
          statusSpan.textContent = 'Current';
          statusSpan.style.color = 'var(--primary)';
        }
      } else {
        box.style.borderColor = 'var(--line)';
        box.style.background = 'transparent';
        if (statusSpan) {
          statusSpan.textContent = 'Pending';
          statusSpan.style.color = 'var(--ink-3)';
        }
      }
    });
  }

  btnCapturePose?.addEventListener('click', async () => {
    if (!video || !video.videoWidth) return;
    const currentPose = POSES[currentPoseIndex];

    const vw = video.videoWidth || 640;
    const vh = video.videoHeight || 480;
    const targetW = Math.min(vw, 640);
    const targetH = Math.round(targetW * (vh / vw));

    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, targetW, targetH);
    const dataUrl = canvas.toDataURL('image/jpeg', 0.92);

    btnCapturePose.disabled = true;
    if (hintBar) hintBar.textContent = 'Verifying pose...';

    try {
      const q = await faceApi.quality(dataUrl, 'enrol', currentPose);
      if (!q.face_found) {
        toastError('No face detected. Please center your face inside the frame.');
        if (hintBar) hintBar.textContent = 'No face detected. Align face inside frame and hold steady.';
        btnCapturePose.disabled = false;
        return;
      }
      const isOk = q.ready || (q.quality && q.quality.ok);
      if (!isOk) {
        const reason = (q.quality && q.quality.reasons && q.quality.reasons[0]) || q.hint || 'Quality check failed.';
        toastWarning(reason);
        if (hintBar) hintBar.textContent = reason;
        btnCapturePose.disabled = false;
        return;
      }

      // Success for this pose
      capturedFrames[currentPose] = dataUrl;
      toastSuccess(`Pose ${currentPoseIndex + 1}/5 captured!`);

      currentPoseIndex++;
      if (currentPoseIndex < POSES.length) {
        updatePoseUi();
        btnCapturePose.disabled = false;
      } else {
        // All 5 poses captured!
        if (hintBar) hintBar.textContent = 'All 5 poses captured successfully! Review consent and finalize.';
        btnCapturePose.hidden = true;
        btnRetake.hidden = false;
        btnComplete.disabled = !checkConsent.checked;
        updatePoseUi();
      }
    } catch (err) {
      toastError(err.message || 'Frame quality check error.');
      btnCapturePose.disabled = false;
    }
  });

  btnRetake?.addEventListener('click', () => {
    currentPoseIndex = 0;
    Object.keys(capturedFrames).forEach(k => delete capturedFrames[k]);
    btnCapturePose.hidden = false;
    btnCapturePose.disabled = false;
    btnRetake.hidden = true;
    btnComplete.disabled = true;
    updatePoseUi();
  });

  checkConsent?.addEventListener('change', () => {
    if (currentPoseIndex >= POSES.length) {
      btnComplete.disabled = !checkConsent.checked;
    }
  });

  btnComplete?.addEventListener('click', async () => {
    if (!checkConsent.checked) {
      toastWarning('You must check the biometric consent declaration.');
      return;
    }

    const rawAccount = sessionStorage.getItem('f2c_reg_account');
    const rawProfile = sessionStorage.getItem('f2c_reg_profile');
    if (!rawAccount || !rawProfile) {
      toastError('Registration session expired. Please restart registration.');
      window.location.href = '/register';
      return;
    }

    const account = JSON.parse(rawAccount);
    const profile = JSON.parse(rawProfile);

    btnComplete.disabled = true;
    btnComplete.textContent = 'Finalizing Biometrics & Enrolling...';

    const payload = {
      account,
      profile,
      face: {
        frames: capturedFrames,
        consent: true,
        allow_qr_card: profile.allow_qr_card ?? true,
      }
    };

    try {
      const res = await authApi.registerComplete(payload);
      toastSuccess('Registration and biometric enrolment complete!');

      // Stop camera
      if (mediaStream) {
        mediaStream.getTracks().forEach(t => t.stop());
      }

      // Clear registration storage
      sessionStorage.removeItem('f2c_reg_account');
      sessionStorage.removeItem('f2c_reg_profile');

      setTimeout(() => {
        if (res.pending) {
          window.location.href = '/waiting-approval';
        } else {
          window.location.href = '/signin';
        }
      }, 1200);
    } catch (err) {
      toastError(err.message || 'Registration completion failed.');
      btnComplete.disabled = false;
      btnComplete.textContent = 'Finalize Registration & Enrol';
    }
  });
}
