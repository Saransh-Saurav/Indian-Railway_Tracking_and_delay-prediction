import * as maplibregl from 'https://cdn.jsdelivr.net/npm/maplibre-gl@6.23.1/dist/maplibre-gl.mjs';

const $ = id => document.getElementById(id);
const INDIA = [[67, 6], [98, 37]];

const map = new maplibregl.Map({
  container: 'map',
  style: 'https://tiles.openfreemap.org/styles/dark',
  bounds: INDIA,
  fitBoundsOptions: { padding: 20 },
  minZoom: 3,
  attributionControl: { compact: true, customAttribution: 'Stations: <a href="https://www.wikidata.org/">Wikidata</a>' },
});
map.addControl(new maplibregl.NavigationControl(), 'bottom-right');
map.addControl(new maplibregl.GeolocateControl(), 'bottom-right');

const stations = fetch('/api/map/stations').then(r => r.json()).then(rows => new Map(
  rows.map(([code, name, lng, lat, trains, estimated]) => [code, { code, name, lng, lat, trains, estimated }])));

const toGeoJSON = list => ({
  type: 'FeatureCollection',
  features: list.map(s => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [s.lng, s.lat] }, properties: s })),
});

function addSatellite() {
  // Borders are drawn differently by different countries, so the map leaves them out
  map.getStyle().layers.filter(l => l.id.startsWith('boundary_country')).forEach(l => map.removeLayer(l.id));
  map.addSource('satellite', {
    type: 'raster', tileSize: 256, maxzoom: 14,
    tiles: ['https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg'],
    attribution: '<a href="https://cloudless.eox.at">EOxCloudless</a> by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2016 &amp; 2017)',
  });
  map.addLayer({ id: 'satellite', type: 'raster', source: 'satellite', paint: { 'raster-brightness-max': 0.75 } }, 'boundary_state');
  map.addLayer({
    id: 'tracks', type: 'line', source: 'openmaptiles', 'source-layer': 'transportation',
    filter: ['==', ['get', 'class'], 'rail'],
    paint: { 'line-color': '#fbbf24', 'line-opacity': 0.8, 'line-width': ['interpolate', ['linear'], ['zoom'], 7, 0.8, 14, 2.5] },
  });
  // English names only, in a colour that is readable over a satellite picture
  map.getStyle().layers.filter(l => l.id.startsWith('place_')).forEach(({ id }) => {
    map.setLayoutProperty(id, 'text-field', ['coalesce', ['get', 'name_en'], ['get', 'name']]);
    map.setPaintProperty(id, 'text-color', '#d1d5db');
  });
}

async function addStations() {
  map.addSource('stations', { type: 'geojson', data: toGeoJSON([...(await stations).values()]) });
  // Zoomed out, show only stations with many trains. Zooming in reveals the rest
  const busyEnough = ['>=', ['get', 'trains'], ['step', ['zoom'], 150, 5, 80, 6, 40, 7, 15, 8, 0]];
  map.addLayer({
    id: 'stations', type: 'circle', source: 'stations', filter: busyEnough,
    paint: {
      'circle-color': '#38bdf8', 'circle-stroke-color': '#0b1220', 'circle-stroke-width': 1,
      'circle-radius': ['interpolate', ['linear'], ['get', 'trains'], 0, 3.5, 100, 5, 400, 8],
    },
  });
  map.addLayer({
    id: 'station-names', type: 'symbol', source: 'stations', minzoom: 8, filter: busyEnough,
    layout: {
      'text-field': ['get', 'name'], 'text-font': ['Noto Sans Regular'], 'text-size': 11,
      'text-offset': [0, 1], 'text-anchor': 'top', 'symbol-sort-key': ['-', ['get', 'trains']],
    },
    paint: { 'text-color': '#e0f2fe', 'text-halo-color': '#0b1220', 'text-halo-width': 1.5 },
  });
  map.addLayer({
    id: 'selected', type: 'circle', source: 'stations', filter: ['==', ['get', 'code'], ''],
    paint: { 'circle-radius': 13, 'circle-opacity': 0, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 3 },
  });
  map.on('click', 'stations', e => showStation(e.features[0].properties));
  map.on('mouseenter', 'stations', () => { map.getCanvas().style.cursor = 'pointer'; });
  map.on('mouseleave', 'stations', () => { map.getCanvas().style.cursor = ''; });
}

function showStation(station) {
  $('stationName').textContent = `${station.name} (${station.code})`;
  $('stationInfo').textContent = `${station.trains} trains in the timetable${station.estimated ? ' · Approximate position' : ''}`;
  $('fromLink').href = `/?from=${station.code}`;
  $('toLink').href = `/?to=${station.code}`;
  $('stationCard').hidden = false;
  map.setFilter('selected', ['==', ['get', 'code'], station.code]);
}

$('closeCard').onclick = () => {
  $('stationCard').hidden = true;
  map.setFilter('selected', ['==', ['get', 'code'], '']);
};

$('layerButton').onclick = ({ currentTarget }) => {
  const show = currentTarget.getAttribute('aria-pressed') !== 'true';
  currentTarget.setAttribute('aria-pressed', show);
  map.setLayoutProperty('satellite', 'visibility', show ? 'visible' : 'none');
};

const ready = map.once('load').then(() => { addSatellite(); return addStations(); });

autocomplete('mapSearch', 'mapSearchList', '/api/stations', {
  onPick: async ({ code, name }) => {
    await ready;
    const station = (await stations).get(code);
    if (!station) {
      $('stationName').textContent = `${name} (${code})`;
      $('stationInfo').textContent = 'The position of this station is not known.';
      $('stationCard').hidden = false;
      return;
    }
    showStation(station);
    map.flyTo({ center: [station.lng, station.lat], zoom: 12 });
  },
});
