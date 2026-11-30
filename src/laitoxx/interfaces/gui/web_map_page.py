from __future__ import annotations

DARK_TILES = "https://services.arcgisonline.com/arcgis/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"
LIGHT_TILES = "https://services.arcgisonline.com/arcgis/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
SATELLITE_TILES = "https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"

AREA_COLORS = {
    "residential": "#00ccff",
    "commercial": "#b388ff",
    "cafe": "#ffaa00",
    "shop": "#ff7eb6",
    "education": "#ffd54f",
    "health": "#ff5252",
    "religious": "#bcaaa4",
    "park": "#55ff55",
    "transport": "#90a4ae",
    "building": "#78909c",
}

PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
html, body, #map { height: 100vh; width: 100vw; margin: 0; padding: 0; background: __BG__; }
.leaflet-tooltip { background: __PANEL__; color: __TEXT__; border: 1px solid __BORDER__; box-shadow: none; }
.leaflet-popup-content-wrapper, .leaflet-popup-tip { background: __PANEL__; color: __TEXT__; }
.leak-meta { opacity: .7; font-size: 11px; }
.ltx-box { background: __PANEL__; color: __TEXT__; border: 1px solid __BORDER__; border-radius: 8px;
  padding: 8px 10px; font: 12px 'Segoe UI', sans-serif; opacity: .94; max-width: 260px; }
.ltx-row { display: flex; align-items: center; gap: 7px; margin: 3px 0; }
.ltx-row svg { width: 15px; height: 15px; flex: none; }
.ltx-legend .ltx-row { cursor: pointer; user-select: none; }
.ltx-legend .ltx-off { opacity: .35; }
.ltx-swatch { width: 11px; height: 11px; border-radius: 3px; flex: none; }
.ltx-title { font-weight: 700; margin-bottom: 4px; }
.ltx-focus { width: 18px; height: 18px; border-radius: 50%; background: __ACCENT__; border: 3px solid __STROKE__;
  box-shadow: 0 0 0 6px __ACCENT__55; }
</style></head>
<body><div id="map"></div>
<script>
var map = L.map('map', {center: [55.75, 37.62], zoom: 3, worldCopyJump: true, zoomControl: false});
L.control.zoom({position: 'bottomright'}).addTo(map);
var base = L.tileLayer('__TILES__', {maxZoom: 19, attribution: '&copy; Esri, &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, <a href="https://open-meteo.com/">Open-Meteo</a>'}).addTo(map);
var satellite = L.tileLayer('__SAT__', {maxZoom: 19, attribution: '&copy; Esri, &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, <a href="https://open-meteo.com/">Open-Meteo</a>'});
L.control.layers({'Map': base, 'Satellite': satellite}, {}, {position: 'topright'}).addTo(map);
var areaGroup = L.featureGroup().addTo(map);
var group = L.featureGroup().addTo(map);
var focusGroup = L.featureGroup().addTo(map);
var areaLayers = {};
var hidden = {};
function setPins(pins, fit) {
  group.clearLayers();
  pins.forEach(function (pin) {
    if (pin.geometry && (pin.geometry.type === 'Polygon' || pin.geometry.type === 'MultiPolygon')) {
      L.geoJSON(pin.geometry, {style: {color: pin.color, weight: 2, fillColor: pin.color,
        fillOpacity: pin.role === 'city' ? 0.22 : 0.12}}).bindTooltip(pin.label).addTo(group);
    }
    var leak = pin.role === 'leak' || pin.role === 'wifi';
    var radius = leak ? (pin.precision === 'exact' ? 7 : (pin.precision === 'street' ? 8 : 10)) : 5;
    var marker = L.circleMarker([pin.lat, pin.lon], {
      radius: radius, color: leak ? '__STROKE__' : pin.color, weight: 2, fillColor: pin.color, fillOpacity: 0.9
    });
    marker.bindTooltip(pin.label, leak ? {} : {permanent: true, direction: 'right', offset: [6, 0]});
    marker.bindPopup(pin.popup);
    marker.addTo(group);
  });
  if (fit) { fitPins(); }
}
function fitPins() {
  var bounds = L.latLngBounds([]);
  [group, focusGroup, areaGroup].forEach(function (layer) {
    if (layer.getLayers().length) { bounds.extend(layer.getBounds()); }
  });
  if (bounds.isValid()) { map.fitBounds(bounds.pad(0.2), {maxZoom: 17}); }
}
function setFocus(focus) {
  focusGroup.clearLayers();
  if (!focus) { return; }
  var icon = L.divIcon({className: '', html: '<div class="ltx-focus"></div>', iconSize: [24, 24], iconAnchor: [12, 12]});
  L.marker([focus.lat, focus.lon], {icon: icon, zIndexOffset: 1000}).bindTooltip(focus.label, {permanent: !!focus.label, direction: 'top', offset: [0, -14]})
    .bindPopup(focus.popup).addTo(focusGroup);
  map.setView([focus.lat, focus.lon], focus.zoom || 17);
}
var legend = L.control({position: 'bottomleft'});
legend.onAdd = function () { this._div = L.DomUtil.create('div', 'ltx-box ltx-legend'); this._div.style.display = 'none';
  L.DomEvent.disableClickPropagation(this._div); return this._div; };
