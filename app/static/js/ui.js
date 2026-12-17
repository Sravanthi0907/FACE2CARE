/**
 * ui.js — Shared UI components, toasts, accessible modal dialogs, and exact microcopy (Section 13.9).
 */

// ── Exact Microcopy (Section 13.9) ─────────────────────────────────────────
export const COPY = {
  STRONG: 'Strong match. Confirm identity before opening.',
  POSSIBLE: 'Possible match. Check carefully before relying on it.',
  AMBIGUOUS: 'Two similar people found. Check identity with another method.',
  NO_MATCH: 'No enrolled person matched. You can retry, search manually, or register an unknown patient.',
  LOW_RELIABILITY: 'Image quality was low, so this result is less reliable.',
  IDENTITY_UNCONFIRMED: 'IDENTITY NOT CONFIRMED. Read-only. Do not rely on this for transfusion or drug decisions.',
  CAMERA_DENIED: "The camera is blocked. Click the camera icon in your browser's address bar, choose Allow, then reload.",
  OFFLINE: 'No connection. Scanning needs the server.',
  LOCKED: (n) => `Too many tries. Try again in ${n} minutes.`,
  DISCLAIMER: 'Decision-support tool. Always verify patient identity before treatment.',
};

// ── Toast Notifications ────────────────────────────────────────────────────
const toastContainer = () => document.getElementById('toast-container');

export function toast(message, type = 'info', duration = 4000) {
  const container = toastContainer();
  if (!container) return;

  const el = document.createElement('div');
  el.className = `toast toast--${type}`;
  el.setAttribute('role', 'status');

  const iconName = type === 'success' ? 'check-circle' :
                   type === 'danger' ? 'x-circle' :
                   type === 'warning' ? 'alert-triangle' : 'info';

  el.innerHTML = `
    <svg width="20" height="20" aria-hidden="true" style="flex-shrink:0;"><use href="/static/img/icons.svg#${iconName}"/></svg>
    <span>${escHtml(message)}</span>
  `;

  container.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity 200ms ease';
    setTimeout(() => el.remove(), 200);
  }, duration);
}

export const toastSuccess = (msg) => toast(msg, 'success');
export const toastError   = (msg) => toast(msg, 'danger');
export const toastWarning = (msg) => toast(msg, 'warning');
export const toastInfo    = (msg) => toast(msg, 'info');

// ── Modal Dialog (Accessible with Escape & Focus Management) ────────────────
const dialogOverlay = () => document.getElementById('dialog-overlay');

export function showDialog({ title, body, actions = [] }) {
  const overlay = dialogOverlay();
  if (!overlay) return;

  overlay.innerHTML = `
    <div class="dialog-box" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <h2 id="dialog-title" class="dialog__title" style="margin-bottom:var(--space-3); font-size:1.25rem;">${escHtml(title)}</h2>
      <div class="dialog__content" style="margin-bottom:var(--space-6); color:var(--ink-2); line-height:1.5;">${body}</div>
      <div class="dialog__actions" style="display:flex; justify-content:flex-end; gap:var(--space-2);">
        ${actions.map(a =>
          `<button class="btn ${a.className || 'btn--secondary'}" data-action="${escHtml(a.id || '')}">${escHtml(a.label)}</button>`
        ).join('')}
      </div>
    </div>`;

  overlay.hidden = false;
  overlay.style.display = 'flex';

  const firstBtn = overlay.querySelector('button');
  if (firstBtn) firstBtn.focus();

  const handleEscape = (e) => {
    if (e.key === 'Escape') {
      hideDialog();
      window.removeEventListener('keydown', handleEscape);
    }
  };
  window.addEventListener('keydown', handleEscape);

  overlay.querySelector('.dialog__actions')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const action = actions.find(a => a.id === btn.dataset.action);
    if (action && action.handler) {
      action.handler();
    } else {
      hideDialog();
    }
  });
}

export function hideDialog() {
  const overlay = dialogOverlay();
  if (overlay) {
    overlay.hidden = true;
    overlay.style.display = 'none';
    overlay.innerHTML = '';
  }
}

// ── Utility Helpers ────────────────────────────────────────────────────────
export function escHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function debounce(fn, ms = 250) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

export function formatDate(isoStr) {
  if (!isoStr) return '—';
  try {
    return new Date(isoStr).toLocaleDateString(undefined, {
      day: 'numeric', month: 'short', year: 'numeric'
    });
  } catch {
    return isoStr;
  }
}

export function formatTime(isoStr) {
  if (!isoStr) return '';
  try {
    return new Date(isoStr).toLocaleTimeString(undefined, {
      hour: '2-digit', minute: '2-digit'
    });
  } catch {
    return '';
  }
}

export function initTagInput(containerEl, initialTags = [], onChange = null) {
  let tags = [...initialTags];

  function render() {
    containerEl.innerHTML = '';
    tags.forEach((tag, idx) => {
      const chip = document.createElement('span');
      chip.className = 'tag-chip';
      chip.innerHTML = `
        <span>${escHtml(tag)}</span>
        <button type="button" class="tag-chip__remove" data-idx="${idx}" aria-label="Remove ${escHtml(tag)}">
          <svg width="14" height="14"><use href="/static/img/icons.svg#x-mark"/></svg>
        </button>
      `;
      containerEl.appendChild(chip);
    });

    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'tag-input-field';
    input.placeholder = tags.length === 0 ? 'Type and press Enter...' : 'Add another...';
    containerEl.appendChild(input);

    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ',') {
        e.preventDefault();
        const val = input.value.trim().replace(/^,+|,+$/g, '');
        if (val && !tags.includes(val)) {
          tags.push(val);
          render();
          if (onChange) onChange(tags);
        }
      } else if (e.key === 'Backspace' && !input.value && tags.length > 0) {
        tags.pop();
        render();
        if (onChange) onChange(tags);
      }
    });
  }

  containerEl.addEventListener('click', (e) => {
    const removeBtn = e.target.closest('.tag-chip__remove');
    if (removeBtn) {
      const idx = parseInt(removeBtn.dataset.idx, 10);
      tags.splice(idx, 1);
      render();
      if (onChange) onChange(tags);
    }
  });

  render();
  return {
    getTags: () => [...tags],
    setTags: (newTags) => { tags = [...newTags]; render(); }
  };
}
