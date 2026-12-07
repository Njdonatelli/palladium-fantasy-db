import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { CompendiumStore } from '../server/compendium_store.ts';
import { createCompendiumServer } from '../server/http_server.ts';
import {
  bboxAreaSqMi,
  bboxContains,
  bboxIntersects,
  computeQuadCode,
  computeRepresentativeScale,
  degreesToMiles,
  distanceBetweenMiles,
  formatCoords,
  formatDMS,
  milesToDegrees,
  normalizeBBox,
  pointInBBox,
  queryMapsByArea,
  queryMapsByPoint,
} from '../web/src/utils/palladiumCoords.ts';
import { locationToHash, parseHashToLocation } from '../web/src/utils/navigationHistory.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');
const LIVE_DB_PATH = path.join(PROJECT_ROOT, 'data', 'palladium_fantasy.db');
const PUBLIC_DATA_DIR = path.join(PROJECT_ROOT, 'web', 'public', 'data');

test('palladiumCoords: PCRS-1 conversions, DMS formatting, quad codes, and travel caliper', () => {
  assert.equal(milesToDegrees(60), 1);
  assert.equal(degreesToMiles(5), 300);
  assert.equal(formatDMS(0, 'lat'), "00°00'N");
  assert.equal(formatDMS(0, 'lon'), "00°00'E");
  assert.equal(formatDMS(744, 'lat'), "12°24'N");
  assert.equal(formatDMS(-645, 'lon'), "10°45'W");
  assert.equal(formatDMS(Number.NaN, 'lat'), '—');

  assert.equal(computeQuadCode(600, 600), 'Q-N10-E10');
  assert.equal(computeQuadCode(-301, -301), 'Q-S10-W10');
  assert.equal(computeQuadCode(0, 0, 'world'), 'Q-WORLD');
  assert.equal(computeQuadCode(0, 0, 'extradimensional'), 'Q-PLANAR');

  const c = formatCoords(300, -600);
  assert.equal(c.dms, "10°00'S, 05°00'E");
  assert.equal(c.quad, 'Q-S10-E05');

  // Bearing & travel time math
  const north = distanceBetweenMiles(0, 0, 0, 240);
  assert.equal(Math.round(north.miles), 240);
  assert.equal(Math.round(north.bearingDeg), 0);
  assert.equal(north.cardinal, 'N');
  assert.equal(north.daysFoot, 10);
  assert.equal(north.daysHorse, 5);
  assert.equal(north.daysShip, 2.5);

  const east = distanceBetweenMiles(0, 0, 100, 0);
  assert.equal(Math.round(east.bearingDeg), 90);
  assert.equal(east.cardinal, 'E');

  // Inverted bbox normalization & intersection
  const norm = normalizeBBox({ min_x_mi: 200, min_y_mi: 100, max_x_mi: -50, max_y_mi: -20 });
  assert.deepEqual(norm, { min_x_mi: -50, min_y_mi: -20, max_x_mi: 200, max_y_mi: 100 });
  assert.equal(bboxAreaSqMi(norm), 30000);
  assert.equal(pointInBBox(0, 0, norm), true);
  assert.equal(pointInBBox(210, 0, norm, 15), true);
  assert.equal(pointInBBox(210, 0, norm, 5), false);
  assert.equal(bboxContains(norm, { min_x_mi: 0, min_y_mi: 0, max_x_mi: 50, max_y_mi: 50 }), true);
  assert.equal(bboxIntersects(norm, { min_x_mi: 201, min_y_mi: 0, max_x_mi: 300, max_y_mi: 50 }), false);

  assert.match(computeRepresentativeScale(1800, 800), /^1:[\d,]+$/);
});

