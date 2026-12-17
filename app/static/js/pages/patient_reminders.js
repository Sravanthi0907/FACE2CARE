// patient_reminders.js
import { patient } from '../api.js';
import { toastOk, toastError, escHtml, formatDate } from '../ui.js';

async function load() {
  const data = await patient.record();
  const list = document.getElementById('reminders-list');
  if (!list) return;
  list.innerHTML = data.reminders.map(r =>
    \<li><span>\</span> <small>\</small>\n    <button class=\"btn btn--sm\" onclick=\"markDone(\)\">Done</button></li>\).join('');
}
window.markDone = async (id) => {
  await patient.markDone(id);
  toastOk('Marked done');
  load();
};
load().catch(console.error);
