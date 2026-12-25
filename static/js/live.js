// Live status tab: each stop with its planned time and, below it, the real one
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
    ? `<a href="https://www.ecatering.irctc.co.in/station/${stop.stationCode}/outlets" target="_blank" rel="noopener">Order food</a>` : '';
  return `
    <li class="${ahead ? '' : 'passed'} ${here ? 'here' : ''}">
      ${timeCell(stop.scheduledArrival, stop.actualArrival, ahead ? delay : stop.delayArrival, ahead)}
      <div class="stop">
        <strong>${stop.stationName}</strong>${here ? `<em>Train is here</em>${TRAIN}` : ''}
        <span>${Math.round(stop.distance ?? 0)} km${stop.platform ? `, platform <mark>${stop.platform}</mark>` : ''}</span>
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
    <button class="btn light" popovertarget="dayCalendar">${chosen ? format(new Date(chosen), { weekday: 'short', day: 'numeric', month: 'short' }) : 'Choose a day'}</button>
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
  if (!trainNo) { result.innerHTML = errBox('Missing train number', 'Type a train number, or pick a train from the list.'); return; }
  await run($('liveBtn'), result, 'Finding your train', async () => {
    const { data } = await getJSON(`/live_status?train=${trainNo}&date=${day}`);
    saveRecent('live', `Train ${input}`, ['liveTrainInput']);
    const { train = {}, route = [], delayMinutes: delay = 0, status, startDate } = data;
    const now = data.currentLocation || {}; // empty before the train starts
    const running = status !== 'completed';
    const stops = route.filter(s => s.isHalt || (running && s.stationCode === now.stationCode));

    let lastDay = '';
    const rows = stops.map(stop => {
      const date = dayOf(stop.scheduledArrival || stop.scheduledDeparture, { weekday: 'short', day: 'numeric', month: 'short' });
      const heading = date === lastDay ? '' : `<li class="day"><span>Arrival</span><span>${date}</span><span>Departure</span></li>`;
      lastDay = date;
      return heading + stopRow(stop, running && stop.stationCode === now.stationCode, delay, running);
    }).join('');

    const place = await findStation(now.stationCode || '');
    const next = running && stops.find(s => s.status === 'upcoming' && s.stationCode !== now.stationCode);
    const nextTime = next && (next.scheduledArrival || next.scheduledDeparture); // the first station has no arrival
    const end = stops.at(-1) || {};
    const number = train.number || trainNo;
    try {
      localStorage.setItem('lastTrain', JSON.stringify({
        train: number, name: train.name || number, near: now.stationName, delay, time: data.lastUpdatedAt || new Date(),
        part: (now.distanceFromOriginKm || 0) / (end.distance || 1), from: stops[0]?.stationName, to: end.stationName,
      }));
      showLastTrain();
    } catch { /* storage is off */ }

    return `
      <section class="live-now">
        <div>
          <p>${number} ${train.name || ''}</p>
          <h2>${delay > 0 ? `${delay} minute${delay > 1 ? 's' : ''} late` : 'On time'}</h2>
          ${next ? `<p>Next stop ${next.stationName}, planned at ${formatTime(nextTime)}.</p>` : ''}
          <div class="plan-actions">${dayCalendar(startDate, train.runDays)}
            ${next ? `<button class="btn light" onclick="investigate('${number}', '${next.stationCode}', '${nextTime.slice(0, 10)}')">${delay > 0 ? 'Why is it late?' : 'Will it stay on time?'}</button>
            <button class="btn yellow" onclick="alertFor('${number}', '${next.stationCode}', '${nextTime.slice(0, 10)}')">Guard this journey</button>` : ''}</div>
        </div>
        <div class="post"><div><span lang="hi">${place.hindi || ''}</span><strong>${now.stationName || '—'}</strong>
          <small>${running ? 'near here' : 'journey finished'}, updated ${data.lastUpdatedAt ? formatTime(data.lastUpdatedAt) : '—'}</small></div></div>
      </section>
      ${train.coachPosition ? `<h2>Where to stand</h2>${trainPicture(number, train.coachPosition)}` : ''}
      ${running ? berthForm(number, stops) : ''}
      <h2>Every stop</h2>
      <ol class="timeline">${rows}</ol>`;
  });
}
