/**
 * camera.js — Single-purpose Camera Controller (Section 11.5).
 *
 * Strict Rules:
 * - ONLY place in the codebase that touches navigator.mediaDevices.getUserMedia.
 * - Always requests the front camera ({video: {facingMode: 'user', width: {ideal: 640}, height: {ideal: 480}}}).
 * - Visual preview mirrored via CSS ONLY (scaleX(-1)).
 * - Frames captured on canvas and sent to server are strictly UN-MIRRORED.
 * - Automatically stops all media tracks when page is left or tab is hidden.
 * - Detects missing getUserMedia (plain HTTP) with informative guidance.
 * - Exposes events: 'ready', 'hint', 'captured', 'error'.
 * - Preview quality loop: sends 320px frames max 2/sec to /api/v1/face/quality,
 *   auto-captures full 640px frame after 3 consecutive steady good checks.
 */

import { faceApi } from './api.js';
import { COPY } from './ui.js';

export class CameraController {
  constructor(videoEl, options = {}) {
    this.video = videoEl;
    this.options = {
      mode: options.mode || 'scan',             // 'scan', 'login', 'enrol'
      requestedPose: options.requestedPose || 'front',
      autoCapture: options.autoCapture !== false,
      maxQualityFps: 2,                         // max 2 requests per second
      ...options
    };

    this.stream = null;
    this.offscreenCanvas = document.createElement('canvas');
    this.offscreenCtx = this.offscreenCanvas.getContext('2d');
    this.previewCanvas = document.createElement('canvas');
    this.previewCtx = this.previewCanvas.getContext('2d');

    this.listeners = {};
    this.qualityInterval = null;
    this.inFlight = false;
    this.goodFrameCount = 0;
    this.hasCaptured = false;

    // Visibility and teardown listeners
    this._handleVisibility = this._handleVisibility.bind(this);
    this._handlePageHide = this._handlePageHide.bind(this);
    document.addEventListener('visibilitychange', this._handleVisibility);
    window.addEventListener('pagehide', this._handlePageHide);
    window.addEventListener('beforeunload', this._handlePageHide);
  }

  on(event, callback) {
    if (!this.listeners[event]) this.listeners[event] = [];
    this.listeners[event].push(callback);
    return this;
  }

  emit(event, data) {
    const handlers = this.listeners[event] || [];
    handlers.forEach(h => {
      try { h(data); } catch (e) { console.error('Camera listener error:', e); }
    });
  }

  async start() {
    // 1. Check for secure context and getUserMedia availability
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      const isHttp = window.location.protocol === 'http:' &&
                     !['localhost', '127.0.0.1'].includes(window.location.hostname);
      const msg = isHttp
        ? "Camera needs a secure connection. Use localhost or https."
        : COPY.CAMERA_DENIED;
      this.emit('error', { code: 'NO_GETUSERMEDIA', message: msg });
      return false;
    }

