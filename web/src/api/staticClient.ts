import type {
  BookPage,
  CompendiumEntity,
  DashboardStats,
  EditionFilter,
  EngineMode,
  EntityType,
  MapImageSize,
  EntityWikiGroupTag,
  PaginatedResponse,
  RulesIssue,
  SearchHit,
  SourceBook,
  VisualPagesCatalog,
  WikiFirstLinkInfo,
  WikiFirstLinkStep,
  WikiGraphNode,
  WikiInconsistency,
  WikiNetworkPayload,
  WikiNetworkStatus,
  WorldAtlasPayload,
  WorldBasemapMeta,
} from '../types/compendium';

type RectificationRecord = NonNullable<CompendiumEntity['rectifications']>[number];
type CrossrefLink = NonNullable<CompendiumEntity['crossrefs']>[number];

interface ManifestRectRow {
  id: number;
  issue_id: number;
  target_table?: string;
  target_type?: string;
  target_slug?: string;
  patch_mode?: string;
  effective_edition?: string;
  rectified_patch_json?: string;
  rationale?: string;
  rationale_text?: string;
  issue_code?: string;
  title?: string;
  severity?: string;
  category?: string;
}

interface StaticManifest {
  stats: DashboardStats;
  sources: SourceBook[];
  issues: RulesIssue[];
  rectifications: ManifestRectRow[];
  crossrefs: Array<{
    from_entity_type?: string;
    from_entity_slug?: string;
    to_entity_type?: string;
    to_entity_slug?: string;
    from_type?: string;
    from_slug?: string;
    to_type?: string;
    to_slug?: string;
    relation_type?: string;
    relation?: string;
    note?: string;
    notes?: string;
  }>;
}

interface StaticSearchEntry {
  entity_type: EntityType;
  slug: string;
  name: string;
  category: string;
  book_code: string | null;
  edition: string | null;
  master_page: number | null;
  master_id: string | null;
  megaverse_leak_flag: number;
  snippet: string | null;
}

const DATA_BASE = `${(import.meta as { env?: { BASE_URL?: string } }).env?.BASE_URL ?? '/'}data`;
const FORBIDDEN_PATCH_KEYS = new Set(['__proto__', 'constructor', 'prototype']);

let manifestPromise: Promise<StaticManifest> | null = null;
let searchIndexPromise: Promise<StaticSearchEntry[]> | null = null;
let visualPagesPromise: Promise<VisualPagesCatalog> | null = null;
let wikiNetworkPromise: Promise<WikiNetworkPayload> | null = null;
let worldAtlasPromise: Promise<WorldAtlasPayload> | null = null;
const entityCache = new Map<EntityType, Promise<CompendiumEntity[]>>();

