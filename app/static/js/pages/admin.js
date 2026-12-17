// admin.js — Master administration module for approvals, immutable audit, settings, and backups
import { adminApi, clinicalApi } from '../api.js';
import { toastError, toastSuccess, escHtml, formatDate, formatTime, debounce } from '../ui.js';

// ============================================================================
// 1. OVERVIEW DASHBOARD
// ============================================================================
if (document.getElementById('overview-panel')) {
  adminApi.getStats().then(data => {
    const s = data.stats || data;
    const patEl = document.getElementById('stat-patients');
    if (patEl) patEl.textContent = s.total_patients ?? s.patients ?? 0;

    const docEl = document.getElementById('stat-doctors');
    if (docEl) docEl.textContent = s.approved_doctors ?? s.doctors ?? 0;

    const pendEl = document.getElementById('stat-pending');
    if (pendEl) pendEl.textContent = s.pending_doctors ?? 0;

    const auditEl = document.getElementById('stat-audit');
    if (auditEl) auditEl.textContent = s.total_audit_events ?? s.audit_count ?? 0;
  }).catch(err => {
    toastError(err.message || 'Could not load statistics.');
  });
}

// ============================================================================
// 2. DOCTOR APPROVALS QUEUE
// ============================================================================
const approvalsTbody = document.getElementById('approvals-tbody');
if (approvalsTbody) {
  loadApprovals();
}

async function loadApprovals() {
  try {
    const res = await adminApi.getPendingDoctors();
    const list = res.pending_doctors || res.doctors || res.pending || (Array.isArray(res) ? res : []);

    if (list.length === 0) {
      approvalsTbody.innerHTML = `
        <tr>
          <td colspan="4" style="padding: var(--space-8) var(--space-4); text-align: center; color: var(--ink-2);">
            <svg width="40" height="40" style="color: var(--success); margin-bottom: var(--space-2);"><use href="/static/img/icons.svg#check-circle"/></svg>
            <h3 style="font-size: 1.125rem; font-weight: 600; color: var(--ink); margin-bottom: 2px;">No Pending Doctor Registrations</h3>
            <p style="font-size: 0.875rem; margin: 0; color: var(--ink-3);">All clinician applications have been reviewed.</p>
          </td>
        </tr>
      `;
      return;
    }

    approvalsTbody.innerHTML = list.map(d => `
      <tr style="border-bottom: 1px solid var(--line);">
        <td style="padding: var(--space-3) var(--space-4);">
          <strong style="color: var(--ink); display: block;">Dr. ${escHtml(d.full_name || d.username)}</strong>
          <span style="font-size: 0.75rem; color: var(--ink-3);">Username: <code>${escHtml(d.username)}</code></span>
        </td>
        <td style="padding: var(--space-3) var(--space-4); font-family: var(--font-mono); font-size: 0.875rem;">
          ${escHtml(d.licence_no || 'Pending Check')}
        </td>
        <td style="padding: var(--space-3) var(--space-4); font-size: 0.8125rem; color: var(--ink-2);">
          ${escHtml(d.hospital || 'Hospital')}<br>
          <span style="color: var(--ink-3); font-size: 0.75rem;">${escHtml(d.department || 'Trauma')}</span>
        </td>
        <td style="padding: var(--space-3) var(--space-4); text-align: right;">
          <div style="display: inline-flex; gap: var(--space-2);">
            <button type="button" class="btn btn--primary btn--sm approve-btn" data-id="${d.id || d.user_id}">
              Approve
            </button>
            <button type="button" class="btn btn--secondary btn--sm reject-btn" data-id="${d.id || d.user_id}">
              Reject
            </button>
          </div>
        </td>
      </tr>
    `).join('');
  } catch (err) {
    approvalsTbody.innerHTML = `
      <tr>
        <td colspan="4" style="padding: var(--space-6); text-align: center; color: var(--danger);">
          Error loading approvals: ${escHtml(err.message)}
        </td>
      </tr>
    `;
  }
}

