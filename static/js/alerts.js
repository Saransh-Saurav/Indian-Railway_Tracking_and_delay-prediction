// Sign in, and email alerts for a train at one station
const send = (url, method, data) => fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: data && JSON.stringify(data) });

async function showAccount() {
  const { user, emails_ready } = await getJSON('/api/me');
  $('signedOut').hidden = !!user;
  $('signedIn').hidden = !user;
  if (!user) return;
  $('noEmails').hidden = emails_ready;
  $('userName').innerHTML = `${user.name} <small>${user.email}</small>`;
  await showAlerts();
}

async function showAlerts() {
  const alerts = await getJSON('/api/alerts');
  $('alertList').innerHTML = alerts.map(a => `
    <div class="dashboard-item">
      <span class="dashboard-item-title">${a.train} at ${a.station}</span>
      <span class="dashboard-item-route">${dayOf(a.day, { weekday: 'short', day: 'numeric', month: 'short' })}
        ${a.told_delay === null ? '' : ` · ${a.told_delay} min late`}
        <button class="link-btn" onclick="removeAlert(${a.id})">Delete</button></span>
    </div>`).join('') || '<p class="dashboard-empty">No alerts yet.</p>';
}

async function loadAlertStops(train) {
  const { stops } = await getJSON(`/api/trains/${train.code}/route`);
  $('alertStation').innerHTML = stops.map(s => `<option value="${s.code}">${s.name}</option>`).join('');
}

async function addAlert() {
  const train = $('alertTrainInput').value.match(/\d{4,5}/)?.[0];
  const station = $('alertStation').value;
  if (!train || !station) { $('alertMessage').innerHTML = errBox('Missing details', 'Please pick a train from the list, then a station.'); return; }
  await run($('alertBtn'), $('alertMessage'), 'Saving...', async () => {
    const reply = await (await send('/api/alerts', 'POST', { train, station, date: $('alertDate').value })).json();
    if (reply.error) throw new Error(reply.error);
    await showAlerts();
    const first = `${reply.first_email}+05:30`;
    return `<p class="early">Saved. The first email comes around ${dayOf(first, { day: 'numeric', month: 'short' })}, ${formatTime(first)}.</p>`;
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