async function loadJson<T>(path: string): Promise<T> {
  const res = await fetch(`${DATA_BASE}/${path}`, {
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) {
    throw new Error(`Static data fetch failed (${res.status}): ${path}`);
  }
  return (await res.json()) as T;
}

function getManifest(_signal?: AbortSignal): Promise<StaticManifest> {
  if (!manifestPromise) {
    manifestPromise = loadJson<StaticManifest>('manifest.json').catch((err) => {
      manifestPromise = null;
      throw err;
    });
  }
  return manifestPromise;
}

function getSearchIndex(_signal?: AbortSignal): Promise<StaticSearchEntry[]> {
  if (!searchIndexPromise) {
    searchIndexPromise = loadJson<StaticSearchEntry[]>('search_index.json').catch((err) => {
      searchIndexPromise = null;
      throw err;
    });
  }
  return searchIndexPromise;
}

function getEntityList(type: EntityType, _signal?: AbortSignal): Promise<CompendiumEntity[]> {
  let p = entityCache.get(type);
  if (!p) {
    p = loadJson<CompendiumEntity[]>(`entities/${type}.json`).catch((err) => {
      entityCache.delete(type);
      throw err;
    });
    entityCache.set(type, p);
  }
  return p;
}

function getEntityCategory(type: EntityType, row: CompendiumEntity): string {
  const rec = row as Record<string, unknown>;
  if (type === 'occs') return String(rec.category ?? '');
  if (type === 'races') return String(rec.race_type ?? rec.race_group ?? '');
  if (type === 'creatures') return String(rec.creature_type ?? rec.taxonomy ?? '');
  if (type === 'spells') return String(rec.tradition ?? '');
  if (type === 'psionics' || type === 'skills') return String(rec.category ?? '');
  if (type === 'items') return String(rec.item_type ?? '');
  if (type === 'deities') return String(rec.pantheon ?? rec.deity_rank ?? '');
  if (type === 'locations') return String(rec.location_type ?? '');
  if (type === 'rules') return String(rec.rule_category ?? rec.subsystem ?? '');
  return '';
}

function matchesEdition(rowEdition: unknown, filter: EditionFilter): boolean {
  if (filter === 'all') return true;
  const ed = String(rowEdition ?? '').toLowerCase();
  if (filter === '2e') return ed === '2e' || ed === 'both' || ed === '';
  if (filter === '1e') return ed === '1e' || ed === '1e_revised' || ed === 'both';
  return true;
}

function editionMatchesRect(effectiveEdition: unknown, entityEdition: unknown): boolean {
  const eff = String(effectiveEdition ?? 'all').toLowerCase();
  if (!eff || eff === 'all' || eff === 'both') return true;
  const ent = String(entityEdition ?? '').toLowerCase();
  if (!ent) return true;
  if (eff === '1e') return ent === '1e' || ent === '1e_revised';
  return ent === eff;
}

function applyRectificationsToEntity(
  entity: CompendiumEntity,
  rects: ManifestRectRow[],
  mode: EngineMode,
): CompendiumEntity {
  if (rects.length === 0) return entity;
  const attached: RectificationRecord[] = [];
  const patched: Record<string, unknown> = { ...entity };
  const rawSnapshot: Record<string, unknown> = {};

  for (const r of rects) {
    if (!editionMatchesRect(r.effective_edition, entity.edition)) continue;
    let parsedPatch: Record<string, unknown> = {};
    if (r.rectified_patch_json) {
      try {
        parsedPatch = JSON.parse(r.rectified_patch_json) as Record<string, unknown>;
      } catch {
        parsedPatch = {};
      }
    }
    const rawVals: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(parsedPatch)) {
      if (FORBIDDEN_PATCH_KEYS.has(k)) continue;
      rawVals[k] = patched[k] ?? null;
      if (mode === 'rectified') {
        if (!(k in rawSnapshot)) {
          rawSnapshot[k] = patched[k] ?? null;
        }
        patched[k] = v;
      }
    }
    attached.push({
      issue_code: r.issue_code ?? `ISSUE-${r.issue_id}`,
      title: r.title ?? 'Rectified Rule',
      severity: r.severity,
      category: r.category,
      rationale: r.rationale ?? r.rationale_text,
      patch: parsedPatch,
      raw_values: rawVals,
    });
  }

  return {
    ...(patched as CompendiumEntity),
    is_rectified: attached.length > 0,
    rectifications: attached,
    raw_snapshot: Object.keys(rawSnapshot).length > 0 ? rawSnapshot : undefined,
  };
}

export async function staticFetchStats(signal?: AbortSignal): Promise<DashboardStats> {
  const m = await getManifest(signal);
  return m.stats;
}

export async function staticFetchSources(signal?: AbortSignal): Promise<SourceBook[]> {
  const m = await getManifest(signal);
  return m.sources;
}

