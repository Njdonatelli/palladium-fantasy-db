import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ArrowLeft, RotateCcw, Scale, Search } from 'lucide-react';
import { fetchIssueDetail, fetchIssues } from '../api/client';
import { fmtVal, humanizeCode } from '../config/views';
import type { EngineMode, EntityType, RulesIssue } from '../types/compendium';
import { CitationBadge } from './CitationBadge';
import { reflowArchivalText } from '../utils/textReflow';

interface RulesIssuesViewProps {
  mode: EngineMode;
  initialIssues?: RulesIssue[];
  selectedIssueCode: string | null;
  onSelectIssueCode: (code: string | null, opts?: { replace?: boolean; label?: string }) => void;
  onChangeMode: (mode: EngineMode) => void;
  onOpenPage: (masterRef: string | number) => void;
  onNavigateEntity: (type: EntityType, slug: string, label?: string) => void;
  onActiveLabelChange?: (label: string) => void;
}

function parsePatchObject(raw: unknown): Record<string, unknown> | null {
  if (!raw) return null;
  if (typeof raw === 'object' && !Array.isArray(raw)) {
    return raw as Record<string, unknown>;
  }
  if (typeof raw === 'string') {
    try {
      const parsed = JSON.parse(raw) as unknown;
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        return parsed as Record<string, unknown>;
      }
    } catch {
      return null;
    }
  }
  return null;
}

