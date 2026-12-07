import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  Calculator,
  ChevronLeft,
  ChevronRight,
  Link2,
  RotateCcw,
  Scale,
  Search,
} from 'lucide-react';
import { fetchEntities, fetchEntityDetail } from '../api/client';
import { CODEX_VIEW_CONFIGS, editionLabel, fmtVal, formatMasterId, humanizeCode } from '../config/views';
import type {
  CompendiumEntity,
  EditionFilter,
  EngineMode,
  EntityType,
  SourceBook,
} from '../types/compendium';
import { CitationBadge } from './CitationBadge';
import { StructuredProse } from './StructuredProse';
import { parseAttributesStrip } from '../utils/structuredText';
import { reflowArchivalText } from '../utils/textReflow';

interface EntityCodexViewProps {
  entityType: EntityType;
  edition: EditionFilter;
  mode: EngineMode;
  hideLeaks: boolean;
  sources: SourceBook[];
  selectedSlug: string | null;
  onSelectSlug: (slug: string | null, opts?: { replace?: boolean; label?: string }) => void;
  onNavigateEntity: (type: EntityType, slug: string, label?: string) => void;
  onOpenPage: (masterRef: string | number) => void;
  onTestSkillInCalculator?: (skill: CompendiumEntity) => void;
  onJumpToIssue?: (issueCode: string) => void;
  onActiveLabelChange?: (label: string) => void;
}

const PAGE_SIZE = 50;

