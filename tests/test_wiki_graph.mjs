import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { CompendiumStore } from '../server/compendium_store.ts';
import { createCompendiumServer } from '../server/http_server.ts';
import {
  annotateFirstMentions,
  buildInlineLinkTargets,
  extractLocalSubgraph,
  findShortestPath,
  traceFirstLinkPath,
} from '../web/src/utils/wikiGraph.ts';
import {
  locationToHash,
  parseHashToLocation,
} from '../web/src/utils/navigationHistory.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');
const LIVE_DB_PATH = path.join(PROJECT_ROOT, 'data', 'palladium_fantasy.db');
const PUBLIC_DATA_DIR = path.join(PROJECT_ROOT, 'web', 'public', 'data');

test('wikiGraph: traceFirstLinkPath follows chains, stops at hubs, and detects cycles', () => {
  const mkNode = (id, first_link, degree = 3) => ({
    id,
    entity_type: id.split(':')[0],
    slug: id.split(':')[1],
    name: id,
    category: 'other',
    book_code: 'B01',
    edition: '2e',
    master_page: 36,
    master_ref: 'M-0036',
    megaverse_leak_flag: 0,
    group: 'arcane-magic',
    secondary_groups: [],
    subcluster: null,
    degree,
    in_degree: 1,
    out_degree: 1,
    inconsistency_count: 0,
    first_link,
    first_link_path_len: 1,
    first_link_cycle: false,
  });

  const nodes = new Map([
    ['occs:wizard', mkNode('occs:wizard', 'spells:fireball')],
    ['spells:fireball', mkNode('spells:fireball', 'rules:magic')],
    ['rules:magic', mkNode('rules:magic', 'spells:fireball')],
  ]);

  // Stopping at hub on 2 hops
  const hubPath = traceFirstLinkPath('occs:wizard', nodes, new Set(['rules:magic']));
  assert.deepEqual(hubPath.nodeIds, ['occs:wizard', 'spells:fireball', 'rules:magic']);
  assert.equal(hubPath.cycleDetected, false);

  // Stopping at hub on 1 hop (must NOT overshoot into cycle!)
  const oneHopHub = traceFirstLinkPath('spells:fireball', nodes, new Set(['rules:magic']));
  assert.deepEqual(oneHopHub.nodeIds, ['spells:fireball', 'rules:magic']);
  assert.equal(oneHopHub.cycleDetected, false);

  // Without hub stop, detects cycle
  const cyclePath = traceFirstLinkPath('occs:wizard', nodes, new Set());
  assert.equal(cyclePath.cycleDetected, true);
  assert.deepEqual(cyclePath.nodeIds, [
    'occs:wizard',
    'spells:fireball',
    'rules:magic',
    'spells:fireball',
  ]);

  // Missing node returns empty path safely
  const missing = traceFirstLinkPath('occs:nope', nodes, new Set());
  assert.deepEqual(missing.nodeIds, []);
});

test('wikiGraph: findShortestPath and extractLocalSubgraph handle connected & disconnected graphs', () => {
  const mkNode = (id, degree, first_link = null) => ({
    id,
    entity_type: 'locations',
    slug: id.split(':')[1],
    name: id,
    category: 'city',
    book_code: 'B01',
    edition: '2e',
    master_page: 36,
    master_ref: 'M-0036',
    megaverse_leak_flag: 0,
    group: 'palladium-world-atlas',
    secondary_groups: [],
    subcluster: null,
    degree,
    in_degree: degree,
    out_degree: 1,
    inconsistency_count: 0,
    first_link,
    first_link_path_len: 1,
    first_link_cycle: false,
  });

  const nodes = [
    mkNode('locations:a', 2, 'locations:b'),
    mkNode('locations:b', 4, 'locations:c'),
    mkNode('locations:c', 3),
    mkNode('locations:island', 0),
  ];
  const edges = [
    { source: 'locations:a', target: 'locations:b', relation: 'references', is_first_link: true },
    { source: 'locations:b', target: 'locations:c', relation: 'references', is_first_link: true },
  ];

  const sp = findShortestPath('locations:a', 'locations:c', edges);
  assert.ok(sp);
  assert.deepEqual(sp.nodeIds, ['locations:a', 'locations:b', 'locations:c']);
  assert.equal(findShortestPath('locations:a', 'locations:island', edges), null);

  const sub1 = extractLocalSubgraph('locations:a', nodes, edges, 1, 10);
  assert.deepEqual(sub1.nodes.map((n) => n.id).sort(), ['locations:a', 'locations:b']);

  const sub2 = extractLocalSubgraph('locations:a', nodes, edges, 2, 10);
  assert.deepEqual(sub2.nodes.map((n) => n.id).sort(), ['locations:a', 'locations:b', 'locations:c']);
});

test('wikiGraph: annotateFirstMentions links only first occurrence and respects word boundaries', () => {
  const targets = buildInlineLinkTargets([
    {
      target_type: 'locations',
      target_slug: 'the-western-empire-b01',
      target_name: 'The Western Empire',
      relation: 'references',
      is_first_link: true,
    },
    {
      target_type: 'spells',
      target_slug: 'fire-ball-invocation',
      target_name: 'Fire Ball',
      relation: 'grants_spell',
      is_first_link: false,
    },
  ]);

  const tracker = new Set();
  const segs1 = annotateFirstMentions(
    'Born in The Western Empire, she mastered Fire Ball before returning to The Western Empire.',
    targets,
    tracker,
  );
  const links1 = segs1.filter((s) => s.kind === 'link');
  assert.equal(links1.length, 2, 'Should link each target only on its first mention');
  assert.equal(links1[0].text, 'The Western Empire');
  assert.equal(links1[0].target.is_first_link, true);
  assert.equal(links1[1].text, 'Fire Ball');

  // Second paragraph using same folio tracker must NOT re-link already-linked targets
  const segs2 = annotateFirstMentions(
    'Another Fire Ball struck The Western Empire.',
    targets,
    tracker,
  );
  assert.equal(segs2.filter((s) => s.kind === 'link').length, 0);
});