export function RulesIssuesView({
  mode,
  initialIssues,
  selectedIssueCode,
  onSelectIssueCode,
  onChangeMode,
  onOpenPage,
  onNavigateEntity,
  onActiveLabelChange,
}: RulesIssuesViewProps) {
  const [issues, setIssues] = useState<RulesIssue[]>(initialIssues ?? []);
  const [loading, setLoading] = useState(!initialIssues || initialIssues.length === 0);
  const [error, setError] = useState<string | null>(null);
  const [searchText, setSearchText] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');

  const [detail, setDetail] = useState<RulesIssue | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    if (initialIssues && initialIssues.length > 0) {
      setIssues(initialIssues);
      setLoading(false);
      return;
    }
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    fetchIssues({}, ctrl.signal)
      .then((rows) => {
        setIssues(rows);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Unable to load rules issues.');
        setLoading(false);
      });
    return () => ctrl.abort();
  }, [initialIssues]);

  const categories = useMemo(
    () => Array.from(new Set(issues.map((i) => i.category).filter(Boolean))).sort(),
    [issues],
  );

  const filtered = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return issues.filter((i) => {
      if (severityFilter && i.severity !== severityFilter) return false;
      if (categoryFilter && i.category !== categoryFilter) return false;
      if (q) {
        const hay = `${i.issue_code} ${i.title} ${i.category} ${i.analysis ?? i.summary ?? ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [issues, searchText, severityFilter, categoryFilter]);

  useEffect(() => {
    if (!selectedIssueCode && filtered.length > 0 && window.innerWidth > 1024) {
      onSelectIssueCode(filtered[0].issue_code, { replace: true, label: filtered[0].issue_code });
    }
  }, [selectedIssueCode, filtered, onSelectIssueCode]);

  useEffect(() => {
    if (!selectedIssueCode) {
      setDetail(null);
      return;
    }
    const ctrl = new AbortController();
    setDetailLoading(true);
    fetchIssueDetail(selectedIssueCode, ctrl.signal)
      .then((data) => {
        setDetail(data);
        setDetailLoading(false);
        if (data?.issue_code) onActiveLabelChange?.(data.issue_code);
      })
      .catch(() => {
        const local = issues.find((i) => i.issue_code === selectedIssueCode) ?? null;
        setDetail(local);
        setDetailLoading(false);
        if (local?.issue_code) onActiveLabelChange?.(local.issue_code);
      });
    return () => ctrl.abort();
  }, [selectedIssueCode, issues, onActiveLabelChange]);

  const parsedPatch = useMemo(() => parsePatchObject(detail?.rectified_patch_json), [detail]);
  const hasFilters = Boolean(searchText || severityFilter || categoryFilter);

  const quoteA = String(detail?.raw_quote_primary ?? detail?.verbatim_quote_a ?? '').trim();
  const quoteB = String(detail?.raw_quote_secondary ?? detail?.verbatim_quote_b ?? '').trim();
  const primaryPage = typeof detail?.primary_master_page === 'number' ? detail.primary_master_page : null;
  const secondaryPage = typeof detail?.secondary_master_page === 'number' ? detail.secondary_master_page : null;
  const analysisText = String(detail?.analysis ?? detail?.summary ?? '').trim();
  const rulingText = String(detail?.recommended_ruling ?? detail?.rectification_rationale ?? '').trim();

  return (
    <div className={`codex-split${selectedIssueCode ? ' has-selection' : ''}`}>
      <section className="codex-list-pane" aria-label="Rules issues ledger">
        <div className="codex-toolbar">
          <div className="codex-toolbar-top">
            <h1 className="codex-heading">Rules Issues &amp; Rectifications</h1>
            <span className="badge mono">{loading ? '...' : `${filtered.length} issues`}</span>
          </div>
          <div className="codex-filter-row">
            <div className="search-input-wrap">
              <Search size={14} strokeWidth={1.75} className="search-input-icon" aria-hidden="true" />
              <input
                type="search"
                className="input-field"
                placeholder="Filter PF-ISS-XXX or keyword..."
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                aria-label="Filter rules issues"
              />
            </div>

            <select
              className="select-field"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              aria-label="Filter by severity"
            >
              <option value="">All Severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>

            {categories.length > 0 && (
              <select
                className="select-field"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Filter by issue category"
              >
                <option value="">All Categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {humanizeCode(cat)}
                  </option>
                ))}
              </select>
            )}

            {hasFilters && (
              <button
                type="button"
                className="btn btn-sm"
                style={{ height: 33 }}
                onClick={() => {
                  setSearchText('');
                  setSeverityFilter('');
                  setCategoryFilter('');
                }}
              >
                <RotateCcw size={13} strokeWidth={1.75} />
                Reset
              </button>
            )}
          </div>
        </div>

        <div className="codex-table-wrap">
          {error ? (
            <div className="empty-state">
              <AlertTriangle size={20} strokeWidth={1.75} style={{ color: 'var(--status-quarantine)' }} />
              <p className="empty-state-title">Unable to load rules issues</p>
              <p className="empty-state-text">{error}</p>
            </div>
          ) : loading ? (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Title</th>
                  <th>Severity</th>
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 8 }).map((_, idx) => (
                  <tr key={idx}>
                    <td><div className="skeleton-line" style={{ width: '72%' }} /></td>
                    <td><div className="skeleton-line" style={{ width: '88%' }} /></td>
                    <td><div className="skeleton-line" style={{ width: '60%' }} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : filtered.length === 0 ? (
            <div className="empty-state">
              <p className="empty-state-title">No rules issues match your filter</p>
              <p className="empty-state-text">
                {issues.length === 0
                  ? 'No PF-ISS-XXX audit records are loaded in the database yet.'
                  : 'Clear one or more filter controls to see all logged contradictions.'}
              </p>
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Contradiction / Finding</th>
                  <th>Category</th>
                  <th>Severity</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((iss) => (
                  <tr
                    key={iss.issue_code}
                    className={iss.issue_code === selectedIssueCode ? 'selected' : undefined}
                    onClick={() => onSelectIssueCode(iss.issue_code)}
                  >
                    <td className="mono" style={{ fontWeight: 600, whiteSpace: 'nowrap' }}>
                      {iss.issue_code}
                    </td>
                    <td>{iss.title}</td>
                    <td style={{ color: 'var(--ink-secondary)', whiteSpace: 'nowrap' }}>
                      {humanizeCode(iss.category)}
                    </td>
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

      <section className="codex-detail-pane" aria-label="Rules issue detail">
        <button
          type="button"
          className="btn btn-sm mobile-back-btn"
          onClick={() => onSelectIssueCode(null)}
        >
          <ArrowLeft size={14} strokeWidth={1.75} />
          Back to Issues
        </button>

        {detailLoading ? (
          <div className="folio-sheet">
            <div className="skeleton-line" style={{ width: '44%', height: 22, marginBottom: 14 }} />
            <div className="skeleton-line" style={{ width: '96%', marginBottom: 10 }} />
            <div className="skeleton-line" style={{ width: '80%' }} />
          </div>
        ) : !detail ? (
          <div className="folio-sheet">
            <div className="empty-state">
              <p className="empty-state-title">Select a rules issue to audit</p>
              <p className="empty-state-text">
                Inspect verbatim contradicting quotes across the 23 Palladium sourcebooks, click{' '}
                <span className="mono">M-XXXX</span> badges to verify original pages, and inspect the structured
                rectification patch.
              </p>
            </div>
          </div>
        ) : (
          <article className="folio-sheet">
            <div className="folio-title-row">
              <div style={{ minWidth: 0 }}>
                <h2 className="folio-title">
                  <span className="mono" style={{ marginRight: 8, color: 'var(--accent-prussian)' }}>
                    {detail.issue_code}
                  </span>
                  {detail.title}
                </h2>
                <div className="meta-row">
                  <span className={`badge ${detail.severity}`}>{detail.severity}</span>
                  <span className="badge">{humanizeCode(detail.category)}</span>
                  {detail.status && <span className="badge verified">{humanizeCode(detail.status)}</span>}
                  {typeof detail.affected_entity_type === 'string' &&
                    typeof detail.affected_entity_slug === 'string' &&
                    detail.affected_entity_type !== 'book_pages' &&
                    detail.affected_entity_type !== 'sources' && (
                      <button
                        type="button"
                        className="citation-chip"
                        onClick={() =>
                          onNavigateEntity(
                            detail.affected_entity_type as EntityType,
                            String(detail.affected_entity_slug),
                          )
                        }
                      >
                        {detail.affected_entity_type}/{String(detail.affected_entity_slug)}
                      </button>
                    )}
                </div>
              </div>

              <button
                type="button"
                className={`btn btn-sm${mode === 'rectified' ? '' : ' btn-primary'}`}
                onClick={() => onChangeMode(mode === 'rectified' ? 'raw' : 'rectified')}
              >
                <Scale size={14} strokeWidth={1.75} />
                {mode === 'rectified' ? 'Switch to RAW View' : 'Activate Rectified Mode'}
              </button>
            </div>

            {analysisText && (
              <div className="prose-section" style={{ marginTop: 0 }}>
                <h3 className="prose-heading">Contradiction Analysis</h3>
                <p className="prose-body">{reflowArchivalText(analysisText)}</p>
              </div>
            )}

            {(quoteA || quoteB) && (
              <div className="prose-section">
                <h3 className="prose-heading">Verbatim Source Evidence</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {quoteA && (
                    <div className="verbatim-box" style={{ marginTop: 0 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                        <span style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--ink-secondary)' }}>
                          Primary Verbatim Quote {detail.quote_a_book_code ? `(${detail.quote_a_book_code})` : ''}
                        </span>
                        {(primaryPage || detail.quote_a_master_id) && (
                          <CitationBadge
                            masterId={detail.quote_a_master_id}
                            masterPage={primaryPage}
                            bookCode={detail.quote_a_book_code}
                            onOpenPage={onOpenPage}
                          />
                        )}
                      </div>
                      <pre className="verbatim-text">{reflowArchivalText(quoteA)}</pre>
                    </div>
                  )}

                  {quoteB && (
                    <div className="verbatim-box" style={{ marginTop: 0 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                        <span style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--ink-secondary)' }}>
                          Secondary / Conflicting Quote {detail.quote_b_book_code ? `(${detail.quote_b_book_code})` : ''}
                        </span>
                        {(secondaryPage || detail.quote_b_master_id) && (
                          <CitationBadge
                            masterId={detail.quote_b_master_id}
                            masterPage={secondaryPage}
                            bookCode={detail.quote_b_book_code}
                            onOpenPage={onOpenPage}
                          />
                        )}
                      </div>
                      <pre className="verbatim-text">{reflowArchivalText(quoteB)}</pre>
                    </div>
                  )}
                </div>
              </div>
            )}

            {rulingText && (
              <div className="prose-section">
                <h3 className="prose-heading">Recommended Ruling &amp; Rectification Rationale</h3>
                <p className="prose-body">{reflowArchivalText(rulingText)}</p>
              </div>
            )}

            {detail.rectifications && detail.rectifications.length > 0 && (
              <div className="prose-section">
                <h3 className="prose-heading">Structured Rectification Patches</h3>
                <table className="diff-table">
                  <thead>
                    <tr>
                      <th>Target Entity</th>
                      <th>Patch Payload</th>
                      <th>Rationale</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.rectifications.map((r, idx) => {
                      const targetTable = (r as Record<string, unknown>).target_table as string | undefined ?? r.entity_type;
                      const targetSlug = (r as Record<string, unknown>).target_slug as string | undefined ?? r.entity_slug;
                      const patchVal = (r as Record<string, unknown>).rectified_patch_json ?? r.patch_json ?? r.rectified_value;
                      return (
                        <tr key={idx}>
                          <td className="mono">
                            {targetTable && targetSlug && targetTable !== 'book_pages' ? (
                              <button
                                type="button"
                                className="citation-chip"
                                onClick={() => onNavigateEntity(targetTable as EntityType, targetSlug)}
                              >
                                {targetTable}/{targetSlug}
                              </button>
                            ) : (
                              fmtVal(targetTable ?? r.field_name ?? 'Global Rule')
                            )}
                          </td>
                          <td className="mono diff-rectified">{fmtVal(patchVal)}</td>
                          <td>{fmtVal(r.rationale)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {parsedPatch && (
              <div className="prose-section">
                <h3 className="prose-heading">Structured Patch JSON</h3>
                <pre
                  className="verbatim-text"
                  style={{
                    marginTop: 6,
                    background: 'var(--bg-canvas)',
                    padding: 12,
                    border: '1px solid var(--border-hairline)',
                    borderRadius: 4,
                  }}
                >
                  {JSON.stringify(parsedPatch, null, 2)}
                </pre>
              </div>
            )}
          </article>
        )}
      </section>
    </div>
  );
}
