// Recent searches are kept in this browser only (localStorage), never sent to the server
const RECENT_KEY = 'recentSearches';
const ACTIONS = { pnr: checkPNR, trains: searchTrains, live: checkLiveStatus, station: showBoard, delay: predictDelay };

const route = (from, fromName, to, toName) => ({
  tab: 'trains', title: `${fromName} to ${toName}`,
  fields: { fromInput: fromName, fromCode: from, toInput: toName, toCode: to },
});
const QUICK_ROUTES = [
  route('NDLS', 'New Delhi', 'MMCT', 'Mumbai Central'),
  route('MAS', 'Chennai Central', 'SBC', 'KSR Bengaluru'),
  route('HWH', 'Howrah', 'PURI', 'Puri'),
];

function loadRecent() {
  try { return JSON.parse(localStorage.getItem(RECENT_KEY)) || []; } catch { return []; }
}

// `fields` maps input ids to values, so a click can fill the form again and repeat the search
function saveRecent(tab, title, fieldIds) {
  const fields = Object.fromEntries(fieldIds.map(id => [id, $(id).value]));
  const others = loadRecent().filter(r => r.tab !== tab || r.title !== title);
  try { localStorage.setItem(RECENT_KEY, JSON.stringify([{ tab, title, fields }, ...others].slice(0, 5))); } catch { /* storage is off */ }
  showRecent();
}

function clearRecent() {
  localStorage.removeItem(RECENT_KEY);
  showRecent();
}

function repeatSearch({ tab, fields }) {
  switchTab(tab);
  for (const [id, value] of Object.entries(fields)) if ($(id)) $(id).value = value;
  if (tab === 'trains') drawSign();
  ACTIONS[tab]();
}

function searchButton(item) {
  const button = document.createElement('button');
  button.textContent = item.title.replace('→', 'to'); // searches saved by the old page had an arrow
  button.title = TOOLS[item.tab];
  button.onclick = () => repeatSearch(item);
  return button;
}

function showRecent() {
  const items = loadRecent();
  $('recentList').replaceChildren(...items.map(searchButton));
  $('recentEmpty').hidden = items.length > 0;
  $('recentClear').hidden = !items.length;
}

// The last live status you looked at, kept in this browser. Showing it again costs no request
function showLastTrain() {
  let last;
  try { last = JSON.parse(localStorage.getItem('lastTrain')); } catch { /* storage is off */ }
  if (!last) return;
  $('lastTrain').hidden = false;
  $('lastTrain').innerHTML = `
    <button class="btn" onclick="showTrainInfo('${last.train}')">See where it is now</button>
    <h2>${last.name} was near ${last.near}, ${last.delay > 0 ? `${last.delay} minutes late` : 'on time'}</h2>
    <div class="track" style="--part: ${last.part}"><i></i>${TRAIN}</div>
    <p><b>${last.from}</b><span>You looked ${dayOf(last.time, { weekday: 'short', day: 'numeric', month: 'short' })}, ${formatTime(last.time)}</span><b>${last.to}</b></p>`;
}

$('quickRoutes').replaceChildren(...QUICK_ROUTES.map(searchButton));
showRecent();
showLastTrain();
