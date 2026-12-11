import type {
  BookPage,
  CompendiumEntity,
  DashboardStats,
  EditionFilter,
  EngineMode,
  EntityType,
  MapImageSize,
  PaginatedResponse,
  RulesIssue,
  SearchHit,
  SourceBook,
  VisualPagesCatalog,
  WikiArticle,
  WikiInconsistency,
  WikiNetworkPayload,
  WikiNetworkStatus,
  WorldAtlasPayload,
} from '../types/compendium';

import {
  staticFetchEntities,
  staticFetchEntityDetail,
  staticFetchIssueDetail,
  staticFetchIssues,
  staticFetchPage,
  staticFetchSearch,
  staticFetchSources,
  staticFetchStats,
  staticFetchVisualPages,
  staticFetchWikiInconsistencies,
  staticFetchWikiNetwork,
  staticFetchWikiStatus,
  staticFetchWorldAtlas,
  staticGetBasemapImageUrl,
  staticGetMapImageUrl,
  staticGetBasemapTileUrl,
} from './staticClient';

const API_BASE = '/api/v1';
const IS_STATIC = import.meta.env.VITE_STATIC_MODE === 'true';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, {
    headers: { Accept: 'application/json' },
    signal,
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { error?: string; message?: string };
      if (body.error || body.message) {
        message = body.error ?? body.message ?? message;
      }
    } catch {
      // keep default status message
    }
    throw new ApiError(message, res.status);
  }
  return (await res.json()) as T;
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') {
      sp.set(k, String(v));
    }
  }
  const str = sp.toString();
  return str ? `?${str}` : '';
}

export async function fetchStats(signal?: AbortSignal): Promise<DashboardStats> {
  if (IS_STATIC) return staticFetchStats(signal);
  const raw = await fetchJson<Record<string, unknown>>(`${API_BASE}/stats`, signal);
  const countsObj = (raw.counts ?? raw.entities ?? raw) as Record<string, unknown>;
  const getNum = (obj: Record<string, unknown>, ...keys: string[]): number => {
    for (const k of keys) {
      if (typeof obj[k] === 'number') return obj[k] as number;
    }
    return 0;
  };
  return {
    sources: getNum(raw, 'sources', 'books', 'source_count'),
    book_pages: getNum(raw, 'book_pages', 'pages', 'page_count'),
    toc_entries: getNum(raw, 'toc_entries', 'toc', 'toc_count'),
    megaverse_leaks: getNum(raw, 'megaverse_leaks', 'quarantined_pages', 'leak_count'),
    rules_issues: getNum(raw, 'rules_issues', 'issues', 'issue_count'),
    rectifications: getNum(raw, 'rectifications', 'rectification_count'),
    world_maps: typeof raw.world_maps === 'number' ? raw.world_maps : undefined,
    wiki_links: typeof raw.wiki_links === 'number' ? raw.wiki_links : undefined,
    wiki_inconsistencies: typeof raw.wiki_inconsistencies === 'number' ? raw.wiki_inconsistencies : undefined,
    wiki_version: typeof raw.wiki_version === 'string' ? raw.wiki_version : undefined,
    counts: {
      occs: getNum(countsObj, 'occs'),
      races: getNum(countsObj, 'races'),
      creatures: getNum(countsObj, 'creatures'),
      spells: getNum(countsObj, 'spells'),
      psionics: getNum(countsObj, 'psionics'),
      skills: getNum(countsObj, 'skills'),
      items: getNum(countsObj, 'items'),
      deities: getNum(countsObj, 'deities'),
      locations: getNum(countsObj, 'locations'),
      rules: getNum(countsObj, 'rules'),
    },
  };
}

export async function fetchSources(signal?: AbortSignal): Promise<SourceBook[]> {
  if (IS_STATIC) return staticFetchSources(signal);
  const raw = await fetchJson<SourceBook[] | { items?: SourceBook[]; sources?: SourceBook[] }>(
    `${API_BASE}/sources`,
    signal,
  );
  const list = Array.isArray(raw) ? raw : raw.items ?? raw.sources ?? [];
  return list.map((s) => {
    const rec = s as unknown as Record<string, unknown>;
    const canonicalEdition = String(rec.edition_code ?? rec.edition ?? '');
    return {
      ...s,
      code: String(rec.book_code ?? rec.code ?? ''),
      edition: canonicalEdition,
      edition_code: canonicalEdition,
      edition_label: typeof rec.edition_label === 'string' ? rec.edition_label : undefined,
    };
  });
}

