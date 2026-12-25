// Helpers shared by every tab
const $ = id => document.getElementById(id);

// Today in India, whatever the visitor's own time zone (YYYY-MM-DD)
const todayIST = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
const formatTime = iso => iso
  ? new Date(iso).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: true })
  : '—';

const dayOf = (day, options) => new Date(day).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', ...options });

const escapeHTML = s => s.replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);

function errBox(title, msg) {
  return `<div class="error-box"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/></svg><div><div class="error-title">${title}</div><div class="error-msg">${msg}</div></div></div>`;
}

// Every string is escaped while parsing, so replies are safe to place in HTML
const parseSafe = text => JSON.parse(text, (key, value) => typeof value === 'string' ? escapeHTML(value) : value);

async function getJSON(url) {
  const data = parseSafe(await (await fetch(url)).text());
  if (data.error) throw new Error(data.error);
  return data;
}

// Runs a search: shows a spinner on the button, then the HTML that `task` returns, or an error
async function run(button, result, label, task) {
  const original = button.innerHTML;
  button.disabled = true;
  button.innerHTML = `<div class="spinner"></div> ${label}`;
  result.innerHTML = '';
  try {
    result.innerHTML = await task();
  } catch (err) {
    result.innerHTML = errBox('Something went wrong', err.message);
  } finally {
    button.disabled = false;
    button.innerHTML = original;
  }
}

function switchTab(tab) {
  const tabs = ['pnr', 'trains', 'plan', 'live', 'station', 'notices', 'delay', 'detective'];
  document.querySelectorAll('.tab-btn').forEach((b, i) => b.classList.toggle('active', tabs[i] === tab));
  tabs.forEach(t => $('tab-' + t).classList.toggle('active', t === tab));
  if (tab === 'notices') showNotices();
}
