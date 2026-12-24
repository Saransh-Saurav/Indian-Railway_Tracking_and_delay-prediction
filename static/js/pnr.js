function getPillClass(s) {
  if (!s) return 'pill-unk';
  s = s.toUpperCase();
  if (s.startsWith('CNF') || s.startsWith('CONFIRM')) return 'pill-cnf';
  if (s.startsWith('WL') || s.startsWith('RLWL') || s.startsWith('GNWL')) return 'pill-wl';
  if (s.startsWith('CAN')) return 'pill-can';
  return 'pill-unk';
}

async function checkPNR() {
  const pnr = $('pnr').value.trim();
  const result = $('pnr-result');
  if (pnr.length !== 10) { result.innerHTML = errBox('Invalid PNR', 'Please enter a valid 10-digit PNR number.'); return; }
  await run($('checkBtn'), result, 'Checking...', async () => {
    const data = await getJSON(`/check?pnr=${pnr}`);
    saveRecent('pnr', `PNR ${pnr}`, ['pnr']);
    const d = data.data || data;
    const passengers = d.passengerList || d.Passangers || d.Passengers || [];
    const passengerRows = passengers.map((p, i) => {
      const cur = p.currentStatusDetails || p.currentStatus || p.CurrentStatus || 'Unknown';
      const booked = p.bookingStatusDetails || p.BookingStatus || '—';
      return `<div class="passenger-row"><div><div class="p-name">Passenger ${p.passengerSerialNumber || (i + 1)}</div><div class="p-booking">Booked: ${booked}</div></div><span class="status-pill ${getPillClass(cur)}">${cur}</span></div>`;
    }).join('');
    const trainName = d.trainName || d.TrainName || 'Unknown Train';
    const trainNo = d.trainNumber || d.TrainNumber || '—';
    const jClass = d.journeyClass || d.JourneyClass || '—';
    const from = d.boardingPoint || d.sourceStation || d.From || '—';
    const to = d.destinationStation || d.To || '—';
    const [fromName, toName] = await Promise.all([from, to].map(stationLabel));
    const date = d.dateOfJourney || d.JourneyDate || '—';
    const chart = d.chartStatus || d.ChatPrepared || '';
    const isWL = d.isWL === 'Y';
    const fare = d.bookingFare ? `₹${d.bookingFare}` : '—';
    return `
  <div class="result" style="margin-top:1rem;">
    <div class="result-header">
      <div class="train-icon"><svg viewBox="0 0 24 24"><rect x="2" y="6" width="20" height="12" rx="3"/><path d="M6 18v2M18 18v2M2 11h20M8 6V4M16 6V4"/></svg></div>
      <div><div class="train-name">${trainName}</div><div class="train-meta">Train #${trainNo} · ${jClass} Class</div></div>
      <div class="pnr-tag">${pnr}</div>
    </div>
    <div class="journey-box">
      <div><div class="stn-name">${fromName}</div><div class="stn-code">Boarding</div></div>
      <div class="jmid"><div class="track"><div class="dot"></div><div class="line"></div><div class="dot"></div></div><div class="cls-badge">${jClass}</div></div>
      <div class="stn-end"><div class="stn-name">${toName}</div><div class="stn-code">Destination</div></div>
    </div>
    <div class="journey-date">📅 ${date} · Chart: ${chart || 'Not prepared'}</div>
    <div class="stats">
      <div class="stat"><div class="stat-label">WL Status</div><div class="stat-value" style="color:${isWL ? '#854d0e' : '#166534'}">${isWL ? 'Waitlisted' : 'Confirmed'}</div></div>
      <div class="stat" style="text-align:center"><div class="stat-label">Passengers</div><div class="stat-value">${passengers.length}</div></div>
      <div class="stat" style="text-align:right"><div class="stat-label">Fare</div><div class="stat-value">${fare}</div></div>
    </div>
    <div class="sec-title">Passenger Status</div>
    ${passengerRows || '<div style="font-size:0.82rem;color:#94a3b8;">No passenger data.</div>'}
  </div>`;
  });
}