export function EntityCodexView({
  entityType,
  edition,
  mode,
  hideLeaks,
  sources,
  selectedSlug,
  onSelectSlug,
  onNavigateEntity,
  onOpenPage,
  onTestSkillInCalculator,
  onJumpToIssue,
  onActiveLabelChange,
}: EntityCodexViewProps) {
  const config = CODEX_VIEW_CONFIGS[entityType];
  const [searchText, setSearchText] = useState('');
  const [bookFilter, setBookFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [sort, setSort] = useState(config.defaultSort);
  const [offset, setOffset] = useState(0);

  const [items, setItems] = useState<CompendiumEntity[]>([]);
  const [total, setTotal] = useState(0);
  const [facets, setFacets] = useState<string[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [detail, setDetail] = useState<CompendiumEntity | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [showEmptyStats, setShowEmptyStats] = useState(false);
  const [showVerbatim, setShowVerbatim] = useState(false);

  // Reset local filters when switching entity type
  useEffect(() => {
    setSearchText('');
    setBookFilter('');
    setCategoryFilter('');
    setSort(CODEX_VIEW_CONFIGS[entityType].defaultSort);
    setOffset(0);
    setItems([]);
    setDetail(null);
    setDetailError(null);
  }, [entityType]);

  // Reset pagination when filters change
  useEffect(() => {
    setOffset(0);
  }, [searchText, bookFilter, categoryFilter, sort, edition, mode, hideLeaks]);

  // Fetch entity list
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      setListLoading(true);
      setListError(null);
      fetchEntities(
        {
          type: entityType,
          edition,
          mode,
          q: searchText,
          book: bookFilter,
          category: categoryFilter,
          hideLeaks,
          sort,
          limit: PAGE_SIZE,
          offset,
        },
        ctrl.signal,
      )
        .then((res) => {
          setItems(res.items);
          setTotal(res.total);
          const apiCategories = res.facets?.category ?? res.facets?.categories;
          if (apiCategories && apiCategories.length > 0) {
            setFacets(apiCategories);
          } else {
            const derived = Array.from(
              new Set(
                res.items
                  .map((it) =>
                    String(
                      it.category ??
                        it.race_type ??
                        it.creature_type ??
                        it.tradition ??
                        it.item_type ??
                        it.pantheon ??
                        it.location_type ??
                        it.rule_category ??
                        '',
                    ).trim(),
                  )
                  .filter(Boolean),
              ),
            ).sort((a, b) => a.localeCompare(b));
            if (derived.length > 0 && !categoryFilter) {
              setFacets(derived);
            }
          }
          setListLoading(false);
        })
        .catch((err: unknown) => {
          if ((err as { name?: string })?.name === 'AbortError') return;
          setListError(err instanceof Error ? err.message : 'Unable to load entries.');
          setListLoading(false);
        });
    }, searchText ? 140 : 0);

    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [entityType, edition, mode, hideLeaks, searchText, bookFilter, categoryFilter, sort, offset]);

  // Auto-select first item on desktop if nothing is selected and current list matches entityType
  useEffect(() => {
    if (
      !listLoading &&
      !selectedSlug &&
      items.length > 0 &&
      (!items[0].entity_type || items[0].entity_type === entityType) &&
      window.innerWidth > 1024
    ) {
      onSelectSlug(items[0].slug, { replace: true, label: items[0].name });
    }
  }, [listLoading, selectedSlug, items, entityType, onSelectSlug]);

  // Fetch selected entity detail
  useEffect(() => {
    setShowEmptyStats(false);
    setShowVerbatim(false);
    if (!selectedSlug) {
      setDetail(null);
      return;
    }
    const ctrl = new AbortController();
    setDetailLoading(true);
    setDetailError(null);
    fetchEntityDetail(entityType, selectedSlug, mode, ctrl.signal)
      .then((data) => {
        setDetail(data);
        setDetailLoading(false);
        if (data?.name) onActiveLabelChange?.(data.name);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        const fallback = items.find((i) => i.slug === selectedSlug) ?? null;
        if (fallback) {
          setDetail(fallback);
          setDetailLoading(false);
          if (fallback.name) onActiveLabelChange?.(fallback.name);
        } else {
          setDetailError(err instanceof Error ? err.message : 'Unable to load specimen details.');
          setDetailLoading(false);
        }
      });
    return () => ctrl.abort();
  }, [entityType, selectedSlug, mode, items, onActiveLabelChange]);

  const patchedFields = useMemo(() => {
    const map = new Map<string, { raw: unknown; rectified: unknown; issueCode: string }>();
    if (!detail?.rectifications) return map;
    for (const r of detail.rectifications) {
      if (r.patch && typeof r.patch === 'object') {
        for (const [k, v] of Object.entries(r.patch)) {
          map.set(k, {
            raw: r.raw_values?.[k] ?? detail.raw_snapshot?.[k],
            rectified: v,
            issueCode: r.issue_code,
          });
        }
      }
    }
    return map;
  }, [detail]);

  const populatedStats = useMemo(() => {
    if (!detail) return { populated: [] as typeof config.statFields, emptyCount: 0 };
    const populated: typeof config.statFields = [];
    let emptyCount = 0;
    for (const sf of config.statFields) {
      const val = sf.getValue(detail);
      const isEmpty =
        val === null ||
        val === undefined ||
        String(val).trim() === '' ||
        String(val).trim() === '—';
      if (isEmpty && !patchedFields.has(sf.key)) {
        emptyCount += 1;
      } else {
        populated.push(sf);
      }
    }
    return { populated, emptyCount };
  }, [detail, config.statFields, patchedFields]);

  const attrStrip = useMemo(() => {
    if (!detail) return [];
    return parseAttributesStrip(detail.attributes_json ?? detail.attributes);
  }, [detail]);

  const activeProseSections = useMemo(() => {
    if (!detail) return [];
    return config.proseFields
      .filter((pf) => !(pf.key === 'attributes_json' && attrStrip.length > 0))
      .map((pf) => ({ key: pf.key, label: pf.label, value: pf.getValue(detail) }))
      .filter((pf): pf is { key: string; label: string; value: string } => Boolean(pf.value && pf.value.trim()));
  }, [detail, config.proseFields, attrStrip.length]);

  const visibleStats = showEmptyStats ? config.statFields : populatedStats.populated;

  const scrollToFolioSection = (elementId: string) => {
    const el = document.getElementById(elementId);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  const hasActiveFilters = Boolean(searchText || bookFilter || categoryFilter);
  const startIdx = total === 0 ? 0 : offset + 1;
  const endIdx = Math.min(offset + items.length, total);

  return (
    <div className={`codex-split${selectedSlug ? ' has-selection' : ''}`}>
      <section className="codex-list-pane" aria-label={`${config.label} index`}>
        <div className="codex-toolbar">
          <div className="codex-toolbar-top">
            <h1 className="codex-heading">{config.label}</h1>
            <span className="badge mono">
              {listLoading ? '...' : `${total.toLocaleString()} entries`}
            </span>
          </div>

          <div className="codex-filter-row">
            <div className="search-input-wrap">
              <Search size={14} strokeWidth={1.75} className="search-input-icon" aria-hidden="true" />
              <input
                type="search"
                className="input-field"
                placeholder={`Filter ${config.label.toLowerCase()}...`}
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                aria-label={`Filter ${config.label}`}
              />
            </div>

            <select
              className="select-field"
              value={bookFilter}
              onChange={(e) => setBookFilter(e.target.value)}
              aria-label="Filter by source book"
            >
              <option value="">All Books</option>
              {sources.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.code} · {s.short_title ?? s.title}
                </option>
              ))}
            </select>

            {facets.length > 0 && (
              <select
                className="select-field"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label={config.categoryFilterLabel ?? 'Filter by category'}
              >
                <option value="">All {config.categoryFilterLabel ?? 'Categories'}</option>
                {facets.map((f) => (
                  <option key={f} value={f}>
                    {humanizeCode(f)}
                  </option>
                ))}
              </select>
            )}

            <select
              className="select-field"
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              aria-label="Sort entries"
            >
              {config.sortOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  Sort: {opt.label}
                </option>
              ))}
            </select>

            {hasActiveFilters && (
              <button
                type="button"
                className="btn btn-sm"
                style={{ height: 33 }}
                onClick={() => {
                  setSearchText('');
                  setBookFilter('');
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
          {listError ? (
            <div className="empty-state">
              <AlertTriangle size={20} strokeWidth={1.75} style={{ color: 'var(--status-quarantine)' }} />
              <p className="empty-state-title">Unable to reach compendium API</p>
              <p className="empty-state-text">{listError}</p>
            </div>
          ) : listLoading ? (
            <table className="data-table">
              <thead>
                <tr>
                  {config.columns.map((c) => (
                    <th key={c.key}>{c.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 10 }).map((_, idx) => (
                  <tr key={idx}>
                    {config.columns.map((c) => (
                      <td key={c.key}>
                        <div className="skeleton-line" style={{ width: c.key === 'name' ? '78%' : '52%' }} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : items.length === 0 ? (
            <div className="empty-state">
              <p className="empty-state-title">No {config.label.toLowerCase()} match these filters</p>
              <p className="empty-state-text">
                Active filters: Edition <strong>{edition.toUpperCase()}</strong>
                {bookFilter ? `, Book ${bookFilter}` : ''}
                {categoryFilter ? `, ${categoryFilter}` : ''}. Try resetting filters or switching Edition to All.
              </p>
              {hasActiveFilters && (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    setSearchText('');
                    setBookFilter('');
                    setCategoryFilter('');
                  }}
                >
                  Clear local filters
                </button>
              )}
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  {config.columns.map((col) => (
                    <th key={col.key} style={{ textAlign: col.align ?? 'left' }}>
                      {col.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {items.map((item) => {
                  const isSel = item.slug === selectedSlug;
                  return (
                    <tr
                      key={item.slug}
                      className={isSel ? 'selected' : undefined}
                      tabIndex={0}
                      onClick={() => onSelectSlug(item.slug, { label: item.name })}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          onSelectSlug(item.slug, { label: item.name });
                        }
                      }}
                    >
                      {config.columns.map((col, colIdx) => (
                        <td
                          key={col.key}
                          className={col.mono ? 'mono' : undefined}
                          style={{ textAlign: col.align ?? 'left' }}
                        >
                          {colIdx === 0 ? (
                            <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                              <span>{col.render(item)}</span>
                              {item.is_rectified && mode === 'rectified' && (
                                <span className="badge rectified" style={{ fontSize: '0.67rem', padding: '0 5px' }}>
                                  Patched
                                </span>
                              )}
                              {Boolean(item.megaverse_leak_flag) && (
                                <span className="badge quarantine" style={{ fontSize: '0.67rem', padding: '0 5px' }}>
                                  Leak
                                </span>
                              )}
                            </div>
                          ) : (
                            col.render(item)
                          )}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        <div className="codex-pagination">
          <span className="mono">
            {total > 0 ? `${startIdx}–${endIdx} of ${total.toLocaleString()}` : '0 results'}
          </span>
          <div style={{ display: 'inline-flex', gap: 6 }}>
            <button
              type="button"
              className="btn btn-sm"
              disabled={offset === 0 || listLoading}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            >
              <ChevronLeft size={14} strokeWidth={1.75} />
              Prev
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={offset + PAGE_SIZE >= total || listLoading}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              Next
              <ChevronRight size={14} strokeWidth={1.75} />
            </button>
          </div>
        </div>
      </section>

      <section className="codex-detail-pane" aria-label={`${config.singular} detail folio`}>
        <button
          type="button"
          className="btn btn-sm mobile-back-btn"
          onClick={() => onSelectSlug(null)}
        >
          <ArrowLeft size={14} strokeWidth={1.75} />
          Back to {config.label}
        </button>

        {detailLoading ? (
          <div className="folio-sheet">
            <div className="skeleton-line" style={{ width: '48%', height: 22, marginBottom: 14 }} />
            <div className="skeleton-line" style={{ width: '100%', marginBottom: 10 }} />
            <div className="skeleton-line" style={{ width: '88%', marginBottom: 10 }} />
            <div className="skeleton-line" style={{ width: '76%' }} />
          </div>
        ) : detailError ? (
          <div className="folio-sheet">
            <div className="callout quarantine">{detailError}</div>
          </div>
        ) : !detail ? (
          <div className="folio-sheet">
            <div className="empty-state">
              <p className="empty-state-title">Select a {config.singular.toLowerCase()}</p>
              <p className="empty-state-text">
                Choose any row from the index to inspect its full stat block, verbatim{' '}
                <span className="mono">M-XXXX</span> citation, and RAW vs. Rectified engine overlay.
              </p>
            </div>
          </div>
        ) : (
          <article className="folio-sheet">
            <div className="folio-title-row">
              <div style={{ minWidth: 0 }}>
                <h2 className="folio-title">{detail.name}</h2>
                <div className="meta-row">
                  <span className={`badge ${editionLabel(detail.edition) === '1e' ? 'edition-1e' : 'edition-2e'}`}>
                    {editionLabel(detail.edition)}
                  </span>
                  {detail.book_code && (
                    <span className="badge mono" title={detail.book_title ?? undefined}>
                      {detail.book_code}
                      {detail.printed_page ? ` · p.${detail.printed_page}` : ''}
                    </span>
                  )}
                  <CitationBadge
                    masterId={formatMasterId(detail)}
                    masterPage={detail.master_page}
                    bookCode={detail.book_code}
                    printedPage={detail.printed_page}
                    onOpenPage={onOpenPage}
                  />
                  {detail.is_rectified && (
                    <span className="badge rectified">
                      <Scale size={12} strokeWidth={1.75} aria-hidden="true" />
                      {mode === 'rectified' ? 'Rectified Overlay Active' : 'Rectification Available'}
                    </span>
                  )}
                </div>
              </div>

              {entityType === 'skills' && onTestSkillInCalculator && (
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => onTestSkillInCalculator(detail)}
                >
                  <Calculator size={14} strokeWidth={1.75} />
                  Open in Calculator
                </button>
              )}
            </div>

            {Boolean(detail.megaverse_leak_flag) && (
              <div className="callout quarantine">
                <AlertTriangle size={16} strokeWidth={1.75} style={{ flexShrink: 0, marginTop: 2 }} />
                <div>
                  <strong>Megaverse Leak Flagged:</strong> Source text references Rifts, M.D.C., or external
                  Megaverse rules. Review the verbatim page before applying directly in Palladium Fantasy S.D.C. play.
                </div>
              </div>
            )}

            {detail.rectifications && detail.rectifications.length > 0 && (
              <div className="callout rectified">
                <Scale size={16} strokeWidth={1.75} style={{ flexShrink: 0, marginTop: 2 }} />
                <div style={{ width: '100%' }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                    <strong>
                      {mode === 'rectified'
                        ? 'Rectified Rules Overlay Active'
                        : 'Viewing RAW Printed Values (Rectification Available)'}
                    </strong>
                    <div style={{ display: 'inline-flex', gap: 6, flexWrap: 'wrap' }}>
                      {detail.rectifications.map((r) => (
                        <button
                          key={r.issue_code}
                          type="button"
                          className="citation-chip"
                          onClick={() => onJumpToIssue?.(r.issue_code)}
                        >
                          {r.issue_code}
                        </button>
                      ))}
                    </div>
                  </div>
                  {patchedFields.size > 0 && (
                    <table className="diff-table">
                      <thead>
                        <tr>
                          <th>Field</th>
                          <th>RAW Printed</th>
                          <th>Rectified</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Array.from(patchedFields.entries()).map(([field, vals]) => (
                          <tr key={field}>
                            <td className="mono">{field}</td>
                            <td className="diff-raw">{fmtVal(vals.raw)}</td>
                            <td className="diff-rectified">{fmtVal(vals.rectified)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>
            )}

            {(activeProseSections.length >= 2 || attrStrip.length > 0) && (
              <nav className="section-jump-bar" aria-label="Quick-jump entry sections">
                <span className="section-jump-label">Jump:</span>
                {visibleStats.length > 0 && (
                  <button
                    type="button"
                    className="section-jump-chip"
                    onClick={() => scrollToFolioSection('folio-stats')}
                  >
                    Stats
                  </button>
                )}
                {attrStrip.length > 0 && (
                  <button
                    type="button"
                    className="section-jump-chip"
                    onClick={() => scrollToFolioSection('folio-attrs')}
                  >
                    Attributes
                  </button>
                )}
                {activeProseSections.map((sec) => (
                  <button
                    key={sec.key}
                    type="button"
                    className="section-jump-chip"
                    onClick={() => scrollToFolioSection(`folio-sec-${sec.key}`)}
                  >
                    {sec.label}
                  </button>
                ))}
                {detail.raw_excerpt && (
                  <button
                    type="button"
                    className="section-jump-chip"
                    onClick={() => {
                      setShowVerbatim(true);
                      window.requestAnimationFrame(() => scrollToFolioSection('folio-verbatim'));
                    }}
                  >
                    Verbatim
                  </button>
                )}
              </nav>
            )}

            {visibleStats.length > 0 && (
              <div id="folio-stats" className="stat-grid-wrap">
                <div className="stat-grid">
                  {visibleStats.map((sf) => {
                    const rawVal = sf.getValue(detail);
                    const isPatched = mode === 'rectified' && patchedFields.has(sf.key);
                    return (
                      <div key={sf.key} className={`stat-cell${isPatched ? ' patched' : ''}`}>
                        <div className="stat-cell-label">{sf.label}</div>
                        <div className={`stat-cell-value${sf.mono ? ' mono' : ''}`}>{fmtVal(rawVal)}</div>
                      </div>
                    );
                  })}
                </div>
                {populatedStats.emptyCount > 0 && (
                  <button
                    type="button"
                    className="stat-toggle-link"
                    onClick={() => setShowEmptyStats((prev) => !prev)}
                  >
                    {showEmptyStats
                      ? `Hide ${populatedStats.emptyCount} unspecified stat field${populatedStats.emptyCount === 1 ? '' : 's'}`
                      : `Show ${populatedStats.emptyCount} unspecified stat field${populatedStats.emptyCount === 1 ? '' : 's'}`}
                  </button>
                )}
              </div>
            )}

            {attrStrip.length > 0 && (
              <div id="folio-attrs" className="prose-section">
                <h3 className="prose-heading">Attributes</h3>
                <div className="attr-strip" role="list" aria-label="Character attributes">
                  {attrStrip.map((pill) => (
                    <div key={pill.key} className="attr-pill" role="listitem">
                      <span className="attr-pill-key">{pill.key}</span>
                      <span className="attr-pill-val mono">{pill.value}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {activeProseSections.map((sec) => (
              <div key={sec.key} id={`folio-sec-${sec.key}`} className="prose-section">
                <h3 className="prose-heading">{sec.label}</h3>
                <StructuredProse text={sec.value} />
              </div>
            ))}

            {detail.crossrefs && detail.crossrefs.length > 0 && (
              <div className="prose-section">
                <h3 className="prose-heading">Cross-References</h3>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {detail.crossrefs.map((cr, idx) => {
                    const rec = cr as unknown as Record<string, unknown>;
                    const targetType = String(rec.to_entity_type ?? cr.target_type ?? '');
                    const targetSlug = String(rec.to_entity_slug ?? cr.target_slug ?? '');
                    const targetName = String(rec.target_name ?? rec.to_name ?? targetSlug);
                    if (!targetType || !targetSlug) return null;
                    const isIssueRef = targetType === 'rules_issues';
                    const isKnownEntity = targetType in CODEX_VIEW_CONFIGS;
                    if (!isIssueRef && !isKnownEntity) return null;
                    return (
                      <button
                        key={`${targetType}-${targetSlug}-${idx}`}
                        type="button"
                        className="btn btn-sm"
                        onClick={() => {
                          if (isIssueRef) {
                            onJumpToIssue?.(targetSlug);
                          } else {
                            onNavigateEntity(targetType as EntityType, targetSlug);
                          }
                        }}
                      >
                        <Link2 size={12} strokeWidth={1.75} />
                        <span>{targetName}</span>
                        <span className="mono" style={{ fontSize: '0.7rem', color: 'var(--ink-muted)' }}>
                          {isIssueRef ? 'issue' : targetType}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {detail.raw_excerpt && (
              <div id="folio-verbatim" className="verbatim-box">
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="stat-toggle-link"
                    style={{ margin: 0, fontWeight: 700, color: 'var(--ink-secondary)' }}
                    onClick={() => setShowVerbatim((prev) => !prev)}
                    aria-expanded={showVerbatim}
                  >
                    {showVerbatim ? '▾ Hide Verbatim Source Excerpt' : '▸ Show Verbatim Source Excerpt'}
                  </button>
                  <CitationBadge
                    masterId={formatMasterId(detail)}
                    masterPage={detail.master_page}
                    bookCode={detail.book_code}
                    printedPage={detail.printed_page}
                    onOpenPage={onOpenPage}
                  />
                </div>
                {showVerbatim && (
                  <pre className="verbatim-text">{reflowArchivalText(detail.raw_excerpt)}</pre>
                )}
              </div>
            )}
          </article>
        )}
      </section>
    </div>
  );
}