export interface ListEntitiesParams {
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
}

export async function fetchEntities(
  params: ListEntitiesParams,
  signal?: AbortSignal,
): Promise<PaginatedResponse<CompendiumEntity>> {
  if (IS_STATIC) return staticFetchEntities(params, signal);
  const qs = buildQuery({
    edition: params.edition === 'all' ? undefined : params.edition,
    mode: params.mode,
    q: params.q?.trim() || undefined,
    book: params.book || undefined,
    category: params.category || undefined,
    hide_leaks: params.hideLeaks ? '1' : '0',
    sort: params.sort || undefined,
    limit: params.limit ?? 50,
    offset: params.offset ?? 0,
  });
  const raw = await fetchJson<Record<string, unknown>>(`${API_BASE}/entities/${params.type}${qs}`, signal);
  const items = (raw.items ?? raw.data ?? raw.results ?? (Array.isArray(raw) ? raw : [])) as CompendiumEntity[];
  const total = typeof raw.total === 'number' ? raw.total : items.length;
  return {
    items,
    total,
    limit: typeof raw.limit === 'number' ? raw.limit : params.limit ?? 50,
    offset: typeof raw.offset === 'number' ? raw.offset : params.offset ?? 0,
    facets: (raw.facets as Record<string, string[]> | undefined) ?? undefined,
  };
}

export async function fetchEntityDetail(
  type: EntityType,
  slug: string,
  mode: EngineMode,
  signal?: AbortSignal,
): Promise<CompendiumEntity> {
  if (IS_STATIC) return staticFetchEntityDetail(type, slug, mode, signal);
  const qs = buildQuery({ mode });
  const raw = await fetchJson<Record<string, unknown>>(
    `${API_BASE}/entities/${type}/${encodeURIComponent(slug)}${qs}`,
    signal,
  );
  if (raw.entity && typeof raw.entity === 'object') {
    return {
      ...(raw.entity as CompendiumEntity),
      rectifications: (raw.rectifications as CompendiumEntity['rectifications']) ?? (raw.entity as CompendiumEntity).rectifications,
      crossrefs: (raw.crossrefs as CompendiumEntity['crossrefs']) ?? (raw.entity as CompendiumEntity).crossrefs,
    };
  }
  return raw as CompendiumEntity;
}

export async function fetchSearch(
  params: { q: string; edition: EditionFilter; mode: EngineMode; hideLeaks?: boolean; limit?: number },
  signal?: AbortSignal,
): Promise<SearchHit[]> {
  if (IS_STATIC) return staticFetchSearch(params, signal);
  if (!params.q.trim()) return [];
  const qs = buildQuery({
    q: params.q.trim(),
    edition: params.edition === 'all' ? undefined : params.edition,
    mode: params.mode,
    hide_leaks: params.hideLeaks ? '1' : '0',
    limit: params.limit ?? 24,
  });
  const raw = await fetchJson<Record<string, unknown> | SearchHit[]>(`${API_BASE}/search${qs}`, signal);
  if (Array.isArray(raw)) return raw;

  const hits: SearchHit[] = [];
  const entities = (raw.entities ?? raw.items ?? raw.results ?? []) as Array<Record<string, unknown>>;
  for (const row of entities) {
    if (row.kind === 'page') {
      hits.push({
        kind: 'page',
        name: String(row.name ?? row.title ?? row.master_id ?? 'Book Page'),
        book_code: (row.book_code as string) ?? null,
        edition: (row.edition as string) ?? null,
        master_id: (row.master_id as string) ?? null,
        master_page: typeof row.master_page === 'number' ? row.master_page : null,
        snippet: (row.snippet as string) ?? null,
        megaverse_leak_flag: row.megaverse_leak_flag as number | boolean | undefined,
      });
    } else {
      hits.push({
        kind: 'entity',
        entity_type: (row.entity_type ?? row.type) as EntityType,
        slug: String(row.slug ?? ''),
        name: String(row.name ?? row.title ?? ''),
        book_code: (row.book_code as string) ?? null,
        edition: (row.edition as string) ?? null,
        master_id: (row.master_id as string) ?? null,
        master_page: typeof row.master_page === 'number' ? row.master_page : null,
        snippet: (row.snippet as string) ?? null,
        megaverse_leak_flag: row.megaverse_leak_flag as number | boolean | undefined,
      });
    }
  }
  const pages = (raw.pages ?? []) as Array<Record<string, unknown>>;
  for (const p of pages) {
    hits.push({
      kind: 'page',
      name: `${String(p.book_code ?? '')} · ${String(p.master_id ?? `M-${String(p.master_page ?? '').padStart(4, '0')}`)}`,
      book_code: (p.book_code as string) ?? null,
      edition: (p.edition as string) ?? null,
      master_id: (p.master_id as string) ?? null,
      master_page: typeof p.master_page === 'number' ? p.master_page : null,
      snippet: (p.snippet as string) ?? null,
      megaverse_leak_flag: p.megaverse_leak_flag as number | boolean | undefined,
    });
  }
  return hits;
}