test('palladiumCoords: point & area queries rank specificity and exclude planar realms', () => {
  const sampleMaps = [
    {
      slug: 'world-b01',
      title: 'Known World',
      book_code: 'B01',
      edition: '2e',
      scale_tier: 'world',
      region_slug: 'known-world',
      min_x_mi: -1750,
      min_y_mi: -1530,
      max_x_mi: 1750,
      max_y_mi: 1770,
      center_x_mi: 0,
      center_y_mi: 120,
    },
    {
      slug: 'timiro-regional',
      title: 'Timiro Kingdom',
      book_code: 'B06',
      edition: '2e',
      scale_tier: 'regional',
      region_slug: 'timiro-kingdom',
      min_x_mi: 430,
      min_y_mi: -930,
      max_x_mi: 1250,
      max_y_mi: -350,
      center_x_mi: 840,
      center_y_mi: -640,
    },
    {
      slug: 'credia-city',
      title: 'Credia',
      book_code: 'B06',
      edition: '2e',
      scale_tier: 'city_town',
      region_slug: 'timiro-kingdom',
      min_x_mi: 1014,
      min_y_mi: -586,
      max_x_mi: 1066,
      max_y_mi: -534,
      center_x_mi: 1040,
      center_y_mi: -560,
    },
    {
      slug: 'dyval-planar',
      title: 'Heroic Realm: Dyval',
      book_code: 'B18',
      edition: '2e',
      scale_tier: 'extradimensional',
      region_slug: 'extradimensional-realms',
      min_x_mi: 0,
      min_y_mi: 0,
      max_x_mi: 0,
      max_y_mi: 0,
      center_x_mi: 0,
      center_y_mi: 0,
    },
  ];

  // Point on Credia -> city_town first, then regional, then world; never planar
  const ptHits = queryMapsByPoint(sampleMaps, 1040, -560, { pointToleranceMi: 20 });
  assert.deepEqual(
    ptHits.map((h) => h.map.slug),
    ['credia-city', 'timiro-regional', 'world-b01'],
  );
  assert.equal(ptHits[0].relation, 'contains_point');

  // Point at origin (0, 0) must NEVER return Dyval planar map
  const originHits = queryMapsByPoint(sampleMaps, 0, 0, { pointToleranceMi: 50 });
  assert.ok(!originHits.some((h) => h.map.slug === 'dyval-planar'));

  // Area box covering eastern Timiro -> inside_aoi (Credia) before overlaps/encloses
  const areaHits = queryMapsByArea(
    sampleMaps,
    { min_x_mi: 980, min_y_mi: -620, max_x_mi: 1120, max_y_mi: -500 },
    { includeWorldMaps: false },
  );
  assert.deepEqual(
    areaHits.map((h) => h.map.slug),
    ['credia-city', 'timiro-regional'],
  );
  assert.equal(areaHits[0].relation, 'inside_aoi');
  assert.equal(areaHits[1].relation, 'encloses_aoi');
});

test('navigationHistory: #/atlas and deep-linked map slug round-trip cleanly', () => {
  const rootLoc = parseHashToLocation('#/atlas');
  assert.equal(rootLoc.view, 'atlas');
  assert.equal(rootLoc.slug, null);
  assert.equal(locationToHash(rootLoc), '#/atlas');

  const deep = parseHashToLocation('#/atlas/city-map-of-bizantium-b25-p49');
  assert.equal(deep.view, 'atlas');
  assert.equal(deep.slug, 'city-map-of-bizantium-b25-p49');
  assert.equal(locationToHash(deep), '#/atlas/city-map-of-bizantium-b25-p49');
});

