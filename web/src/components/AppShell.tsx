import type { ReactNode } from 'react';
import {
  AlertTriangle,
  Backpack,
  BookMarked,
  Brain,
  Compass,
  Crown,
  Flame,
  Globe,
  LayoutDashboard,
  Map,
  Menu,
  Network,
  Scale,
  Search,
  Shield,
  ShieldAlert,
  Skull,
  Users,
  Wrench,
  X,
} from 'lucide-react';
import type { AppViewId, DashboardStats, EditionFilter, EngineMode } from '../types/compendium';
import { NAV_GROUPS } from '../config/views';
import type { NavHistoryState } from '../utils/navigationHistory';
import { PathHistoryBar } from './PathHistoryBar';

interface AppShellProps {
  activeView: AppViewId;
  edition: EditionFilter;
  mode: EngineMode;
  hideLeaks: boolean;
  stats: DashboardStats | null;
  mobileNavOpen: boolean;
  history: NavHistoryState;
  onHistoryBack: () => void;
  onHistoryForward: () => void;
  onHistoryJump: (index: number) => void;
  onToggleMobileNav: (open: boolean) => void;
  onSelectView: (view: AppViewId) => void;
  onChangeEdition: (ed: EditionFilter) => void;
  onChangeMode: (mode: EngineMode) => void;
  onToggleHideLeaks: () => void;
  onOpenOmnibar: () => void;
  children: ReactNode;
}

function NavIcon({ id }: { id: AppViewId }) {
  const props = { size: 15, strokeWidth: 1.75, 'aria-hidden': true as const };
  switch (id) {
    case 'dashboard':
      return <LayoutDashboard {...props} />;
    case 'occs':
      return <Shield {...props} />;
    case 'races':
      return <Users {...props} />;
    case 'creatures':
      return <Skull {...props} />;
    case 'spells':
      return <Flame {...props} />;
    case 'psionics':
      return <Brain {...props} />;
    case 'skills':
      return <Wrench {...props} />;
    case 'items':
      return <Backpack {...props} />;
    case 'deities':
      return <Crown {...props} />;
    case 'locations':
      return <Map {...props} />;
    case 'rules':
      return <BookMarked {...props} />;
    case 'issues':
      return <Scale {...props} />;
    case 'network':
      return <Network {...props} />;
    case 'atlas':
      return <Globe {...props} />;
  }
}