export async function fetchPage(masterRef: string | number, signal?: AbortSignal): Promise<BookPage> {
  if (IS_STATIC) return staticFetchPage(masterRef, signal);
  const normalized =
    typeof masterRef === 'number'
      ? String(masterRef)
      : masterRef.trim().replace(/^M-0*/i, '') || masterRef.trim();
  const raw = await fetchJson<Record<string, unknown>>(
    `${API_BASE}/pages/${encodeURIComponent(normalized)}`,
    signal,
  );
  const page = (raw.page ?? raw) as Record<string, unknown>;
  const num = Number(page.master_page ?? normalized);
  return {
    id: typeof page.id === 'number' ? page.id : undefined,
    book_code: String(page.book_code ?? ''),
    book_title: (page.book_title as string) ?? (page.title as string) ?? null,
    book_short_title: (page.book_short_title as string) ?? (page.short_title as string) ?? null,
    edition: (page.edition_label as string) ?? (page.edition as string) ?? null,
    master_page: Number.isFinite(num) ? num : 0,
    master_id:
      typeof page.master_ref === 'string' && page.master_ref
        ? page.master_ref
        : typeof page.master_id === 'string' && page.master_id
          ? page.master_id
          : `M-${String(Number.isFinite(num) ? num : 0).padStart(4, '0')}`,
    src_pdf_page: typeof page.src_pdf_page === 'number' ? page.src_pdf_page : null,
    printed_page: typeof page.printed_page === 'number' ? page.printed_page : null,
    is_divider: page.is_divider as number | boolean | undefined,
    megaverse_leak_flag: page.megaverse_leak_flag as number | boolean | undefined,
    megaverse_terms: (page.megaverse_leak_terms as string) ?? (page.megaverse_terms as string) ?? null,
    text_content: String(page.raw_text ?? page.text_content ?? page.text ?? page.content ?? ''),
    prev_master_page: typeof page.prev_master_page === 'number' ? page.prev_master_page : num > 1 ? num - 1 : null,
    next_master_page: typeof page.next_master_page === 'number' ? page.next_master_page : num + 1,
  };
}

export async function fetchIssues(
  params: { severity?: string; category?: string; q?: string },
  signal?: AbortSignal,
): Promise<RulesIssue[]> {
  if (IS_STATIC) return staticFetchIssues(params, signal);
  const qs = buildQuery({
    severity: params.severity || undefined,
    category: params.category || undefined,
    q: params.q?.trim() || undefined,
  });
  const raw = await fetchJson<RulesIssue[] | { items?: RulesIssue[]; issues?: RulesIssue[] }>(
    `${API_BASE}/issues${qs}`,
    signal,
  );
  if (Array.isArray(raw)) return raw;
  return raw.items ?? raw.issues ?? [];
}

