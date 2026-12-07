/**
 * Pure wiki-network graph utilities: first-link path tracing, BFS shortest path,
 * local ego-subgraph extraction, and inline first-mention prose link annotation.
 *
 * Zero DOM dependencies — fully unit-testable under Node.
 */

import type {
  CrossReference,
  EntityType,
  WikiGraphEdge,
  WikiGraphNode,
} from '../types/compendium';

export interface TracedPath {
  nodeIds: string[];
  edgeKeys: Set<string>;
  cycleDetected: boolean;
}

export interface LocalSubgraph {
  nodes: WikiGraphNode[];
  edges: WikiGraphEdge[];
}

export interface InlineLinkTarget {
  target_type: EntityType;
  target_slug: string;
  target_name: string;
  relation?: string;
  is_first_link?: boolean;
}

export type InlineProseSegment =
  | { kind: 'text'; text: string }
  | { kind: 'link'; text: string; target: InlineLinkTarget };

export function edgeKey(source: string, target: string): string {
  return `${source}->${target}`;
}

/**
 * Follow each node's canonical first_link pointer until a hub, dead end, or cycle.
 */
export function traceFirstLinkPath(
  startId: string,
  nodeMap: Map<string, WikiGraphNode>,
  hubIds: Set<string>,
  maxDepth = 18,
): TracedPath {
  const start = nodeMap.get(startId);
  if (!start) {
    return { nodeIds: [], edgeKeys: new Set(), cycleDetected: false };
  }

  const nodeIds: string[] = [startId];
  const edgeKeys = new Set<string>();
  const visited = new Set<string>([startId]);
  let cur = start;
  let cycleDetected = false;

  for (let step = 0; step < maxDepth; step++) {
    const nextId = cur.first_link;
    if (!nextId) break;
    const nxt = nodeMap.get(nextId);
    if (!nxt) break;
    edgeKeys.add(edgeKey(cur.id, nxt.id));
    nodeIds.push(nxt.id);
    if (visited.has(nxt.id)) {
      cycleDetected = true;
      break;
    }
    visited.add(nxt.id);
    cur = nxt;
    if (hubIds.has(nxt.id)) {
      break;
    }
  }

  return { nodeIds, edgeKeys, cycleDetected };
}

/**
 * Unweighted BFS shortest path (undirected) between two wiki entities.
 */
export function findShortestPath(
  startId: string,
  endId: string,
  edges: WikiGraphEdge[],
): TracedPath | null {
  if (!startId || !endId) return null;
  if (startId === endId) {
    return { nodeIds: [startId], edgeKeys: new Set(), cycleDetected: false };
  }

  const adj = new Map<string, string[]>();
  for (const e of edges) {
    let a = adj.get(e.source);
    if (!a) {
      a = [];
      adj.set(e.source, a);
    }
    a.push(e.target);

    let b = adj.get(e.target);
    if (!b) {
      b = [];
      adj.set(e.target, b);
    }
    b.push(e.source);
  }

  const parent = new Map<string, string | null>();
  parent.set(startId, null);
  const queue: string[] = [startId];
  let head = 0;

  while (head < queue.length) {
    const cur = queue[head++];
    if (cur === endId) break;
    const neighbors = adj.get(cur);
    if (!neighbors) continue;
    for (const nxt of neighbors) {
      if (!parent.has(nxt)) {
        parent.set(nxt, cur);
        queue.push(nxt);
      }
    }
  }

  if (!parent.has(endId)) return null;

  const nodeIds: string[] = [];
  let walk: string | null | undefined = endId;
  while (walk) {
    nodeIds.push(walk);
    walk = parent.get(walk);
  }
  nodeIds.reverse();

  const edgeKeys = new Set<string>();
  for (let i = 0; i < nodeIds.length - 1; i++) {
    edgeKeys.add(edgeKey(nodeIds[i], nodeIds[i + 1]));
    edgeKeys.add(edgeKey(nodeIds[i + 1], nodeIds[i]));
  }
  return { nodeIds, edgeKeys, cycleDetected: false };
}

/**
 * Extract an Obsidian-style local ego-graph (1-hop or 2-hop) around centerId,
 * bounded to maxNodes by prioritizing first-link targets, direct neighbors, and highest degree.
 */
