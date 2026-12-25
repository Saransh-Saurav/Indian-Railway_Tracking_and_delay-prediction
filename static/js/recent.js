// Recent searches are kept in this browser only (localStorage), never sent to the server
const RECENT_KEY = 'recentSearches';
const ACTIONS = { pnr: checkPNR, trains: searchTrains, live: checkLiveStatus, station: showBoard, delay: predictDelay };
const TAB_NAMES = { pnr: 'PNR status', trains: 'Train search', live: 'Live status', station: 'Station board', delay: 'Delay forecast' };

const route = (from, fromName, to, toName) => ({
  tab: 'trains', title: `${fromName} → ${toName}`,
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
  for (const [id, value] of Object.entries(fields)) $(id).value = value;
  ACTIONS[tab]();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function searchButton(item) {
  const button = document.createElement('button');
  const title = document.createElement('span');
  const detail = document.createElement('span');
  button.className = 'dashboard-item';
  title.className = 'dashboard-item-title';
  detail.className = 'dashboard-item-route';
  title.textContent = item.title;
  detail.textContent = TAB_NAMES[item.tab];
  button.append(title, detail);
  button.onclick = () => repeatSearch(item);
  return button;
}

function showRecent() {
  const items = loadRecent();
  $('recentList').replaceChildren(...items.map(searchButton));
  $('recentEmpty').hidden = items.length > 0;
  $('recentClear').hidden = !items.length;
}

$('quickRoutes').replaceChildren(...QUICK_ROUTES.map(searchButton));
showRecent();
