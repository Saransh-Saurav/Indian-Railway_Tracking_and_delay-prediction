// Vacant berths after charting, shown inside the live status of a running train
function berthForm(trainNo, stops) {
  const options = list => list.map(s => `<option value="${s.stationCode}" data-day="${(s.scheduledDeparture || s.scheduledArrival).slice(0, 10)}">${s.stationName}</option>`).join('');
  const ahead = stops.filter(s => s.isHalt && s.status === 'upcoming');
  if (ahead.length < 2) return '';
  return `
    <details class="berths">
      <summary>Vacant berths after charting</summary>
      <div class="berth-form" data-route="${stops.map(s => s.stationCode).join()}">
        <label>From <select id="berthFrom">${options(ahead.slice(0, -1))}</select></label>
        <label>To <select id="berthTo">${options(ahead.slice(1).reverse())}</select></label>
        <button class="btn" id="berthBtn" onclick="showBerths('${trainNo}')">Show berths</button>
      </div>
      <div id="berthResult"></div>
    </details>`;
}

async function showBerths(trainNo) {
  const from = $('berthFrom');
  const route = document.querySelector('.berth-form').dataset.route.split(',');
  const [start, end] = [route.indexOf(from.value), route.indexOf($('berthTo').value)];
  await run($('berthBtn'), $('berthResult'), 'Reading the chart...', async () => {
    if (start >= end) throw new Error('The second station must come after the first.');
    const chart = await getJSON(`/api/chart?train=${trainNo}&station=${from.value}&date=${from.selectedOptions[0].dataset.day}`);
    if (!chart.prepared) return `<p>${chart.message}</p>`;
    // A berth is useful only when it is empty for the whole trip
    const free = chart.berths.filter(b => route.includes(b.from) && route.indexOf(b.from) <= start && route.indexOf(b.to) >= end);
    const coaches = Object.groupBy(free, b => `${b.coach} · ${b.class}`);
    return `
      <p><b>${free.length} berths</b> are empty for the whole trip. Chart made ${chart.made_at.slice(0, 16)}.</p>
      ${Object.entries(coaches).map(([coach, berths]) => `
        <div class="berth-coach"><b>${coach}</b>${berths.map(b => `<span>${b.berthNo}${b.berthType.length > 1 ? ` <small>${b.berthType}</small>` : ''}</span>`).join('')}</div>`).join('')}
      <p>Berths can go quickly. Only IRCTC or the ticket examiner (TTE) can give you one.</p>`;
  });
}
