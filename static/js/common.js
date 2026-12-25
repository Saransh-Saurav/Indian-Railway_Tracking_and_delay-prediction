// Helpers shared by every tab
const $ = id => document.getElementById(id);

// Today in India, whatever the visitor's own time zone (YYYY-MM-DD)
const todayIST = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
const formatTime = iso => iso
  ? new Date(iso).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: true })
  : '—';

const dayOf = (day, options) => new Date(day).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', ...options });

const escapeHTML = s => s.replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);

const errBox = (title, msg) => `<div class="error-box" role="alert"><i class="signal red"></i><p><b>${title}</b>${msg}</p></div>`;

const TRAIN = '<svg class="train" viewBox="0 0 92 32" aria-hidden="true"><use href="#train" /></svg>';

// A train running round a circle of track. Each circle is 100 units long, so the dashes are easy to read
const loader = text => `
  <div class="loader" role="status">
    <svg viewBox="0 0 100 100" aria-hidden="true">
      <circle class="sleepers" cx="50" cy="50" r="40" pathLength="100" />
      <circle class="rail" cx="50" cy="50" r="36" /><circle class="rail" cx="50" cy="50" r="44" />
      <g><circle class="coaches" cx="50" cy="50" r="40" pathLength="100" transform="rotate(-103.7 50 50)" />
        <circle class="windows" cx="50" cy="50" r="40" pathLength="100" transform="rotate(-103.7 50 50)" />
        <path class="nose" d="M85 49.5h10c0 6-2.5 10-6 10s-4-4-4-10z" /></g>
    </svg>${text}</div>`;

// Every string is escaped while parsing, so replies are safe to place in HTML
const parseSafe = text => JSON.parse(text, (key, value) => typeof value === 'string' ? escapeHTML(value) : value);

async function getJSON(url) {
  const data = await fetch(url).then(reply => reply.text()).then(parseSafe).catch(() => ({ error: 'The website did not answer. Please check your connection and try again.' }));
  if (data.error) throw new Error(data.error);
  return data;
}

// Runs a search: shows the running train, then the HTML that `task` returns, or an error
async function run(button, result, label, task) {
  button.disabled = true;
  result.innerHTML = loader(label);
  try {
    result.innerHTML = await task();
  } catch (err) {
    result.innerHTML = errBox('Something went wrong', err.message);
  } finally {
    button.disabled = false;
  }
}

// The tools of each part of the menu. The address names the open one, like /#live, so the Back button works
const STAGES = { plan: ['plan', 'delay'], live: ['live', 'pnr', 'station'], journeys: ['journeys', 'detective', 'notices'] };
const TOOLS = {
  trains: 'Trains', plan: 'AI planner', delay: 'Delay forecast', live: 'Live train', pnr: 'PNR status', station: 'Station board',
  journeys: 'My journeys', detective: 'Why is it late?', notices: 'Cancelled trains',
};

function showTab() {
  const name = location.hash.slice(1);
  const tab = TOOLS[name] ? name : 'home';
  const stage = Object.keys(STAGES).find(s => STAGES[s].includes(tab));
  const here = on => on ? 'aria-current="page"' : '';
  const draw = () => {
    document.body.dataset.tab = tab;
    document.querySelectorAll('.tab-content').forEach(t => { t.hidden = t.id !== `tab-${tab}`; });
    document.querySelectorAll('#menu a').forEach(a => a.setAttribute('aria-current', a.hash === `#${stage}` ? 'page' : 'false'));
    $('tabs').innerHTML = (STAGES[stage] || []).map(t => `<a href="#${t}" ${here(t === tab)}>${TOOLS[t]}</a>`).join('');
    window.scrollTo(0, 0);
  };
  // The browser blends the old and new page. The signboard and the menu marker glide to their new places
  if (document.startViewTransition && document.body.dataset.tab !== tab) document.startViewTransition(draw).ready.catch(() => {}); // a quick second click skips the first
  else draw();
  if (tab === 'notices') showNotices();
}

function switchTab(tab) {
  if (location.hash === `#${tab}`) return;
  history.pushState(null, '', `#${tab}`);
  showTab();
}