legend.addTo(map);
function toggleCategory(name) {
  hidden[name] = !hidden[name];
  (areaLayers[name] || []).forEach(function (layer) { hidden[name] ? areaGroup.removeLayer(layer) : areaGroup.addLayer(layer); });
  renderLegend();
}
var legendData = null;
function renderLegend() {
  var div = legend._div;
  if (!legendData || !legendData.rows.length) { div.style.display = 'none'; return; }
  div.style.display = 'block';
  var html = '<div class="ltx-title">' + legendData.title + '</div>';
  legendData.rows.forEach(function (row) {
    html += '<div class="ltx-row' + (hidden[row.key] ? ' ltx-off' : '') + '" data-key="' + row.key + '">' +
      '<span class="ltx-swatch" style="background:' + row.color + '"></span><span>' + row.label + ' &middot; ' + row.count + '</span></div>';
  });
  div.innerHTML = html;
  div.querySelectorAll('.ltx-row').forEach(function (node) {
    node.onclick = function () { toggleCategory(node.getAttribute('data-key')); };
  });
}
function setArea(area) {
  areaGroup.clearLayers();
  areaLayers = {};
  legendData = area ? area.legend : null;
  if (area) {
    if (area.center) {
      var ring = L.circle([area.center.lat, area.center.lon], {radius: area.radius, color: '__ACCENT__', weight: 1,
        dashArray: '4 6', fill: false, interactive: false});
      ring.addTo(areaGroup);
    }
    area.features.forEach(function (feature) {
      var color = area.colors[feature.category] || '#78909c';
      var layer;
      if (feature.geometry.type === 'Point') {
        layer = L.circleMarker([feature.lat, feature.lon], {radius: 4, color: color, weight: 1, fillColor: color, fillOpacity: 0.95});
      } else {
        layer = L.geoJSON(feature.geometry, {style: {color: color, weight: 1.5, fillColor: color, fillOpacity: 0.35}});
      }
      layer.bindTooltip(feature.label);
      layer.bindPopup(feature.popup);
      (areaLayers[feature.category] = areaLayers[feature.category] || []).push(layer);
      if (!hidden[feature.category]) { layer.addTo(areaGroup); }
    });
  }
  renderLegend();
}
var info = L.control({position: 'topleft'});
info.onAdd = function () { this._div = L.DomUtil.create('div', 'ltx-box'); this._div.style.display = 'none'; return this._div; };
info.addTo(map);
var infoZone = '';
var infoRows = [];
function clockText() {
  if (!infoZone) { return ''; }
  try { return new Date().toLocaleTimeString([], {timeZone: infoZone, hour: '2-digit', minute: '2-digit'}) + ' (' + infoZone + ')'; }
  catch (error) { return infoZone; }
}
function renderInfo() {
  var div = info._div;
  if (!infoRows.length) { div.style.display = 'none'; return; }
  div.style.display = 'block';
  div.innerHTML = infoRows.map(function (row) {
    var text = row.clock ? (clockText() || row.text) : row.text;
    return '<div class="ltx-row">' + row.icon + '<span>' + text + '</span></div>';
  }).join('');
}
function setInfo(rows, zone) { infoRows = rows || []; infoZone = zone || ''; renderInfo(); }
setInterval(renderInfo, 30000);
var overlayGroup = L.featureGroup().addTo(map);
function setOverlays(items, fit) {
  overlayGroup.clearLayers();
  (items || []).forEach(function (item) {
    var style = {color: item.color || '__ACCENT__', weight: item.weight || 2, opacity: item.opacity || 0.95,
      dashArray: item.dash || null, fillColor: item.color || '__ACCENT__', fillOpacity: item.fill || 0.15};
    var layer = null;
    if (item.type === 'polyline') { layer = L.polyline(item.points, style); }
    else if (item.type === 'polygon') { layer = L.polygon(item.points, style); }
    else if (item.type === 'circle') { layer = L.circle(item.center, Object.assign({radius: item.radius}, style)); }
    else if (item.type === 'geojson') { layer = L.geoJSON(item.data, {style: style}); }
    else if (item.type === 'marker') {
      layer = L.circleMarker(item.center, {radius: item.radius || 6, color: '__STROKE__', weight: 2,
        fillColor: item.color || '__ACCENT__', fillOpacity: 0.95});
    }
    if (!layer) { return; }
    if (item.label) { layer.bindTooltip(item.label, item.permanent ? {permanent: true, direction: 'right'} : {}); }
    if (item.popup) { layer.bindPopup(item.popup); }
    layer.addTo(overlayGroup);
  });
  if (fit && overlayGroup.getLayers().length) { map.fitBounds(overlayGroup.getBounds().pad(0.15), {maxZoom: 16}); }
}
var tileOverlay = null;
function setTileOverlay(spec) {
  if (tileOverlay) { map.removeLayer(tileOverlay); tileOverlay = null; }
  if (!spec) { return; }
  tileOverlay = L.tileLayer(spec.url, {opacity: spec.opacity, maxNativeZoom: spec.maxNativeZoom || 9, maxZoom: 19,
    attribution: spec.attribution || ''}).addTo(map);
}
function setTileOpacity(value) { if (tileOverlay) { tileOverlay.setOpacity(value); } }
var picking = false;
function setPicking(flag) { picking = !!flag; map.getContainer().style.cursor = picking ? 'crosshair' : ''; }
map.on('click', function (event) {
  if (!picking) { return; }
  document.title = 'pick:' + event.latlng.lat.toFixed(6) + ',' + event.latlng.wrap().lng.toFixed(6) + ':' + Date.now();
});
window.laitoxxReady = true;
</script></body></html>"""
