// The data has names in capitals. Short forms without vowels, such as KSR, stay as they are
const neat = name => name.replace(/[A-Z]+/g, w => /[AEIOUY]/.test(w) || w === 'JN' ? w[0] + w.slice(1).toLowerCase() : w);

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
    const items = (await res.json()).map(i => ({ ...i, name: neat(i.name) }));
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

// { code, name, hindi } of one station. The names are empty when we do not know the code
const known = {};
const findStation = code => known[code] ??= getJSON(`/api/stations?q=${encodeURIComponent(code)}`).catch(() => [])
  .then(([s]) => s?.code === code.trim().toUpperCase() ? { ...s, name: neat(s.name) } : { code, name: '', hindi: '' });
