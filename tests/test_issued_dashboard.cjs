const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = process.env.PERMIT_REPO_ROOT || path.resolve(__dirname, '..');

async function dashboard(records, hash = '', realGeography = false) {
  class Node {
    constructor(tag = 'div') { this.tagName = tag.toUpperCase(); this.children = []; this.events = {}; this.dataset = {}; this.value = ''; this.style = {}; }
    set textContent(value) { this.text = String(value); this.children = []; }
    get textContent() { return (this.text || '') + this.children.map(child => typeof child === 'object' ? child.textContent : String(child)).join(''); }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.text = ''; this.children = children; }
    setAttribute(name, value) { this[name] = value; }
    removeAttribute(name) { delete this[name]; }
    classList = {add() {}, remove() {}};
    scrollIntoView() {}
    focus() { this.events.focus(); }
    select() {}
    addEventListener(type, listener) { this.events[type] = listener; }
  }
  const nodes = new Map();
  const get = id => { if (!nodes.has(id)) nodes.set(id, new Node()); return nodes.get(id); };
  get('sort').value = 'newest';
  const geographic = {city: '', enabled: false, records: [], clear() { this.city = ''; }, setRecords(value) { this.records = value; }, matches(record) { return !this.city || record.city === this.city; }};
  const window = {location: {hash}, addEventListener() {}};
  let details, exported;
  const context = vm.createContext({window, document: {getElementById: get, createElement: tag => new Node(tag)}, URL, Intl, Blob,
    PermitGeography: {mount: () => { geographic.enabled = true; return geographic; }},
    fetch: async url => ({ok: true, json: async () => url === 'data/permits.json'
      ? {generated_at: '2026-12-12T12:00:00Z', permits: records} : {generated_at: '2026-12-12T12:00:00Z', sources: []}})});
  vm.runInContext(fs.readFileSync(path.join(root, 'dashboard-assets/permit-ui-v1.js'), 'utf8'), context);
  context.PermitUI = {...window.PermitUI, installDetails: getter => { details = getter; }, downloadCsv: (filename, headers, rows) => { exported = {filename, headers, rows}; }};
  if (realGeography) {
    for (const id of ['city-filter', 'county-filter']) get(id).id = id;
    vm.runInContext(fs.readFileSync(path.join(root, 'dashboard-assets/permit-geography-v1.js'), 'utf8'), context);
    context.PermitGeography = window.PermitGeography;
  }
  vm.runInContext(fs.readFileSync(path.join(root, 'dashboard-assets/issued-dashboard-v1.js'), 'utf8'), context);
  await new Promise(resolve => setImmediate(resolve));
  return {get, geographic, details: key => details(key), exported: () => exported, fire(id, type = 'click') { get(id).events[type](); }};
}

function permit(index, overrides = {}) {
  const number = 'P26-' + String(index).padStart(5, '0');
  return {key: 'TEST:' + number, issuer: index % 2 ? 'Issuer B' : 'Issuer A', state: 'NV', jurisdiction: 'Test',
    permit_number: number, permit_id: number, record_kind: 'building_permit', stage: 'issued', issued_flag: true,
    issue_date: '2026-12-11', issued_date: '2026-12-11', classification: 'SINGLE_FAMILY', address: 'Test address ' + index,
    city: index % 2 ? 'Town B' : 'Town A', description: 'Published description '.repeat(30), valuation: null, units: 0,
    source_url: 'https://services1.arcgis.com/F1v0ufATbBQScMtY/arcgis/rest/services/OpenData_Building_Permits_/FeatureServer/0/query?' + new URLSearchParams({where: "APNO = '" + number + "'"}),
    first_observed_at: '2026-12-11', last_observed_at: '2026-12-12', revisions: [{field: 'description', previous: null}], ...overrides};
}

function nodesOf(node, tag) { return [node, ...node.children.filter(child => typeof child === 'object').flatMap(child => nodesOf(child, tag))].filter(child => !tag || child.tagName === tag.toUpperCase()); }

