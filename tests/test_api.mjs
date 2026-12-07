import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { DatabaseSync } from 'node:sqlite';
import { CompendiumStore } from '../server/compendium_store.ts';
import { createCompendiumServer } from '../server/http_server.ts';

function rawHttpGet(baseUrl, rawPath) {
  const url = new URL(baseUrl);
  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        hostname: url.hostname,
        port: url.port,
        path: rawPath,
        method: 'GET',
      },
      (res) => {
        let body = '';
        res.setEncoding('utf8');
        res.on('data', (chunk) => {
          body += chunk;
        });
        res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body }));
      },
    );
    req.on('error', reject);
    req.end();
  });
}

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');
const LIVE_DB_PATH = path.join(PROJECT_ROOT, 'data', 'palladium_fantasy.db');
const SCHEMA_PATH = path.join(PROJECT_ROOT, 'db', 'schema.sql');

async function startTestServer(dbPath, webDistDir) {
  const store = new CompendiumStore(dbPath);
  const server = createCompendiumServer({ store, webDistDir });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const addr = server.address();
  assert(addr && typeof addr === 'object', 'Expected listening TCP address');
  const baseUrl = `http://127.0.0.1:${addr.port}`;
  return {
    baseUrl,
    async close() {
      await new Promise((resolve) => server.close(resolve));
      store.close();
    },
  };
}

