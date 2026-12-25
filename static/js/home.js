// Connects the forms on the main page. Loaded last, after every tab's script
for (const id of ['travelDate', 'delayDate', 'detectiveDate', 'alertDate', 'planDate']) $(id).value = $(id).min = todayIST();

const trainLabel = t => `${t.code} – ${t.name}`;
autocomplete('fromInput', 'fromList', '/api/stations', { codeId: 'fromCode' });
autocomplete('toInput', 'toList', '/api/stations', { codeId: 'toCode' });
autocomplete('planFromInput', 'planFromList', '/api/stations', { codeId: 'planFromCode' });
autocomplete('planToInput', 'planToList', '/api/stations', { codeId: 'planToCode' });
autocomplete('delayStationInput', 'delayStationList', '/api/stations', { codeId: 'delayStationCode', label: s => `${s.name} (${s.code})` });
autocomplete('delayTrainInput', 'delayTrainList', '/api/trains', { codeId: 'delayTrainNo', label: trainLabel });
autocomplete('alertTrainInput', 'alertTrainList', '/api/trains', { label: trainLabel, onPick: loadAlertStops });
autocomplete('boardStationInput', 'boardStationList', '/api/stations', { codeId: 'boardStationCode', onPick: () => showBoard() });
autocomplete('detectiveTrainInput', 'detectiveTrainList', '/api/trains', { label: trainLabel });
autocomplete('detectiveStationInput', 'detectiveStationList', '/api/stations', { codeId: 'detectiveStationCode' });
autocomplete('liveTrainInput', 'liveTrainList', '/api/trains', { label: trainLabel, onPick: () => checkLiveStatus() });

const tomorrow = new Date(`${todayIST()}T12:00:00Z`);
tomorrow.setUTCDate(tomorrow.getUTCDate() + 1);
$('detectiveDate').max = tomorrow.toISOString().slice(0, 10); // later days have no live clues yet

// Links from the map look like /?from=CNB, /?to=CNB or /?train=12301
for (const [side, code] of new URLSearchParams(location.search)) {
  if (side === 'train') {
    switchTab('live');
    $('liveTrainInput').value = code;
    checkLiveStatus();
  }
  if (side !== 'from' && side !== 'to') continue;
  switchTab('trains');
  getJSON(`/api/stations?q=${encodeURIComponent(code)}`).then(([station]) => {
    if (station?.code !== code) return;
    $(side + 'Input').value = station.name;
    $(side + 'Code').value = station.code;
  });
}
