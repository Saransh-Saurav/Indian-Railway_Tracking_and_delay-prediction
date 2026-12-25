// Delay forecast: how late is this train at this station on this day?
async function predictDelay() {
  const train = $('delayTrainCode').value || $('delayTrainInput').value.match(/\d{3,5}/)?.[0];
  const station = $('delayStationCode').value || $('delayStationInput').value.trim().split(' ')[0].toUpperCase();
  const result = $('delay-result');
  if (!train || !station) { result.innerHTML = errBox('Missing details', 'Pick a train and a station.'); return; }
  await run($('delayBtn'), result, 'Reading a year of past delays', async () => {
    const d = await getJSON(`/predict_delay?${new URLSearchParams({ train, station, date: $('delayDate').value })}`);
    saveRecent('delay', `Train ${train} at ${station}`, ['delayTrainInput', 'delayTrainCode', 'delayStationInput', 'delayStationCode']);
    const light = { green: 'green', orange: 'amber', amber: 'amber', red: 'red' }[d.color];
    return `
      <section class="panel forecast">
        <i class="signal ${light}"></i>
        <div>
          <p>${d.train_no} at ${d.station}, ${d.day_of_week}</p>
          <h2>${d.predicted_delay > 0 ? `About ${Math.round(d.predicted_delay)} minutes late` : 'On time'}</h2>
          ${d.mode === 'forecast' ? `<p>Usually ${d.usual_delay} min here. Over 30 min late on ${d.late_chance}% of runs. On its worst days (1 in 10), ${d.bad_day} min or more.</p>` : ''}
          <p class="note">${d.source_note}</p>
        </div>
      </section>`;
  });
}