function createSeededFixtureDb() {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'pf-api-test-'));
  const dbPath = path.join(tmpDir, 'fixture.db');
  const webDistDir = path.join(tmpDir, 'dist');
  fs.mkdirSync(path.join(webDistDir, 'assets'), { recursive: true });
  fs.writeFileSync(path.join(webDistDir, 'index.html'), '<!doctype html><html><body>Palladium UI</body></html>');
  fs.writeFileSync(path.join(webDistDir, 'assets', 'app.js'), 'console.log("ok");');
  fs.writeFileSync(path.join(tmpDir, 'secret.txt'), 'TOP_SECRET_OUTSIDE_DIST');

  const db = new DatabaseSync(dbPath);
  db.exec(fs.readFileSync(SCHEMA_PATH, 'utf8'));

  db.prepare(`
    INSERT INTO sources (
      book_code, part, title, short_title, edition, edition_label, filename,
      notes, page_count, page_offset, text_coverage_pct,
      divider_master_page, content_start_master_page, end_master_page, is_core
    ) VALUES
      ('B01', 'Core', 'Palladium Fantasy 2e Main Book', 'Main Book 2e', '2e', '2nd Edition', 'b01.pdf', NULL, 300, 0, 99.5, 35, 36, 335, 1),
      ('B03', 'Core', 'Palladium Fantasy 1e Revised', 'Main Book 1e', '1e_revised', '1st Edition Revised', 'b03.pdf', NULL, 250, 0, 98.0, 500, 501, 750, 1)
  `).run();

  db.prepare(`
    INSERT INTO book_pages (
      master_page, master_ref, book_code, src_pdf_page, printed_page, is_divider,
      char_count, raw_text, megaverse_leak_flag, megaverse_leak_terms
    ) VALUES
      (35, 'M-0035', 'B01', NULL, NULL, 1, 20, 'Main Book 2e Divider', 0, NULL),
      (36, 'M-0036', 'B01', 1, 1, 0, 120, 'Fireball spell invocation costs 10 P.P.E. and deals 1D6 damage per level.', 0, NULL),
      (37, 'M-0037', 'B01', 2, 2, 0, 90, 'Coalition States M.D.C. Rifts Megaverse crossover sidebar.', 1, 'Coalition,M.D.C.,Rifts,Megaverse'),
      (501, 'M-0501', 'B03', 1, 1, 0, 100, 'First edition Fire Ball spell deals 1D6 per level with no P.P.E. pool.', 0, NULL)
  `).run();

  db.prepare(`
    INSERT INTO spells (
      slug, name, tradition, spell_level, ppe_cost, ppe_cost_min, spell_range,
      duration, saving_throw, casting_time, damage_effect, description,
      master_page, raw_excerpt, megaverse_leak_flag
    ) VALUES
      ('fireball-2e', 'Fireball', 'invocation', 5, '10 P.P.E.', 10, '100 ft', 'Instant', 'Dodge', '1 melee action', '1D6 per level', 'Hurls a blazing sphere of fire.', 36, 'Fireball costs 10 P.P.E.', 0),
      ('rift-bolt-leak', 'Rift Bolt', 'invocation', 8, '30 P.P.E.', 30, '200 ft', 'Instant', 'None', '2 melee actions', '1D4x10 M.D.C.', 'Leaked Megaverse spell.', 37, 'Deals M.D.C. from Rifts.', 1),
      ('fire-ball-1e', 'Fire Ball (1e)', 'invocation', 4, 'Daily slot', 0, '80 ft', 'Instant', 'Dodge', '1 melee', '1D6 per level', '1st Edition fireball.', 501, 'First edition Fire Ball spell.', 0)
  `).run();

  db.prepare(`
    INSERT INTO occs (
      slug, name, category, base_ppe, summary, master_page, raw_excerpt, megaverse_leak_flag
    ) VALUES
      ('wizard-2e', 'Wizard', 'men_of_magic', '2D4x10', 'Master of invocation magic.', 36, 'Wizard O.C.C. invocation caster.', 0)
  `).run();

  db.prepare(`
    INSERT INTO items (
      slug, name, item_type, cost_text, cost_gold, description, master_page, raw_excerpt, megaverse_leak_flag
    ) VALUES
      ('iron-ration-2e', 'Iron Ration', 'gear', '3 gold', 3.0, 'Trail food.', 36, 'Iron Ration 3 gold.', 0)
  `).run();

  db.prepare(`
    INSERT INTO entities_fts (entity_type, entity_slug, book_code, edition, master_page, name, category, summary, raw_excerpt)
    VALUES
      ('spells', 'fireball-2e', 'B01', '2e', 36, 'Fireball', 'invocation', 'Hurls a blazing sphere of fire.', 'Fireball costs 10 P.P.E.'),
      ('spells', 'rift-bolt-leak', 'B01', '2e', 37, 'Rift Bolt', 'invocation', 'Leaked Megaverse spell.', 'Deals M.D.C. from Rifts.'),
      ('spells', 'fire-ball-1e', 'B03', '1e_revised', 501, 'Fire Ball (1e)', 'invocation', '1st Edition fireball.', 'First edition Fire Ball spell.'),
      ('occs', 'wizard-2e', 'B01', '2e', 36, 'Wizard', 'men_of_magic', 'Master of invocation magic.', 'Wizard O.C.C. invocation caster.'),
      ('items', 'iron-ration-2e', 'B01', '2e', 36, 'Iron Ration', 'gear', 'Trail food.', 'Iron Ration 3 gold.')
  `).run();

  db.prepare(`
    INSERT INTO rules_issues (
      issue_code, title, category, severity, status,
      affected_entity_type, affected_entity_slug,
      primary_master_page, secondary_master_page,
      raw_quote_primary, raw_quote_secondary, analysis, recommended_ruling
    ) VALUES
      (
        'PF-ISS-001', 'Fireball spell level drift between 1e and 2e', 'edition_drift', 'high', 'rectified',
        'spells', 'fireball-2e', 36, 501,
        'Fireball costs 10 P.P.E. (Level 5)', 'First edition Fire Ball (Level 4)',
        '2nd Edition moved Fireball to Level 5 and introduced P.P.E.',
        'Use Level 6 rectified balance cost 12 P.P.E. in Rectified mode.'
      ),
      (
        'PF-ISS-002', 'Wizard note_only clarification and edition-scoped patch test', 'magic_ppe_saves', 'medium', 'rectified',
        'occs', 'wizard-2e', 36, NULL,
        'Wizard O.C.C. invocation caster.', NULL,
        'Clarifies wizard invocation casting note.',
        'Attach rectified_note in Rectified mode.'
      )
  `).run();

  const issueId = db.prepare("SELECT id FROM rules_issues WHERE issue_code = 'PF-ISS-001'").get().id;
  const issue2Id = db.prepare("SELECT id FROM rules_issues WHERE issue_code = 'PF-ISS-002'").get().id;
  db.prepare(`
    INSERT INTO rectifications (
      slug, issue_id, target_table, target_slug, patch_mode,
      rectified_patch_json, rationale, effective_edition, is_active
    ) VALUES
      (
        'rect-fireball-2e-001', ?, 'spells', 'fireball-2e', 'merge',
        '{"spell_level": 6, "ppe_cost": "12 P.P.E.", "__proto__": {"polluted": true}}',
        'Standardize Fireball cost for 2e rectified engine.', '2e', 1
      ),
      (
        'rect-fireball-1e-only', ?, 'spells', 'fireball-2e', 'merge',
        '{"spell_level": 99}',
        'Should NOT apply to 2e entity.', '1e', 1
      ),
      (
        'rect-wizard-note-002', ?, 'occs', 'wizard-2e', 'note_only',
        '{"rectified_note": "Clarified 2e invocation casting rule."}',
        'Surface note_only patch field in rectified mode.', '2e', 1
      )
  `).run(issueId, issueId, issue2Id);

  db.prepare(`
    INSERT INTO entity_crossrefs (
      from_entity_type, from_entity_slug, to_entity_type, to_entity_slug,
      relation_type, evidence_master_page, note
    ) VALUES
      ('occs', 'wizard-2e', 'spells', 'fireball-2e', 'grants_spell', 36, 'Core invocation spell'),
      ('spells', 'fireball-2e', 'spells', 'fire-ball-1e', 'edition_counterpart', 501, '1e counterpart')
  `).run();

  db.close();
  return { tmpDir, dbPath, webDistDir };
}

