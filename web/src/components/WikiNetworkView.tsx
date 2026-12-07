import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Compass,
  ExternalLink,
  GitBranch,
  Network,
  RefreshCw,
  Route,
  Search,
  Sliders,
} from 'lucide-react';
import {
  fetchWikiNetwork,
  fetchWikiStatus,
  IS_STATIC_BUILD,
} from '../api/client';
import { CODEX_VIEW_CONFIGS, humanizeCode } from '../config/views';
import type {
  EditionFilter,
  EntityType,
  WikiGraphNode,
  WikiNetworkPayload,
} from '../types/compendium';
import {
  extractLocalSubgraph,
  findShortestPath,
  traceFirstLinkPath,
} from '../utils/wikiGraph';
import { CitationBadge } from './CitationBadge';
import { ForceGraphCanvas, type GraphColorMode } from './ForceGraphCanvas';

interface WikiNetworkViewProps {
  edition: EditionFilter;
  hideLeaks: boolean;
  initialFocusSlug: string | null;
  onNavigateEntity: (type: EntityType, slug: string, label?: string) => void;
  onOpenPage: (masterRef: string | number) => void;
  onJumpToIssue: (issueCode: string) => void;
  onActiveLabelChange?: (label: string) => void;
}

type NetworkSubTab = 'map' | 'inconsistencies';

const RELATION_LABELS: Record<string, string> = {
  references: 'Wiki References',
  grants_skill: 'Grants Skill',
  grants_spell: 'Grants Spell',
  grants_psionic: 'Grants Psionic',
  allowed_race: 'Allowed Race / O.C.C.',
  inhabits: 'Inhabits',
  worships: 'Worships',
  wields: 'Wields / Gear',
  edition_counterpart: '1e / 2e Counterpart',
  contradicts: 'Contradicts',
  supersedes: 'Supersedes',
};

