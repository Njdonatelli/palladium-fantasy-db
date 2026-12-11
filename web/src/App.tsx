import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchIssues, fetchSources, fetchStats, fetchVisualPages } from './api/client';
import { AppShell } from './components/AppShell';
import { CoreRulesView, type RulesSubTab } from './components/CoreRulesView';
import { DashboardView } from './components/DashboardView';
import { EntityCodexView } from './components/EntityCodexView';
import { OmnibarModal } from './components/OmnibarModal';
import { PageDrawer } from './components/PageDrawer';
import { RulesIssuesView } from './components/RulesIssuesView';
import { WikiNetworkView } from './components/WikiNetworkView';
import { WorldAtlasView } from './components/WorldAtlasView';
import type {
  AppViewId,
  CompendiumEntity,
  DashboardStats,
  EditionFilter,
  EngineMode,
  EntityType,
  RulesIssue,
  SourceBook,
  VisualPagesCatalog,
} from './types/compendium';
import {
  canGoBack,
  canGoForward,
  createHistory,
  getCurrentLocation,
  isSameLocation,
  jumpHistory,
  locationToHash,
  makeLocation,
  parseHashToLocation,
  pushLocation,
  replaceCurrentLocation,
  stepHistory,
  updateCurrentLabel,
  type NavHistoryState,
  type NavLocation,
} from './utils/navigationHistory';

