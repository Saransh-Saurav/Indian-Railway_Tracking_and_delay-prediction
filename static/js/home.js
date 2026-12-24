// Connects the forms on the main page. Loaded last, after every tab's script
for (const id of ['travelDate', 'delayDate']) $(id).value = $(id).min = todayIST();

const trainLabel = t => `${t.code} – ${t.name}`;
autocomplete('fromInput', 'fromList', '/api/stations', { codeId: 'fromCode' });
autocomplete('toInput', 'toList', '/api/stations', { codeId: 'toCode' });
autocomplete('delayStationInput', 'delayStationList', '/api/stations', { codeId: 'delayStationCode', label: s => `${s.name} (${s.code})` });
autocomplete('delayTrainInput', 'delayTrainList', '/api/trains', { codeId: 'delayTrainNo', label: trainLabel });
autocomplete('liveTrainInput', 'liveTrainList', '/api/trains', { label: trainLabel, onPick: () => checkLiveStatus() });

// Links from the map look like /?from=CNB or /?to=CNB
for (const [side, code] of new URLSearchParams(location.search)) {
  if (side !== 'from' && side !== 'to') continue;
  switchTab('trains');
  getJSON(`/api/stations?q=${encodeURIComponent(code)}`).then(([station]) => {
    if (station?.code !== code) return;
    $(side + 'Input').value = station.name;
    $(side + 'Code').value = station.code;
  });
}