export function AppShell({
  activeView,
  edition,
  mode,
  hideLeaks,
  stats,
  mobileNavOpen,
  history,
  onHistoryBack,
  onHistoryForward,
  onHistoryJump,
  onToggleMobileNav,
  onSelectView,
  onChangeEdition,
  onChangeMode,
  onToggleHideLeaks,
  onOpenOmnibar,
  children,
}: AppShellProps) {
  const getCount = (key?: string): number | null => {
    if (!stats || !key) return null;
    if (key === 'issues') return stats.rules_issues;
    if (key === 'wiki_links') return typeof stats.wiki_links === 'number' ? stats.wiki_links : null;
    if (key === 'world_maps') return typeof stats.world_maps === 'number' ? stats.world_maps : null;
    return stats.counts[key as keyof DashboardStats['counts']] ?? null;
  };

  return (
    <div className="app-shell">
      {mobileNavOpen && (
        <div
          className="rail-mobile-backdrop"
          onClick={() => onToggleMobileNav(false)}
          aria-hidden="true"
        />
      )}

      <aside className={`app-rail${mobileNavOpen ? ' open' : ''}`} aria-label="Compendium navigation">
        <div style={{ display: 'flex', alignItems: 'center', borderBottom: '1px solid var(--border-hairline)' }}>
          <button
            type="button"
            className="rail-brand"
            style={{ borderBottom: 0 }}
            onClick={() => {
              onSelectView('dashboard');
              onToggleMobileNav(false);
            }}
          >
            <span className="rail-brand-mark" aria-hidden="true">
              <Compass size={16} strokeWidth={1.85} />
            </span>
            <span style={{ minWidth: 0 }}>
              <div className="rail-brand-title">Palladium Codex</div>
              <div className="rail-brand-sub">Archival Fantasy Reference</div>
            </span>
          </button>
          {mobileNavOpen && (
            <button
              type="button"
              className="btn btn-sm"
              style={{ marginRight: 10 }}
              onClick={() => onToggleMobileNav(false)}
              aria-label="Close navigation menu"
            >
              <X size={15} strokeWidth={1.75} />
            </button>
          )}
        </div>

        <nav className="rail-nav">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="rail-group">
              <div className="rail-group-label">{group.label}</div>
              {group.items.map((item) => {
                const count = getCount(item.countKey);
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`rail-item${activeView === item.id ? ' active' : ''}`}
                    aria-current={activeView === item.id ? 'page' : undefined}
                    onClick={() => {
                      onSelectView(item.id);
                      onToggleMobileNav(false);
                    }}
                  >
                    <span className="rail-item-left">
                      <NavIcon id={item.id} />
                      <span className="rail-item-label">{item.label}</span>
                    </span>
                    {count !== null && <span className="rail-count">{count.toLocaleString()}</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="rail-footer">
          <span className="mono">{stats ? `${stats.sources} Books` : '23 Books'}</span>
          <span className="mono">{stats ? `${stats.book_pages.toLocaleString()} pp` : '4,426 pp'}</span>
        </div>
      </aside>

      <header className="topbar">
        <div className="topbar-left">
          <button
            type="button"
            className="mobile-menu-btn"
            aria-label="Open navigation menu"
            onClick={() => onToggleMobileNav(true)}
          >
            <Menu size={17} strokeWidth={1.75} />
          </button>

          <button
            type="button"
            className="omnibar-trigger"
            onClick={onOpenOmnibar}
            aria-label="Open global search (Ctrl+K)"
          >
            <span className="omnibar-trigger-left">
              <Search size={14} strokeWidth={1.75} aria-hidden="true" />
              <span>Search spells, O.C.C.s, monsters, M-XXXX...</span>
            </span>
            <span className="kbd-pill">Ctrl+K</span>
          </button>
        </div>

        <div className="topbar-controls">
          <div className="control-group" role="group" aria-label="Edition filter">
            <span className="control-label">Edition</span>
            <div className="segmented">
              {(['2e', '1e', 'all'] as EditionFilter[]).map((ed) => (
                <button
                  key={ed}
                  type="button"
                  className={`segmented-btn${edition === ed ? ' active' : ''}`}
                  aria-pressed={edition === ed}
                  onClick={() => onChangeEdition(ed)}
                >
                  {ed === 'all' ? 'All' : ed.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          <div className="control-group" role="group" aria-label="Rules engine mode">
            <span className="control-label">Engine</span>
            <div className="segmented">
              <button
                type="button"
                className={`segmented-btn${mode === 'raw' ? ' active' : ''}`}
                aria-pressed={mode === 'raw'}
                onClick={() => onChangeMode('raw')}
                title="Show verbatim printed values as published in the sourcebooks"
              >
                RAW
              </button>
              <button
                type="button"
                className={`segmented-btn${mode === 'rectified' ? ' active rectified' : ''}`}
                aria-pressed={mode === 'rectified'}
                onClick={() => onChangeMode('rectified')}
                title="Apply structured auditor rectifications over contradicting RAW entries"
              >
                Rectified
              </button>
            </div>
          </div>

          <button
            type="button"
            className={`quarantine-toggle${!hideLeaks ? ' showing-leaks' : ''}`}
            aria-pressed={!hideLeaks}
            onClick={onToggleHideLeaks}
            title="Quarantine or inspect Rifts / M.D.C. / Megaverse leakage entries"
          >
            {hideLeaks ? (
              <ShieldAlert size={14} strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <AlertTriangle size={14} strokeWidth={1.75} aria-hidden="true" />
            )}
            <span>{hideLeaks ? 'Leaks Quarantined' : 'Showing Leaks'}</span>
          </button>
        </div>
      </header>

      <PathHistoryBar
        history={history}
        onBack={onHistoryBack}
        onForward={onHistoryForward}
        onJump={onHistoryJump}
      />

      <main className="app-main">{children}</main>
    </div>
  );
}