export function extractLocalSubgraph(
  centerId: string,
  nodes: WikiGraphNode[],
  edges: WikiGraphEdge[],
  depth: 1 | 2 = 1,
  maxNodes = 65,
): LocalSubgraph {
  const nodeMap = new Map<string, WikiGraphNode>(nodes.map((n) => [n.id, n]));
  const center = nodeMap.get(centerId);
  if (!center) return { nodes: [], edges: [] };

  const selected = new Set<string>([centerId]);
  const hop1 = new Set<string>();

  // Always include center's first-link target first
  if (center.first_link && nodeMap.has(center.first_link)) {
    selected.add(center.first_link);
    hop1.add(center.first_link);
  }

  // Gather 1-hop neighbors sorted by whether they are outgoing first-link / degree
  const hop1Candidates: WikiGraphNode[] = [];
  for (const e of edges) {
    if (e.source === centerId && nodeMap.has(e.target) && !hop1.has(e.target)) {
      hop1.add(e.target);
      hop1Candidates.push(nodeMap.get(e.target)!);
    } else if (e.target === centerId && nodeMap.has(e.source) && !hop1.has(e.source)) {
      hop1.add(e.source);
      hop1Candidates.push(nodeMap.get(e.source)!);
    }
  }
  hop1Candidates.sort((a, b) => b.degree - a.degree || a.name.localeCompare(b.name));
  for (const n of hop1Candidates) {
    if (selected.size >= maxNodes) break;
    selected.add(n.id);
  }

  if (depth === 2 && selected.size < maxNodes) {
    const hop2Candidates: WikiGraphNode[] = [];
    const seenHop2 = new Set<string>(selected);
    for (const e of edges) {
      if (hop1.has(e.source) && !seenHop2.has(e.target) && nodeMap.has(e.target)) {
        seenHop2.add(e.target);
        hop2Candidates.push(nodeMap.get(e.target)!);
      } else if (hop1.has(e.target) && !seenHop2.has(e.source) && nodeMap.has(e.source)) {
        seenHop2.add(e.source);
        hop2Candidates.push(nodeMap.get(e.source)!);
      }
    }
    hop2Candidates.sort((a, b) => b.degree - a.degree || a.name.localeCompare(b.name));
    for (const n of hop2Candidates) {
      if (selected.size >= maxNodes) break;
      selected.add(n.id);
    }
  }

  const subNodes = Array.from(selected)
    .map((id) => nodeMap.get(id))
    .filter((n): n is WikiGraphNode => Boolean(n));
  const subEdges = edges.filter((e) => selected.has(e.source) && selected.has(e.target));
  return { nodes: subNodes, edges: subEdges };
}

const VALID_ENTITY_TYPES = new Set<string>([
  'occs',
  'races',
  'creatures',
  'spells',
  'psionics',
  'skills',
  'items',
  'deities',
  'locations',
  'rules',
]);

function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function cleanSurfaceAlias(name: string): string {
  return name
    .replace(/\s*\((?:1e|2e|overview|revised|optional|npc|n\.p\.c\.)\)\s*$/i, '')
    .replace(/\s+(?:o\.c\.c\.|r\.c\.c\.|n\.p\.c\.|p\.c\.c\.)$/i, '')
    .trim();
}

/**
 * Prepare deduplicated inline wiki-link targets from an entity's crossrefs.
 */
export function buildInlineLinkTargets(crossrefs?: CrossReference[]): InlineLinkTarget[] {
  if (!crossrefs || crossrefs.length === 0) return [];
  const byKey = new Map<string, InlineLinkTarget>();
  for (const cr of crossrefs) {
    if (!VALID_ENTITY_TYPES.has(cr.target_type)) continue;
    const rawName = (cr.target_name ?? '').trim();
    if (!rawName || rawName === cr.target_slug) continue;
    const alias = cleanSurfaceAlias(rawName);
    if (alias.length < 4) continue;
    const key = `${cr.target_type}:${cr.target_slug}`;
    const existing = byKey.get(key);
    if (!existing || (cr.is_first_link && !existing.is_first_link)) {
      byKey.set(key, {
        target_type: cr.target_type as EntityType,
        target_slug: cr.target_slug,
        target_name: alias,
        relation: cr.relation,
        is_first_link: Boolean(cr.is_first_link),
      });
    }
  }
  return Array.from(byKey.values());
}

/**
 * Wikipedia First-Link Prose Annotator: splits text into plain segments and clickable
 * wiki-link segments, linking ONLY the first mention of each distinct target entity
 * across a shared `linkedTargets` set.
 */
export function annotateFirstMentions(
  text: string,
  targets: InlineLinkTarget[],
  linkedTargets: Set<string> = new Set(),
): InlineProseSegment[] {
  if (!text || targets.length === 0) {
    return [{ kind: 'text', text }];
  }

  // Filter to unlinked targets and build longest-first term map
  const termMap = new Map<string, InlineLinkTarget>();
  const terms: string[] = [];
  for (const t of targets) {
    const id = `${t.target_type}:${t.target_slug}`;
    if (linkedTargets.has(id)) continue;
    const lower = t.target_name.toLowerCase();
    if (!termMap.has(lower)) {
      termMap.set(lower, t);
      terms.push(t.target_name);
    }
  }
  if (terms.length === 0) {
    return [{ kind: 'text', text }];
  }

  terms.sort((a, b) => b.length - a.length || a.localeCompare(b));
  const rx = new RegExp(
    `(?<![A-Za-z0-9])(?:${terms.map(escapeRegExp).join('|')})(?![A-Za-z0-9])`,
    'gi',
  );

  const segments: InlineProseSegment[] = [];
  let lastIdx = 0;
  let match: RegExpExecArray | null;

  while ((match = rx.exec(text)) !== null) {
    const matchedText = match[0];
    const target = termMap.get(matchedText.toLowerCase());
    if (!target) continue;
    const targetId = `${target.target_type}:${target.target_slug}`;
    if (linkedTargets.has(targetId)) continue;

    if (match.index > lastIdx) {
      segments.push({ kind: 'text', text: text.slice(lastIdx, match.index) });
    }
    segments.push({ kind: 'link', text: matchedText, target });
    linkedTargets.add(targetId);
    lastIdx = match.index + matchedText.length;
  }

  if (lastIdx < text.length) {
    segments.push({ kind: 'text', text: text.slice(lastIdx) });
  }
  return segments.length > 0 ? segments : [{ kind: 'text', text }];
}
