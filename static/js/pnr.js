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
      const now = p.currentStatusDetails || p.currentStatus || p.CurrentStatus || 'Unknown';
      const booked = p.bookingStatusDetails || p.BookingStatus || '—';
      return `<li><span>Passenger ${p.passengerSerialNumber || (i + 1)}<small>Booked as ${booked}</small></span><b class="stamp ${getPillClass(now)}">${now}</b></li>`;
    }).join('');
    const [from, to] = await Promise.all([d.boardingPoint || d.sourceStation || d.From, d.destinationStation || d.To]
      .map(async code => code ? { ...await findStation(code), code } : { name: '—', hindi: '', code: '' }));
    const place = s => `<div><span lang="hi">${s.hindi}</span><strong>${s.name || s.code}</strong></div>`;
    return `
  <section class="ticket">
    <p><b>${d.trainNumber || d.TrainNumber || ''} ${neat(d.trainName || d.TrainName || 'Unknown train')}</b><span>PNR ${pnr}</span></p>
    <div class="ticket-route">${place(from)}<i></i>${place(to)}</div>
    <p><span>${d.dateOfJourney || d.JourneyDate || '—'}</span><span>Class ${d.journeyClass || d.JourneyClass || '—'}</span>
      <span>${d.bookingFare ? `₹${d.bookingFare}` : ''}</span><span>${d.chartStatus || d.ChatPrepared || 'Chart not prepared'}</span></p>
    <ul>${passengerRows || '<li>No passenger data.</li>'}</ul>
  </section>`;
  });
}