export function App() {
  const [historyState, setHistoryState] = useState<NavHistoryState>(() =>
    createHistory(parseHashToLocation(window.location.hash)),
  );
  const historyRef = useRef<NavHistoryState>(historyState);
  historyRef.current = historyState;

  const currentLoc = getCurrentLocation(historyState);
  const activeView = currentLoc.view;
  const selectedSlug = currentLoc.slug;
  const rulesTab: RulesSubTab = currentLoc.rulesTab;

  const [prefilledSkill, setPrefilledSkill] = useState<CompendiumEntity | null>(null);

  const [edition, setEdition] = useState<EditionFilter>('2e');
  const [mode, setMode] = useState<EngineMode>('rectified');
  const [hideLeaks, setHideLeaks] = useState<boolean>(true);

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [omnibarOpen, setOmnibarOpen] = useState(false);
  const [pageDrawerTarget, setPageDrawerTarget] = useState<string | number | null>(null);

  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [sources, setSources] = useState<SourceBook[]>([]);
  const [issues, setIssues] = useState<RulesIssue[]>([]);
  const [visualPages, setVisualPages] = useState<VisualPagesCatalog | null>(null);
  const [bootLoading, setBootLoading] = useState(true);
  const [bootError, setBootError] = useState<string | null>(null);

  const commitNavigation = useCallback((nextLoc: NavLocation, replace = false) => {
    const prev = historyRef.current;
    const prevLoc = getCurrentLocation(prev);
    const updated = replace
      ? replaceCurrentLocation(prev, nextLoc)
      : pushLocation(prev, nextLoc);

    if (updated === prev) return;
    historyRef.current = updated;
    setHistoryState(updated);

    const hash = locationToHash(getCurrentLocation(updated));
    const statePayload = { pfrpgNavIndex: updated.index };
    if (replace || isSameLocation(prevLoc, nextLoc)) {
      window.history.replaceState(statePayload, '', hash);
    } else {
      window.history.pushState(statePayload, '', hash);
    }
  }, []);

  const handleHistoryBack = useCallback(() => {
    const prev = historyRef.current;
    if (!canGoBack(prev)) return;
    const next = stepHistory(prev, -1);
    historyRef.current = next;
    setHistoryState(next);
    window.history.replaceState(
      { pfrpgNavIndex: next.index },
      '',
      locationToHash(getCurrentLocation(next)),
    );
  }, []);

  const handleHistoryForward = useCallback(() => {
    const prev = historyRef.current;
    if (!canGoForward(prev)) return;
    const next = stepHistory(prev, 1);
    historyRef.current = next;
    setHistoryState(next);
    window.history.replaceState(
      { pfrpgNavIndex: next.index },
      '',
      locationToHash(getCurrentLocation(next)),
    );
  }, []);

  const handleHistoryJump = useCallback((targetIndex: number) => {
    const prev = historyRef.current;
    const next = jumpHistory(prev, targetIndex);
    if (next === prev) return;
    historyRef.current = next;
    setHistoryState(next);
    window.history.replaceState(
      { pfrpgNavIndex: next.index },
      '',
      locationToHash(getCurrentLocation(next)),
    );
  }, []);

  const handleActiveLabelChange = useCallback((label: string) => {
    setHistoryState((prev) => {
      const next = updateCurrentLabel(prev, label);
      historyRef.current = next;
      return next;
    });
  }, []);

  // Stamp initial browser history entry and listen to native Back/Forward (popstate)
  useEffect(() => {
    const initialLoc = getCurrentLocation(historyRef.current);
    window.history.replaceState({ pfrpgNavIndex: 0 }, '', locationToHash(initialLoc));

    const onPopState = (e: PopStateEvent) => {
      const idx = (e.state as { pfrpgNavIndex?: unknown } | null)?.pfrpgNavIndex;
      const cur = historyRef.current;
      if (typeof idx === 'number' && idx >= 0 && idx < cur.entries.length) {
        const jumped = jumpHistory(cur, idx);
        historyRef.current = jumped;
        setHistoryState(jumped);
        return;
      }
      const parsed = parseHashToLocation(window.location.hash);
      const pushed = pushLocation(cur, parsed);
      historyRef.current = pushed;
      setHistoryState(pushed);
    };

    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  // Global keyboard shortcuts: Ctrl+K omnibar, Alt+Left / Alt+Right path history
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOmnibarOpen((prev) => !prev);
        return;
      }
      if (e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
        const tag = (e.target as HTMLElement | null)?.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
        if (e.key === 'ArrowLeft') {
          e.preventDefault();
          handleHistoryBack();
        } else if (e.key === 'ArrowRight') {
          e.preventDefault();
          handleHistoryForward();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [handleHistoryBack, handleHistoryForward]);

  // Load corpus stats, 23 sourcebooks, and issues summary on mount
  useEffect(() => {
    const ctrl = new AbortController();
    setBootLoading(true);
    setBootError(null);
    Promise.all([
      fetchStats(ctrl.signal),
      fetchSources(ctrl.signal),
      fetchIssues({}, ctrl.signal).catch(() => [] as RulesIssue[]),
      fetchVisualPages(ctrl.signal).catch(() => null),
    ])
      .then(([st, src, iss, vis]) => {
        setStats(st);
        setSources(src);
        setIssues(iss);
        setVisualPages(vis);
        setBootLoading(false);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setBootError(err instanceof Error ? err.message : 'Unable to connect to local compendium API.');
        setBootLoading(false);
      });
    return () => ctrl.abort();
  }, []);

  const handleSelectView = useCallback(
    (view: AppViewId) => {
      commitNavigation(makeLocation(view, null, 'codex'));
    },
    [commitNavigation],
  );

  const handleSelectSlug = useCallback(
    (slug: string | null, opts?: { replace?: boolean; label?: string }) => {
      const cur = getCurrentLocation(historyRef.current);
      commitNavigation(
        makeLocation(cur.view, slug, 'codex', opts?.label),
        Boolean(opts?.replace),
      );
    },
    [commitNavigation],
  );

  const handleChangeRulesTab = useCallback(
    (tab: RulesSubTab) => {
      commitNavigation(makeLocation('rules', null, tab));
    },
    [commitNavigation],
  );

  const handleNavigateEntity = useCallback(
    (type: EntityType, slug: string, label?: string) => {
      commitNavigation(makeLocation(type, slug, 'codex', label));
    },
    [commitNavigation],
  );

  const handleOpenAtlasMap = useCallback(
    (mapSlug: string, label: string) => {
      commitNavigation(makeLocation('atlas', mapSlug, 'codex', label));
    },
    [commitNavigation],
  );

  const handleJumpToIssue = useCallback(
    (issueCode: string) => {
      commitNavigation(makeLocation('issues', issueCode, 'codex', issueCode));
    },
    [commitNavigation],
  );

  const handleOpenNetworkFocus = useCallback(
    (focusSlug: string | null, label?: string) => {
      commitNavigation(makeLocation('network', focusSlug, 'codex', label ?? 'Wiki Network'));
    },
    [commitNavigation],
  );

  const handleOpenTool = useCallback(
    (tool: 'roller' | 'skill-calc') => {
      commitNavigation(makeLocation('rules', null, tool));
    },
    [commitNavigation],
  );

  const handleTestSkillInCalculator = useCallback(
    (skill: CompendiumEntity) => {
      setPrefilledSkill(skill);
      commitNavigation(makeLocation('rules', null, 'skill-calc'));
    },
    [commitNavigation],
  );

  return (
    <>
      <AppShell
        activeView={activeView}
        edition={edition}
        mode={mode}
        hideLeaks={hideLeaks}
        stats={stats}
        mobileNavOpen={mobileNavOpen}
        history={historyState}
        onHistoryBack={handleHistoryBack}
        onHistoryForward={handleHistoryForward}
        onHistoryJump={handleHistoryJump}
        onToggleMobileNav={setMobileNavOpen}
        onSelectView={handleSelectView}
        onChangeEdition={setEdition}
        onChangeMode={setMode}
        onToggleHideLeaks={() => setHideLeaks((prev) => !prev)}
        onOpenOmnibar={() => setOmnibarOpen(true)}
      >
        {activeView === 'dashboard' && (
          <DashboardView
            stats={stats}
            sources={sources}
            issues={issues}
            visualPages={visualPages}
            edition={edition}
            mode={mode}
            hideLeaks={hideLeaks}
            loading={bootLoading}
            error={bootError}
            onSelectView={handleSelectView}
            onOpenPage={setPageDrawerTarget}
            onOpenIssue={handleJumpToIssue}
            onOpenTool={handleOpenTool}
          />
        )}

        {activeView === 'rules' && (
          <CoreRulesView
            edition={edition}
            mode={mode}
            hideLeaks={hideLeaks}
            sources={sources}
            selectedSlug={selectedSlug}
            activeTab={rulesTab}
            prefilledSkill={prefilledSkill}
            onChangeTab={handleChangeRulesTab}
            onSelectSlug={handleSelectSlug}
            onNavigateEntity={handleNavigateEntity}
            onOpenPage={setPageDrawerTarget}
            onJumpToIssue={handleJumpToIssue}
            onOpenNetworkFocus={handleOpenNetworkFocus}
            onActiveLabelChange={handleActiveLabelChange}
          />
        )}

        {activeView === 'issues' && (
          <RulesIssuesView
            mode={mode}
            initialIssues={issues}
            selectedIssueCode={selectedSlug}
            onSelectIssueCode={handleSelectSlug}
            onChangeMode={setMode}
            onOpenPage={setPageDrawerTarget}
            onNavigateEntity={handleNavigateEntity}
            onActiveLabelChange={handleActiveLabelChange}
          />
        )}

        {activeView === 'network' && (
          <WikiNetworkView
            edition={edition}
            hideLeaks={hideLeaks}
            initialFocusSlug={selectedSlug}
            onNavigateEntity={handleNavigateEntity}
            onOpenPage={setPageDrawerTarget}
            onJumpToIssue={handleJumpToIssue}
            onActiveLabelChange={handleActiveLabelChange}
          />
        )}

        {activeView === 'atlas' && (
          <WorldAtlasView
            edition={edition}
            initialFocusSlug={selectedSlug}
            onSelectSlug={handleSelectSlug}
            onNavigateEntity={handleNavigateEntity}
            onOpenPage={setPageDrawerTarget}
            onActiveLabelChange={handleActiveLabelChange}
          />
        )}

        {activeView !== 'dashboard' &&
          activeView !== 'rules' &&
          activeView !== 'issues' &&
          activeView !== 'network' &&
          activeView !== 'atlas' && (
          <EntityCodexView
            key={activeView}
            entityType={activeView}
            edition={edition}
            mode={mode}
            hideLeaks={hideLeaks}
            sources={sources}
            selectedSlug={selectedSlug}
            onSelectSlug={handleSelectSlug}
            onOpenAtlasMap={handleOpenAtlasMap}
            onNavigateEntity={handleNavigateEntity}
            onOpenPage={setPageDrawerTarget}
            onTestSkillInCalculator={activeView === 'skills' ? handleTestSkillInCalculator : undefined}
            onJumpToIssue={handleJumpToIssue}
            onOpenNetworkFocus={handleOpenNetworkFocus}
            onActiveLabelChange={handleActiveLabelChange}
          />
        )}
      </AppShell>

      <OmnibarModal
        open={omnibarOpen}
        edition={edition}
        mode={mode}
        hideLeaks={hideLeaks}
        onClose={() => setOmnibarOpen(false)}
        onSelectEntity={handleNavigateEntity}
        onOpenPage={setPageDrawerTarget}
      />

      <PageDrawer
        masterRef={pageDrawerTarget}
        visualPages={visualPages}
        onClose={() => setPageDrawerTarget(null)}
        onNavigatePage={(p) => setPageDrawerTarget(p)}
      />
    </>
  );
}