test('every matching permit is accessible across pages, and counts, filters and export use the complete result', async () => {
  const overrides = [
    {valuation: 123.45}, {classification: 'MULTIFAMILY', valuation: 0},
    {classification: 'COMMERCIAL'}, {classification: 'RESIDENTIAL', valuation: '2.30'},
  ];
  const issued = Array.from({length: 55}, (_, index) => permit(index, overrides[index]));
  const input = [...issued, permit(56, {record_kind: 'planning', stage: 'application'}), permit(57, {issued_flag: false})];
  const b = await dashboard(input);
  assert.match(b.get('published').textContent, /55 published issued permits/);
  assert.match(b.get('published').textContent, /2 other published records/);
  assert.match(b.get('count').textContent, /55 matching issued permits · Showing 1–25/);
  assert.equal(b.get('matching').textContent, '55');
  assert.equal(b.get('single-family').textContent, '52');
  assert.equal(b.get('multifamily').textContent, '1');
  assert.equal(b.get('commercial').textContent, '1');
  assert.equal(b.get('other-type').textContent, '1');
  assert.equal(b.get('other-type-label').textContent, 'Other residential');
  assert.equal(b.get('valuation').textContent, '$125.75');
  assert.equal(b.get('valuation-coverage').textContent, 'Value reported for 3 of 55 records');
  assert.match(b.get('updated').textContent, /MST/);
  assert.equal(b.get('updated').datetime, '2026-12-12T12:00:00Z');
  const ids = [];
  for (let page = 0; page < 3; page++) {
    ids.push(...b.get('records').children.map(row => row.dataset.permitKey));
    if (page < 2) b.fire('next');
  }
  assert.equal(new Set(ids).size, 55);
  assert.deepEqual([...ids].sort(), issued.map(record => record.key).sort());
  assert.match(b.get('count').textContent, /Showing 51–55/);
  assert.equal(b.get('valuation').textContent, '$125.75');
  b.fire('export');
  assert.equal(b.exported().rows.length, 55);
  const idColumn = b.exported().headers.indexOf('key');
  assert.deepEqual(Array.from(b.exported().rows, row => row[idColumn]).sort(), issued.map(record => record.key).sort());
  b.get('issuer').value = 'Issuer B'; b.fire('issuer', 'input');
  assert.match(b.get('count').textContent, /27 matching issued permits · Showing 1–25/);
  assert.equal(b.get('valuation').textContent, '$2.30');
  assert.equal(b.get('valuation-coverage').textContent, 'Value reported for 2 of 27 records');
  b.get('search').value = 'no record matches this'; b.fire('search', 'input');
  assert.match(b.get('count').textContent, /0 matching issued permits · Showing 0–0/);
  if (b.geographic.enabled) b.geographic.city = 'Town B'; b.get('period').value = 'custom'; b.get('start').value = '2026-12-10';
  b.fire('show-all');
  assert.equal(b.get('issuer').value, ''); assert.equal(b.get('search').value, ''); assert.equal(b.get('start').value, '');
  assert.equal(b.geographic.city, '');
  assert.match(b.get('count').textContent, /55 matching issued permits · Showing 1–25/);
  const original = issued[0], detail = b.details(original.key);
  assert.equal(detail.collectedRecord, original);
  assert.equal(detail.description, original.description);
  assert.equal(detail.evidenceUrl, original.source_url);
  const row = b.get('records').children.find(row => row.dataset.permitKey === original.key);
  const links = nodesOf(row, 'a');
  assert.equal(links.find(link => link.textContent === original.permit_number).href, original.source_url);
  assert.equal(links.find(link => link.textContent === 'View details').href, '#permit/' + encodeURIComponent(original.key));
});

test('unmatched record IDs and unsafe links never masquerade as the official permit', async () => {
  const wrong = permit(1, {source_url: permit(2).source_url});
  const unsafe = permit(3, {source_url: 'javascript:alert(1)'});
  const signed = permit(4, {source_url: 'https://agency.example/report?AuthToken=secret'});
  const b = await dashboard([wrong, unsafe, signed]);
  for (const record of [wrong, unsafe, signed]) {
    const row = b.get('records').children.find(item => item.dataset.permitKey === record.key);
    assert.equal(nodesOf(row, 'a').filter(link => link.href.startsWith('http')).length, 0);
    assert.equal(b.details(record.key).evidenceUrl, null);
  }
});

test('stored report, dataset, and manual-search links retain their original evidence URL and accurate label', async () => {
  const name = path.basename(root);
  const snapshot = JSON.parse(fs.readFileSync(path.join(root, 'data/permits.json'), 'utf8')).permits;
  const checks = name.startsWith('Montana') ? [['Billings', 'Open official report'], ['Kalispell', 'Open official record']]
    : name.startsWith('New_Mexico') ? [['Rio Rancho', 'Open official report'], ['Albuquerque', 'Open official dataset']]
    : name.startsWith('California') ? [['San Diego', 'Open official dataset'], ['Irvine', 'Search official permits']]
    : name.startsWith('Arizona') ? [['Maricopa County', 'Open official workbook'], ['Scottsdale', 'Open official record']]
    : [];
  const b = await dashboard(snapshot);
  for (const [issuer, label] of checks) {
    const records = snapshot.filter(record => record.issuer === issuer);
    assert.ok(records.length, issuer + ' published evidence fixture');
    for (const record of records) {
      const detail = b.details(record.key);
      assert.equal(detail.evidenceUrl, record.source_url, record.key);
      assert.equal(detail.evidenceLabel, label, record.key);
      assert.equal(detail.collectedRecord, record);
    }
  }
  assert.equal(new Set(snapshot.map(record => record.key)).size, snapshot.length);
});