document.addEventListener('click', async (e) => {
  const appBtn = e.target.closest('.approve-btn');
  if (appBtn) {
    const uid = appBtn.dataset.id;
    appBtn.disabled = true;
    try {
      await adminApi.approveDoctor(uid);
      toastSuccess('Doctor approved for clinical ER scanning.');
      loadApprovals();
    } catch (err) {
      toastError(err.message || 'Approval failed.');
      appBtn.disabled = false;
    }
    return;
  }

  const rejBtn = e.target.closest('.reject-btn');
  if (rejBtn) {
    const uid = rejBtn.dataset.id;
    const reason = prompt('Please enter clinical reason for rejection (required):', 'Licence verification failed');
    if (reason) {
      rejBtn.disabled = true;
      try {
        await adminApi.rejectDoctor(uid, reason);
        toastSuccess('Doctor registration rejected.');
        loadApprovals();
      } catch (err) {
        toastError(err.message || 'Rejection failed.');
        rejBtn.disabled = false;
      }
    }
  }
});

// ============================================================================
// 3. AUDIT LOG VIEWER
// ============================================================================
const auditTbody = document.getElementById('audit-tbody');
if (auditTbody) {
  loadAuditLogs();

  document.getElementById('input-audit-search')?.addEventListener('input', debounce(() => {
    loadAuditLogs();
  }, 250));

  document.getElementById('select-audit-action')?.addEventListener('change', () => {
    loadAuditLogs();
  });

  document.getElementById('btn-export-audit')?.addEventListener('click', () => {
    window.location.href = '/api/v1/admin/audit/export';
  });
}