export function WikiNetworkView({
  edition,
  hideLeaks,
  initialFocusSlug,
  onNavigateEntity,
  onOpenPage,
  onJumpToIssue,
  onActiveLabelChange,
}: WikiNetworkViewProps) {
  const [payload, setPayload] = useState<WikiNetworkPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncPulse, setSyncPulse] = useState(false);

  const [subTab, setSubTab] = useState<NetworkSubTab>('map');
  const [colorMode, setColorMode] = useState<GraphColorMode>('group');
  const [scopeMode, setScopeMode] = useState<'global' | 'local'>('global');
  const [showSettings, setShowSettings] = useState(false);
  const [inconsistenciesOnly, setInconsistenciesOnly] = useState(false);
  const [highlightFirstLink, setHighlightFirstLink] = useState(true);

  const [repelStrength, setRepelStrength] = useState(-95);
  const [linkDistance, setLinkDistance] = useState(42);
  const [disabledGroups, setDisabledGroups] = useState<Set<string>>(() => new Set());
  const [disabledRelations, setDisabledRelations] = useState<Set<string>>(() => new Set());

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [focusNodeId, setFocusNodeId] = useState<string | null>(null);
  const [focusSeq, setFocusSeq] = useState(0);
  const [pendingChanges, setPendingChanges] = useState(0);
  const [searchQuery, setSearchQuery] = useState('');
  const [pathTargetQuery, setPathTargetQuery] = useState('');
  const [pathTargetId, setPathTargetId] = useState<string | null>(null);

  // Inconsistency queue filters
  const [incKindFilter, setIncKindFilter] = useState('');
  const [incSeverityFilter, setIncSeverityFilter] = useState('');
  const [incSearch, setIncSearch] = useState('');

  const versionRef = useRef<string>('');
  const appliedInitialFocusRef = useRef<string | null>(null);
  const preFlagColorModeRef = useRef<GraphColorMode>('group');

  const loadGraph = useCallback(async (signal?: AbortSignal) => {
    try {
      const data = await fetchWikiNetwork(signal);
      setPayload(data);
      versionRef.current = data.meta.version_hash;
      setPendingChanges(data.meta.pending_changes ?? 0);
      setError(null);
      setLoading(false);
    } catch (err: unknown) {
      if ((err as { name?: string })?.name === 'AbortError') return;
      setError(err instanceof Error ? err.message : 'Unable to load wiki network.');
      setLoading(false);
    }
  }, []);

  // Initial load
  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    void loadGraph(ctrl.signal);
    return () => ctrl.abort();
  }, [loadGraph]);

  // Self-updating live poll in API mode: auto-reloads whenever version_hash changes!
  useEffect(() => {
    if (IS_STATIC_BUILD) return;
    let active = true;
    const poll = async () => {
      try {
        const status = await fetchWikiStatus();
        if (!active || !status) return;
        setPendingChanges(status.pending_changes ?? 0);
        if (status.version_hash && status.version_hash !== versionRef.current) {
          setSyncPulse(true);
          await loadGraph();
          window.setTimeout(() => setSyncPulse(false), 1800);
        }
      } catch {
        // ignore transient poll hiccups
      }
    };
    const timer = window.setInterval(() => void poll(), 5000);
    const onFocus = () => void poll();
    window.addEventListener('focus', onFocus);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener('focus', onFocus);
    };
  }, [loadGraph]);

  // Apply deep-link initial focus ONCE per distinct initialFocusSlug (never hijacking user state on 5s live auto-sync!)
  useEffect(() => {
    if (!payload || !initialFocusSlug) return;
    if (appliedInitialFocusRef.current === initialFocusSlug) return;
    appliedInitialFocusRef.current = initialFocusSlug;

    if (initialFocusSlug.startsWith('group:')) {
      const grp = initialFocusSlug.slice(6);
      const allSlugs = payload.subject_groups.map((g) => g.slug);
      if (allSlugs.includes(grp)) {
        setDisabledGroups(new Set(allSlugs.filter((s) => s !== grp)));
        const gObj = payload.subject_groups.find((g) => g.slug === grp);
        if (gObj?.hub_entity_type && gObj?.hub_entity_slug) {
          const hid = `${gObj.hub_entity_type}:${gObj.hub_entity_slug}`;
          setSelectedNodeId(hid);
          setFocusNodeId(hid);
          setFocusSeq((s) => s + 1);
        }
      }
      return;
    }
    const found = payload.nodes.find((n) => n.id === initialFocusSlug);
    if (found) {
      setSelectedNodeId(found.id);
      setFocusNodeId(found.id);
      setFocusSeq((s) => s + 1);
      setScopeMode('local');
      onActiveLabelChange?.(`Network · ${found.name}`);
    }
  }, [payload, initialFocusSlug, onActiveLabelChange]);

  const nodeMap = useMemo(() => {
    const map = new Map<string, WikiGraphNode>();
    for (const n of payload?.nodes ?? []) {
      map.set(n.id, n);
    }
    return map;
  }, [payload]);

  const groupMap = useMemo(() => {
    return new Map((payload?.subject_groups ?? []).map((g) => [g.slug, g]));
  }, [payload]);

  const hubIds = useMemo(() => {
    const set = new Set<string>();
    for (const g of payload?.subject_groups ?? []) {
      if (g.hub_entity_type && g.hub_entity_slug) {
        set.add(`${g.hub_entity_type}:${g.hub_entity_slug}`);
      }
    }
    return set;
  }, [payload]);

  const groupCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const n of payload?.nodes ?? []) {
      counts.set(n.group, (counts.get(n.group) ?? 0) + 1);
    }
    return counts;
  }, [payload]);

  // Filter graph nodes & edges cleanly
  const { visibleNodes, visibleEdges } = useMemo(() => {
    if (!payload) return { visibleNodes: [], visibleEdges: [] };

    const baseNodes = payload.nodes.filter((n) => {
      if (edition !== 'all') {
        if (edition === '2e' && n.edition !== '2e') return false;
        if (edition === '1e' && n.edition !== '1e' && n.edition !== '1e_revised') return false;
      }
      if (hideLeaks && n.megaverse_leak_flag === 1) return false;
      if (disabledGroups.has(n.group)) return false;
      if (inconsistenciesOnly && n.inconsistency_count === 0) return false;
      return true;
    });

    const allowedIds = new Set(baseNodes.map((n) => n.id));
    const baseEdges = payload.edges.filter(
      (e) =>
        allowedIds.has(e.source) &&
        allowedIds.has(e.target) &&
        !disabledRelations.has(e.relation),
    );

    if (scopeMode === 'local' && selectedNodeId && allowedIds.has(selectedNodeId)) {
      const sub = extractLocalSubgraph(selectedNodeId, baseNodes, baseEdges, 2, 95);
      return { visibleNodes: sub.nodes, visibleEdges: sub.edges };
    }

    return { visibleNodes: baseNodes, visibleEdges: baseEdges };
  }, [payload, edition, hideLeaks, disabledGroups, disabledRelations, inconsistenciesOnly, scopeMode, selectedNodeId]);

  const selectedNode = selectedNodeId ? nodeMap.get(selectedNodeId) ?? null : null;
  const selectedIsHiddenOnCanvas = Boolean(
    selectedNodeId && !visibleNodes.some((n) => n.id === selectedNodeId),
  );

  // Compute highlighted path (Shortest Path A -> B takes priority if set, else First-Link Path)
  const tracedPath = useMemo(() => {
    if (!payload || !selectedNodeId) return null;
    if (pathTargetId && pathTargetId !== selectedNodeId) {
      return {
        mode: 'shortest' as const,
        result: findShortestPath(selectedNodeId, pathTargetId, payload.edges),
      };
    }
    if (highlightFirstLink) {
      return {
        mode: 'first-link' as const,
        result: traceFirstLinkPath(selectedNodeId, nodeMap, hubIds),
      };
    }
    return null;
  }, [payload, selectedNodeId, pathTargetId, highlightFirstLink, nodeMap, hubIds]);

  const selectedNeighbors = useMemo(() => {
    if (!payload || !selectedNodeId) return { outgoing: [] as Array<{ node: WikiGraphNode; relation: string; isFirst: boolean }>, incoming: [] as Array<{ node: WikiGraphNode; relation: string }> };
    const outgoing: Array<{ node: WikiGraphNode; relation: string; isFirst: boolean }> = [];
    const incoming: Array<{ node: WikiGraphNode; relation: string }> = [];
    for (const e of payload.edges) {
      if (e.source === selectedNodeId) {
        const tgt = nodeMap.get(e.target);
        if (tgt) outgoing.push({ node: tgt, relation: e.relation, isFirst: e.is_first_link });
      } else if (e.target === selectedNodeId) {
        const src = nodeMap.get(e.source);
        if (src) incoming.push({ node: src, relation: e.relation });
      }
    }
    outgoing.sort((a, b) => (b.isFirst ? 1 : 0) - (a.isFirst ? 1 : 0) || a.node.name.localeCompare(b.node.name));
    incoming.sort((a, b) => b.node.degree - a.node.degree || a.node.name.localeCompare(b.node.name));
    return { outgoing, incoming };
  }, [payload, selectedNodeId, nodeMap]);

  const selectedInconsistencies = useMemo(() => {
    if (!payload || !selectedNode) return [];
    return payload.inconsistencies.filter(
      (inc) =>
        (inc.entity_a_type === selectedNode.entity_type && inc.entity_a_slug === selectedNode.slug) ||
        (inc.entity_b_type === selectedNode.entity_type && inc.entity_b_slug === selectedNode.slug),
    );
  }, [payload, selectedNode]);

  const searchMatches = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q || !payload) return [];
    return payload.nodes
      .filter((n) => n.name.toLowerCase().includes(q) || n.slug.includes(q))
      .sort((a, b) => {
        const aStarts = a.name.toLowerCase().startsWith(q) ? 1 : 0;
        const bStarts = b.name.toLowerCase().startsWith(q) ? 1 : 0;
        return bStarts - aStarts || b.degree - a.degree;
      })
      .slice(0, 8);
  }, [searchQuery, payload]);

  const pathTargetMatches = useMemo(() => {
    const q = pathTargetQuery.trim().toLowerCase();
    if (!q || !payload) return [];
    return payload.nodes
      .filter((n) => n.id !== selectedNodeId && n.name.toLowerCase().includes(q))
      .sort((a, b) => b.degree - a.degree)
      .slice(0, 6);
  }, [pathTargetQuery, payload, selectedNodeId]);

  const filteredInconsistencies = useMemo(() => {
    const list = payload?.inconsistencies ?? [];
    const q = incSearch.trim().toLowerCase();
    return list.filter((inc) => {
      if (incKindFilter && inc.kind !== incKindFilter) return false;
      if (incSeverityFilter && inc.severity !== incSeverityFilter) return false;
      if (q) {
        const hay = `${inc.inconsistency_code} ${inc.title} ${inc.summary} ${inc.entity_a_slug} ${inc.entity_b_slug ?? ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [payload, incKindFilter, incSeverityFilter, incSearch]);

  const incKindCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const inc of payload?.inconsistencies ?? []) {
      map.set(inc.kind, (map.get(inc.kind) ?? 0) + 1);
    }
    return map;
  }, [payload]);

  const toggleGroup = (slug: string) => {
    setDisabledGroups((prev) => {
      const next = new Set(prev);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      return next;
    });
  };

  const toggleRelation = (rel: string) => {
    setDisabledRelations((prev) => {
      const next = new Set(prev);
      if (next.has(rel)) next.delete(rel);
      else next.add(rel);
      return next;
    });
  };

  const focusAndSelect = (node: WikiGraphNode) => {
    setSelectedNodeId(node.id);
    setFocusNodeId(node.id);
    setFocusSeq((s) => s + 1);
    setSubTab('map');
    setSearchQuery('');
    onActiveLabelChange?.(`Network · ${node.name}`);
  };

  return (
    <div className="wiki-network-shell">
      <div className="wiki-network-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <h1 className="codex-heading" style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
            <Network size={18} strokeWidth={1.85} aria-hidden="true" />
            Wiki Network Map
          </h1>

          <div className="segmented" role="tablist" aria-label="Wiki network views">
            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'map'}
              className={`segmented-btn${subTab === 'map' ? ' active' : ''}`}
              onClick={() => setSubTab('map')}
            >
              Interactive Map ({visibleNodes.length.toLocaleString()})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'inconsistencies'}
              className={`segmented-btn${subTab === 'inconsistencies' ? ' active' : ''}`}
              onClick={() => setSubTab('inconsistencies')}
            >
              Lore Review Flags ({payload?.inconsistencies.length ?? 0})
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          {payload && (
            <span
              className={`badge mono${syncPulse ? ' rectified' : pendingChanges > 0 ? ' quarantine' : ' edition-2e'}`}
              title={`Graph version ${payload.meta.version_hash} · Rebuilt ${payload.meta.last_rebuilt_at || 'static build'}${pendingChanges > 0 ? ` · ${pendingChanges} pending trigger change(s) awaiting reconcile` : ''}`}
            >
              {IS_STATIC_BUILD
                ? `Snapshot · v${payload.meta.version_hash.slice(0, 8)}`
                : syncPulse
                  ? `Auto-Amended · v${payload.meta.version_hash.slice(0, 8)}`
                  : pendingChanges > 0
                    ? `Pending (${pendingChanges}) · v${payload.meta.version_hash.slice(0, 8)}`
                    : `Live Sync · v${payload.meta.version_hash.slice(0, 8)}`}
            </span>
          )}
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void loadGraph()}
            title="Refresh wiki network graph"
          >
            <RefreshCw size={13} strokeWidth={1.75} />
            Sync
          </button>
        </div>
      </div>

      {error && (
        <div className="callout quarantine" style={{ margin: '12px 16px' }}>
          <AlertTriangle size={16} strokeWidth={1.75} />
          <span>{error}</span>
        </div>
      )}

      {subTab === 'map' ? (
        <div className="wiki-network-body">
          <div className="wiki-network-stage">
            <div className="wiki-network-toolbar">
              <div className="wiki-search-box">
                <Search size={14} strokeWidth={1.75} className="search-input-icon" aria-hidden="true" />
                <input
                  type="search"
                  className="input-field"
                  placeholder="Fly to any entity..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  aria-label="Search nodes in wiki network"
                />
                {searchMatches.length > 0 && (
                  <div className="wiki-search-dropdown" role="listbox">
                    {searchMatches.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        className="wiki-search-option"
                        onClick={() => focusAndSelect(m)}
                      >
                        <span>{m.name}</span>
                        <span className="mono" style={{ fontSize: '0.72rem', color: 'var(--ink-muted)' }}>
                          {m.entity_type} · {m.degree} links
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <select
                className="select-field"
                value={colorMode}
                onChange={(e) => setColorMode(e.target.value as GraphColorMode)}
                aria-label="Color nodes by"
              >
                <option value="group">Color: Subject Groups</option>
                <option value="domain">Color: Entity Domain</option>
                <option value="edition">Color: Edition (1e/2e)</option>
                <option value="inconsistency">Color: Lore Review Flags</option>
              </select>

              <div className="segmented" role="group" aria-label="Graph scope">
                <button
                  type="button"
                  className={`segmented-btn${scopeMode === 'global' ? ' active' : ''}`}
                  onClick={() => setScopeMode('global')}
                >
                  Full Map
                </button>
                <button
                  type="button"
                  className={`segmented-btn${scopeMode === 'local' ? ' active' : ''}`}
                  disabled={!selectedNodeId}
                  onClick={() => setScopeMode('local')}
                  title="Focus 2-hop Obsidian local graph around selected node"
                >
                  Local 2-Hop
                </button>
              </div>

              <button
                type="button"
                className={`btn btn-sm${highlightFirstLink ? ' btn-primary' : ''}`}
                onClick={() => {
                  setPathTargetId(null);
                  setPathTargetQuery('');
                  setHighlightFirstLink((prev) => !prev);
                }}
                title="Highlight canonical First-Link Path from selected node"
              >
                <GitBranch size={13} strokeWidth={1.75} />
                First-Link Path
              </button>

              <button
                type="button"
                className={`btn btn-sm${inconsistenciesOnly ? ' btn-primary' : ''}`}
                onClick={() => {
                  const nextVal = !inconsistenciesOnly;
                  setInconsistenciesOnly(nextVal);
                  if (nextVal) {
                    if (colorMode !== 'inconsistency') {
                      preFlagColorModeRef.current = colorMode;
                    }
                    setColorMode('inconsistency');
                  } else if (colorMode === 'inconsistency') {
                    setColorMode(preFlagColorModeRef.current);
                  }
                }}
              >
                <AlertTriangle size={13} strokeWidth={1.75} />
                Flagged Only
              </button>

              <button
                type="button"
                className={`btn btn-sm${showSettings ? ' btn-primary' : ''}`}
                onClick={() => setShowSettings((prev) => !prev)}
                aria-expanded={showSettings}
              >
                <Sliders size={13} strokeWidth={1.75} />
                Groups &amp; Forces
              </button>
            </div>

            {showSettings && payload && (
              <div className="wiki-settings-drawer">
                <div className="wiki-settings-section">
                  <div className="wiki-settings-label">Subject Groups (Click to Toggle)</div>
                  <div className="wiki-group-chips">
                    {payload.subject_groups.map((g) => {
                      const active = !disabledGroups.has(g.slug);
                      const cnt = groupCounts.get(g.slug) ?? 0;
                      return (
                        <button
                          key={g.slug}
                          type="button"
                          className={`wiki-group-chip${active ? ' active' : ''}`}
                          onClick={() => toggleGroup(g.slug)}
                        >
                          <span className="wiki-dot" style={{ backgroundColor: g.color_hex }} />
                          <span>{g.name}</span>
                          <span className="mono">{cnt}</span>
                        </button>
                      );
                    })}
                    {disabledGroups.size > 0 && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => setDisabledGroups(new Set())}
                      >
                        Show All
                      </button>
                    )}
                  </div>
                </div>

                <div className="wiki-settings-row">
                  <div className="wiki-settings-section" style={{ flex: 1 }}>
                    <div className="wiki-settings-label">Link Relations</div>
                    <div className="wiki-group-chips">
                      {Object.entries(RELATION_LABELS).map(([rel, label]) => {
                        const active = !disabledRelations.has(rel);
                        return (
                          <button
                            key={rel}
                            type="button"
                            className={`wiki-group-chip${active ? ' active' : ''}`}
                            onClick={() => toggleRelation(rel)}
                          >
                            <span>{label}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="wiki-forces-box">
                    <div className="wiki-settings-label">Physics Forces</div>
                    <label className="wiki-slider-row">
                      <span>Repel ({Math.abs(repelStrength)})</span>
                      <input
                        type="range"
                        min={-240}
                        max={-30}
                        step={5}
                        value={repelStrength}
                        onChange={(e) => setRepelStrength(Number(e.target.value))}
                      />
                    </label>
                    <label className="wiki-slider-row">
                      <span>Link Distance ({linkDistance}px)</span>
                      <input
                        type="range"
                        min={20}
                        max={120}
                        step={4}
                        value={linkDistance}
                        onChange={(e) => setLinkDistance(Number(e.target.value))}
                      />
                    </label>
                  </div>
                </div>
              </div>
            )}

            <div className="wiki-canvas-host">
              {loading ? (
                <div className="empty-state" style={{ height: '100%' }}>
                  <p className="empty-state-title">Building Palladium Fantasy Wiki Network…</p>
                  <p className="empty-state-text">
                    Computing force layout across 2,355 entities and 5,500+ lore links.
                  </p>
                </div>
              ) : (
                <ForceGraphCanvas
                  nodes={visibleNodes}
                  edges={visibleEdges}
                  subjectGroups={payload?.subject_groups ?? []}
                  colorMode={colorMode}
                  selectedNodeId={selectedNodeId}
                  focusNodeId={focusNodeId}
                  focusSeq={focusSeq}
                  highlightedPathIds={tracedPath?.result?.nodeIds ?? []}
                  highlightedEdgeKeys={tracedPath?.result?.edgeKeys}
                  repelStrength={repelStrength}
                  linkDistance={linkDistance}
                  onSelectNode={(n) => {
                    setSelectedNodeId(n ? n.id : null);
                    if (!n && scopeMode === 'local') {
                      setScopeMode('global');
                    }
                    setPathTargetId(null);
                    setPathTargetQuery('');
                    if (n) onActiveLabelChange?.(`Network · ${n.name}`);
                  }}
                  onDoubleClickNode={(n) => onNavigateEntity(n.entity_type, n.slug, n.name)}
                />
              )}

              {/* Compact Legend overlay */}
              {payload && colorMode === 'group' && (
                <div className="wiki-legend-overlay" aria-label="Subject group legend">
                  {payload.subject_groups.map((g) => (
                    <button
                      key={g.slug}
                      type="button"
                      className={`wiki-legend-item${disabledGroups.has(g.slug) ? ' muted' : ''}`}
                      onClick={() => toggleGroup(g.slug)}
                      title={g.description}
                    >
                      <span className="wiki-dot" style={{ backgroundColor: g.color_hex }} />
                      <span>{g.name}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <aside className="wiki-inspector" aria-label="Selected node inspector">
            {!selectedNode ? (
              <div className="wiki-inspector-empty">
                <Compass size={22} strokeWidth={1.65} style={{ color: 'var(--accent-prussian)' }} />
                <h2 className="panel-title" style={{ marginTop: 8 }}>Explore the Lore Network</h2>
                <p className="empty-state-text">
                  Click any node to trace its <strong>First-Link Path</strong>, inspect backlinks,
                  or double-click to open its archival folio. Drag nodes to rearrange; scroll to zoom.
                </p>

                {payload && (
                  <div className="wiki-hubs-list">
                    <div className="wiki-settings-label">Subject-Group Hubs</div>
                    {payload.subject_groups.map((g) => {
                      const hid =
                        g.hub_entity_type && g.hub_entity_slug
                          ? `${g.hub_entity_type}:${g.hub_entity_slug}`
                          : null;
                      const hubNode = hid ? nodeMap.get(hid) : null;
                      if (!hubNode) return null;
                      return (
                        <button
                          key={g.slug}
                          type="button"
                          className="wiki-hub-row"
                          onClick={() => focusAndSelect(hubNode)}
                        >
                          <span className="wiki-dot" style={{ backgroundColor: g.color_hex }} />
                          <span style={{ flex: 1, textAlign: 'left' }}>
                            <div style={{ fontWeight: 600, fontSize: '0.84rem' }}>{hubNode.name}</div>
                            <div style={{ fontSize: '0.73rem', color: 'var(--ink-muted)' }}>{g.name}</div>
                          </span>
                          <span className="mono" style={{ fontSize: '0.73rem', color: 'var(--ink-muted)' }}>
                            {hubNode.degree}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            ) : (
              <div className="wiki-inspector-body">
                <div className="wiki-inspector-head">
                  <div style={{ minWidth: 0 }}>
                    <div className="mono" style={{ fontSize: '0.72rem', color: 'var(--ink-muted)' }}>
                      {CODEX_VIEW_CONFIGS[selectedNode.entity_type]?.singular ?? selectedNode.entity_type} ·{' '}
                      {selectedNode.book_code} · {selectedNode.edition}
                    </div>
                    <h2 className="wiki-inspector-title">{selectedNode.name}</h2>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() =>
                      onNavigateEntity(selectedNode.entity_type, selectedNode.slug, selectedNode.name)
                    }
                  >
                    <ExternalLink size={13} strokeWidth={1.75} />
                    Folio
                  </button>
                </div>

                <div className="meta-row" style={{ marginBottom: 10 }}>
                  <CitationBadge
                    masterId={selectedNode.master_ref}
                    masterPage={selectedNode.master_page}
                    bookCode={selectedNode.book_code}
                    onOpenPage={onOpenPage}
                  />
                  {(() => {
                    const g = groupMap.get(selectedNode.group);
                    if (!g) return null;
                    return (
                      <span className="badge" style={{ borderColor: g.color_hex, color: g.color_hex }}>
                        <span className="wiki-dot" style={{ backgroundColor: g.color_hex }} />
                        {g.name}
                      </span>
                    );
                  })()}
                  {selectedNode.subcluster && (
                    <span className="badge">{selectedNode.subcluster}</span>
                  )}
                </div>

                {selectedIsHiddenOnCanvas && (
                  <div className="callout rectified" style={{ marginBottom: 10, padding: '7px 9px', fontSize: '0.78rem' }}>
                    <AlertTriangle size={14} strokeWidth={1.75} style={{ flexShrink: 0, marginTop: 1 }} />
                    <div>
                      Hidden on canvas by active Edition ({edition.toUpperCase()}), Quarantine, or Group filter.
                      {disabledGroups.has(selectedNode.group) && (
                        <button
                          type="button"
                          className="stat-toggle-link"
                          style={{ marginLeft: 6 }}
                          onClick={() => toggleGroup(selectedNode.group)}
                        >
                          Enable group
                        </button>
                      )}
                    </div>
                  </div>
                )}

                {/* First-Link Path / Shortest Path Section */}
                <div className="wiki-inspector-section">
                  <div className="wiki-settings-label" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span>
                      {tracedPath?.mode === 'shortest' ? 'Shortest Lore Path' : 'First-Link Path'}
                    </span>
                    {tracedPath?.result?.cycleDetected && (
                      <span className="badge mono" style={{ fontSize: '0.67rem' }}>Cycle</span>
                    )}
                  </div>

                  {tracedPath?.result && tracedPath.result.nodeIds.length > 1 ? (
                    <div className="wiki-path-trail">
                      {tracedPath.result.nodeIds.map((nid, idx) => {
                        const pn = nodeMap.get(nid);
                        if (!pn) return null;
                        return (
                          <div key={`${nid}-${idx}`} className="wiki-path-step">
                            {idx > 0 && (
                              <ArrowRight size={12} strokeWidth={1.75} style={{ color: 'var(--status-rectified)', flexShrink: 0 }} />
                            )}
                            <button
                              type="button"
                              className={`wiki-path-chip${nid === selectedNodeId ? ' active' : ''}`}
                              onClick={() => focusAndSelect(pn)}
                            >
                              <span className="mono">{idx + 1}.</span> {pn.name}
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <p className="empty-state-text" style={{ margin: '4px 0 0', textAlign: 'left' }}>
                      {tracedPath?.mode === 'shortest'
                        ? 'No path connects those two entities under current links.'
                        : 'No outgoing first-link recorded for this entry.'}
                    </p>
                  )}

                  {/* Shortest Path Finder A -> B */}
                  <div style={{ marginTop: 10, position: 'relative' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <Route size={13} strokeWidth={1.75} style={{ color: 'var(--ink-muted)', flexShrink: 0 }} />
                      <input
                        type="search"
                        className="input-field"
                        style={{ height: 29, fontSize: '0.8rem', paddingLeft: 8 }}
                        placeholder="Find shortest path to another entity…"
                        value={pathTargetQuery}
                        onChange={(e) => {
                          setPathTargetQuery(e.target.value);
                          if (!e.target.value.trim()) setPathTargetId(null);
                        }}
                      />
                    </div>
                    {pathTargetMatches.length > 0 && (
                      <div className="wiki-search-dropdown" role="listbox">
                        {pathTargetMatches.map((m) => (
                          <button
                            key={m.id}
                            type="button"
                            className="wiki-search-option"
                            onClick={() => {
                              setPathTargetId(m.id);
                              setPathTargetQuery(m.name);
                            }}
                          >
                            <span>{m.name}</span>
                            <span className="mono" style={{ fontSize: '0.7rem', color: 'var(--ink-muted)' }}>
                              {m.entity_type}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {/* Flagged Lore Inconsistencies on this node */}
                {selectedInconsistencies.length > 0 && (
                  <div className="wiki-inspector-section">
                    <div className="wiki-settings-label" style={{ color: 'var(--status-quarantine)' }}>
                      Lore Review Flags ({selectedInconsistencies.length})
                    </div>
                    {selectedInconsistencies.map((inc) => (
                      <div key={inc.inconsistency_code} className="wiki-inc-mini">
                        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                          <strong className="mono" style={{ fontSize: '0.74rem' }}>{inc.inconsistency_code}</strong>
                          <span className={`badge ${inc.severity}`}>{humanizeCode(inc.kind)}</span>
                        </div>
                        <div style={{ fontSize: '0.8rem', marginTop: 3 }}>{inc.summary}</div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Outgoing Links */}
                <div className="wiki-inspector-section">
                  <div className="wiki-settings-label">
                    Outgoing Links ({selectedNeighbors.outgoing.length})
                  </div>
                  <div className="wiki-neighbor-list">
                    {selectedNeighbors.outgoing.slice(0, 18).map((item, idx) => (
                      <button
                        key={`out-${item.node.id}-${idx}`}
                        type="button"
                        className="wiki-neighbor-btn"
                        onClick={() => focusAndSelect(item.node)}
                      >
                        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {item.isFirst && <strong style={{ color: 'var(--status-rectified)' }}>★ </strong>}
                          {item.node.name}
                        </span>
                        <span className="mono" style={{ fontSize: '0.69rem', color: 'var(--ink-muted)', flexShrink: 0 }}>
                          {humanizeCode(item.relation)}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Incoming Backlinks */}
                <div className="wiki-inspector-section">
                  <div className="wiki-settings-label">
                    Backlinks ({selectedNeighbors.incoming.length})
                  </div>
                  <div className="wiki-neighbor-list">
                    {selectedNeighbors.incoming.slice(0, 18).map((item, idx) => (
                      <button
                        key={`in-${item.node.id}-${idx}`}
                        type="button"
                        className="wiki-neighbor-btn"
                        onClick={() => focusAndSelect(item.node)}
                      >
                        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {item.node.name}
                        </span>
                        <span className="mono" style={{ fontSize: '0.69rem', color: 'var(--ink-muted)', flexShrink: 0 }}>
                          {item.node.entity_type}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </aside>
        </div>
      ) : (
        <div className="scroll-workspace" style={{ paddingTop: 14 }}>
          <div className="callout rectified" style={{ marginBottom: 14 }}>
            <AlertTriangle size={16} strokeWidth={1.75} style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Strict Lore Accuracy Policy:</strong> Every inconsistency below is surfaced
              for human review without silently altering verbatim Palladium Fantasy sourcebook text.
              Inspect both <span className="mono">M-XXXX</span> citations before reconciling.
            </div>
          </div>

          <div className="codex-filter-row" style={{ marginBottom: 12 }}>
            <div className="search-input-wrap" style={{ maxWidth: 280 }}>
              <Search size={14} strokeWidth={1.75} className="search-input-icon" aria-hidden="true" />
              <input
                type="search"
                className="input-field"
                placeholder="Search WIKI-INC flags..."
                value={incSearch}
                onChange={(e) => setIncSearch(e.target.value)}
              />
            </div>

            <select
              className="select-field"
              value={incKindFilter}
              onChange={(e) => setIncKindFilter(e.target.value)}
              aria-label="Filter inconsistencies by kind"
            >
              <option value="">All Kinds ({payload?.inconsistencies.length ?? 0})</option>
              {Array.from(incKindCounts.entries()).map(([k, cnt]) => (
                <option key={k} value={k}>
                  {humanizeCode(k)} ({cnt})
                </option>
              ))}
            </select>

            <select
              className="select-field"
              value={incSeverityFilter}
              onChange={(e) => setIncSeverityFilter(e.target.value)}
              aria-label="Filter inconsistencies by severity"
            >
              <option value="">All Severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>

            <span className="badge mono" style={{ marginLeft: 'auto' }}>
              {filteredInconsistencies.length} flagged for review
            </span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {filteredInconsistencies.map((inc) => {
              const nodeA = nodeMap.get(`${inc.entity_a_type}:${inc.entity_a_slug}`);
              const nodeB =
                inc.entity_b_type && inc.entity_b_slug
                  ? nodeMap.get(`${inc.entity_b_type}:${inc.entity_b_slug}`)
                  : null;
              return (
                <article key={inc.inconsistency_code} className="panel">
                  <div className="panel-header">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <span className="mono" style={{ fontWeight: 700 }}>{inc.inconsistency_code}</span>
                      <span className={`badge ${inc.severity}`}>{inc.severity}</span>
                      <span className="badge">{humanizeCode(inc.kind)}</span>
                      <strong style={{ fontSize: '0.92rem' }}>{inc.title}</strong>
                    </div>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      {inc.related_issue_code && (
                        <button
                          type="button"
                          className="citation-chip"
                          onClick={() => onJumpToIssue(inc.related_issue_code!)}
                        >
                          {inc.related_issue_code}
                        </button>
                      )}
                      {nodeA && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => focusAndSelect(nodeA)}
                        >
                          <Network size={12} strokeWidth={1.75} />
                          Locate on Map
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="panel-body" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    <p style={{ margin: 0, fontSize: '0.88rem' }}>{inc.summary}</p>
                    <div className="wiki-inc-evidence-grid">
                      {inc.verbatim_a && (
                        <div className="wiki-inc-evidence-card">
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                            <button
                              type="button"
                              className="wiki-inline-link"
                              onClick={() =>
                                onNavigateEntity(
                                  inc.entity_a_type as EntityType,
                                  inc.entity_a_slug,
                                  nodeA?.name,
                                )
                              }
                            >
                              {nodeA?.name ?? inc.entity_a_slug} ({inc.entity_a_type})
                            </button>
                            {inc.evidence_a_master_page && (
                              <CitationBadge
                                masterId={inc.evidence_a_master_ref}
                                masterPage={inc.evidence_a_master_page}
                                bookCode={inc.evidence_a_book_code}
                                onOpenPage={onOpenPage}
                              />
                            )}
                          </div>
                          <div className="mono" style={{ fontSize: '0.78rem', color: 'var(--ink-secondary)' }}>
                            {inc.verbatim_a}
                          </div>
                        </div>
                      )}
                      {inc.verbatim_b && inc.entity_b_type && inc.entity_b_slug && (
                        <div className="wiki-inc-evidence-card">
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                            <button
                              type="button"
                              className="wiki-inline-link"
                              onClick={() =>
                                onNavigateEntity(
                                  inc.entity_b_type as EntityType,
                                  inc.entity_b_slug!,
                                  nodeB?.name,
                                )
                              }
                            >
                              {nodeB?.name ?? inc.entity_b_slug} ({inc.entity_b_type})
                            </button>
                            {inc.evidence_b_master_page && (
                              <CitationBadge
                                masterId={inc.evidence_b_master_ref}
                                masterPage={inc.evidence_b_master_page}
                                bookCode={inc.evidence_b_book_code}
                                onOpenPage={onOpenPage}
                              />
                            )}
                          </div>
                          <div className="mono" style={{ fontSize: '0.78rem', color: 'var(--ink-secondary)' }}>
                            {inc.verbatim_b}
                          </div>
                        </div>
                      )}
                    </div>
                    <div style={{ fontSize: '0.82rem', color: 'var(--ink-secondary)' }}>
                      <strong>Review Guidance:</strong> {inc.review_note}
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
