// AI Detective tab: will this train really leave on time?
function verdictCard(step) {
  const late = step.delay_minutes;
  return `
    <div class="verdict">
      <small>VERDICT · ${step.confidence} confidence · ${step.cause}</small>
      <strong>${late > 0 ? `About ${late} min late` : 'Expected on time'}</strong>
      <div>Planned ${step.planned} → expected around <b>${step.expected}</b></div>
      <p>${step.explanation}</p>
      <p><b>Advice:</b> ${step.advice}</p>
      <small>This is an estimate. The railway can use other coaches or make up time, so check the official status before you change your plans.</small>
    </div>`;
}

async function startCase() {
  const result = $('detective-result');
  const train = $('detectiveTrainInput').value.match(/\d{4,5}/)?.[0];
  const station = $('detectiveStationCode').value;
  if (!train || !station) { result.innerHTML = errBox('Missing details', 'Please pick a train and your boarding station.'); return; }
  await runTeam($('detectiveBtn'), result, `/api/detective?train=${train}&station=${station}&date=${$('detectiveDate').value}`, { verdict: verdictCard });
}