export async function fetchIssueDetail(issueCode: string, signal?: AbortSignal): Promise<RulesIssue> {
  if (IS_STATIC) return staticFetchIssueDetail(issueCode, signal);
  const raw = await fetchJson<Record<string, unknown>>(
    `${API_BASE}/issues/${encodeURIComponent(issueCode)}`,
    signal,
  );
  if (raw.issue && typeof raw.issue === 'object') {
    return {
      ...(raw.issue as RulesIssue),
      rectifications: (raw.rectifications as RulesIssue['rectifications']) ?? (raw.issue as RulesIssue).rectifications,
    };
  }
  return raw as RulesIssue;
}

export async function fetchVisualPages(signal?: AbortSignal): Promise<VisualPagesCatalog | null> {
  if (IS_STATIC) return staticFetchVisualPages(signal);
  try {
    return await fetchJson<VisualPagesCatalog>(`${API_BASE}/visual-pages`, signal);
  } catch {
    return null;
  }
}

export async function fetchWikiStatus(signal?: AbortSignal): Promise<WikiNetworkStatus | null> {
  if (IS_STATIC) return staticFetchWikiStatus(signal);
  try {
    return await fetchJson<WikiNetworkStatus>(`${API_BASE}/wiki/status`, signal);
  } catch {
    return null;
  }
}

export async function fetchWikiNetwork(signal?: AbortSignal): Promise<WikiNetworkPayload> {
  if (IS_STATIC) return staticFetchWikiNetwork(signal);
  return fetchJson<WikiNetworkPayload>(`${API_BASE}/wiki/network`, signal);
}

export async function fetchWikiInconsistencies(
  params: { severity?: string; kind?: string; status?: string; q?: string } = {},
  signal?: AbortSignal,
): Promise<WikiInconsistency[]> {
  if (IS_STATIC) return staticFetchWikiInconsistencies(params, signal);
  const qs = buildQuery({
    severity: params.severity || undefined,
    kind: params.kind || undefined,
    status: params.status || undefined,
    q: params.q?.trim() || undefined,
  });
  const raw = await fetchJson<{ items?: WikiInconsistency[] } | WikiInconsistency[]>(
    `${API_BASE}/wiki/inconsistencies${qs}`,
    signal,
  );
  return Array.isArray(raw) ? raw : raw.items ?? [];
}

export async function fetchWorldAtlas(signal?: AbortSignal): Promise<WorldAtlasPayload> {
  if (IS_STATIC) return staticFetchWorldAtlas(signal);
  return fetchJson<WorldAtlasPayload>(`${API_BASE}/maps`, signal);
}

export function getMapImageUrl(slug: string, size: MapImageSize = 'full'): string {
  if (IS_STATIC) return staticGetMapImageUrl(slug, size);
  return `${API_BASE}/maps/${encodeURIComponent(slug)}/image?size=${size}`;
}

export function getBasemapTileUrl(basemapId: string, z: number, col: number, row: number): string {
  if (IS_STATIC) return staticGetBasemapTileUrl(basemapId, z, col, row);
  return `${API_BASE}/maps/tiles/${encodeURIComponent(basemapId)}/${z}/${col}_${row}`;
}

export function getBasemapImageUrl(basemapId: string): string {
  if (IS_STATIC) return staticGetBasemapImageUrl(basemapId);
  return `${API_BASE}/maps/basemaps/${encodeURIComponent(basemapId)}`;
}

export const IS_STATIC_BUILD = IS_STATIC;

const articleCache = new Map<EntityType, Promise<Record<string, WikiArticle>>>();
const ARTICLES_BASE = `${(import.meta as { env?: { BASE_URL?: string } }).env?.BASE_URL ?? '/'}data/articles`;

/** Articles are static JSON in both modes (the local server serves web/dist, which includes public/data). */
export function fetchArticle(type: EntityType, slug: string): Promise<WikiArticle | null> {
  let pending = articleCache.get(type);
  if (!pending) {
    pending = fetch(`${ARTICLES_BASE}/${type}.json`, { headers: { Accept: 'application/json' } })
      .then((res) => (res.ok ? (res.json() as Promise<Record<string, WikiArticle>>) : {}))
      .catch(() => {
        articleCache.delete(type);
        return {};
      });
    articleCache.set(type, pending);
  }
  return pending.then((all) => all[slug] ?? null);
}
