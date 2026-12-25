// Sign in, and email alerts for a train at one station
const send = (url, method, data) => fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: data && JSON.stringify(data) });

async function showAccount() {
  const { user, emails_ready } = await getJSON('/api/me');
  $('signedOut').hidden = !!user;
  $('signedIn').hidden = $('alertList').hidden = !user;
  if (!user) return;
  $('noEmails').hidden = emails_ready;
  $('userName').innerHTML = `${user.name} <small>${user.email}</small>`;
  await showAlerts();
}

async function showAlerts() {
  const alerts = await getJSON('/api/alerts');
  $('alertList').innerHTML = alerts.map(a => `
    <div class="journey">
      <div class="journey-head">${a.train} from ${a.station}${a.destination ? ` to ${a.destination}` : ''}
        <button class="link-btn" onclick="removeAlert(${a.id})">Delete</button>
        ${a.destination ? `<button class="link-btn" onclick="findAnother(this, '${a.train}', '${a.station}', '${a.destination}', '${a.day}', '${a.be_there_by || ''}')">Find another train</button>` : ''}</div>
      <small>${dayOf(a.day, { weekday: 'short', day: 'numeric', month: 'short' })}${a.be_there_by ? `, be there by ${moment(a.be_there_by)}` : ''}</small>
      ${a.events.map(e => `<div class="event ${e.kind}"><small>${moment(e.time)}</small> ${e.text}</div>`).join('') || '<div class="event">Watching. No news yet.</div>'}
      <div class="another"></div>
    </div>`).join('') || '<p class="note empty">No journeys yet. Add one, and the Guardian starts watching it.</p>';
}

const moment = time => new Date(`${time}+05:30`).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

// The Trip team, leaving out the train of this journey
async function findAnother(button, train, from, to, day, limit) {
  const need = limit ? `I must be there by ${limit}.` : '';
  await runTeam(button, button.closest('.journey').querySelector('.another'),
    `/api/trip?from=${from}&to=${to}&date=${day}&skip=${train}&need=${encodeURIComponent(need)}`, { plan: planCard });
}

async function loadAlertStops(train) {
  const { stops } = await getJSON(`/api/trains/${train.code}/route`);
  const options = stops.map(s => `<option value="${s.code}">${neat(s.name)}</option>`);
  $('alertStation').innerHTML = options.join('');
  $('alertDestination').innerHTML = '<option value="">Not needed</option>' + options.slice(1).join('');
}

async function addAlert() {
  const train = $('alertTrainInput').value.match(/\d{4,5}/)?.[0];
  const station = $('alertStation').value;
  if (!train || !station) { $('alertMessage').innerHTML = errBox('Missing details', 'Pick a train from the list, then a station.'); return; }
  await run($('alertBtn'), $('alertMessage'), 'Saving', async () => {
    const reply = await (await send('/api/alerts', 'POST', {
      train, station, date: $('alertDate').value, destination: $('alertDestination').value, be_there_by: $('alertLimit').value,
    })).json();
    if (reply.error) throw new Error(reply.error);
    await showAlerts();
    const first = `${reply.first_email}+05:30`;
    return `<p class="saved"><i class="signal green"></i>Saved. The first email comes around ${dayOf(first, { day: 'numeric', month: 'short' })}, ${formatTime(first)}.</p>`;
  });
}

async function removeAlert(id) {
  await send(`/api/alerts/${id}`, 'DELETE');
  await showAlerts();
}

async function signOut() {
  await send('/logout', 'POST');
  await showAccount();
}

async function deleteAccount() {
  if (!confirm('Delete your account and all your alerts?')) return;
  await send('/api/me', 'DELETE');
  await showAccount();
}

const LOGIN_PROBLEMS = {
  failed: 'You were not signed in. Please try again.',
  'not-ready': 'Sign-in is not set up on this server yet.',
};
const loginProblem = LOGIN_PROBLEMS[new URLSearchParams(location.search).get('login')];
if (loginProblem) $('alertMessageOut').innerHTML = errBox('Sign in', loginProblem);
showAccount().catch(() => {});