async function loadAuditLogs() {
  if (!auditTbody) return;
  const q = document.getElementById('input-audit-search')?.value.trim() || '';
  const action = document.getElementById('select-audit-action')?.value || '';

  try {
    const res = await adminApi.getAudit({ q, action, limit: 100 });
    const logs = res.logs || res.audit || [];

    if (logs.length === 0) {
      auditTbody.innerHTML = `
        <tr>
          <td colspan="6" style="padding: var(--space-6); text-align: center; color: var(--ink-3);">
            No audit events matched your search criteria.
          </td>
        </tr>
      `;
      return;
    }

    auditTbody.innerHTML = logs.map(l => `
      <tr style="border-bottom: 1px solid var(--line); font-size: 0.8125rem;">
        <td style="padding: var(--space-2) var(--space-4); white-space: nowrap;">
          <strong>${formatDate(l.timestamp || l.created_at)}</strong><br>
          <span style="font-family: var(--font-mono); font-size: 0.75rem; color: var(--ink-3);">${formatTime(l.timestamp || l.created_at)}</span>
        </td>
        <td style="padding: var(--space-2) var(--space-4);">
          <span class="badge ${l.action?.includes('FAIL') || l.action?.includes('LOCKED') ? 'badge--danger' : 'badge--neutral'}" style="font-size: 0.75rem; font-family: var(--font-mono);">
            ${escHtml(l.action)}
          </span>
        </td>
        <td style="padding: var(--space-2) var(--space-4);">
          <strong>UID #${l.actor_id ?? '—'}</strong><br>
          <span style="color: var(--ink-3); font-size: 0.75rem; text-transform: capitalize;">${escHtml(l.actor_role || 'system')}</span>
        </td>
        <td style="padding: var(--space-2) var(--space-4); font-family: var(--font-mono);">
          ${l.patient_id ? `#${l.patient_id}` : '—'}
        </td>
        <td style="padding: var(--space-2) var(--space-4); max-width: 320px;">
          ${escHtml(l.reason || '—')}
        </td>
        <td style="padding: var(--space-2) var(--space-4); font-family: var(--font-mono); color: var(--ink-3); font-size: 0.75rem;">
          ${escHtml(l.ip_address || l.ip || '—')}
        </td>
      </tr>
    `).join('');
  } catch (err) {
    auditTbody.innerHTML = `
      <tr>
        <td colspan="6" style="padding: var(--space-6); text-align: center; color: var(--danger);">
          Failed to load audit events: ${escHtml(err.message)}
        </td>
      </tr>
    `;
  }
}

// ============================================================================
// 4. SYSTEM SETTINGS
// ============================================================================
const formSettings = document.getElementById('form-admin-settings');
if (formSettings) {
  adminApi.getSettings().then(res => {
    const s = res.settings || res;
    if (s.strong_threshold) document.getElementById('set-strong').value = s.strong_threshold;
    if (s.possible_threshold) document.getElementById('set-possible').value = s.possible_threshold;
    if (s.max_scans_per_hour) document.getElementById('set-scan-rate').value = s.max_scans_per_hour;
    if (s.session_timeout_minutes) document.getElementById('set-session-timeout').value = s.session_timeout_minutes;
    if (s.liveness_active_enabled !== undefined) {
      document.getElementById('check-active-liveness').checked = Boolean(s.liveness_active_enabled);
    }
    if (s.liveness_passive_enabled !== undefined) {
      document.getElementById('check-passive-liveness').checked = Boolean(s.liveness_passive_enabled);
    }
  }).catch(() => {});

  formSettings.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = document.getElementById('btn-save-settings');
    btn.disabled = true;
    btn.textContent = 'Saving...';

    const payload = {
      strong_threshold: parseFloat(document.getElementById('set-strong').value),
      possible_threshold: parseFloat(document.getElementById('set-possible').value),
      max_scans_per_hour: parseInt(document.getElementById('set-scan-rate').value, 10),
      session_timeout_minutes: parseInt(document.getElementById('set-session-timeout').value, 10),
      liveness_active_enabled: document.getElementById('check-active-liveness').checked,
      liveness_passive_enabled: document.getElementById('check-passive-liveness').checked,
    };

    try {
      await adminApi.updateSettings(payload);
      toastSuccess('System configuration saved and reloaded.');
    } catch (err) {
      toastError(err.message || 'Failed to update settings.');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Save System Configuration';
    }
  });
}

// ============================================================================
// 5. DATABASE BACKUP (EXCEL .XLSX FORMAT)
// ============================================================================
document.getElementById('btn-create-backup')?.addEventListener('click', async () => {
  const btn = document.getElementById('btn-create-backup');
  const msgEl = document.getElementById('backup-result-msg');
  btn.disabled = true;
  btn.textContent = 'Generating Excel (.xlsx) backup snapshot...';
  if (msgEl) msgEl.textContent = '';

  try {
    const res = await fetch('/api/v1/admin/backup', {
      method: 'GET'
    });
    if (!res.ok) {
      let errMsg = 'Backup failed.';
      try {
        const errJson = await res.json();
        errMsg = errJson.error?.message || errMsg;
      } catch {}
      toastError(errMsg);
      return;
    }

    const blob = await res.blob();
    const disposition = res.headers.get('content-disposition') || '';
    let filename = 'face2care_backup.xlsx';
    if (disposition && disposition.includes('filename=')) {
      filename = disposition.split('filename=')[1].replace(/["';]/g, '').trim();
    }

    const blobUrl = window.URL.createObjectURL(blob);
    const downloadLink = document.createElement('a');
    downloadLink.href = blobUrl;
    downloadLink.download = filename;
    document.body.appendChild(downloadLink);
    downloadLink.click();
    downloadLink.remove();
    window.URL.revokeObjectURL(blobUrl);

    toastSuccess('Excel database backup created and downloaded successfully.');
    if (msgEl) msgEl.textContent = `✓ Downloaded ${filename} (${blob.size.toLocaleString()} bytes)`;
  } catch (err) {
    toastError(err.message || 'Backup generation error.');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Export Excel Backup (.xlsx)';
  }
});

// ============================================================================
// 6. RECORD MERGE
// ============================================================================
document.getElementById('form-merge-records')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const sourceId = parseInt(document.getElementById('merge-source-id').value, 10);
  const targetId = parseInt(document.getElementById('merge-target-id').value, 10);
  const reason = document.getElementById('merge-reason').value.trim();

  if (!sourceId || !targetId || !reason) {
    toastError('Source ID, Target ID, and Clinical Justification are required.');
    return;
  }

  const btn = document.getElementById('btn-submit-merge');
  btn.disabled = true;
  btn.textContent = 'Merging records...';

  try {
    await clinicalApi.mergeUnknown({
      unknown_patient_id: sourceId,
      target_patient_id: targetId,
      reason: reason
    });
    toastSuccess(`Merged Unknown #${sourceId} into Target #${targetId}`);
    setTimeout(() => {
      window.location.href = `/doctor/patient/${targetId}`;
    }, 1200);
  } catch (err) {
    toastError(err.message || 'Merge failed.');
    btn.disabled = false;
    btn.textContent = 'Execute Record Merge';
  }
});