test('Live DB: stats, sources, verbatim pages, and FTS5 search', async () => {
  assert(fs.existsSync(LIVE_DB_PATH), 'Live data/palladium_fantasy.db must exist');
  const ctx = await startTestServer(LIVE_DB_PATH);
  try {
    const healthRes = await fetch(`${ctx.baseUrl}/api/v1/health`);
    assert.equal(healthRes.status, 200);
    assert.deepEqual(await healthRes.json(), { ok: true });

    // Security headers check
    assert.equal(healthRes.headers.get('x-content-type-options'), 'nosniff');
    assert.equal(healthRes.headers.get('x-frame-options'), 'DENY');
    assert.equal(healthRes.headers.get('referrer-policy'), 'no-referrer');
    assert.equal(healthRes.headers.get('cross-origin-opener-policy'), 'same-origin');
    assert.equal(healthRes.headers.get('cross-origin-resource-policy'), 'same-origin');
    assert.equal(healthRes.headers.get('cache-control'), 'no-store');
    assert.match(healthRes.headers.get('content-security-policy') ?? '', /default-src 'self'/);

    const statsRes = await fetch(`${ctx.baseUrl}/api/v1/stats`);
    assert.equal(statsRes.status, 200);
    const stats = await statsRes.json();
    assert.equal(stats.sources, 27);
    assert.equal(stats.book_pages, 5204);
    assert.equal(stats.toc_entries, 4301);
    assert.ok(stats.megaverse_leaks > 0);
    assert.ok(stats.world_maps >= 225);
    assert.equal(typeof stats.counts.spells, 'number');

    const sourcesRes = await fetch(`${ctx.baseUrl}/api/v1/sources`);
    assert.equal(sourcesRes.status, 200);
    const sources = await sourcesRes.json();
    assert.equal(sources.items.length, 27);
    assert.equal(sources.items[0].code, 'B01');

    const sources1eRes = await fetch(`${ctx.baseUrl}/api/v1/sources?edition=1e`);
    const sources1e = await sources1eRes.json();
    assert.ok(sources1e.items.length > 0);
    assert.ok(sources1e.items.every((b) => b.edition === '1e' || b.edition === '1e_revised'));

    // Page lookup by M-XXXX and integer
    const p1Res = await fetch(`${ctx.baseUrl}/api/v1/pages/M-0035`);
    assert.equal(p1Res.status, 200);
    const p1 = await p1Res.json();
    assert.equal(p1.master_page, 35);
    assert.equal(p1.master_id, 'M-0035');
    assert.equal(p1.prev_master_page, null);
    assert.equal(p1.next_master_page, 36);

    const p2Res = await fetch(`${ctx.baseUrl}/api/v1/pages/36`);
    assert.equal(p2Res.status, 200);
    const p2 = await p2Res.json();
    assert.equal(p2.master_page, 36);
    assert.equal(p2.prev_master_page, 35);

    const pLastRes = await fetch(`${ctx.baseUrl}/api/v1/pages/M-5238`);
    assert.equal(pLastRes.status, 200);
    const pLast = await pLastRes.json();
    assert.equal(pLast.next_master_page, null);

    // Search with valid term + adversarial FTS5 punctuation
    const s1Res = await fetch(`${ctx.baseUrl}/api/v1/search?q=Palladium&limit=10`);
    assert.equal(s1Res.status, 200);
    const s1 = await s1Res.json();
    assert.ok(s1.pages.length > 0);

    const sAdvRes = await fetch(
      `${ctx.baseUrl}/api/v1/search?q=${encodeURIComponent('"unclosed OR NEAR/5 (*:^) -drop')}`,
    );
    assert.equal(sAdvRes.status, 200);
    const sAdv = await sAdvRes.json();
    assert.ok(Array.isArray(sAdv.entities));
    assert.ok(Array.isArray(sAdv.pages));

    // Visual pages endpoint resolves relative to server module even if process.cwd() changes
    const prevCwd = process.cwd();
    try {
      process.chdir(os.tmpdir());
      const visRes = await fetch(`${ctx.baseUrl}/api/v1/visual-pages`);
      assert.equal(visRes.status, 200);
      const vis = await visRes.json();
      assert.equal(vis.scanned_books, 27);
      assert.ok(vis.visual_pages_total > 550);
      assert.ok(Array.isArray(vis.pages) && vis.pages.length === vis.visual_pages_total);
    } finally {
      process.chdir(prevCwd);
    }
  } finally {
    await ctx.close();
  }
});

