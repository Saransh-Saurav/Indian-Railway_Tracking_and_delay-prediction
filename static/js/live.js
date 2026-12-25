// Live status tab: each stop with its planned time and, below it, the real one
const dayOf = (iso, options) => new Date(iso).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', ...options });

// Planned time, then the real time in green or red. For stops still ahead: planned time plus today's delay
function timeCell(planned, actual, late, ahead) {
  if (!planned) return '<div></div>';
  const real = actual || (ahead && late > 0 && new Date(new Date(planned).getTime() + late * 60000));
  const color = ahead ? 'expected' : late > 1 ? 'late' : 'early'; // seconds can round up to one minute
  return `<div>${formatTime(planned)}<b class="${color}">${real ? (ahead ? '~' : '') + formatTime(real) : '—'}</b></div>`;
}

function stopRow(stop, here, delay, running) {
  const ahead = stop.status === 'upcoming';
  const minutes = (new Date(stop.scheduledDeparture) - new Date(stop.scheduledArrival)) / 60000;
  const food = running && ahead && minutes >= 5
    ? `<a href="https://www.ecatering.irctc.co.in/station/${stop.stationCode}/outlets" target="_blank" rel="noopener">🍽 Order food</a>` : '';
  return `
    <li class="${ahead ? '' : 'passed'} ${here ? 'here' : ''}">
      ${timeCell(stop.scheduledArrival, stop.actualArrival, ahead ? delay : stop.delayArrival, ahead)}
      <div class="stop">
        <strong>${stop.stationName}</strong>${here ? '<em>Train is here</em>' : ''}
        <span>${Math.round(stop.distance ?? 0)} km${stop.platform ? ` · Platform <mark>${stop.platform}</mark>` : ''}</span>
        ${food}
      </div>
      ${timeCell(stop.scheduledDeparture, stop.actualDeparture, ahead ? delay : stop.delayDeparture, ahead)}
    </li>`;
}

// A calendar of the last 30 days. Days on which the train does not run cannot be chosen
function dayCalendar(chosen, runDays = []) {
  const format = (day, options) => day.toLocaleDateString('en-IN', { timeZone: 'UTC', ...options });
  const today = new Date(`${todayIST()}T12:00:00Z`);
  const first = new Date(today - 30 * 86400000);
  const day = new Date(first - ((first.getUTCDay() + 6) % 7) * 86400000); // back to a Monday
  let cells = '';
  for (; day <= today; day.setUTCDate(day.getUTCDate() + 1)) {
    const value = day.toISOString().slice(0, 10);
    const runs = !runDays.length || runDays.includes(format(day, { weekday: 'short' }).toLowerCase());
    const month = !cells || day.getUTCDate() === 1 ? `<small>${format(day, { month: 'short' })}</small>` : '';
    cells += `<button class="${value === chosen ? 'chosen' : ''}" ${day >= first && runs ? '' : 'disabled'}
      aria-label="${format(day, { dateStyle: 'full' })}" onclick="checkLiveStatus('${value}')">${month}${day.getUTCDate()}</button>`;
  }
  return `
    <button class="day-button" popovertarget="dayCalendar">📅 ${chosen ? format(new Date(chosen), { weekday: 'short', day: 'numeric', month: 'short' }) : 'Choose a day'}</button>
    <div id="dayCalendar" class="calendar" popover>
      <strong>Day the train started</strong>
      <div>${['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(name => `<span>${name}</span>`).join('')}${cells}</div>
      <p>Grey days: the train does not run, or the run is over 30 days old.</p>
    </div>`;
}

// Coach codes start with letters that give the class
const COACHES = [
  [/^(ENG|L)$/, 'engine', 'Engine'], [/^H/, 'ac1', 'AC First'], [/^A/, 'ac2', 'AC 2 Tier'], [/^B/, 'ac3', 'AC 3 Tier'],
  [/^M/, 'ac3e', 'AC 3 Economy'], [/^(EC|EA|E|K)\d/, 'ac1', 'Executive'], [/^CC|^C\d/, 'chair', 'AC Chair'],
  [/^S\d/, 'sleeper', 'Sleeper'], [/^D\d/, 'general', 'Second Sitting'], [/^(GEN|GS|UR)/, 'general', 'General'],
  [/^PC/, 'pantry', 'Pantry'],
];

function trainPicture(number, order) {
  const coaches = order.split('-').map(code => {
    const [, kind, name] = COACHES.find(([pattern]) => pattern.test(code)) || [null, 'other', 'Luggage'];
    return `<li class="${kind}" title="${name}"><b>${kind === 'engine' ? number : code}</b><small>${name}</small></li>`;
  });
  return `<ol class="rake" aria-label="Coach order">${coaches.join('')}</ol>`;
}

async function checkLiveStatus(day = '') {
  const input = $('liveTrainInput').value.trim();
  const trainNo = input.match(/\d{4,5}/)?.[0];
  const result = $('live-result');
  if (!trainNo) { result.innerHTML = errBox('Missing train number', 'Please enter a train number or pick a train.'); return; }
  await run($('liveBtn'), result, 'Fetching...', async () => {
    const { data } = await getJSON(`/live_status?train=${trainNo}&date=${day}`);
    saveRecent('live', `Train ${input}`, ['liveTrainInput']);
    const { train = {}, route = [], currentLocation: now = {}, delayMinutes: delay = 0, status, startDate } = data;
    const running = status !== 'completed';
    const stops = route.filter(s => s.isHalt || (running && s.stationCode === now.stationCode));

    let lastDay = '';
    const rows = stops.map(stop => {
      const date = dayOf(stop.scheduledArrival || stop.scheduledDeparture, { weekday: 'short', day: 'numeric', month: 'short' });
      const heading = date === lastDay ? '' : `<li class="day"><span>Arrival</span><span>${date}</span><span>Departure</span></li>`;
      lastDay = date;
      return heading + stopRow(stop, running && stop.stationCode === now.stationCode, delay, running);
    }).join('');

    return `
      <div class="live-head">
        <div>
          <div class="train-name">${train.number || trainNo} ${train.name || ''}</div>
          <div class="${delay > 0 ? 'late' : 'early'}">
            ${running ? 'Now near' : 'Reached'} ${now.stationName || '—'} · ${delay > 0 ? `${delay} min late` : 'on time'}
          </div>
          <div class="train-meta">Updated ${data.lastUpdatedAt ? `${dayOf(data.lastUpdatedAt, { day: 'numeric', month: 'short' })}, ${formatTime(data.lastUpdatedAt)}` : '—'}</div>
        </div>
        ${dayCalendar(startDate, train.runDays)}
      </div>
      ${train.coachPosition ? trainPicture(train.number || trainNo, train.coachPosition) : ''}
      ${running ? '<a class="chart-link" href="https://www.irctc.co.in/online-charts/" target="_blank" rel="noopener">Vacant berths after charting (IRCTC) ↗</a>' : ''}
      <ol class="timeline">${rows}</ol>`;
  });
}
