import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PUBLIC_DATA_DIR = path.resolve(__dirname, '..', 'web', 'public', 'data');

// Wire global fetch to read directly from the exported static bundle on disk
globalThis.fetch = async (input, init) => {
  if (init?.signal?.aborted) {
    const err = new Error('The operation was aborted.');
    err.name = 'AbortError';
    throw err;
  }
  const urlStr = typeof input === 'string' ? input : input.toString();
  const rel = urlStr.replace(/^\/?data\//, '');
  const fullPath = path.join(PUBLIC_DATA_DIR, rel);
  if (!fs.existsSync(fullPath)) {
    return new Response(JSON.stringify({ error: 'Not found' }), { status: 404 });
  }
  const text = fs.readFileSync(fullPath, 'utf8');
  return new Response(text, {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  });
};

const {
  staticFetchStats,
  staticFetchSources,
  staticFetchEntities,
  staticFetchEntityDetail,
  staticFetchIssues,
  staticFetchPage,
  staticFetchVisualPages,
  staticFetchWorldAtlas,
} = await import('../web/src/api/staticClient.ts');

test('staticClient serves exported bundle with full parity (rectifications, crossrefs, issues, visual pages)', async () => {
  const stats = await staticFetchStats();
  assert.equal(stats.sources, 27);
  assert.equal(stats.book_pages, 5204);
  assert.ok(stats.visual_pages > 550);
  assert.ok(stats.world_maps >= 225);

  const sources = await staticFetchSources();
  assert.equal(sources.length, 27);
  assert.equal(sources[0].code, 'B01');
  assert.equal(sources[sources.length - 1].code, 'B27');

  // Deities: all canon Palladium Fantasy deities (B04 + B06 + B24 + B25 Bizantium) visible with hideLeaks=true
  const deitiesRes = await staticFetchEntities({
    type: 'deities',
    edition: 'all',
    mode: 'rectified',
    hideLeaks: true,
    limit: 200,
    offset: 0,
  });
  assert.equal(deitiesRes.total, 115);
  assert.ok(deitiesRes.items.some((d) => d.slug === 'ra-b04'));
  assert.ok(deitiesRes.items.some((d) => d.book_code === 'B24'));
  assert.ok(deitiesRes.items.some((d) => d.book_code === 'B25'));

  // Rules entity list: check rectification badge flag + issue metadata + category facets
  const rulesRes = await staticFetchEntities({
    type: 'rules',
    edition: 'all',
    mode: 'rectified',
    limit: 50,
    offset: 0,
  });
  assert.equal(rulesRes.total, 41);
  assert.ok(rulesRes.facets.category.length >= 5);
  const ppeRule = rulesRes.items.find((r) => r.slug === 'how-magic-works-p-p-e-sources');
  assert.ok(ppeRule, 'Expected how-magic-works-p-p-e-sources rule');
  assert.equal(ppeRule.is_rectified, true);
  assert.ok(ppeRule.rectifications && ppeRule.rectifications.length >= 1);
  assert.match(ppeRule.rectifications[0].issue_code, /^PF-ISS-\d+/);
  assert.ok(ppeRule.rectifications[0].severity, 'Expected enriched issue severity');

  // Spells sorting by numeric spell_level & category filtering
  const spellsRes = await staticFetchEntities({
    type: 'spells',
    edition: '2e',
    mode: 'rectified',
    sort: 'spell_level',
    limit: 20,
    offset: 0,
  });
  assert.ok(spellsRes.total > 200);
  assert.ok(spellsRes.facets.category.includes('invocation'));
  assert.ok(spellsRes.items[0].book_code, 'Expected joined book_code on static entity');

  // Entity detail crossrefs resolve human-readable target_name
  const occDetail = await staticFetchEntityDetail('occs', 'acrobat-tumbler-o-c-c-b08', 'rectified');
  assert.ok(occDetail.crossrefs && occDetail.crossrefs.length >= 1);
  assert.notEqual(occDetail.crossrefs[0].target_name, occDetail.crossrefs[0].target_slug);

  // Issues search matches analysis text & carries quote_a_master_id / quote_a_book_code
  const issues = await staticFetchIssues({ q: 'P.P.E.' });
  assert.ok(issues.length >= 1, 'Expected issues search to match analysis text');
  assert.match(String(issues[0].quote_a_master_id ?? ''), /^M-\d{4}$/);
  assert.match(String(issues[0].quote_a_book_code ?? ''), /^B\d{2}$/);

  // Static citation card lists matching rules issues using primary_master_page
  const firstIssuePage = Number(issues[0].primary_master_page);
  assert.ok(firstIssuePage > 0);
  const pageCard = await staticFetchPage(firstIssuePage);
  assert.match(pageCard.text_content, /Rules Issues citing this Master Page:/);
  assert.ok(pageCard.text_content.includes(issues[0].issue_code));

  // Visual pages catalog loads cleanly with 0 misclassified Robotech color_plate ads
  const visual = await staticFetchVisualPages();
  assert.ok(visual && visual.scanned_books === 27);
  const nonKitColorPlates = visual.pages.filter((p) => p.visual_type === 'color_plate' && p.book_code !== 'B26');
  assert.equal(nonKitColorPlates.length, 0, 'Robotech ads must not be classified as color_plate');
  assert.ok((visual.by_type.ad_catalog ?? 0) >= 14);

  // World Atlas static bundle loads cleanly with all 23 regions and 225+ maps
  const atlas = await staticFetchWorldAtlas();
  assert.equal(atlas.datum.code, 'PCRS-1');
  assert.equal(atlas.regions.length, 23);
  assert.ok(atlas.maps.length >= 225);
});

test('staticClient shared cache is never poisoned by an aborted caller signal', async () => {
  const abortedCtrl = new AbortController();
  abortedCtrl.abort();
  const res = await staticFetchEntities(
    { type: 'creatures', edition: 'all', mode: 'rectified', limit: 10, offset: 0 },
    abortedCtrl.signal,
  );
  assert.ok(res.total > 250, 'Expected creatures list to resolve even if one caller passed an aborted signal');
  const second = await staticFetchEntities({
    type: 'creatures',
    edition: 'all',
    mode: 'rectified',
    limit: 10,
    offset: 0,
  });
  assert.equal(second.total, res.total);
});
