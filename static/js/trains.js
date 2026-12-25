// The signboard: big names that shrink to fit, with the Hindi name above each one
function drawSign() {
  for (const side of ['from', 'to']) {
    const [input, code] = [$(`${side}Input`), $(`${side}Code`).value];
    input.style.setProperty('--letters', Math.max(input.value.length || 12, 9));
    if (!code) $(`${side}Hindi`).textContent = '';
    else findStation(code).then(s => { if ($(`${side}Code`).value === code) $(`${side}Hindi`).textContent = s.hindi || ''; });
  }
}

function swapStations() {
  for (const part of ['Input', 'Code']) [$(`from${part}`).value, $(`to${part}`).value] = [$(`to${part}`).value, $(`from${part}`).value];
  drawSign();
  // Both names turn over, like the flaps of an old station board
  document.querySelectorAll('.sign-name').forEach(name => name.animate([{ transform: 'rotateX(90deg)', opacity: 0 }, {}], { duration: 350, easing: 'ease-out' }));
}

const dayAfter = days => new Date(Date.parse(todayIST()) + days * 86400000).toISOString().slice(0, 10);

function pickDay(days) {
  $('travelDate').value = dayAfter(days);
  showDay();
}

function showDay() {
  document.querySelectorAll('.sign-days [type="button"]').forEach((b, days) => b.setAttribute('aria-pressed', $('travelDate').value === dayAfter(days)));
}

async function fetchTrains(from, to, day) {
  return (await getJSON(`/trains_between?from=${from}&to=${to}&date=${day}`)).data?.trains || [];
}

// True when today's scheduled departure time has passed
function hasLeft(time, day) {
  const now = new Date().toLocaleTimeString('en-GB', { timeZone: 'Asia/Kolkata' });
  return day === todayIST() && !!time && time < now;
}

// Official notices for the run that reaches this station on the travel day. The search works without them
async function findNotices(day) {
  const all = await loadNotices().catch(() => []);
  return (number, dayAtStation) => {
    const start = new Date(`${day}T12:00:00Z`);
    start.setUTCDate(start.getUTCDate() - (dayAtStation || 1) + 1);
    return all.find(n => n.train === number && n.day === start.toISOString().slice(0, 10));
  };
}

const minuteOf = time => time ? time.slice(0, 2) * 60 + +time.slice(3, 5) : 0;

// All bars of a list share one clock, from the first departure to the latest arrival on a bad day
function clockFor(trains) {
  const start = Math.min(...trains.map(t => minuteOf(t.from.departure)));
  const end = Math.max(...trains.map(t => minuteOf(t.from.departure) + t.duration + (t.forecast?.bad_day || 0)));
  return minutes => `${(minutes / (end - start) * 100).toFixed(2)}%`;
}

function timeBar({ from, duration, forecast }, start, share) {
  const { predicted_delay: late = 0, bad_day: bad = 0 } = forecast || {};
  const ride = minuteOf(from.departure) - start;
  const part = (name, left, width) => `<i class="${name}" style="left: ${share(left)}; width: ${share(width)}"></i>`;
  const label = forecast ? `Expected ${late} minutes late, ${bad} minutes on a bad day` : 'No past delays known';
  return `<div class="time-bar" role="img" aria-label="${label}">${part('bad', ride + duration, Math.max(bad, late))}${part('delay', ride + duration, late)}${part('ride', ride, duration)}</div>`;
}

function expectText(forecast) {
  if (!forecast) return '';
  const late = forecast.predicted_delay;
  const text = late < 5 ? 'Expect it on time' : `Expect about ${late < 90 ? `${late} min` : hours(late)} late`;
  return `<span class="${late <= 15 ? 'early' : late <= 60 ? 'expected' : 'late'}">${text}</span>`;
}

