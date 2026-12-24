// Shows suggestions from `url` under an input. `codeId` is the hidden field that stores the picked code.
function autocomplete(inputId, listId, url, { codeId, label = i => i.name, onPick } = {}) {
  const input = document.getElementById(inputId);
  const list = document.getElementById(listId);
  const code = codeId && document.getElementById(codeId);
  const hide = () => { list.style.display = 'none'; };
  let timer;

  function pick(item) {
    input.value = label(item);
    if (code) code.value = item.code;
    hide();
    onPick?.(item);
  }

  function row(item) {
    const div = document.createElement('div');
    const badge = document.createElement('span');
    const name = document.createElement('span');
    div.className = 'autocomplete-item';
    badge.className = 'station-badge';
    badge.textContent = item.code;
    name.textContent = item.route ? `${item.name} (${item.route})` : item.name;
    div.append(badge, name);
    div.onclick = () => pick(item);
    return div;
  }

  async function suggest(query) {
    const res = await fetch(`${url}?q=${encodeURIComponent(query)}`);
    if (!res.ok || query !== input.value.trim()) return; // the user has typed more since
    const items = await res.json();
    list.replaceChildren(...items.map(row));
    list.style.display = items.length ? 'block' : 'none';
  }

  input.addEventListener('input', () => {
    if (code) code.value = ''; // edited text no longer matches the picked code
    clearTimeout(timer);
    const query = input.value.trim();
    if (query.length < 2) return hide();
    timer = setTimeout(() => suggest(query).catch(hide), 150); // wait for a pause in typing
  });
  document.addEventListener('click', e => { if (e.target !== input) hide(); });
}

async function stationLabel(code) {
  try {
    const [s] = await (await fetch(`/api/stations?q=${encodeURIComponent(code)}`)).json();
    return s?.code === code.trim().toUpperCase() ? `${s.name} (${s.code})` : code;
  } catch { return code; }
}

const trainLabel = t => `${t.code} – ${t.name}`;
autocomplete('fromInput', 'fromList', '/api/stations', { codeId: 'fromCode' });
autocomplete('toInput', 'toList', '/api/stations', { codeId: 'toCode' });
autocomplete('delayStationInput', 'delayStationList', '/api/stations', { codeId: 'delayStationCode', label: s => `${s.name} (${s.code})` });
autocomplete('delayTrainInput', 'delayTrainList', '/api/trains', { codeId: 'delayTrainNo', label: trainLabel });
autocomplete('liveTrainInput', 'liveTrainList', '/api/trains', { label: trainLabel, onPick: () => checkLiveStatus() });
