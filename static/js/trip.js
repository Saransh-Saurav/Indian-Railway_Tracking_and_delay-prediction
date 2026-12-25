// AI Planner: which train should I take?
const tripLegs = trip => trip.legs.map(leg => `
  <div class="plan-leg"><b>${leg.train} ${leg.name}</b><br>${leg.leave} from ${leg.from_name}<br>${leg.arrive} at ${leg.to_name}</div>`).join('');

const tripDetails = trip => `${tripLegs(trip)}<p>${trip.arrival}<br>${trip.cost}</p>
  ${trip.problems.length ? `<ul class="watch-out">${trip.problems.map(p => `<li>${p}</li>`).join('')}</ul>` : ''}`;

// "Take" is kept for a train that still has a seat
const HEADLINES = { free: 'Take', waiting: 'Best option, on the waiting list:', unknown: 'No confirmed seat. Closest match:' };

function planCard({ choice, backup, reason, next }) {
  const first = choice.legs[0];
  const details = `'${first.train}', '${first.from}', '${choice.day}', '${first.to}'`;
  return `
    <div class="verdict">
      <strong>${HEADLINES[choice.seat]} ${choice.legs.map(leg => leg.train).join(' + ')}</strong>
      <p>${reason}</p>
      ${tripDetails(choice)}
      <div class="plan-actions">
        <button type="button" onclick="alertFor(${details})">Guard this journey</button>
        ${choice.day <= $('detectiveDate').max ? `<button type="button" onclick="investigate(${details})">Will it leave on time?</button>` : ''}
      </div>
      <b>What to do next</b>
      <ul>${next.map(n => `<li>${n.link ? `<a href="${n.link}" target="_blank" rel="noopener">${n.text}</a>` : n.text}</li>`).join('')}</ul>
      ${backup ? `<details><summary>Backup: ${backup.legs.map(leg => leg.train).join(' + ')}</summary>${tripDetails(backup)}</details>` : ''}
      <small>Seats, fares and times are unofficial. Check IRCTC before you pay.</small>
    </div>`;
}

async function planTrip() {
  const result = $('plan-result');
  const [from, to] = [$('fromCode').value, $('toCode').value];
  if (!from || !to) { result.innerHTML = errBox('Missing station', 'Pick both stations on the signboard first.'); return; }
  const need = encodeURIComponent($('planNeed').value);
  await runTeam($('planBtn'), result, `/api/trip?from=${from}&to=${to}&date=${$('travelDate').value}&need=${need}`, { plan: planCard });
}

// Buttons on a plan, a train or the live status fill in the other forms
async function alertFor(train, station, day, destination) {
  $('alertTrainInput').value = train;
  $('alertDate').value = day;
  $('alertLimit').value = ''; // it belonged to another journey
  switchTab('journeys');
  await loadAlertStops({ code: train }).catch(() => {}); // a new train may be missing from our timetable
  $('alertStation').value = station;
  $('alertDestination').value = destination || '';
}

function investigate(train, station, day) {
  switchTab('detective');
  $('detectiveTrainInput').value = train;
  $('detectiveStationInput').value = $('detectiveStationCode').value = station;
  $('detectiveDate').value = day;
  startCase();
}
