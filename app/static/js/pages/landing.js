// landing.js — landing page interactions
import { authApi } from '../api.js';

// If user is already authenticated, update hero action buttons to point directly to their dashboard
authApi.session().then(data => {
  if (data && data.user) {
    const role = data.user.active_role || (data.user.roles && data.user.roles[0]);
    const actions = document.getElementById('hero-actions');
    if (actions && role) {
      const dest = role === 'admin' ? '/admin/' : role === 'doctor' ? '/doctor/' : '/patient/';
      const roleName = role.charAt(0).toUpperCase() + role.slice(1);
      actions.innerHTML = `
        <a href="${dest}" class="btn btn--primary btn--lg" style="min-width: 200px;">
          <svg width="20" height="20" aria-hidden="true"><use href="/static/img/icons.svg#check-circle"/></svg>
          Go to ${roleName} Dashboard
        </a>
        <a href="/role-chooser" class="btn btn--secondary btn--lg">
          Switch View / Role
        </a>
      `;
    }
  }
}).catch(() => {
  // Guest visitor — keep default landing CTAs
});
