async function checkLiveStatus() {
  const input = $('liveTrainInput').value.trim();
  const trainNo = input.match(/\d{4,5}/)?.[0];
  const result = $('live-result');
  if (!trainNo) { result.innerHTML = errBox('Missing train number', 'Please enter a train number or pick a train.'); return; }
  await run($('liveBtn'), result, 'Fetching...', async () => {
    const data = await getJSON(`/live_status?train=${trainNo}`);
    saveRecent('live', `Train ${input}`, ['liveTrainInput']);
    const d = data.data || data;
    const train = d.train || {};
    const route = d.route || [];
    const currentLoc = d.currentLocation || {};
    const delay = d.delayMinutes ?? null;
    const delayText = delay === null ? '—' : delay === 0 ? '🟢 On Time' : `🔴 ${delay} min late`;
    const delayColor = delay === 0 ? '#166534' : delay > 0 ? '#991b1b' : '#166534';
    const delayBg = delay === 0 ? '#dcfce7' : delay > 0 ? '#fee2e2' : '#eff6ff';

    // Find current station name
    const currentStation = route.find(s => s.stationCode === currentLoc.stationCode);
    const currentName = currentStation?.stationName || '';

    // Build station rows
    const stationRows = route.map((s, i) => {
      const isPast = s.status === 'departed';
      const isCurrent = s.stationCode === currentLoc.stationCode;
      const isUpcoming = s.status === 'upcoming';
      const isHalt = s.isHalt;

      const schedArr = formatTime(s.scheduledArrival);
      const schedDep = formatTime(s.scheduledDeparture);
      const actArr = formatTime(s.actualArrival);
      const actDep = formatTime(s.actualDeparture);
      const delayArr = s.delayArrival ? `+${s.delayArrival}m` : '';
      const delayDep = s.delayDeparture ? `+${s.delayDeparture}m` : '';
      const platform = s.platform ? `PF ${s.platform}` : '';

      const dotColor = isCurrent ? '#2563eb' : isPast ? '#94a3b8' : '#e2e8f0';
      const lineColor = isPast ? '#94a3b8' : '#e2e8f0';
      const nameColor = isCurrent ? '#2563eb' : isPast ? '#64748b' : '#1e293b';
      const nameBold = (isCurrent || isHalt) ? '700' : '400';

      // Skip non-halt stations if not current (show as small)
      if (!isHalt && !isCurrent) {
        return `
    <div style="display:flex;align-items:stretch;gap:10px;padding:4px 0;opacity:${isPast ? 0.4 : 0.7}">
      <div style="display:flex;flex-direction:column;align-items:center;">
        <div style="width:6px;height:6px;border-radius:50%;background:${dotColor};flex-shrink:0;margin-top:4px;"></div>
        ${i < route.length - 1 ? `<div style="width:1px;flex:1;background:${lineColor};min-height:16px;"></div>` : ''}
      </div>
      <div style="flex:1;padding-bottom:2px;">
        <div style="font-size:0.75rem;color:${nameColor};">${s.stationName} <span style="color:#cbd5e1;font-size:0.68rem;">${s.stationCode}</span></div>
      </div>
      <div style="font-size:0.7rem;color:#94a3b8;text-align:right;">${schedArr !== '—' ? schedArr : schedDep}</div>
    </div>`;
      }

      return `
  <div style="display:flex;align-items:stretch;gap:10px;padding:8px 0;border-bottom:1px solid #f1f5f9;${isPast ? 'opacity:0.55' : ''}">
    <div style="display:flex;flex-direction:column;align-items:center;">
      <div style="width:${isCurrent ? 14 : 10}px;height:${isCurrent ? 14 : 10}px;border-radius:50%;background:${dotColor};border:2px solid ${isCurrent ? '#2563eb' : isPast ? '#94a3b8' : '#cbd5e1'};flex-shrink:0;${isCurrent ? 'box-shadow:0 0 0 3px #bfdbfe;' : ''}margin-top:2px;"></div>
      ${i < route.length - 1 ? `<div style="width:2px;flex:1;background:${lineColor};min-height:24px;margin:2px 0;"></div>` : ''}
    </div>
    <div style="flex:1;">
      <div style="font-size:0.88rem;font-weight:${nameBold};color:${nameColor};">
        ${s.stationName}
        ${isCurrent ? '<span style="font-size:0.65rem;background:#2563eb;color:white;padding:1px 6px;border-radius:4px;margin-left:4px;">● HERE</span>' : ''}
      </div>
      <div style="font-size:0.7rem;color:#94a3b8;margin-top:1px;">
        ${s.stationCode}${s.distance ? ' · ' + s.distance + ' km' : ''}${platform ? ' · ' + platform : ''}
      </div>
      ${(actArr || actDep) && !isUpcoming ? `<div style="font-size:0.7rem;color:#2563eb;margin-top:2px;">Actual: ${actArr} / ${actDep} ${delayArr || delayDep ? `<span style="color:#dc2626;">(${delayDep || delayArr})</span>` : ''}</div>` : ''}
    </div>
    <div style="text-align:right;flex-shrink:0;min-width:60px;">
      <div style="font-size:0.78rem;font-weight:600;color:#1e293b;">${schedArr !== '—' ? schedArr : ''}</div>
      <div style="font-size:0.72rem;color:#64748b;">${schedDep !== schedArr && schedDep !== '—' ? schedDep : ''}</div>
    </div>
  </div>`;
    }).join('');

    const updatedAt = d.lastUpdatedAt ? formatTime(d.lastUpdatedAt) : '';

    return `
  <div style="margin-top:1rem;">
    <div class="result-header">
      <div class="train-icon"><svg viewBox="0 0 24 24"><rect x="2" y="6" width="20" height="12" rx="3"/><path d="M6 18v2M18 18v2M2 11h20M8 6V4M16 6V4"/></svg></div>
      <div>
        <div class="train-name">${train.name || d.trainName || 'Train ' + trainNo}</div>
        <div class="train-meta">#${train.number || trainNo} · ${train.type || ''} · ${train.totalHalts || ''} halts</div>
      </div>
      <div class="pnr-tag" style="background:${delayBg};color:${delayColor};font-size:0.75rem;">${delayText}</div>
    </div>

    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:1rem;">
      <div style="background:#f8fafc;border-radius:8px;padding:0.7rem;">
        <div style="font-size:0.65rem;color:#94a3b8;margin-bottom:3px;">FROM</div>
        <div style="font-size:0.82rem;font-weight:700;color:#1e293b;">${train.source?.name || '—'}</div>
      </div>
      <div style="background:#f8fafc;border-radius:8px;padding:0.7rem;text-align:right;">
        <div style="font-size:0.65rem;color:#94a3b8;margin-bottom:3px;">TO</div>
        <div style="font-size:0.82rem;font-weight:700;color:#1e293b;">${train.destination?.name || '—'}</div>
      </div>
    </div>

    ${currentName ? `
    <div style="background:#eff6ff;border:1.5px solid #bfdbfe;border-radius:10px;padding:0.9rem;margin-bottom:1rem;display:flex;align-items:center;justify-content:space-between;">
      <div>
        <div style="font-size:0.65rem;color:#2563eb;font-weight:700;margin-bottom:3px;">📍 CURRENT LOCATION</div>
        <div style="font-size:1rem;font-weight:700;color:#1e293b;">${currentName}</div>
        <div style="font-size:0.72rem;color:#64748b;margin-top:2px;">Status: ${currentLoc.status || '—'}${updatedAt ? ' · Updated ' + updatedAt : ''}</div>
      </div>
      <div style="text-align:right;">
        <div style="font-size:0.65rem;color:#94a3b8;">Avg Speed</div>
        <div style="font-size:0.9rem;font-weight:700;color:#1e293b;">${train.avgSpeed || '—'} km/h</div>
      </div>
    </div>` : ''}

    <div style="font-size:0.72rem;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:0.5rem;">
      Full Route · ${route.length} stations
    </div>
    <div style="max-height:500px;overflow-y:auto;padding-right:4px;">
      ${stationRows}
    </div>
  </div>`;
  });
}