test('Live HTTP API /api/v1/maps: spatial point, area bbox, detail, validation, and static bundle parity', async () => {
  const store = new CompendiumStore(LIVE_DB_PATH);
  const server = createCompendiumServer({ store });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const addr = server.address();
  assert(addr && typeof addr === 'object');
  const baseUrl = `http://127.0.0.1:${addr.port}`;

  try {
    // Full atlas endpoint
    const fullRes = await fetch(`${baseUrl}/api/v1/maps`);
    assert.equal(fullRes.status, 200);
    const full = await fullRes.json();
    assert.equal(full.datum.code, 'PCRS-1');
    assert.equal(full.regions.length, 23);
    assert.ok(full.maps.length >= 290, `Expected >= 290 aggregated maps, got ${full.maps.length}`);

    // Point query on Credia (1040, -560) — must rank city_town BEFORE regional/world!
    const ptRes = await fetch(`${baseUrl}/api/v1/maps?x=1040&y=-560`);
    assert.equal(ptRes.status, 200);
    const ptData = await ptRes.json();
    assert.ok(ptData.maps.some((m) => /credia/i.test(m.title)));
    assert.equal(ptData.maps[0].scale_tier, 'city_town', 'Point query must sort most specific tier first');
    assert.ok(ptData.maps.some((m) => m.scale_tier === 'regional'));
    assert.ok(!ptData.maps.some((m) => m.scale_tier === 'extradimensional'));

    // Point query on Mount Nimro (-210, -720) — must include B16 Invasion Targets map
    const nimroRes = await fetch(`${baseUrl}/api/v1/maps?x=-210&y=-720`);
    assert.equal(nimroRes.status, 200);
    const nimroData = await nimroRes.json();
    assert.ok(nimroData.maps.some((m) => m.book_code === 'B16'), 'Mount Nimro point query must return B16 map');

    // Highlighted area query over Western Empire (-1340..-160, -320..210)
    const boxRes = await fetch(
      `${baseUrl}/api/v1/maps?min_x=-1340&min_y=-320&max_x=-160&max_y=210&scale_tier=city_town`,
    );
    assert.equal(boxRes.status, 200);
    const boxData = await boxRes.json();
    assert.ok(boxData.maps.length >= 10, `Expected >= 10 Western Empire city maps, got ${boxData.maps.length}`);
    assert.ok(boxData.maps.some((m) => /caer itom/i.test(m.title)));

    // Single map detail + 404
    const firstSlug = full.maps[0].slug;
    const detRes = await fetch(`${baseUrl}/api/v1/maps/${encodeURIComponent(firstSlug)}`);
    assert.equal(detRes.status, 200);
    const det = await detRes.json();
    assert.equal(det.slug, firstSlug);
    assert.equal((await fetch(`${baseUrl}/api/v1/maps/nonexistent-map-slug`)).status, 404);

    // Input validation / security boundary tests
    assert.equal((await fetch(`${baseUrl}/api/v1/maps?x=abc&y=10`)).status, 400);
    assert.equal((await fetch(`${baseUrl}/api/v1/maps?x=10`)).status, 400);
    assert.equal((await fetch(`${baseUrl}/api/v1/maps?min_x=0&max_x=100`)).status, 400);
    assert.equal((await fetch(`${baseUrl}/api/v1/maps?scale_tier=invalid_tier`)).status, 400);
    assert.equal((await fetch(`${baseUrl}/api/v1/maps/${encodeURIComponent(firstSlug)}/image?size=huge`)).status, 400);
    assert.equal((await fetch(`${baseUrl}/api/v1/maps/BAD_SLUG!/image?size=thumb`)).status, 400);
    assert.equal((await fetch(`${baseUrl}/api/v1/maps/basemaps/BAD_ID!`)).status, 400);

    // Local rendered map image endpoints (when data/map_images/manifest.json exists locally)
    assert.ok(full.map_images && typeof full.map_images.available === 'boolean');
    if (full.map_images.available) {
      assert.ok(full.map_images.basemaps.length >= 3, 'Expected 3 official world basemaps');
      const bmRes = await fetch(`${baseUrl}/api/v1/maps/basemaps/${full.map_images.basemaps[0].id}`);
      assert.equal(bmRes.status, 200);
      assert.equal(bmRes.headers.get('content-type'), 'image/webp');
      const thumbRes = await fetch(`${baseUrl}/api/v1/maps/${encodeURIComponent(firstSlug)}/image?size=thumb`);
      assert.equal(thumbRes.status, 200);
      assert.equal(thumbRes.headers.get('content-type'), 'image/webp');
      const fullImgRes = await fetch(`${baseUrl}/api/v1/maps/${encodeURIComponent(firstSlug)}/image?size=full`);
      assert.equal(fullImgRes.status, 200);
      assert.equal(fullImgRes.headers.get('content-type'), 'image/webp');
    }

    // Static bundle world_maps.json parity
    const pubJson = JSON.parse(fs.readFileSync(path.join(PUBLIC_DATA_DIR, 'world_maps.json'), 'utf8'));
    assert.equal(pubJson.summary.maps_total, full.summary.maps_total);
    assert.equal(pubJson.summary.regions_total, full.summary.regions_total);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    store.close();
  }
});
