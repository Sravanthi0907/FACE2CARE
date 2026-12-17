/**
 * theme.js — Dark / light mode toggle.
 *
 * Loaded before the page body renders to prevent flash.
 * Preference is stored in localStorage so it survives sessions.
 */

(function () {
  const KEY = 'f2c-theme';
  const root = document.documentElement;

  function applyTheme(theme) {
    root.setAttribute('data-theme', theme);
  }

  // Apply saved theme immediately (before paint)
  const saved = localStorage.getItem(KEY);
  if (saved) {
    applyTheme(saved);
  } else if (window.matchMedia('(prefers-color-scheme: dark)').matches) {
    applyTheme('dark');
  }

  // Wire up the toggle button after DOM is ready
  document.addEventListener('DOMContentLoaded', () => {
    const btn = document.getElementById('theme-toggle-btn');
    if (!btn) return;

    btn.addEventListener('click', () => {
      const current = root.getAttribute('data-theme') ?? 'light';
      const next = current === 'dark' ? 'light' : 'dark';
      applyTheme(next);
      localStorage.setItem(KEY, next);
      btn.setAttribute('aria-label', `Switch to ${current} theme`);
    });

    // Keep in sync if OS preference changes while page is open
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', e => {
      if (!localStorage.getItem(KEY)) {
        applyTheme(e.matches ? 'dark' : 'light');
      }
    });
  });
})();