test('Seeded Fixture: entities, RAW vs Rectified overlay, crossrefs, issues, and filtering', async () => {
  const fixture = createSeededFixtureDb();
  const ctx = await startTestServer(fixture.dbPath, fixture.webDistDir);
  try {
    // List spells with leak filtering
    const allSpells = await (await fetch(`${ctx.baseUrl}/api/v1/entities/spells?sort=level`)).json();
    assert.equal(allSpells.total, 3);
    assert.equal(allSpells.items[0].slug, 'fire-ball-1e');

    const cleanSpells = await (
      await fetch(`${ctx.baseUrl}/api/v1/entities/spells?hide_leaks=1&edition=2e`)
    ).json();
    assert.equal(cleanSpells.total, 1);
    assert.equal(cleanSpells.items[0].slug, 'fireball-2e');

    // Edition 1e includes 1e_revised
    const ed1Spells = await (await fetch(`${ctx.baseUrl}/api/v1/entities/spells?edition=1e`)).json();
    assert.equal(ed1Spells.total, 1);
    assert.equal(ed1Spells.items[0].slug, 'fire-ball-1e');

    // RAW detail vs Rectified detail + crossrefs + prototype pollution safety
    const rawDetail = await (
      await fetch(`${ctx.baseUrl}/api/v1/entities/spells/fireball-2e?mode=raw`)
    ).json();
    assert.equal(rawDetail.is_rectified, false);
    assert.equal(rawDetail.spell_level, 5);
    assert.equal(rawDetail.level, 5);
    assert.equal(rawDetail.ppe_cost, '10 P.P.E.');
    assert.equal(rawDetail.crossrefs.length, 2);
    assert.ok(rawDetail.crossrefs.some((c) => c.direction === 'incoming' && c.target_slug === 'wizard-2e'));
    assert.ok(rawDetail.crossrefs.some((c) => c.direction === 'outgoing' && c.target_slug === 'fire-ball-1e'));

    const rectDetail = await (
      await fetch(`${ctx.baseUrl}/api/v1/entities/spells/fireball-2e?mode=rectified`)
    ).json();
    assert.equal(rectDetail.is_rectified, true);
    assert.equal(rectDetail.spell_level, 6);
    assert.equal(rectDetail.level, 6);
    assert.equal(rectDetail.ppe_cost, '12 P.P.E.');
    assert.equal(rectDetail.raw_snapshot.spell_level, 5);
    assert.equal(rectDetail.raw_snapshot.ppe_cost, '10 P.P.E.');
    assert.equal(({}).polluted, undefined);

    // Issues list + detail
    const issuesRes = await fetch(`${ctx.baseUrl}/api/v1/issues?severity=high`);
    assert.equal(issuesRes.status, 200);
    const issues = await issuesRes.json();
    assert.equal(issues.items.length, 1);
    assert.equal(issues.items[0].issue_code, 'PF-ISS-001');
    assert.equal(issues.items[0].quote_a_master_id, 'M-0036');
    assert.equal(issues.items[0].quote_b_master_id, 'M-0501');
    assert.equal(issues.items[0].rectifications.length, 2);
    assert.equal(rectDetail.rectifications.length, 1);

    const issueDetailRes = await fetch(`${ctx.baseUrl}/api/v1/issues/PF-ISS-001`);
    assert.equal(issueDetailRes.status, 200);
    const issueDetail = await issueDetailRes.json();
    assert.equal(issueDetail.issue_code, 'PF-ISS-001');
    assert.equal(issueDetail.rectified_patch_json.spell_level, 6);

    // Global FTS5 search hits both entities_fts and book_pages_fts and enforces hideLeaks + real leak flags
    const searchClean = await (await fetch(`${ctx.baseUrl}/api/v1/search?q=Rift&hide_leaks=1`)).json();
    assert.ok(!searchClean.entities.some((e) => e.slug === 'rift-bolt-leak'));
    assert.ok(!searchClean.pages.some((p) => p.master_page === 37));

    const searchAll = await (await fetch(`${ctx.baseUrl}/api/v1/search?q=Rift&hide_leaks=0`)).json();
    const leakedHit = searchAll.entities.find((e) => e.slug === 'rift-bolt-leak');
    assert.ok(leakedHit, 'Expected leaked entity when hide_leaks=0');
    assert.equal(leakedHit.megaverse_leak_flag, 1);

    // Numeric cost_gold is preserved (not clobbered by cost_text)
    const itemDetail = await (await fetch(`${ctx.baseUrl}/api/v1/entities/items/iron-ration-2e`)).json();
    assert.equal(typeof itemDetail.cost_gold, 'number');
    assert.equal(itemDetail.cost_gold, 3);
    assert.equal(itemDetail.cost, '3 gold');

    // note_only patch_mode surfaces patch fields in rectified mode; effective_edition='1e' did NOT overwrite 2e spell_level=6 -> 99
    const wizRect = await (await fetch(`${ctx.baseUrl}/api/v1/entities/occs/wizard-2e?mode=rectified`)).json();
    assert.equal(wizRect.is_rectified, true);
    assert.equal(wizRect.rectified_note, 'Clarified 2e invocation casting rule.');

    // Batch rectified listEntities returns rectified overlay without N+1
    const rectSpellsList = await (await fetch(`${ctx.baseUrl}/api/v1/entities/spells?mode=rectified`)).json();
    const fbListHit = rectSpellsList.items.find((s) => s.slug === 'fireball-2e');
    assert.equal(fbListHit.is_rectified, true);
    assert.equal(fbListHit.spell_level, 6);

    const searchRes = await fetch(`${ctx.baseUrl}/api/v1/search?q=Fireball&hide_leaks=1`);
    assert.equal(searchRes.status, 200);
    const search = await searchRes.json();
    assert.ok(search.entities.some((e) => e.slug === 'fireball-2e'));
    assert.ok(search.pages.some((p) => p.master_page === 36));
    assert.ok(!search.pages.some((p) => p.master_page === 37));
  } finally {
    await ctx.close();
    fs.rmSync(fixture.tmpDir, { recursive: true, force: true });
  }
});

