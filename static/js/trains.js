async function fetchTrains(from, to, day) {
  return (await getJSON(`/trains_between?from=${from}&to=${to}&date=${day}`)).data?.trains || [];
}

// True when today's scheduled departure time has passed
function hasLeft(time, day) {
  const now = new Date().toLocaleTimeString('en-GB', { timeZone: 'Asia/Kolkata' });
  return day === todayIST() && !!time && time < now;
}

function trainCard({ train, from, to, duration }, day) {
  const days = (train.runDays || []).map(d => d[0].toUpperCase() + d.slice(1)).join(' · ');
  return `
    <div class="train-card">
      <div class="train-card-top">
        <div class="tc-name">${train.name}</div>
        <div class="tc-tags">
          ${hasLeft(from.departure, day) ? '<span class="tc-left">Departure time passed</span>' : ''}
          ${train.type ? `<span class="tc-type">${train.type}</span>` : ''}
          <div class="tc-num">${train.number}</div>
        </div>
      </div>
      <div class="train-card-bottom">
        <span class="tc-time">${from.departure || '—'}</span>
        <div class="tc-dot"></div>
        <span>⏱ ${duration ? `${Math.floor(duration / 60)}h ${duration % 60}m` : '—'}</span>
        <div class="tc-dot"></div>
        <span class="tc-time">${to.arrival || '—'}</span>
      </div>
      <div class="tc-days">${days}</div>
      <button class="tc-live" onclick="showTrainInfo('${train.number}')">● Live Status</button>
    </div>`;
}

const trainList = (trains, day) => `<div class="train-list">${trains.map(t => trainCard(t, day)).join('')}</div>`;

// One heading per "from" station, with a closed row for each destination
function alternativesHTML(options) {
  const groups = Object.groupBy(options, o => o.from.code);
  return '<h3 class="alt-title">Trains from nearby stations</h3>' + Object.values(groups).map(group => `
    <div class="alt-group">
      <div class="alt-from">From ${group[0].from.name}</div>
      ${group.map(o => `
        <details data-from="${o.from.code}" data-to="${o.to.code}">
          <summary>to ${o.to.name} <span class="station-badge">${o.to.code}</span>
            <span class="alt-count">${o.trains} in timetable</span></summary>
          <div class="alt-trains"></div>
        </details>`).join('')}
    </div>`).join('');
}

// Ask the API for a row's trains only when it is first opened, to save requests
async function openAlternative(row, day) {
  if (!row.open || row.dataset.loaded) return;
  row.dataset.loaded = 'yes';
  const box = row.querySelector('.alt-trains');
  box.textContent = 'Checking trains…';
  try {
    const trains = await fetchTrains(row.dataset.from, row.dataset.to, day);
    box.innerHTML = trains.length ? trainList(trains, day) : 'None of these trains run on this date.';
  } catch (err) {
    delete row.dataset.loaded; // allow another try
    box.innerHTML = errBox('Error', err.message);
  }
}

async function searchTrains() {
  const from = $('fromCode').value;
  const to = $('toCode').value;
  const day = $('travelDate').value || todayIST();
  const result = $('train-result');
  if (!from || !to) {
    result.innerHTML = errBox('Missing station', `Please select a ${from ? 'To' : 'From'} station from the dropdown.`);
    return;
  }

  await run($('searchBtn'), result, 'Searching...', async () => {
    const [trains, options] = await Promise.all([
      fetchTrains(from, to, day),
      getJSON(`/api/alternatives?from=${from}&to=${to}`),
    ]);
    saveRecent('trains', `${$('fromInput').value} → ${$('toInput').value}`, ['fromInput', 'fromCode', 'toInput', 'toCode']);
    const count = trains.length ? `${trains.length} trains found` : 'No direct trains between these two stations on this date.';
    return `<div class="results-count">${count}</div>${trainList(trains, day)}`
      + (options.length ? alternativesHTML(options) : '');
  });
  result.querySelectorAll('details').forEach(row => { row.ontoggle = () => openAlternative(row, day); });
}

function showTrainInfo(number) {
  switchTab('live');
  $('liveTrainInput').value = number;
  checkLiveStatus();
}