function trainCard(t, day, noticeFor, start, share) {
  const { train, from, to, duration, forecast } = t;
  const notice = noticeFor(train.number, from.day);
  const nights = to.day - from.day;
  return `
    <article class="train-card">
      <div class="train-top"><h3>${train.number} ${train.name}</h3>
        ${notice ? noticeTag(notice) : ''}${hasLeft(from.departure, day) ? '<span class="notice left">Departure time passed</span>' : ''}${expectText(forecast)}</div>
      <div class="train-times"><b>${from.departure || '—'}</b>${timeBar(t, start, share)}<b>${to.arrival || '—'}${nights ? `<small>${nights === 1 ? 'next day' : `${nights} days later`}</small>` : ''}</b></div>
      ${notice ? `<p class="late">${notice.text}</p>` : ''}
      <div class="train-more">
        <span>${duration ? hours(duration) : '—'} on the way${train.runDays?.length < 7 ? `, runs ${train.runDays.map(d => d[0].toUpperCase() + d.slice(1)).join(', ')}` : ''}${forecast ? `. Over 30 min late on ${forecast.late_chance}% of runs` : ''}</span>
        <button class="btn light" onclick="showTrainInfo('${train.number}')">Live</button>
        <button class="btn light" onclick="showFares(this, '${train.number}', '${from.code}', '${to.code}', '${day}')">Seats and fares</button>
        <button class="btn" onclick="alertFor('${train.number}', '${from.code}', '${day}', '${to.code}')">Guard this journey</button>
      </div>
      <div class="tc-seats"></div>
    </article>`;
}

async function trainList(trains, day) {
  if (!trains.length) return '';
  const noticeFor = await findNotices(day);
  const start = Math.min(...trains.map(t => minuteOf(t.from.departure)));
  const share = clockFor(trains);
  return `<div class="train-list">${trains.map(t => trainCard(t, day, noticeFor, start, share)).join('')}</div>`;
}

// One heading per "from" station, with a closed row for each destination
function alternativesHTML(options) {
  const groups = Object.groupBy(options, o => o.from.code);
  return '<h3 class="alt-title">Trains from nearby stations</h3>' + Object.values(groups).map(group => `
    <div class="alt-group">
      <div class="alt-from">From ${neat(group[0].from.name)}</div>
      ${group.map(o => `
        <details data-from="${o.from.code}" data-to="${o.to.code}">
          <summary>to ${neat(o.to.name)}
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
  box.innerHTML = loader('Checking the trains');
  try {
    const trains = await fetchTrains(row.dataset.from, row.dataset.to, day);
    box.innerHTML = trains.length ? await trainList(trains, day) : 'None of these trains run on this date.';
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
  switchTab('trains');
  $('plan-result').innerHTML = '';
  if (!from || !to) {
    result.innerHTML = errBox('Missing station', `Pick the station you ${from ? 'go to' : 'start from'} from the list on the signboard.`);
    return;
  }

  await run($('searchBtn'), result, 'Looking for trains', async () => {
    const [trains, options] = await Promise.all([
      fetchTrains(from, to, day),
      getJSON(`/api/alternatives?from=${from}&to=${to}`),
    ]);
    saveRecent('trains', `${$('fromInput').value} to ${$('toInput').value}`, ['fromInput', 'fromCode', 'toInput', 'toCode']);
    const count = trains.length ? `${trains.length} direct train${trains.length > 1 ? 's' : ''}` : 'No direct trains on this day';
    return `<div class="list-head"><h2>${count}</h2>${trains.length ? '<span class="ride">Planned</span><span class="delay">Expected delay</span><span class="bad">A bad day (1 in 10)</span>' : ''}</div>
      ${trains.length > 1 ? '<p class="ask-ai">Not sure which one? <a href="#plan">Let the AI planner pick</a></p>' : ''}${await trainList(trains, day)}
      <button class="btn light" onclick="showTrips(this, '${from}', '${to}', '${day}')">Find trips with a change of train</button><div class="trips"></div>`
      + (options.length ? alternativesHTML(options) : '');
  });
  result.querySelectorAll('details').forEach(row => { row.ontoggle = () => openAlternative(row, day); });
}

function showTrainInfo(number) {
  switchTab('live');
  $('liveTrainInput').value = number;
  checkLiveStatus();
}
