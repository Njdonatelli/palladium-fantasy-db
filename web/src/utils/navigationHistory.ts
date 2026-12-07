/**
 * Deep module for user navigation path history and hash route serialization.
 *
 * Interface:
 *   NavLocation, NavHistoryState, NavRulesTab
 *   VIEW_LABELS, parseHashToLocation, locationToHash, defaultLocationLabel,
 *   createHistory, pushLocation, stepHistory, jumpHistory,
 *   updateCurrentLabel, isSameLocation, getCurrentLocation, canGoBack, canGoForward
 *
 * Invariants:
 *   - Pure, immutable state transitions (zero direct DOM/window coupling —
 *     browser History API sits as a thin adapter at the App seam).
 *   - Never pushes consecutive duplicate locations.
 *   - Branching after going Back trims the forward stack, matching browser semantics.
 *   - Ring-bounded to maxEntries (default 30) so long tabletop sessions stay bounded.
 */

import type { AppViewId } from '../types/compendium';

export type NavRulesTab = 'codex' | 'roller' | 'skill-calc';

export interface NavLocation {
  view: AppViewId;
  slug: string | null;
  rulesTab: NavRulesTab;
  label: string;
}

export interface NavHistoryState {
  entries: NavLocation[];
  index: number;
}

export const VIEW_LABELS: Record<AppViewId, string> = {
  dashboard: 'Dashboard',
  occs: 'O.C.C.s',
  races: 'Races',
  creatures: 'Bestiary',
  spells: 'Spells',
  psionics: 'Psionics',
  skills: 'Skills',
  items: 'Items & Gear',
  deities: 'Deities',
  locations: 'Gazetteer',
  rules: 'Core Rules',
  issues: 'Rules Issues',
  network: 'Wiki Network',
  atlas: 'World Atlas',
};

const VALID_VIEWS = new Set<AppViewId>(Object.keys(VIEW_LABELS) as AppViewId[]);

const TOOL_LABELS: Record<Exclude<NavRulesTab, 'codex'>, string> = {
  roller: '3D6 Attribute Roller',
  'skill-calc': 'Skill % Calculator',
};

export function humanizeSlugFallback(slug: string): string {
  if (/^PF-ISS-\d+$/i.test(slug)) return slug.toUpperCase();
  const stripped = slug.replace(/-b\d{2}$/i, '');
  return stripped
    .split('-')
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

export function defaultLocationLabel(
  view: AppViewId,
  slug: string | null,
  rulesTab: NavRulesTab = 'codex',
): string {
  if (view === 'rules' && rulesTab !== 'codex') {
    return TOOL_LABELS[rulesTab];
  }
  if (slug) {
    return humanizeSlugFallback(slug);
  }
  return VIEW_LABELS[view];
}

export function makeLocation(
  view: AppViewId,
  slug: string | null = null,
  rulesTab: NavRulesTab = 'codex',
  label?: string,
): NavLocation {
  const normalizedTab: NavRulesTab = view === 'rules' ? rulesTab : 'codex';
  const normalizedSlug = normalizedTab !== 'codex' ? null : slug;
  return {
    view,
    slug: normalizedSlug,
    rulesTab: normalizedTab,
    label: label?.trim() || defaultLocationLabel(view, normalizedSlug, normalizedTab),
  };
}

export function isSameLocation(a: NavLocation, b: NavLocation): boolean {
  return a.view === b.view && a.slug === b.slug && a.rulesTab === b.rulesTab;
}

export function locationToHash(loc: NavLocation): string {
  if (loc.view === 'rules' && loc.rulesTab !== 'codex') {
    return `#/rules/tool/${loc.rulesTab}`;
  }
  if (loc.slug) {
    return `#/${loc.view}/${encodeURIComponent(loc.slug)}`;
  }
  return `#/${loc.view}`;
}

export function parseHashToLocation(hash: string): NavLocation {
  const clean = hash.replace(/^#\/?/, '').trim();
  if (!clean) return makeLocation('dashboard', null, 'codex');

  const segments = clean.split('/').filter(Boolean);
  const rawView = segments[0] as AppViewId;
  const view: AppViewId = VALID_VIEWS.has(rawView) ? rawView : 'dashboard';

  if (view === 'rules' && segments[1] === 'tool') {
    const rawTool = segments[2];
    if (rawTool === 'roller' || rawTool === 'skill-calc') {
      return makeLocation('rules', null, rawTool);
    }
    return makeLocation('rules', null, 'codex');
  }

  let slug: string | null = null;
  if (segments[1]) {
    try {
      slug = decodeURIComponent(segments[1]);
    } catch {
      slug = segments[1];
    }
  }
  return makeLocation(view, slug, 'codex');
}

export function createHistory(initial: NavLocation): NavHistoryState {
  return { entries: [initial], index: 0 };
}

export function getCurrentLocation(state: NavHistoryState): NavLocation {
  return state.entries[state.index] ?? state.entries[0];
}

export function canGoBack(state: NavHistoryState): boolean {
  return state.index > 0;
}

export function canGoForward(state: NavHistoryState): boolean {
  return state.index < state.entries.length - 1;
}

export function pushLocation(
  state: NavHistoryState,
  next: NavLocation,
  maxEntries = 30,
): NavHistoryState {
  const current = getCurrentLocation(state);
  if (current && isSameLocation(current, next)) {
    if (next.label && next.label !== current.label) {
      return updateCurrentLabel(state, next.label);
    }
    return state;
  }

  const branch = state.entries.slice(0, state.index + 1);
  branch.push(next);

  const overflow = Math.max(0, branch.length - Math.max(1, maxEntries));
  const trimmed = overflow > 0 ? branch.slice(overflow) : branch;
  return {
    entries: trimmed,
    index: trimmed.length - 1,
  };
}

export function stepHistory(state: NavHistoryState, delta: -1 | 1): NavHistoryState {
  const nextIndex = Math.max(0, Math.min(state.entries.length - 1, state.index + delta));
  if (nextIndex === state.index) return state;
  return { ...state, index: nextIndex };
}

export function jumpHistory(state: NavHistoryState, targetIndex: number): NavHistoryState {
  const clamped = Math.max(0, Math.min(state.entries.length - 1, targetIndex));
  if (clamped === state.index) return state;
  return { ...state, index: clamped };
}

export function updateCurrentLabel(state: NavHistoryState, label: string): NavHistoryState {
  const clean = label.trim();
  const current = getCurrentLocation(state);
  if (!clean || !current || current.label === clean) return state;
  const entries = state.entries.slice();
  entries[state.index] = { ...current, label: clean };
  return { ...state, entries };
}

/**
 * Replace the active history entry in-place (used for desktop auto-selection of the first
 * list item so pressing Back never loops back into an empty auto-redirecting index).
 */
export function replaceCurrentLocation(
  state: NavHistoryState,
  next: NavLocation,
): NavHistoryState {
  const current = getCurrentLocation(state);
  if (current && isSameLocation(current, next) && current.label === next.label) {
    return state;
  }
  const entries = state.entries.slice();
  entries[state.index] = next;
  return { ...state, entries };
}
