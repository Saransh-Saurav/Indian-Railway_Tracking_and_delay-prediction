// Moving trains: small icons whose estimated positions come from /api/map/trains
export const TRAIN_KINDS = [
  { name: 'Vande & Amrit Bharat', color: '#f97316', types: ['T18'] },
  { name: 'Rajdhani & Shatabdi', color: '#ef4444', types: ['RAJ', 'SHT'] },
  { name: 'Superfast', color: '#3b82f6', types: ['SF'] },
  { name: 'Express', color: '#14b8a6', types: ['EXP'] },
  { name: 'Passenger', color: '#22c55e', types: ['PASS'] },
  { name: 'Other special', color: '#ec4899', types: ['PRM', 'GRB'] },
];
const REFRESH = 60000; // each reply holds positions for now and one minute later

function draw(width, height, paint) {
  const canvas = Object.assign(document.createElement('canvas'), { width, height });
  const pen = canvas.getContext('2d');
  const box = (color, x, y, w, h, radius) => {
    pen.fillStyle = color;
    pen.beginPath();
    pen.roundRect(x, y, w, h, radius);
    pen.fill();
  };
  paint(box);
  return pen.getImageData(0, 0, width, height);
}

// Zoomed out: a train seen from above, pointing up so that it can be turned to its direction
const topView = color => draw(20, 44, box => {
  box('#0b1220', 0, 0, 20, 44, [10, 10, 4, 4]);
  box(color, 2, 2, 16, 40, [8, 8, 3, 3]);
  box('#e0f2fe', 5, 7, 10, 6, 3);
  box('rgba(255,255,255,0.45)', 8, 18, 4, 20, 2);
});

// Zoomed in: a round badge with the front of a train
const badge = color => draw(56, 56, box => {
  box('#ffffff', 0, 0, 56, 56, 28);
  box(color, 3, 3, 50, 50, 25);
  box('#ffffff', 16, 11, 24, 29, [9, 9, 5, 5]);
  box(color, 20, 17, 16, 10, 2);
  box(color, 20, 31, 5, 5, 2.5);
  box(color, 31, 31, 5, 5, 2.5);
  box('#ffffff', 17, 42, 5, 4, 1);
  box('#ffffff', 34, 42, 5, 4, 1);
  box('#ffffff', 14, 46, 28, 2, 1);
});

function bearing([, , lng1, lat1, lng2, lat2]) {
  return Math.atan2((lng2 - lng1) * Math.cos(lat1 * Math.PI / 180), lat2 - lat1) * 180 / Math.PI;
}

export function addTrains(map, onCount) {
  const kindOf = {};
  TRAIN_KINDS.forEach(({ color, types }, i) => {
    map.addImage(`top-${i}`, topView(color), { pixelRatio: 2 });
    map.addImage(`badge-${i}`, badge(color), { pixelRatio: 2 });
    types.forEach(t => { kindOf[t] = i; });
  });
  map.addSource('trains', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  map.addLayer({ // a ring around the chosen train
    id: 'train-ring', type: 'circle', source: 'trains', filter: ['==', ['get', 'code'], ''],
    paint: { 'circle-radius': 15, 'circle-color': 'rgba(255,255,255,0.35)', 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2.5 },
  });
  map.addLayer({
    id: 'trains', type: 'symbol', source: 'trains',
    layout: {
      'icon-image': ['step', ['zoom'], ['concat', 'top-', ['get', 'kind']], 7.5, ['concat', 'badge-', ['get', 'kind']]],
      'icon-size': ['interpolate', ['linear'], ['zoom'], 4, 0.45, 7.4, 0.9, 7.5, 0.75, 11, 1],
      'icon-rotate': ['step', ['zoom'], ['get', 'bearing'], 7.5, 0],
      'icon-allow-overlap': true,
      'text-field': ['step', ['zoom'], '', 8.5, ['get', 'code']],
      'text-font': ['Noto Sans Regular'], 'text-size': 11, 'text-offset': [0, -1.6], 'text-optional': true,
    },
    paint: { 'text-color': '#ffffff', 'text-halo-color': '#0b1220', 'text-halo-width': 1.5 },
  });

  let rows = [], loaded = 0;
  function move() {
    const share = Math.min((Date.now() - loaded) / REFRESH, 1.5);
    map.getSource('trains').setData({
      type: 'FeatureCollection',
      features: rows.map(r => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [r[2] + (r[4] - r[2]) * share, r[3] + (r[5] - r[3]) * share] },
        properties: { code: r[0], kind: kindOf[r[1]], bearing: bearing(r) },
      })),
    });
  }
  async function load() {
    if (document.hidden && loaded) return;
    const reply = await fetch('/api/map/trains');
    if (!reply.ok) return; // keep the last positions and try again in a minute
    rows = await reply.json();
    loaded = Date.now();
    onCount(rows.length);
    move();
  }
  setInterval(() => load().catch(() => {}), REFRESH);
  // Zoomed out, a train barely moves in a minute, so only the closer views need steady updates
  setInterval(() => { if (!document.hidden && !map.isMoving() && map.getZoom() > 8) move(); }, 1000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) load().catch(() => {}); });
  return load();
}