test('direct legacy hashes open only the requested disclosure', async () => {
  const b = await dashboard([permit(1)], '#subscriptions');
  assert.equal(b.get('subscriptions').open, true);
  assert.equal(b.get('coverage').open, undefined);
  assert.equal(b.get('collector-health').open, undefined);
  assert.equal(b.get('downloads').open, undefined);
});

function locationInput(b, name) {
  const host = b.get(name + '-filter');
  const [input, clear] = host.children[1].children;
  const [list, status] = host.children[2].children;
  const key = key => input.events.keydown({key, preventDefault() {}});
  function search(value) { input.value = value; input.events.input(); }
  function choose(value) { search(value); key('ArrowDown'); key('Enter'); }
  return {input, clear, list, status, key, search, choose};
}

function checkExport(b, records) {
  b.fire('export');
  const output = b.exported();
  const keys = Array.from(output.rows, row => row[output.headers.indexOf('key')]);
  assert.deepEqual(keys.sort(), records.map(record => record.key).sort());
  assert.ok(b.get('count').textContent.startsWith(records.length.toLocaleString() + ' matching issued permit'));
}

test('searchable locations preserve unknowns, join filters and export all pages', async () => {
  const rows = JSON.parse(fs.readFileSync(path.join(root, 'data/permits.json'))).permits;
  const b = await dashboard(rows, '', true);
  const county = locationInput(b, 'county'), city = locationInput(b, 'city');
  checkExport(b, rows);
  assert.match(b.get('location-coverage').textContent, /lack a county/);
  county.choose('dona ana');
  assert.equal(county.input.value, 'Doña Ana County');
  const countyRows = rows.filter(row => row.county === 'Doña Ana County');
  assert.ok(countyRows.length > 25);
  checkExport(b, countyRows);
  city.choose('Las Cruces');
  assert.equal(city.input.value, 'Las Cruces');
  const cityRows = countyRows.filter(r => r.city === 'Las Cruces' ||
    (!r.city && r.issuer === 'Las Cruces' && r.source_name === 'City of Las Cruces, Information Services BuildingPermits'));
  checkExport(b, cityRows);
  assert.ok(cityRows.some(r => r.permit_id === '26RB0506698' && r.issue_date === '2026-12-04'));
  city.clear.events.click();
  county.clear.events.click();
  city.choose('Albuq');
  const abq = rows.filter(row => row.city === 'Albuquerque');
  assert.ok(abq.some(r => r.permit_id === 'BPR-2026-01052' && r.issue_date === '2026-12-02'));
  checkExport(b, abq);
  b.get('issuer').value = 'Santa Fe';
  b.fire('issuer', 'input');
  assert.ok(b.get('export').disabled);
  b.fire('show-all');
  assert.equal(city.input.value, '');
  checkExport(b, rows);
  county.choose('Santa Fe');
  city.choose('Santa Fe');
  checkExport(b, rows.filter(r => r.city === 'Santa Fe' && r.county === 'Santa Fe County'));
  county.choose('San Juan');
  assert.equal(city.input.value, '');
  checkExport(b, rows.filter(r => r.county === 'San Juan County'));
  b.fire('show-all');
  assert.equal(county.input.value, '');
  checkExport(b, rows);
});

test('same city name remains distinct across counties and an absent county', async () => {
  const rows = ['West', 'East', null].map((county, i) => permit(i, {county, city: 'Town'}));
  const b = await dashboard(rows, '', true);
  const city = locationInput(b, 'city');
  city.search('Town');
  assert.equal(city.list.children.length, 3);
  city.choose('TownEast');
  checkExport(b, [rows[1]]);
  city.search('not present');
  city.key('Escape');
  checkExport(b, [rows[1]]);
  city.clear.events.click();
  checkExport(b, rows);
});

test('only the reviewed City layer can supply Las Cruces when the reported city is missing', async () => {
  const agency = {issuer: 'Las Cruces', city: null, county: 'Doña Ana County', state: 'NM'};
  const records = [permit(1, {...agency, source_name: 'City of Las Cruces, Information Services BuildingPermits'}),
    permit(2, {...agency, source_name: 'Unverified'}), permit(3, {...agency, city: 'Other city'})];
  const b = await dashboard(records, '', true);
  locationInput(b, 'city').choose('Las Cruces');
  checkExport(b, [records[0]]);
  assert.equal(b.exported().rows[0][b.exported().headers.indexOf('city')], null);
  assert.equal(b.details(records[0].key).collectedRecord.city, null);
});
