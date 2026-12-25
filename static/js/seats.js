// Extra details inside the train search: fares, seats, and trips with a change of train
async function showFares(button, train, from, to, day) {
  const box = button.closest('.train-card').querySelector('.tc-seats');
  await run(button, box, 'Loading the fares', async () => {
    const fares = await getJSON(`/api/fares?train=${train}&from=${from}&to=${to}`);
    return `
      <div class="fares">${fares.map(f => `
        <button onclick="showSeats(this, '${train}', '${from}', '${to}', '${day}', '${f.class}')">${f.className}<b>₹${f.totalFare.toLocaleString('en-IN')}</b></button>`).join('')}</div>
      <div class="seats">Choose a class to see its seats.</div>`;
  });
}

async function showSeats(button, train, from, to, day, travelClass) {
  button.parentElement.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b === button));
  await run(button, button.parentElement.nextElementSibling, 'Checking the seats', async () => {
    const days = await getJSON(`/api/seats?train=${train}&from=${from}&to=${to}&class=${travelClass}&date=${day}`);
    return `
      <ul>${days.slice(0, 7).map(d => `
        <li class="${d.type}"><small>${dayOf(d.date, { weekday: 'short', day: 'numeric', month: 'short' })}</small>${seatText(d)}</li>`).join('')}</ul>
      <p>Unofficial data for one adult in the general quota. Check IRCTC before you book.</p>`;
  });
}

// "GNWL84/WL36", or "GNWL 84/WL 36", means 84 people were ever on the list, and a new passenger would now be number 36
function seatText({ status, type }) {
  if (type === 'WAITLIST') return `Waitlist ${status.match(/WL\s*(\d+)$/)?.[1] ?? status}`;
  if (type === 'REGRET') return 'No booking';
  return status.replace(/-0*/, ' ');
}

const stopText = (stop, time) => `<b>${stop[time]}</b> ${stop.name} <small>${dayOf(stop.date, { day: 'numeric', month: 'short' })}</small>`;

function tripCard(trip) {
  const legs = trip.legs.map((leg, i) => {
    const change = trip.transfers[i];
    return `
      <div class="leg"><strong>${leg.train.number} ${leg.train.name}</strong>
        ${stopText(leg.from, 'departure')}<br>${stopText({ ...leg.to, date: leg.to.date || arrivalDay(leg) }, 'arrival')}</div>
      ${change ? `<div class="change ${change.connectionProbability >= 90 ? 'early' : 'expected'}">
        Change at ${change.station.name}: ${hours(change.waitMinutes)} wait, ${change.connectionProbability ?? '?'}% chance of making it
        ${change.backup ? `<br><small>If you miss it: ${change.backup.trainNumber} ${change.backup.trainName} at ${change.backup.departure}, ${dayOf(change.backup.date, { day: 'numeric', month: 'short' })}</small>` : ''}</div>` : ''}`;
  });
  return `<div class="train-card trip"><p><b>${hours(trip.totalDurationMinutes)} in total</b>${trip.recommended ? ' <span class="pick">Recommended</span>' : ''}</p>${legs.join('')}</div>`;
}

const hours = minutes => `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
const arrivalDay = leg => new Date(new Date(`${leg.from.date}T${leg.from.departure}:00+05:30`).getTime() + leg.durationMinutes * 60000);

async function showTrips(button, from, to, day) {
  await run(button, button.nextElementSibling, 'Looking for trips', async () => {
    const trips = await getJSON(`/api/connections?from=${from}&to=${to}&date=${day}`);
    return trips.length ? trips.map(tripCard).join('') : '<p>No trips with a change were found for this date.</p>';
  });
}
