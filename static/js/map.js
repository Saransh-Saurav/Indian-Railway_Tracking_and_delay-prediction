import * as maplibregl from 'https://cdn.jsdelivr.net/npm/maplibre-gl@6.23.1/dist/maplibre-gl.mjs';

const $ = id => document.getElementById(id);
const getData = async url => (await fetch(url)).json();
const point = ([lng, lat], properties) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [lng, lat] }, properties });
const lines = coordinates => ({ type: 'Feature', properties: {}, geometry: { type: 'MultiLineString', coordinates } });
const collection = features => ({ type: 'FeatureCollection', features });

const map = new maplibregl.Map({
  container: 'map',
  style: 'https://tiles.openfreemap.org/styles/dark',
  bounds: [[67, 6], [98, 37.5]],
  fitBoundsOptions: { padding: { top: 90, bottom: 40, left: 20, right: 20 } },
  minZoom: 3,
  attributionControl: {
    compact: true,
    customAttribution: 'Stations: <a href="https://www.wikidata.org/">Wikidata</a> | Borders: <a href="https://github.com/datameet/maps">DataMeet India community</a> (CC BY 4.0)',
  },
});
map.addControl(new maplibregl.NavigationControl(), 'bottom-right');
map.addControl(new maplibregl.GeolocateControl(), 'bottom-right');

const stations = getData('/api/map/stations').then(rows => new Map(
  rows.map(([code, name, lng, lat, trains, estimated]) => [code, { code, name, lng, lat, trains, estimated }])));

// ── Map layers, from bottom to top ──────────────────────────────
const FONT = ['Noto Sans Regular'];
const byZoom = (...stops) => ['interpolate', ['linear'], ['zoom'], ...stops];

function addBackground() {
  const layers = map.getStyle().layers;
  // This map's own borders and state names are replaced by India's official ones below
  layers.filter(l => l.id.startsWith('boundary') || l.id === 'place_state').forEach(l => map.removeLayer(l.id));
  const places = layers.filter(l => l.id.startsWith('place_') && l.id !== 'place_state');
  places.forEach(({ id }) => {
    map.setLayoutProperty(id, 'text-field', ['coalesce', ['get', 'name_en'], ['get', 'name']]);
    map.setPaintProperty(id, 'text-color', '#d1d5db');
  });
  map.addSource('satellite', {
    type: 'raster', tileSize: 256, maxzoom: 14,
    tiles: ['https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg'],
    attribution: '<a href="https://cloudless.eox.at">EOxCloudless</a> by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2016 &amp; 2017)',
  });
  map.addLayer({ id: 'satellite', type: 'raster', source: 'satellite', paint: { 'raster-brightness-max': 0.75 } }, places[0].id);
}

function addBorders() {
  map.addSource('borders', { type: 'geojson', data: '/api/map/borders' });
  const border = (id, kind, paint) => map.addLayer({
    id, type: 'line', source: 'borders', filter: ['==', ['get', 'kind'], kind], layout: { 'line-join': 'round' }, paint,
  });
  border('state-border', 'state', { 'line-color': '#f8fafc', 'line-opacity': 0.8, 'line-width': byZoom(4, 1.2, 8, 2) });
  border('country-glow', 'country', { 'line-color': '#000000', 'line-opacity': 0.5, 'line-width': byZoom(4, 5, 8, 8) });
  border('country-border', 'country', { 'line-color': '#ffffff', 'line-width': byZoom(4, 2, 8, 3.5) });
  map.addLayer({
    id: 'state-names', type: 'symbol', source: 'borders', minzoom: 4.5, maxzoom: 8, filter: ['==', ['get', 'kind'], 'name'],
    layout: { 'text-field': ['upcase', ['get', 'name']], 'text-font': FONT, 'text-size': 11, 'text-letter-spacing': 0.1 },
    paint: { 'text-color': '#fde68a', 'text-halo-color': '#0b1220', 'text-halo-width': 1.5 },
  });
}

async function addRailways() {
  // Zoomed out: straight links between stations. Zoomed in: the real tracks from the background map
  map.addSource('network', { type: 'geojson', data: lines(await getData('/api/map/network')) });
  map.addLayer({
    id: 'network', type: 'line', source: 'network', maxzoom: 9,
    paint: { 'line-color': '#fbbf24', 'line-opacity': 0.6, 'line-width': byZoom(4, 0.6, 9, 1.5) },
  });
  map.addLayer({
    id: 'tracks', type: 'line', source: 'openmaptiles', 'source-layer': 'transportation', minzoom: 9,
    filter: ['==', ['get', 'class'], 'rail'],
    paint: { 'line-color': '#fbbf24', 'line-opacity': 0.8, 'line-width': byZoom(9, 1.2, 14, 2.5) },
  });
  map.addSource('route', { type: 'geojson', data: collection([]) });
  map.addLayer({
    id: 'route', type: 'line', source: 'route', layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': '#f43f5e', 'line-width': byZoom(4, 3, 10, 5) },
  });
}

