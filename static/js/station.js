// Station board tab: trains due at one station, like the display on the platform
function boardTime(side) {
  if (!side?.scheduled) return '<div>—</div>';
  const late = side.delayMinutes > 0;
  return `<div>${side.scheduled}<b class="${late ? 'late' : 'early'}">${(side.actualOrEstimated || '').replace('*', '')}</b></div>`;
}

function boardRow(t) {
  return `
    <li>
      ${boardTime(t.arrival)}
      ${boardTime(t.departure)}
      <div class="board-train">
        <strong>${t.trainNo} ${t.trainName}</strong>
        <span>${t.route.replace('-', ' → ')}</span>
        <button class="tc-live" onclick="showTrainInfo('${t.trainNo}')">● Live Status</button>
      </div>
      <mark class="${t.platform?.isProvisional ? 'maybe' : ''}">${t.platform?.number || '—'}</mark>
    </li>`;
}

async function showBoard() {
  const code = $('boardStationCode').value;
  const result = $('board-result');
  if (!code) { result.innerHTML = errBox('Missing station', 'Please select a station from the dropdown.'); return; }
  await run($('boardBtn'), result, 'Loading the board...', async () => {
    const trains = await getJSON(`/api/stations/${code}/board?hours=${$('boardHours').value}`);
    saveRecent('station', $('boardStationInput').value, ['boardStationInput', 'boardStationCode']);
    if (!trains.length) return '<div class="results-count">No trains are due in this time.</div>';
    return `
      <div class="results-count">${trains.length} trains · planned time, with the expected time below it</div>
      <ol class="board"><li class="day"><span>Arrives</span><span>Departs</span><span>Train</span><span>Platform</span></li>${trains.map(boardRow).join('')}</ol>
      <p class="intro">A dotted platform is not confirmed yet. Listen for announcements at the station.</p>`;
  });
}
