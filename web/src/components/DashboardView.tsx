import { useMemo, useState } from 'react';
import { AlertTriangle, ArrowRight, BookOpen, Calculator, Dices, Image as ImageIcon, Network, Scale } from 'lucide-react';
import { CODEX_VIEW_CONFIGS, humanizeCode } from '../config/views';
import type {
  AppViewId,
  DashboardStats,
  EditionFilter,
  EngineMode,
  EntityType,
  RulesIssue,
  SourceBook,
  VisualPagesCatalog,
} from '../types/compendium';
import { CitationBadge } from './CitationBadge';

interface DashboardViewProps {
  stats: DashboardStats | null;
  sources: SourceBook[];
  issues: RulesIssue[];
  visualPages?: VisualPagesCatalog | null;
  edition: EditionFilter;
  mode: EngineMode;
  hideLeaks: boolean;
  loading: boolean;
  error: string | null;
  onSelectView: (view: AppViewId) => void;
  onOpenPage: (masterRef: string | number) => void;
  onOpenIssue: (issueCode: string) => void;
  onOpenTool: (tool: 'roller' | 'skill-calc') => void;
}

const DOMAIN_ORDER: EntityType[] = [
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
];

export function DashboardView({
  stats,
  sources,
  issues,
  visualPages,
  edition,
  mode,
  hideLeaks,
  loading,
  error,
  onSelectView,
  onOpenPage,
  onOpenIssue,
  onOpenTool,
}: DashboardViewProps) {
  const totalEntities = stats
    ? Object.values(stats.counts).reduce((acc, n) => acc + n, 0)
    : 0;

  const [visualTypeFilter, setVisualTypeFilter] = useState<string>('map');
  const [visualBookFilter, setVisualBookFilter] = useState<string>('');
  const [visualSearch, setVisualSearch] = useState<string>('');
  const [visualLimit, setVisualLimit] = useState<number>(60);

  const filteredVisualPages = useMemo(() => {
    const pages = visualPages?.pages ?? [];
    const q = visualSearch.trim().toLowerCase();
    return pages.filter((vp) => {
      if (visualTypeFilter && vp.visual_type !== visualTypeFilter) return false;
      if (visualBookFilter && vp.book_code !== visualBookFilter) return false;
      if (q) {
        const hay = `${vp.caption} ${vp.book_code} ${vp.master_ref} ${vp.visual_type}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [visualPages, visualTypeFilter, visualBookFilter, visualSearch]);

  return (
    <div className="scroll-workspace">
      <div className="workspace-header">
        <div>
          <h1 className="page-title">Palladium Fantasy Master Compendium</h1>
          <p className="page-subtitle">
            Archival reference and rules-audit workbench across 23 compiled 1st &amp; 2nd Edition sourcebooks.
            Every entry links to its verbatim <span className="mono">M-XXXX</span> page.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-primary" onClick={() => onSelectView('network')}>
            <Network size={15} strokeWidth={1.75} />
            Wiki Network Map
          </button>
          <button type="button" className="btn" onClick={() => onOpenTool('roller')}>
            <Dices size={15} strokeWidth={1.75} />
            3D6 Attribute Roller
          </button>
          <button type="button" className="btn" onClick={() => onOpenTool('skill-calc')}>
            <Calculator size={15} strokeWidth={1.75} />
            Skill % Calculator
          </button>
        </div>
      </div>

      {error && (
        <div className="callout quarantine">
          <AlertTriangle size={16} strokeWidth={1.75} style={{ flexShrink: 0, marginTop: 2 }} />
          <div>
            <strong>Compendium backend unreachable:</strong> {error}. Confirm the local Node.js API server is
            listening on <span className="mono">127.0.0.1:4173</span>.
          </div>
        </div>
      )}

      <div className="ledger-strip" aria-label="Corpus summary">
        <div className="ledger-cell">
          <span className="ledger-key">Source Books</span>
          <span className="ledger-val">{loading ? '—' : (stats?.sources ?? sources.length).toLocaleString()}</span>
        </div>
        <div className="ledger-cell">
          <span className="ledger-key">Indexed Pages</span>
          <span className="ledger-val">{loading ? '—' : (stats?.book_pages ?? 0).toLocaleString()}</span>
        </div>
        <div className="ledger-cell">
          <span className="ledger-key">TOC Anchors</span>
          <span className="ledger-val">{loading ? '—' : (stats?.toc_entries ?? 0).toLocaleString()}</span>
        </div>
        <div className="ledger-cell">
          <span className="ledger-key">Codex Entities</span>
          <span className="ledger-val accent">{loading ? '—' : totalEntities.toLocaleString()}</span>
        </div>
        <div className="ledger-cell" style={{ cursor: 'pointer' }} onClick={() => onSelectView('network')}>
          <span className="ledger-key">Wiki Links</span>
          <span className="ledger-val accent">{loading ? '—' : (stats?.wiki_links ?? 0).toLocaleString()}</span>
        </div>
        <div className="ledger-cell">
          <span className="ledger-key">Rules Issues</span>
          <span className="ledger-val warn">{loading ? '—' : (stats?.rules_issues ?? issues.length).toLocaleString()}</span>
        </div>
        <div className="ledger-cell">
          <span className="ledger-key">Visual Plates</span>
          <span className="ledger-val">{loading ? '—' : (visualPages?.visual_pages_total ?? stats?.visual_pages ?? 0).toLocaleString()}</span>
        </div>
        <div className="ledger-cell">
          <span className="ledger-key">Megaverse Leaks</span>
          <span className="ledger-val danger">{loading ? '—' : (stats?.megaverse_leaks ?? 0).toLocaleString()}</span>
        </div>
      </div>

      <div className="dashboard-grid">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          <section className="panel" aria-label="Compendium domains">
            <div className="panel-header">
              <h2 className="panel-title">Compendium Index</h2>
              <span className="badge mono">10 Domains</span>
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Domain</th>
                    <th>Scope</th>
                    <th style={{ textAlign: 'right' }}>Records</th>
                    <th style={{ width: 42 }} />
                  </tr>
                </thead>
                <tbody>
                  {DOMAIN_ORDER.map((domain) => {
                    const cfg = CODEX_VIEW_CONFIGS[domain];
                    const count = stats?.counts[domain] ?? 0;
                    return (
                      <tr key={domain} onClick={() => onSelectView(domain)}>
                        <td style={{ fontWeight: 600 }}>{cfg.label}</td>
                        <td style={{ color: 'var(--ink-secondary)' }}>{cfg.description}</td>
                        <td className="mono" style={{ textAlign: 'right', fontWeight: 600 }}>
                          {loading ? '—' : count.toLocaleString()}
                        </td>
                        <td style={{ textAlign: 'right', color: 'var(--accent-prussian)' }}>
                          <ArrowRight size={14} strokeWidth={1.75} aria-hidden="true" />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel" aria-label="Source book directory">
            <div className="panel-header">
              <h2 className="panel-title">23-Book Master Compendium Directory</h2>
              <span className="badge mono">B01–B23</span>
            </div>
            <div style={{ overflowX: 'auto', maxHeight: 430 }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Code</th>
                    <th>Title</th>
                    <th>Edition</th>
                    <th style={{ textAlign: 'right' }}>Pages</th>
                    <th>Master Span</th>
                  </tr>
                </thead>
                <tbody>
                  {sources.length === 0 ? (
                    <tr>
                      <td colSpan={5} style={{ textAlign: 'center', padding: 18, color: 'var(--ink-muted)' }}>
                        {loading ? 'Loading 23 sourcebooks...' : 'No sourcebooks returned by API.'}
                      </td>
                    </tr>
                  ) : (
                    sources.map((book) => {
                      const startPage = book.content_start_master_page ?? book.divider_master_page ?? 1;
                      const endPage = book.end_master_page;
                      const startId = `M-${String(startPage).padStart(4, '0')}`;
                      const endId = endPage ? `M-${String(endPage).padStart(4, '0')}` : null;
                      return (
                        <tr key={book.code} onClick={() => onOpenPage(startPage)}>
                          <td className="mono" style={{ fontWeight: 600 }}>
                            {book.code}
                          </td>
                          <td>
                            <div style={{ fontWeight: 500 }}>{book.short_title ?? book.title}</div>
                            {book.part && (
                              <div style={{ fontSize: '0.76rem', color: 'var(--ink-muted)' }}>{book.part}</div>
                            )}
                          </td>
                          <td>
                            {(() => {
                              const edCode = book.edition_code ?? book.edition ?? '';
                              const isFirstEd = edCode === '1e' || edCode === '1e_revised';
                              return (
                                <span
                                  className={`badge ${isFirstEd ? 'edition-1e' : 'edition-2e'}`}
                                  title={book.edition_label ?? undefined}
                                >
                                  {edCode === '1e_revised' ? '1e Rev.' : edCode || '2e'}
                                </span>
                              );
                            })()}
                          </td>
                          <td className="mono" style={{ textAlign: 'right' }}>
                            {book.page_count ?? '—'}
                          </td>
                          <td>
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                              <CitationBadge
                                masterId={startId}
                                masterPage={startPage}
                                bookCode={book.code}
                                onOpenPage={onOpenPage}
                              />
                              {endId && (
                                <span className="mono" style={{ fontSize: '0.74rem', color: 'var(--ink-muted)' }}>
                                  – {endId}
                                </span>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>
          {visualPages && visualPages.pages.length > 0 && (
            <section className="panel" aria-label="Visual pages and maps catalog">
              <div className="panel-header">
                <h2 className="panel-title">
                  <ImageIcon size={15} strokeWidth={1.75} style={{ verticalAlign: '-2px', marginRight: 6 }} aria-hidden="true" />
                  Visual Pages, Maps &amp; Art Plates
                </h2>
                <span className="badge mono">{visualPages.visual_pages_total.toLocaleString()} plates</span>
              </div>
              <div className="panel-body" style={{ paddingBottom: 8, display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                <select
                  className="select-field"
                  value={visualTypeFilter}
                  onChange={(e) => {
                    setVisualTypeFilter(e.target.value);
                    setVisualLimit(60);
                  }}
                  aria-label="Filter visual pages by classification"
                >
                  <option value="">All Visual Types ({visualPages.visual_pages_total})</option>
                  {Object.entries(visualPages.by_type).map(([k, count]) => (
                    <option key={k} value={k}>
                      {humanizeCode(k)} ({count})
                    </option>
                  ))}
                </select>
                <select
                  className="select-field"
                  value={visualBookFilter}
                  onChange={(e) => {
                    setVisualBookFilter(e.target.value);
                    setVisualLimit(60);
                  }}
                  aria-label="Filter visual pages by book"
                >
                  <option value="">All 23 Books</option>
                  {sources.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.code} · {s.short_title ?? s.title}
                    </option>
                  ))}
                </select>
                <input
                  type="search"
                  className="input-field"
                  style={{ maxWidth: 210, height: 32 }}
                  placeholder="Search caption or M-ref..."
                  value={visualSearch}
                  onChange={(e) => {
                    setVisualSearch(e.target.value);
                    setVisualLimit(60);
                  }}
                  aria-label="Search visual pages by caption"
                />
                <span className="mono" style={{ fontSize: '0.78rem', color: 'var(--ink-muted)', marginLeft: 'auto' }}>
                  Showing {Math.min(filteredVisualPages.length, visualLimit)} of {filteredVisualPages.length}
                </span>
              </div>
              <div style={{ overflowX: 'auto', maxHeight: 360 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Page</th>
                      <th>Book</th>
                      <th>Type</th>
                      <th>Caption / TOC</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredVisualPages.slice(0, visualLimit).map((vp) => (
                      <tr key={vp.master_ref} onClick={() => onOpenPage(vp.master_page)}>
                        <td className="mono" style={{ whiteSpace: 'nowrap' }}>
                          {vp.master_ref}
                        </td>
                        <td className="mono" style={{ whiteSpace: 'nowrap' }}>
                          {vp.book_code}
                          {vp.printed_page ? ` p.${vp.printed_page}` : ''}
                        </td>
                        <td style={{ whiteSpace: 'nowrap' }}>
                          <span className={`badge ${vp.is_color ? 'edition-2e' : ''}`}>
                            {humanizeCode(vp.visual_type)}
                            {vp.is_color ? ' · Color' : ''}
                          </span>
                        </td>
                        <td style={{ color: 'var(--ink-secondary)' }}>{vp.caption || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {filteredVisualPages.length > visualLimit && (
                <div style={{ padding: '8px 14px', borderTop: '1px solid var(--border-hairline)', display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setVisualLimit((prev) => prev + 60)}
                  >
                    Show 60 more
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setVisualLimit(filteredVisualPages.length)}
                  >
                    Show all ({filteredVisualPages.length})
                  </button>
                </div>
              )}
            </section>
          )}
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          <section className="panel" aria-label="Active engine configuration">
            <div className="panel-header">
              <h2 className="panel-title">Active Workbench State</h2>
              <span className={`badge ${mode === 'rectified' ? 'rectified' : 'edition-2e'}`}>
                {mode === 'rectified' ? 'Rectified' : 'RAW'}
              </span>
            </div>
            <div className="panel-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.86rem' }}>
                <span style={{ color: 'var(--ink-secondary)' }}>Edition Scope</span>
                <strong className="mono">{edition === 'all' ? 'All (1e + 2e)' : edition.toUpperCase()}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.86rem' }}>
                <span style={{ color: 'var(--ink-secondary)' }}>Rules Overlay</span>
                <strong>{mode === 'rectified' ? 'Structured Patches Applied' : 'Verbatim Printed Text'}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.86rem' }}>
                <span style={{ color: 'var(--ink-secondary)' }}>Megaverse Quarantine</span>
                <strong>{hideLeaks ? 'Rifts / M.D.C. Hidden' : 'Leaks Visible for Audit'}</strong>
              </div>
              <div style={{ paddingTop: 6, borderTop: '1px solid var(--border-hairline)', fontSize: '0.82rem', color: 'var(--ink-secondary)' }}>
                Switch Edition or Engine mode anytime in the top workbench bar. Click any{' '}
                <span className="mono">M-XXXX</span> badge to inspect the underlying PDF page.
              </div>
            </div>
          </section>

          <section className="panel" aria-label="Priority rules issues">
            <div className="panel-header">
              <h2 className="panel-title">Rules Audit &amp; Rectifications</h2>
              <button type="button" className="btn btn-sm" onClick={() => onSelectView('issues')}>
                <Scale size={13} strokeWidth={1.75} />
                Open Console
              </button>
            </div>
            <div style={{ overflowX: 'auto' }}>
              {issues.length === 0 ? (
                <div className="panel-body" style={{ color: 'var(--ink-secondary)', fontSize: '0.86rem' }}>
                  {loading
                    ? 'Loading rules audit ledger...'
                    : 'No rules issues recorded yet. Open the Rules & Rectifications console once auditing finishes.'}
                </div>
              ) : (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Code</th>
                      <th>Issue</th>
                      <th>Severity</th>
                    </tr>
                  </thead>
                  <tbody>
                    {issues.slice(0, 8).map((iss) => (
                      <tr key={iss.issue_code} onClick={() => onOpenIssue(iss.issue_code)}>
                        <td className="mono" style={{ fontWeight: 600, whiteSpace: 'nowrap' }}>
                          {iss.issue_code}
                        </td>
                        <td>{iss.title}</td>
                        <td>
                          <span className={`badge ${iss.severity}`}>{iss.severity}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </section>

          <section className="panel" aria-label="Quick page jump">
            <div className="panel-header">
              <h2 className="panel-title">Key Compendium Plates</h2>
              <BookOpen size={15} strokeWidth={1.75} style={{ color: 'var(--ink-muted)' }} aria-hidden="true" />
            </div>
            <div className="panel-body" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {[
                { label: 'Main Book 2e — World of Palladium', code: 'B01', master: 47 },
                { label: 'Main Book 2e — Character Attributes & Bonuses', code: 'B01', master: 51 },
                { label: 'Main Book 2e — Combat & Armor Rating', code: 'B01', master: 78 },
                { label: 'Main Book 2e — Opening Compendium Plate', code: 'B01', master: 36 },
              ].map((plate) => (
                <div
                  key={plate.master}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                    fontSize: '0.85rem',
                  }}
                >
                  <span>{plate.label}</span>
                  <CitationBadge
                    masterId={`M-${String(plate.master).padStart(4, '0')}`}
                    masterPage={plate.master}
                    bookCode={plate.code}
                    onOpenPage={onOpenPage}
                  />
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
