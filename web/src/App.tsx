import { useCallback, useEffect, useState } from 'react';
import { fetchIssues, fetchSources, fetchStats } from './api/client';
import { AppShell } from './components/AppShell';
import { CoreRulesView, type RulesSubTab } from './components/CoreRulesView';
import { DashboardView } from './components/DashboardView';
import { EntityCodexView } from './components/EntityCodexView';
import { OmnibarModal } from './components/OmnibarModal';
import { PageDrawer } from './components/PageDrawer';
import { RulesIssuesView } from './components/RulesIssuesView';
import type {
  AppViewId,
  CompendiumEntity,
  DashboardStats,
  EditionFilter,
  EngineMode,
  EntityType,
  RulesIssue,
  SourceBook,
} from './types/compendium';

const VALID_VIEWS = new Set<AppViewId>([
  'dashboard',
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
  'issues',
]);

function readInitialRoute(): { view: AppViewId; slug: string | null } {
  const hash = window.location.hash.replace(/^#\/?/, '');
  if (!hash) return { view: 'dashboard', slug: null };
  const [rawView, rawSlug] = hash.split('/');
  const view = VALID_VIEWS.has(rawView as AppViewId) ? (rawView as AppViewId) : 'dashboard';
  return { view, slug: rawSlug ? decodeURIComponent(rawSlug) : null };
}

export function App() {
  const initial = readInitialRoute();
  const [activeView, setActiveView] = useState<AppViewId>(initial.view);
  const [selectedSlug, setSelectedSlug] = useState<string | null>(initial.slug);
  const [rulesTab, setRulesTab] = useState<RulesSubTab>('codex');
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
  const [bootLoading, setBootLoading] = useState(true);
  const [bootError, setBootError] = useState<string | null>(null);

  // Sync URL hash with current view & selection
  useEffect(() => {
    const target = selectedSlug
      ? `#/${activeView}/${encodeURIComponent(selectedSlug)}`
      : `#/${activeView}`;
    if (window.location.hash !== target) {
      window.history.replaceState(null, '', target);
    }
  }, [activeView, selectedSlug]);

  // Global Ctrl+K / Cmd+K omnibar shortcut
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOmnibarOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  // Load corpus stats, 23 sourcebooks, and issues summary on mount
  useEffect(() => {
    const ctrl = new AbortController();
    setBootLoading(true);
    setBootError(null);
    Promise.all([
      fetchStats(ctrl.signal),
      fetchSources(ctrl.signal),
      fetchIssues({}, ctrl.signal).catch(() => [] as RulesIssue[]),
    ])
      .then(([st, src, iss]) => {
        setStats(st);
        setSources(src);
        setIssues(iss);
        setBootLoading(false);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setBootError(err instanceof Error ? err.message : 'Unable to connect to local compendium API.');
        setBootLoading(false);
      });
    return () => ctrl.abort();
  }, []);

  const handleSelectView = useCallback((view: AppViewId) => {
    setActiveView(view);
    setSelectedSlug(null);
    if (view === 'rules') setRulesTab('codex');
  }, []);

  const handleNavigateEntity = useCallback((type: EntityType, slug: string) => {
    setActiveView(type);
    setSelectedSlug(slug);
    if (type === 'rules') setRulesTab('codex');
  }, []);

  const handleJumpToIssue = useCallback((issueCode: string) => {
    setActiveView('issues');
    setSelectedSlug(issueCode);
  }, []);

  const handleOpenTool = useCallback((tool: 'roller' | 'skill-calc') => {
    setActiveView('rules');
    setSelectedSlug(null);
    setRulesTab(tool);
  }, []);

  const handleTestSkillInCalculator = useCallback((skill: CompendiumEntity) => {
    setPrefilledSkill(skill);
    setActiveView('rules');
    setSelectedSlug(null);
    setRulesTab('skill-calc');
  }, []);

  return (
    <>
      <AppShell
        activeView={activeView}
        edition={edition}
        mode={mode}
        hideLeaks={hideLeaks}
        stats={stats}
        mobileNavOpen={mobileNavOpen}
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
            onChangeTab={setRulesTab}
            onSelectSlug={setSelectedSlug}
            onNavigateEntity={handleNavigateEntity}
            onOpenPage={setPageDrawerTarget}
            onJumpToIssue={handleJumpToIssue}
          />
        )}

        {activeView === 'issues' && (
          <RulesIssuesView
            mode={mode}
            initialIssues={issues}
            selectedIssueCode={selectedSlug}
            onSelectIssueCode={setSelectedSlug}
            onChangeMode={setMode}
            onOpenPage={setPageDrawerTarget}
            onNavigateEntity={handleNavigateEntity}
          />
        )}

        {activeView !== 'dashboard' && activeView !== 'rules' && activeView !== 'issues' && (
          <EntityCodexView
            key={activeView}
            entityType={activeView}
            edition={edition}
            mode={mode}
            hideLeaks={hideLeaks}
            sources={sources}
            selectedSlug={selectedSlug}
            onSelectSlug={setSelectedSlug}
            onNavigateEntity={handleNavigateEntity}
            onOpenPage={setPageDrawerTarget}
            onTestSkillInCalculator={activeView === 'skills' ? handleTestSkillInCalculator : undefined}
            onJumpToIssue={handleJumpToIssue}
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
        onClose={() => setPageDrawerTarget(null)}
        onNavigatePage={(p) => setPageDrawerTarget(p)}
      />
    </>
  );
}