test('navigationHistory: #/network and deep-linked entity focus round-trip cleanly', () => {
  for (const h of ['#/network', '#/network/occs%3Awizard-o-c-c', '#/network/group%3Aarcane-magic']) {
    const loc = parseHashToLocation(h);
    assert.equal(loc.view, 'network');
    assert.equal(locationToHash(loc), h);
  }
});

test('Live HTTP API: /api/v1/wiki/status, /network, /inconsistencies, and enriched entity detail', async () => {
  const store = new CompendiumStore(LIVE_DB_PATH);
  const server = createCompendiumServer({ store });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const addr = server.address();
  const baseUrl = `http://127.0.0.1:${addr.port}`;

  try {
    const statusRes = await fetch(`${baseUrl}/api/v1/wiki/status`);
    assert.equal(statusRes.status, 200);
    const status = await statusRes.json();
    assert.equal(status.node_count, 2667);
    assert.ok(status.edge_count > 4000);
    assert.equal(status.version_hash.length, 16);

    const netRes = await fetch(`${baseUrl}/api/v1/wiki/network`);
    assert.equal(netRes.status, 200);
    const net = await netRes.json();
    assert.equal(net.subject_groups.length, 8);
    assert.equal(net.nodes.length, 2667);
    assert.ok(net.edges.length > 4000);
    assert.equal(status.edge_count, net.edges.length, 'wiki/status and wiki/network edge_count must match');
    assert.equal(net.meta.edge_count, net.edges.length);
    assert.ok(net.inconsistencies.length >= 15);

    // Every source node must have at most ONE is_first_link edge
    const firstCounts = new Map();
    for (const e of net.edges) {
      if (e.is_first_link) {
        firstCounts.set(e.source, (firstCounts.get(e.source) ?? 0) + 1);
      }
    }
    const multiFirst = Array.from(firstCounts.entries()).filter(([, c]) => c > 1);
    assert.deepEqual(multiFirst, [], 'No source node may have >1 canonical is_first_link edge');

    const statsRes = await fetch(`${baseUrl}/api/v1/stats`);
    assert.equal(statsRes.status, 200);
    const stats = await statsRes.json();
    assert.equal(stats.wiki_links, net.edges.length, '/api/v1/stats wiki_links must match network edge count');

    const incRes = await fetch(`${baseUrl}/api/v1/wiki/inconsistencies?kind=duplicate_entity`);
    assert.equal(incRes.status, 200);
    const incPayload = await incRes.json();
    assert.ok(incPayload.items.length >= 10);
    assert.ok(incPayload.items.every((i) => i.kind === 'duplicate_entity'));

    // Invalid filter returns 400
    const badRes = await fetch(`${baseUrl}/api/v1/wiki/inconsistencies?kind=invalid_kind`);
    assert.equal(badRes.status, 400);

    // Enriched entity detail carries wiki_groups, first_link path, and named crossrefs
    const wizRes = await fetch(`${baseUrl}/api/v1/entities/occs/wizard-o-c-c?mode=rectified`);
    assert.equal(wizRes.status, 200);
    const wiz = await wizRes.json();
    assert.ok(Array.isArray(wiz.wiki_groups) && wiz.wiki_groups.length >= 1);
    assert.ok(wiz.first_link && Array.isArray(wiz.first_link.path) && wiz.first_link.path.length >= 2);
    assert.ok(Array.isArray(wiz.crossrefs) && wiz.crossrefs.length >= 5);
    assert.ok(wiz.crossrefs.some((c) => c.target_name && c.target_name !== c.target_slug));
  } finally {
    await new Promise((resolve) => server.close(resolve));
    store.close();
  }
});

test('Static bundle: wiki_network.json matches live DB parity', () => {
  const p = path.join(PUBLIC_DATA_DIR, 'wiki_network.json');
  const mp = path.join(PUBLIC_DATA_DIR, 'manifest.json');
  assert.ok(fs.existsSync(p), 'Expected web/public/data/wiki_network.json');
  const data = JSON.parse(fs.readFileSync(p, 'utf8'));
  const manifest = JSON.parse(fs.readFileSync(mp, 'utf8'));
  assert.equal(data.subject_groups.length, 8);
  assert.equal(data.nodes.length, 2667);
  assert.ok(data.edges.length > 4000);
  assert.equal(manifest.stats.wiki_links, data.edges.length, 'manifest.stats.wiki_links must match wiki_network.json');
  assert.equal(manifest.stats.wiki_version, data.meta.version_hash);
  assert.ok(data.inconsistencies.length >= 15);
  assert.equal(data.meta.version_hash.length, 16);

  // Verify unique is_first_link per source in static bundle too
  const firstCounts = new Map();
  for (const e of data.edges) {
    if (e.is_first_link) {
      firstCounts.set(e.source, (firstCounts.get(e.source) ?? 0) + 1);
    }
  }
  const multiFirst = Array.from(firstCounts.entries()).filter(([, c]) => c > 1);
  assert.deepEqual(multiFirst, []);
});