export async function staticFetchEntities(
  params: {
    type: EntityType;
    edition: EditionFilter;
    mode: EngineMode;
    q?: string;
    book?: string;
    category?: string;
    hideLeaks?: boolean;
    sort?: string;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal,
): Promise<PaginatedResponse<CompendiumEntity>> {
  const [rows, manifest] = await Promise.all([
    getEntityList(params.type, signal),
    getManifest(signal),
  ]);

  const quarantinedSlugs = new Set<string>();
  const issueById = new Map<number, RulesIssue>(manifest.issues.map((i) => [Number(i.id ?? 0), i]));
  const rectsBySlug = new Map<string, ManifestRectRow[]>();
  for (const r of manifest.rectifications) {
    const rTable = r.target_table ?? r.target_type;
    if (rTable === params.type && r.target_slug) {
      const iss = r.issue_id ? issueById.get(Number(r.issue_id)) : undefined;
      const enriched: ManifestRectRow = {
        ...r,
        issue_code: r.issue_code ?? iss?.issue_code,
        title: r.title ?? iss?.title,
        severity: r.severity ?? iss?.severity,
        category: r.category ?? iss?.category,
      };
      const list = rectsBySlug.get(r.target_slug) ?? [];
      list.push(enriched);
      rectsBySlug.set(r.target_slug, list);
      if (r.patch_mode === 'quarantine') {
        quarantinedSlugs.add(r.target_slug);
      }
    }
  }

  const editionFiltered = rows.filter((r) => {
    if (!matchesEdition(r.edition, params.edition)) return false;
    if (params.hideLeaks) {
      if (Number(r.megaverse_leak_flag ?? 0) === 1) return false;
      if (params.mode === 'rectified' && quarantinedSlugs.has(r.slug)) return false;
    }
    return true;
  });

  const catSet = new Set<string>();
  const bookSet = new Set<string>();
  for (const r of editionFiltered) {
    const c = getEntityCategory(params.type, r);
    if (c) catSet.add(c);
    if (r.book_code) bookSet.add(r.book_code);
  }

  const q = params.q?.trim().toLowerCase() || '';
  const filtered = editionFiltered.filter((r) => {
    if (params.book && r.book_code !== params.book) return false;
    if (params.category && getEntityCategory(params.type, r) !== params.category) return false;
    if (q) {
      const rec = r as Record<string, unknown>;
      const hay = `${r.name ?? r.title ?? ''} ${rec.summary ?? ''} ${rec.description ?? ''} ${rec.powers_properties ?? ''} ${r.raw_excerpt ?? ''} ${r.book_code ?? ''} ${r.master_ref ?? ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const sort = params.sort ?? 'name';
  const numVal = (v: unknown): number => {
    if (typeof v === 'number' && Number.isFinite(v)) return v;
    const m = String(v ?? '').match(/-?\d+(?:\.\d+)?/);
    return m ? Number(m[0]) : Number.MAX_SAFE_INTEGER;
  };
  filtered.sort((a, b) => {
    const ar = a as Record<string, unknown>;
    const br = b as Record<string, unknown>;
    if (sort === 'name_desc') return String(b.name ?? b.title ?? '').localeCompare(String(a.name ?? a.title ?? ''));
    if (sort === 'page_asc' || sort === 'master_page') return Number(a.master_page ?? 0) - Number(b.master_page ?? 0);
    if (sort === 'book_asc') return String(a.book_code ?? '').localeCompare(String(b.book_code ?? ''));
    if (sort === 'spell_level' || sort === 'ppe_cost_min' || sort === 'isp_cost_min' || sort === 'base_pct' || sort === 'cost_gold') {
      const diff = numVal(ar[sort]) - numVal(br[sort]);
      if (diff !== 0) return diff;
    } else if (sort !== 'name' && sort !== 'name_asc') {
      const diff = String(ar[sort] ?? '').localeCompare(String(br[sort] ?? ''));
      if (diff !== 0) return diff;
    }
    return String(a.name ?? a.title ?? '').localeCompare(String(b.name ?? b.title ?? ''));
  });

  const limit = params.limit ?? 50;
  const offset = params.offset ?? 0;
  const pageItems = filtered.slice(offset, offset + limit).map((item) => {
    const rects = rectsBySlug.get(item.slug) ?? [];
    return applyRectificationsToEntity(item, rects, params.mode);
  });

  return {
    items: pageItems,
    total: filtered.length,
    limit,
    offset,
    facets: {
      category: Array.from(catSet).sort(),
      book: Array.from(bookSet).sort(),
    },
  };
}

function getWikiNetwork(_signal?: AbortSignal): Promise<WikiNetworkPayload> {
  if (!wikiNetworkPromise) {
    wikiNetworkPromise = loadJson<WikiNetworkPayload>('wiki_network.json').catch((err) => {
      wikiNetworkPromise = null;
      throw err;
    });
  }
  return wikiNetworkPromise;
}

function traceFirstLinkFromGraph(
  startId: string,
  nodeMap: Map<string, WikiGraphNode>,
  edgeRelMap: Map<string, string>,
  hubIds: Set<string>,
): WikiFirstLinkInfo | null {
  const start = nodeMap.get(startId);
  if (!start) return null;
  const path: WikiFirstLinkStep[] = [
    { type: start.entity_type, slug: start.slug, name: start.name, group: start.group },
  ];
  const visited = new Set<string>([startId]);
  let cur = start;
  let cycle = false;
  for (let step = 0; step < 18; step++) {
    if (!cur.first_link) break;
    const nxt = nodeMap.get(cur.first_link);
    if (!nxt) break;
    const rel = edgeRelMap.get(`${cur.id}->${nxt.id}`) ?? 'references';
    path.push({
      type: nxt.entity_type,
      slug: nxt.slug,
      name: nxt.name,
      group: nxt.group,
      relation: rel,
    });
    if (visited.has(nxt.id)) {
      cycle = true;
      break;
    }
    visited.add(nxt.id);
    cur = nxt;
    if (hubIds.has(nxt.id)) break;
  }
  const firstStep = path[1];
  const term = path[path.length - 1];
  return {
    target_type: firstStep ? String(firstStep.type) : null,
    target_slug: firstStep ? firstStep.slug : null,
    relation: firstStep?.relation ?? null,
    path,
    path_length: Math.max(0, path.length - 1),
    terminal_type: path.length > 1 ? String(term.type) : null,
    terminal_slug: path.length > 1 ? term.slug : null,
    cycle_detected: cycle,
  };
}

export async function staticFetchEntityDetail(
  type: EntityType,
  slug: string,
  mode: EngineMode,
  signal?: AbortSignal,
): Promise<CompendiumEntity> {
  const [rows, manifest, searchIdx, wikiNet] = await Promise.all([
    getEntityList(type, signal),
    getManifest(signal),
    getSearchIndex(signal).catch(() => [] as StaticSearchEntry[]),
    getWikiNetwork(signal).catch(() => null),
  ]);
  const found = rows.find((r) => r.slug === slug);
  if (!found) {
    throw new Error(`Entity not found: ${type}/${slug}`);
  }

  const rects = manifest.rectifications.filter(
    (r) => (r.target_table ?? r.target_type) === type && r.target_slug === slug,
  );
  const issueById = new Map<number, RulesIssue>(manifest.issues.map((i) => [Number(i.id ?? 0), i]));
  const enrichedRects = rects.map((r) => {
    const iss = r.issue_id ? issueById.get(Number(r.issue_id)) : undefined;
    return {
      ...r,
      issue_code: r.issue_code ?? iss?.issue_code,
      title: r.title ?? iss?.title,
      severity: r.severity ?? iss?.severity,
      category: r.category ?? iss?.category,
    };
  });

  const nameByKey = new Map<string, string>(
    searchIdx.map((entry) => [`${entry.entity_type}:${entry.slug}`, entry.name]),
  );
  for (const iss of manifest.issues) {
    nameByKey.set(`rules_issues:${iss.issue_code}`, `${iss.issue_code}: ${iss.title}`);
  }

  const crossrefs: CrossrefLink[] = [];
  const seenCr = new Set<string>();
  const pushCr = (cr: CrossrefLink) => {
    const key = `${cr.direction ?? ''}:${cr.target_type}:${cr.target_slug}:${cr.relation ?? ''}`;
    if (seenCr.has(key)) return;
    seenCr.add(key);
    crossrefs.push(cr);
  };

  // Curated rules_issues crossrefs from manifest
  for (const c of manifest.crossrefs) {
    const ft = c.from_entity_type ?? c.from_type ?? '';
    const fs = c.from_entity_slug ?? c.from_slug ?? '';
    const tt = c.to_entity_type ?? c.to_type ?? '';
    const ts = c.to_entity_slug ?? c.to_slug ?? '';
    if ((ft === type && fs === slug) || (tt === type && ts === slug)) {
      const isOutgoing = ft === type && fs === slug;
      const targetType = isOutgoing ? tt : ft;
      const targetSlug = isOutgoing ? ts : fs;
      pushCr({
        source_type: type,
        source_slug: slug,
        target_type: targetType,
        target_slug: targetSlug,
        target_name: nameByKey.get(`${targetType}:${targetSlug}`) ?? targetSlug,
        relation: c.relation_type ?? c.relation ?? 'related',
        direction: isOutgoing ? 'outgoing' : 'incoming',
        note: c.note ?? c.notes ?? null,
      });
    }
  }

  let wikiGroups: EntityWikiGroupTag[] = [];
  let firstLink: WikiFirstLinkInfo | null = null;
  let wikiInconsistencies: WikiInconsistency[] = [];

  if (wikiNet) {
    const selfId = `${type}:${slug}`;
    const nodeMap = new Map<string, WikiGraphNode>(wikiNet.nodes.map((n) => [n.id, n]));
    const groupMap = new Map(wikiNet.subject_groups.map((g) => [g.slug, g]));
    const hubIds = new Set<string>(
      wikiNet.subject_groups
        .filter((g) => g.hub_entity_type && g.hub_entity_slug)
        .map((g) => `${g.hub_entity_type}:${g.hub_entity_slug}`),
    );
    const edgeRelMap = new Map<string, string>();

    for (const e of wikiNet.edges) {
      const ek = `${e.source}->${e.target}`;
      if (e.is_first_link || !edgeRelMap.has(ek)) {
        edgeRelMap.set(ek, e.relation);
      }
      if (e.source === selfId || e.target === selfId) {
        const isOutgoing = e.source === selfId;
        const otherId = isOutgoing ? e.target : e.source;
        const sep = otherId.indexOf(':');
        const targetType = sep > 0 ? otherId.slice(0, sep) : '';
        const targetSlug = sep > 0 ? otherId.slice(sep + 1) : otherId;
        const otherNode = nodeMap.get(otherId);
        pushCr({
          source_type: type,
          source_slug: slug,
          target_type: targetType,
          target_slug: targetSlug,
          target_name: otherNode?.name ?? nameByKey.get(otherId) ?? targetSlug,
          relation: e.relation,
          direction: isOutgoing ? 'outgoing' : 'incoming',
          is_first_link: isOutgoing && e.is_first_link,
          evidence_master_page: e.evidence_master_page ?? null,
        });
      }
    }

    const selfNode = nodeMap.get(selfId);
    if (selfNode) {
      const pGrp = groupMap.get(selfNode.group);
      if (pGrp) {
        wikiGroups.push({
          slug: pGrp.slug,
          name: pGrp.name,
          color_hex: pGrp.color_hex,
          is_primary: true,
          subcluster: selfNode.subcluster,
        });
      }
      for (const secSlug of selfNode.secondary_groups) {
        const sGrp = groupMap.get(secSlug);
        if (sGrp) {
          wikiGroups.push({
            slug: sGrp.slug,
            name: sGrp.name,
            color_hex: sGrp.color_hex,
            is_primary: false,
          });
        }
      }
      firstLink = traceFirstLinkFromGraph(selfId, nodeMap, edgeRelMap, hubIds);
    }

    wikiInconsistencies = wikiNet.inconsistencies.filter(
      (inc) =>
        (inc.entity_a_type === type && inc.entity_a_slug === slug) ||
        (inc.entity_b_type === type && inc.entity_b_slug === slug),
    );
  }

  const applied = applyRectificationsToEntity(found, enrichedRects, mode);
  return {
    ...applied,
    crossrefs,
    wiki_groups: wikiGroups,
    first_link: firstLink,
    wiki_inconsistencies: wikiInconsistencies,
  };
}

export async function staticFetchSearch(
  params: { q: string; edition: EditionFilter; mode: EngineMode; hideLeaks?: boolean; limit?: number },
  signal?: AbortSignal,
): Promise<SearchHit[]> {
  const rawQ = params.q.trim();
  if (!rawQ) return [];
  const [index, manifest] = await Promise.all([
    getSearchIndex(signal),
    getManifest(signal),
  ]);

  const quarantined = new Set<string>();
  if (params.mode === 'rectified') {
    for (const r of manifest.rectifications) {
      const rTable = r.target_table ?? r.target_type;
      if (r.patch_mode === 'quarantine' && rTable && r.target_slug) {
        quarantined.add(`${rTable}:${r.target_slug}`);
      }
    }
  }

  const qLow = rawQ.toLowerCase();
  const limit = params.limit ?? 24;
  const scored: Array<{ score: number; hit: SearchHit }> = [];

  for (const row of index) {
    if (!matchesEdition(row.edition, params.edition)) continue;
    if (params.hideLeaks) {
      if (row.megaverse_leak_flag === 1) continue;
      if (quarantined.has(`${row.entity_type}:${row.slug}`)) continue;
    }
    const nameLow = row.name.toLowerCase();
    const snipLow = (row.snippet ?? '').toLowerCase();
    const mRef = (row.master_id ?? '').toLowerCase();
    let score = 0;
    if (nameLow === qLow || mRef === qLow) score = 100;
    else if (nameLow.startsWith(qLow)) score = 60;
    else if (nameLow.includes(qLow)) score = 30;
    else if (snipLow.includes(qLow)) score = 10;
    if (score > 0) {
      scored.push({
        score,
        hit: {
          kind: 'entity',
          entity_type: row.entity_type,
          slug: row.slug,
          name: row.name,
          book_code: row.book_code,
          edition: row.edition,
          master_id: row.master_id,
          master_page: row.master_page,
          snippet: row.snippet,
          megaverse_leak_flag: row.megaverse_leak_flag,
        },
      });
    }
  }

  scored.sort((a, b) => b.score - a.score || a.hit.name.localeCompare(b.hit.name));
  return scored.slice(0, limit).map((s) => s.hit);
}

export async function staticFetchPage(masterRef: string | number, signal?: AbortSignal): Promise<BookPage> {
  const numStr =
    typeof masterRef === 'number'
      ? String(masterRef)
      : masterRef.trim().replace(/^M-0*/i, '') || masterRef.trim();
  const masterPage = Number.parseInt(numStr, 10);
  const manifest = await getManifest(signal);

  const src = manifest.sources.find(
    (s) =>
      typeof s.divider_master_page === 'number' &&
      typeof s.end_master_page === 'number' &&
      masterPage >= s.divider_master_page &&
      masterPage <= s.end_master_page,
  );

  const offset = Number((src as unknown as Record<string, unknown>)?.page_offset ?? 1);
  const divM = Number(src?.divider_master_page ?? 0);
  const srcPdfPage = src ? Math.max(0, masterPage - divM) : null;
  const printedPage = srcPdfPage && srcPdfPage > 0 ? Math.max(1, srcPdfPage - offset) : null;
  const masterId = `M-${String(Number.isFinite(masterPage) ? masterPage : 0).padStart(4, '0')}`;

  const matchingIssues = manifest.issues.filter(
    (i) =>
      i.primary_master_page === masterPage ||
      i.secondary_master_page === masterPage ||
      i.raw_evidence_a_page === masterPage ||
      i.raw_evidence_b_page === masterPage,
  );

  const lines = [
    `[Static GitHub Pages Citation Card — ${masterId}]`,
    src
      ? `Source Volume: ${src.code} — ${src.title} (${src.edition_label ?? src.edition})`
      : 'Source Volume: Compendium Front Matter',
    srcPdfPage !== null
      ? `Location: Source PDF p. ${srcPdfPage}${printedPage !== null ? ` · Printed Book p. ${printedPage}` : ''}`
      : 'Location: Compendium Index / Front Matter',
    '',
    `Full verbatim OCR book-page text (${manifest.stats.book_pages.toLocaleString()} pages) is omitted from the public GitHub Pages`,
    'build to respect Palladium Books copyright. To read full verbatim pages locally, run:',
    '  npm start   (from the palladium-fantasy-db repository)',
  ];

  if (matchingIssues.length > 0) {
    lines.push('', 'Rules Issues citing this Master Page:');
    for (const iss of matchingIssues) {
      lines.push(`  • ${iss.issue_code}: ${iss.title} [${iss.severity}]`);
    }
  }

  return {
    book_code: src?.code ?? 'FM',
    book_title: src?.title ?? 'Compendium Front Matter',
    book_short_title: src?.short_title ?? 'Front Matter',
    edition: src?.edition_label ?? src?.edition ?? null,
    master_page: Number.isFinite(masterPage) ? masterPage : 0,
    master_id: masterId,
    src_pdf_page: srcPdfPage,
    printed_page: printedPage,
    is_divider: src ? masterPage === divM : false,
    megaverse_leak_flag: 0,
    megaverse_terms: null,
    text_content: lines.join('\n'),
    prev_master_page: masterPage > 1 ? masterPage - 1 : null,
    next_master_page: masterPage < manifest.stats.book_pages ? masterPage + 1 : null,
  };
}

export async function staticFetchIssues(
  params: { severity?: string; category?: string; q?: string },
  signal?: AbortSignal,
): Promise<RulesIssue[]> {
  const m = await getManifest(signal);
  const q = params.q?.trim().toLowerCase() || '';
  return m.issues.filter((i) => {
    if (params.severity && i.severity !== params.severity) return false;
    if (params.category && i.category !== params.category) return false;
    if (q) {
      const hay = `${i.issue_code} ${i.title} ${i.analysis ?? i.analysis_text ?? ''} ${i.recommended_ruling ?? ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export async function staticFetchIssueDetail(issueCode: string, signal?: AbortSignal): Promise<RulesIssue> {
  const m = await getManifest(signal);
  const found = m.issues.find((i) => i.issue_code === issueCode);
  if (!found) {
    throw new Error(`Issue not found: ${issueCode}`);
  }
  return found;
}

export async function staticFetchVisualPages(_signal?: AbortSignal): Promise<VisualPagesCatalog | null> {
  if (!visualPagesPromise) {
    visualPagesPromise = loadJson<VisualPagesCatalog>('visual_pages.json');
  }
  try {
    return await visualPagesPromise;
  } catch {
    visualPagesPromise = null;
    return null;
  }
}

export async function staticFetchWikiNetwork(signal?: AbortSignal): Promise<WikiNetworkPayload> {
  return getWikiNetwork(signal);
}

export async function staticFetchWikiStatus(signal?: AbortSignal): Promise<WikiNetworkStatus | null> {
  try {
    const net = await getWikiNetwork(signal);
    return net.meta;
  } catch {
    return null;
  }
}

export async function staticFetchWikiInconsistencies(
  params: { severity?: string; kind?: string; status?: string; q?: string } = {},
  signal?: AbortSignal,
): Promise<WikiInconsistency[]> {
  const net = await getWikiNetwork(signal);
  const q = params.q?.trim().toLowerCase() || '';
  return net.inconsistencies.filter((inc) => {
    if (params.severity && inc.severity !== params.severity) return false;
    if (params.kind && inc.kind !== params.kind) return false;
    if (params.status && inc.status !== params.status) return false;
    if (q) {
      const hay = `${inc.inconsistency_code} ${inc.title} ${inc.summary} ${inc.entity_a_slug} ${inc.entity_b_slug ?? ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export function staticGetMapImageUrl(slug: string, size: MapImageSize = 'full'): string {
  const dir = size === 'thumb' ? 'thumbs' : size;
  return `${DATA_BASE}/map_images/${dir}/${encodeURIComponent(slug)}.webp`;
}

export function staticGetBasemapImageUrl(basemapId: string): string {
  return `${DATA_BASE}/map_images/basemaps/${encodeURIComponent(basemapId)}.webp`;
}

export function staticGetBasemapTileUrl(basemapId: string, z: number, col: number, row: number): string {
  return `${DATA_BASE}/map_images/tiles/${encodeURIComponent(basemapId)}/${z}/${col}_${row}.webp`;
}

export async function staticFetchWorldAtlas(_signal?: AbortSignal): Promise<WorldAtlasPayload> {
  if (!worldAtlasPromise) {
    worldAtlasPromise = Promise.all([
      loadJson<WorldAtlasPayload>('world_maps.json'),
      loadJson<{ rendered_images?: number; basemaps?: WorldBasemapMeta[] }>('map_images/manifest.json').catch(
        () => null,
      ),
    ])
      .then(([atlas, imgManifest]) => {
        if (imgManifest && ((imgManifest.rendered_images ?? 0) > 0 || (imgManifest.basemaps?.length ?? 0) > 0)) {
          return {
            ...atlas,
            map_images: {
              available: true,
              count: imgManifest.rendered_images ?? 0,
              basemaps: Array.isArray(imgManifest.basemaps) ? imgManifest.basemaps : [],
            },
          };
        }
        return atlas;
      })
      .catch((err) => {
        worldAtlasPromise = null;
        throw err;
      });
  }
  return worldAtlasPromise;
}
