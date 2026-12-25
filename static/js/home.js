// Connects the forms on the main page. Loaded last, after every other script
for (const id of ['travelDate', 'delayDate', 'detectiveDate', 'alertDate']) $(id).value = $(id).min = todayIST();
$('detectiveDate').max = dayAfter(1); // later days have no live clues yet

const trainLabel = t => `${t.code} ${t.name}`;
for (const [id, url, options] of [
  ['from', '/api/stations', { onPick: drawSign }], ['to', '/api/stations', { onPick: drawSign }],
  ['delayStation', '/api/stations'], ['detectiveStation', '/api/stations'], ['boardStation', '/api/stations', { onPick: () => showBoard() }],
  ['delayTrain', '/api/trains', { label: trainLabel }], ['detectiveTrain', '/api/trains', { label: trainLabel }],
  ['liveTrain', '/api/trains', { label: trainLabel, onPick: () => checkLiveStatus() }], ['alertTrain', '/api/trains', { label: trainLabel, onPick: loadAlertStops }],
]) autocomplete(`${id}Input`, `${id}List`, url, { codeId: `${id}Code`, ...options });

// A ticket has a 10-digit PNR. Anything else is a train
function trackTicket() {
  const text = $('ticket').value.trim();
  if (!/^\d{10}$/.test(text)) return showTrainInfo(text);
  switchTab('pnr');
  $('pnr').value = text;
  checkPNR();
}

for (const side of ['from', 'to']) $(`${side}Input`).addEventListener('input', drawSign);
drawSign();
showDay();
window.addEventListener('hashchange', showTab);
if (loginProblem) switchTab('journeys'); else showTab();

// Links from the map look like /?from=CNB, /?to=CNB or /?train=12301
for (const [side, code] of new URLSearchParams(location.search)) {
  if (side === 'train') showTrainInfo(code);
  if (side !== 'from' && side !== 'to') continue;
  findStation(code).then(station => {
    if (!station.name) return;
    $(`${side}Input`).value = station.name;
    $(`${side}Code`).value = station.code;
    drawSign();
  });
}