test('Security: allowlists, method enforcement, static serving, and path traversal protection', async () => {
  const fixture = createSeededFixtureDb();
  const ctx = await startTestServer(fixture.dbPath, fixture.webDistDir);
  try {
    // Allowlist enforcement
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/entities/users`)).status, 400);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/entities/spells;DROP%20TABLE%20sources`)).status, 400);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/entities/spells?sort=name;DROP%20TABLE%20spells`)).status, 400);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/entities/spells?edition=3e`)).status, 400);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/entities/spells?mode=hacked`)).status, 400);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/pages/invalid-ref`)).status, 400);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/pages/99999`)).status, 404);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/issues/INVALID`)).status, 400);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/issues/PF-ISS-999`)).status, 404);
    assert.equal((await fetch(`${ctx.baseUrl}/api/v1/issues?category=not_a_real_cat`)).status, 400);

    // Method enforcement
    const postRes = await fetch(`${ctx.baseUrl}/api/v1/stats`, { method: 'POST' });
    assert.equal(postRes.status, 405);
    assert.equal(postRes.headers.get('allow'), 'GET, HEAD');

    // Static serving & SPA fallback
    const idxRes = await fetch(`${ctx.baseUrl}/`);
    assert.equal(idxRes.status, 200);
    assert.match(await idxRes.text(), /Palladium UI/);

    const jsRes = await fetch(`${ctx.baseUrl}/assets/app.js`);
    assert.equal(jsRes.status, 200);
    assert.match(jsRes.headers.get('content-type') ?? '', /text\/javascript/);

    const spaRes = await fetch(`${ctx.baseUrl}/spells/fireball-2e`);
    assert.equal(spaRes.status, 200);
    assert.match(await spaRes.text(), /Palladium UI/);

    // Path traversal blocked without leaking paths or files (raw HTTP request bypasses fetch URL normalization)
    for (const attack of [
      '/../secret.txt',
      '/%2e%2e/secret.txt',
      '/assets/%2e%2e/%2e%2e/secret.txt',
      '/..%5csecret.txt',
      '/assets/..%2f..%2fsecret.txt',
    ]) {
      const res = await rawHttpGet(ctx.baseUrl, attack);
      assert.ok(res.status === 400 || res.status === 403, `Expected 400/403 for ${attack}, got ${res.status}`);
      assert.ok(!res.body.includes('TOP_SECRET_OUTSIDE_DIST'));
      assert.ok(!res.body.includes(fixture.tmpDir));
    }
  } finally {
    await ctx.close();
    fs.rmSync(fixture.tmpDir, { recursive: true, force: true });
  }
});