    try {
      const constraints = {
        video: {
          facingMode: 'user',
          width: { ideal: 640 },
          height: { ideal: 480 }
        },
        audio: false
      };

      this.stream = await navigator.mediaDevices.getUserMedia(constraints);
      this.video.srcObject = this.stream;
      this.video.setAttribute('playsinline', '');
      this.video.muted = true;
      await this.video.play();

      this.emit('ready', { stream: this.stream });

      // Start preview loop if auto quality check is desired
      if (this.options.autoCapture) {
        this.startQualityLoop();
      }
      return true;
    } catch (err) {
      let message = COPY.CAMERA_DENIED;
      if (err.name === 'NotReadableError' || err.name === 'TrackStartError') {
        message = 'Camera is busy or in use by another application.';
      } else if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
        message = 'No camera device found on this system.';
      }
      this.emit('error', { code: err.name || 'CAMERA_ERROR', message });
      return false;
    }
  }

  stop() {
    this.stopQualityLoop();
    if (this.stream) {
      this.stream.getTracks().forEach(track => {
        track.stop();
      });
      this.stream = null;
    }
    if (this.video) {
      this.video.srcObject = null;
    }
  }

  _handleVisibility() {
    if (document.hidden) {
      this.stop();
    } else {
      // Re-initialize if active container exists
      if (this.video && this.video.isConnected) {
        this.start();
      }
    }
  }

  _handlePageHide() {
    this.stop();
  }

  destroy() {
    this.stop();
    document.removeEventListener('visibilitychange', this._handleVisibility);
    window.removeEventListener('pagehide', this._handlePageHide);
    window.removeEventListener('beforeunload', this._handlePageHide);
    this.listeners = {};
  }

  /**
   * Captures an UN-MIRRORED frame from <video> to an off-screen canvas.
   * Visual preview is CSS mirrored (scaleX(-1)), but frame sent is normal.
   * @param {number} maxWidth Max resolution width (e.g. 640 or 320)
   * @param {number} quality JPEG compression quality (0.0 to 1.0)
   */
  captureUnmirrored(maxWidth = 640, quality = 0.85) {
    if (!this.stream || !this.video.videoWidth) return null;

    const vw = this.video.videoWidth;
    const vh = this.video.videoHeight;
    const scale = Math.min(1.0, maxWidth / vw);
    const w = Math.round(vw * scale);
    const h = Math.round(vh * scale);

    this.offscreenCanvas.width = w;
    this.offscreenCanvas.height = h;

    // Draw UN-MIRRORED
    this.offscreenCtx.drawImage(this.video, 0, 0, w, h);
    return this.offscreenCanvas.toDataURL('image/jpeg', quality);
  }

  startQualityLoop() {
    this.stopQualityLoop();
    const intervalMs = Math.round(1000 / this.options.maxQualityFps); // 500ms (max 2/sec)

    this.qualityInterval = setInterval(async () => {
      if (this.inFlight || this.hasCaptured || !this.stream) return;

      const frameB64 = this.captureUnmirrored(320, 0.70);
      if (!frameB64) return;

      this.inFlight = true;
      try {
        const resp = await faceApi.quality(
          frameB64,
          this.options.mode,
          this.options.requestedPose
        );

        this.emit('hint', resp);

        // Update container brackets (teal / green / amber)
        const viewport = this.video.closest('.camera-viewport');
        if (viewport) {
          viewport.classList.remove('ready', 'hint-active');
          if (resp.ready) {
            viewport.classList.add('ready');
          } else if (resp.hint && resp.hint !== 'Ready') {
            viewport.classList.add('hint-active');
          }
        }

        if (resp.ready) {
          this.goodFrameCount++;
          if (this.goodFrameCount >= 3 && !this.hasCaptured) {
            // Steady face for 3 consecutive checks -> AUTO-CAPTURE full 640px frame
            this.hasCaptured = true;
            this.stopQualityLoop();
            const fullFrame = this.captureUnmirrored(640, 0.92);
            this.emit('captured', { image: fullFrame, auto: true });
          }
        } else {
          this.goodFrameCount = 0;
        }
      } catch (err) {
        // Silently skip transient preview failures to avoid spamming
      } finally {
        this.inFlight = false;
      }
    }, intervalMs);
  }

  stopQualityLoop() {
    if (this.qualityInterval) {
      clearInterval(this.qualityInterval);
      this.qualityInterval = null;
    }
    this.inFlight = false;
  }

  triggerManualCapture() {
    this.stopQualityLoop();
    this.hasCaptured = true;
    const fullFrame = this.captureUnmirrored(640, 0.92);
    this.emit('captured', { image: fullFrame, auto: false });
    return fullFrame;
  }

  resetCapture() {
    this.hasCaptured = false;
    this.goodFrameCount = 0;
    if (this.options.autoCapture) {
      this.startQualityLoop();
    }
  }

  setPose(pose) {
    this.options.requestedPose = pose;
    this.resetCapture();
  }
}