async function addStations() {
  map.addSource('stations', {
    type: 'geojson', data: collection([...(await stations).values()].map(s => point([s.lng, s.lat], { ...s }))),
  });
  // Zoomed out, show only stations with many trains. Zooming in reveals the rest
  const busyEnough = ['>=', ['get', 'trains'], ['step', ['zoom'], 150, 5, 80, 6, 40, 7, 15, 8, 0]];
  map.addLayer({
    id: 'stations', type: 'circle', source: 'stations', filter: busyEnough,
    paint: {
      'circle-color': '#38bdf8', 'circle-stroke-color': '#0b1220', 'circle-stroke-width': 1,
      'circle-radius': ['interpolate', ['linear'], ['get', 'trains'], 0, 3, 100, 4, 400, 7],
    },
  });
  map.addSource('stops', { type: 'geojson', data: collection([]) });
  map.addLayer({
    id: 'stops', type: 'circle', source: 'stops',
    paint: { 'circle-radius': 5, 'circle-color': '#ffffff', 'circle-stroke-color': '#f43f5e', 'circle-stroke-width': 2.5 },
  });
  const names = (id, source, extra) => map.addLayer({
    id, type: 'symbol', source, ...extra,
    layout: { 'text-field': ['get', 'name'], 'text-font': FONT, 'text-size': 11, 'text-offset': [0, 1], 'text-anchor': 'top' },
    paint: { 'text-color': '#e0f2fe', 'text-halo-color': '#0b1220', 'text-halo-width': 1.5 },
  });
  names('station-names', 'stations', { minzoom: 8, filter: busyEnough });
  names('stop-names', 'stops', { maxzoom: 8 });
  map.addLayer({
    id: 'selected', type: 'circle', source: 'stations', filter: ['==', ['get', 'code'], ''],
    paint: { 'circle-radius': 13, 'circle-opacity': 0, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 3 },
  });
  for (const layer of ['stations', 'stops']) {
    map.on('mouseenter', layer, () => { map.getCanvas().style.cursor = 'pointer'; });
    map.on('mouseleave', layer, () => { map.getCanvas().style.cursor = ''; });
  }
  map.on('click', e => {
    const [hit] = map.queryRenderedFeatures(e.point, { layers: ['stops', 'stations'] });
    if (hit) showStation(hit.properties.code);
  });
}

// ── The card for a chosen station or train ──────────────────────
let current; // ignores a slow reply when something else has been chosen since

function element(tag, text, properties) {
  return Object.assign(document.createElement(tag), { textContent: text }, properties);
}

function showCard(title, info, links) {
  $('cardTitle').textContent = title;
  $('cardInfo').textContent = info;
  $('cardLinks').replaceChildren(...links.map(([text, href]) => element('a', text, { href })));
  $('cardList').replaceChildren();
  $('card').hidden = false;
}

function row(title, side, detail, onclick) {
  const button = element('button', '', { onclick });
  button.append(element('span', title), element('span', side), element('small', detail));
  return button;
}

const select = code => map.setFilter('selected', ['==', ['get', 'code'], code]);
const clock = minutes => new Date(minutes * 60000).toISOString().slice(11, 16);

function clearRoute() {
  map.getSource('route').setData(collection([]));
  map.getSource('stops').setData(collection([]));
}

async function showStation(code, fly) {
  current = code;
  await ready;
  const station = (await stations).get(code);
  if (!station) return showCard(code, 'The position of this station is not known.', []);
  select(code);
  if (fly) map.flyTo({ center: [station.lng, station.lat], zoom: 11 });
  showCard(`${station.name} (${code})`,
    `${station.trains} trains in the timetable${station.estimated ? ' · Approximate position' : ''}`,
    [['Trains from here', `/?from=${code}`], ['Trains to here', `/?to=${code}`]]);
  const trains = await getData(`/api/stations/${code}/trains`);
  if (current !== code) return;
  $('cardList').replaceChildren(...trains.map(t =>
    row(`${t.code} ${t.name}`, t.time === null ? '' : clock(t.time), t.route, () => showTrain(t.code))));
}

async function showTrain(number) {
  current = number;
  await ready;
  const [route, places] = await Promise.all([getData(`/api/trains/${number}/route`), stations]);
  if (current !== number) return;
  select('');
  clearRoute();
  if (route.error) return showCard(number, route.error, []);
  const { stops, line } = route;
  showCard(`${number} ${route.name}`, `${stops.length} stops · ${stops.at(-1).km} km`, [['Live status', `/?train=${number}`]]);
  $('cardList').replaceChildren(...stops.map(s => {
    const time = s.depart ?? s.arrive;
    return row(s.name, clock(time), `Day ${Math.floor(time / 1440) + 1} · ${s.km} km`, () => showStation(s.code, true));
  }));
  if (!line.length) return;
  map.getSource('route').setData(lines([line]));
  map.getSource('stops').setData(collection(stops.filter(s => places.has(s.code)).map(s => {
    const { lng, lat } = places.get(s.code);
    return point([lng, lat], { code: s.code, name: s.name });
  })));
  const wide = innerWidth > 720;
  map.fitBounds(line.reduce((box, p) => box.extend(p), new maplibregl.LngLatBounds(line[0], line[0])),
    { padding: { top: wide ? 100 : 420, bottom: 60, left: wide ? 370 : 40, right: 80 } });
}

$('closeCard').onclick = () => {
  current = null;
  $('card').hidden = true;
  select('');
  clearRoute();
};

$('layerButton').onclick = ({ currentTarget }) => {
  const show = currentTarget.getAttribute('aria-pressed') !== 'true';
  currentTarget.setAttribute('aria-pressed', show);
  map.setLayoutProperty('satellite', 'visibility', show ? 'visible' : 'none');
};

const ready = map.once('load').then(async () => {
  addBackground();
  addBorders();
  await addRailways();
  await addStations();
});

autocomplete('mapSearch', 'mapSearchList', '/api/search', {
  onPick: item => ('route' in item ? showTrain(item.code) : showStation(item.code, true)),
});
