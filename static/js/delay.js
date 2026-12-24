async function checkModelStatus() {
  const { ready } = await getJSON('/model_status').catch(() => ({ ready: false }));
  $('delay-model-notice').style.display = ready ? 'none' : 'block';
  $('delayBtn').disabled = !ready;
}

async function predictDelay() {
  const trainNo = $('delayTrainNo').value || $('delayTrainInput').value.match(/\d{3,5}/)?.[0];
  const station = $('delayStationCode').value || $('delayStationInput').value.trim().split(' ')[0].toUpperCase();
  const day = $('delayDate').value || todayIST();
  const result = $('delay-result');
  if (!trainNo) { result.innerHTML = errBox('Missing train', 'Please enter a train number.'); return; }
  if (!station) { result.innerHTML = errBox('Missing station', 'Please enter a station code.'); return; }
  await run($('delayBtn'), result, 'Predicting…', async () => {
    const d = await getJSON(`/predict_delay?${new URLSearchParams({ train: trainNo, station, date: day })}`);
    saveRecent('delay', `Train ${trainNo} at ${station}`, ['delayTrainInput', 'delayTrainNo', 'delayStationInput', 'delayStationCode']);
    const colorMap = {
      green: { bg: '#dcfce7', border: '#86efac', text: '#166534', icon: '🟢' },
      orange: { bg: '#ffedd5', border: '#fdba74', text: '#9a3412', icon: '🟡' },
      amber: { bg: '#fef9c3', border: '#fde68a', text: '#78350f', icon: '🟠' },
      red: { bg: '#fee2e2', border: '#fca5a5', text: '#991b1b', icon: '🔴' },
    };
    const c = colorMap[d.color] || colorMap.green;
    return `
  <div style="margin-top:1.25rem;animation:fadeIn .4s ease;">
    <div style="background:${c.bg};border:1.5px solid ${c.border};border-radius:14px;padding:1.25rem;">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.75rem;">
        <div>
          <div style="font-size:0.65rem;font-weight:700;color:${c.text};text-transform:uppercase;letter-spacing:1px;margin-bottom:3px;">${d.result_label}</div>
          <div style="font-size:1.5rem;font-weight:800;color:${c.text};">${c.icon} ${d.status}</div>
        </div>
        <div style="text-align:right;">
          <div style="font-size:0.65rem;color:${c.text};opacity:0.7;">${d.value_label}</div>
          <div style="font-size:2rem;font-weight:800;color:${c.text};">${Math.max(0, Math.round(d.predicted_delay))}<span style="font-size:0.9rem;font-weight:400;"> min</span></div>
        </div>
      </div>
      <div style="border-top:1px solid ${c.border};padding-top:0.75rem;display:grid;grid-template-columns:repeat(3,1fr);gap:4px;">
        <div><div style="font-size:0.6rem;color:${c.text};opacity:0.6;margin-bottom:2px;">TRAIN</div><div style="font-size:0.8rem;font-weight:700;color:${c.text};">${d.train_no}</div></div>
        <div style="text-align:center;"><div style="font-size:0.6rem;color:${c.text};opacity:0.6;margin-bottom:2px;">STATION</div><div style="font-size:0.8rem;font-weight:700;color:${c.text};">${d.station}</div></div>
        <div style="text-align:right;"><div style="font-size:0.6rem;color:${c.text};opacity:0.6;margin-bottom:2px;">DAY</div><div style="font-size:0.8rem;font-weight:700;color:${c.text};">${d.day_of_week}</div></div>
      </div>
    </div>
    <p style="font-size:0.7rem;color:#94a3b8;text-align:center;margin-top:0.6rem;">${d.source_note} Results are approximate.</p>
  </div>`;
  });
}
