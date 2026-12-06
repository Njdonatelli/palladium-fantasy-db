import { useEffect, useRef, useState } from 'react';
import { BookOpen, CornerDownLeft, FileText, Search, X } from 'lucide-react';
import { fetchSearch } from '../api/client';
import type { EditionFilter, EngineMode, EntityType, SearchHit } from '../types/compendium';
import { CODEX_VIEW_CONFIGS } from '../config/views';

interface OmnibarModalProps {
  open: boolean;
  edition: EditionFilter;
  mode: EngineMode;
  hideLeaks: boolean;
  onClose: () => void;
  onSelectEntity: (type: EntityType, slug: string) => void;
  onOpenPage: (masterRef: string | number) => void;
}

export function OmnibarModal({
  open,
  edition,
  mode,
  hideLeaks,
  onClose,
  onSelectEntity,
  onOpenPage,
}: OmnibarModalProps) {
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setActiveIndex(0);
    window.setTimeout(() => inputRef.current?.focus(), 20);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (!trimmed) {
      setHits([]);
      setError(null);
      setLoading(false);
      return;
    }

    // Direct jump support for M-XXXX typed into the omnibar
    const masterMatch = trimmed.match(/^M-?(\d{1,4})$/i);
    if (masterMatch) {
      const num = Number(masterMatch[1]);
      setHits([
        {
          kind: 'page',
          name: `Open Master Compendium Page M-${String(num).padStart(4, '0')}`,
          master_id: `M-${String(num).padStart(4, '0')}`,
          master_page: num,
          snippet: 'Jump directly to the verbatim source page in the Master Compendium.',
        },
      ]);
      setActiveIndex(0);
      setLoading(false);
      return;
    }

    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      setError(null);
      fetchSearch({ q: trimmed, edition, mode, hideLeaks, limit: 24 }, ctrl.signal)
        .then((res) => {
          setHits(res);
          setActiveIndex(0);
          setLoading(false);
        })
        .catch((err: unknown) => {
          if ((err as { name?: string })?.name === 'AbortError') return;
          setError(err instanceof Error ? err.message : 'Search request failed.');
          setLoading(false);
        });
    }, 140);

    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [open, query, edition, mode, hideLeaks]);

  if (!open) return null;

  const activateHit = (hit: SearchHit) => {
    if (hit.kind === 'page') {
      onOpenPage(hit.master_page ?? hit.master_id ?? 1);
      onClose();
      return;
    }
    if (hit.entity_type && hit.slug) {
      onSelectEntity(hit.entity_type, hit.slug);
      onClose();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((prev) => (hits.length ? (prev + 1) % hits.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((prev) => (hits.length ? (prev - 1 + hits.length) % hits.length : 0));
    } else if (e.key === 'Enter' && hits[activeIndex]) {
      e.preventDefault();
      activateHit(hits[activeIndex]);
    }
  };

  return (
    <div
      className="overlay-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Global Compendium Search"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      onKeyDown={handleKeyDown}
    >
      <div className="omnibar-dialog">
        <div className="omnibar-input-row">
          <Search size={17} strokeWidth={1.75} style={{ color: 'var(--ink-muted)', flexShrink: 0 }} />
          <input
            ref={inputRef}
            type="text"
            className="omnibar-input"
            placeholder="Search O.C.C.s, spells, monsters, skills, full-text pages, or type M-0047..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search compendium"
          />
          <button
            type="button"
            className="btn btn-sm"
            onClick={onClose}
            aria-label="Close search"
          >
            <X size={14} strokeWidth={1.75} />
          </button>
        </div>

        <div className="omnibar-results">
          {!query.trim() && (
            <div className="empty-state" style={{ padding: '22px 16px' }}>
              <p className="empty-state-text">
                Type any Palladium Fantasy term (for example <span className="mono">Palladin</span>,{' '}
                <span className="mono">Fireball</span>, <span className="mono">Wolfen</span>,{' '}
                <span className="mono">Armor Rating</span>) or enter a master page citation like{' '}
                <span className="mono">M-0047</span>.
              </p>
            </div>
          )}

          {loading && (
            <div style={{ padding: '12px 10px', display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="skeleton-line" style={{ width: '64%' }} />
              <div className="skeleton-line" style={{ width: '82%' }} />
              <div className="skeleton-line" style={{ width: '58%' }} />
            </div>
          )}

          {error && !loading && (
            <div className="callout quarantine" style={{ margin: 6 }}>
              {error}
            </div>
          )}

          {!loading && !error && query.trim() && hits.length === 0 && (
            <div className="empty-state" style={{ padding: '20px 14px' }}>
              <p className="empty-state-title">No matching compendium entries</p>
              <p className="empty-state-text">
                Try switching Edition to <strong>All</strong> or broadening your search term.
              </p>
            </div>
          )}

          {!loading &&
            hits.map((hit, idx) => {
              const typeLabel =
                hit.kind === 'page'
                  ? 'Book Page'
                  : hit.entity_type
                    ? CODEX_VIEW_CONFIGS[hit.entity_type]?.singular ?? hit.entity_type
                    : 'Entry';
              return (
                <button
                  key={`${hit.kind}-${hit.entity_type ?? ''}-${hit.slug ?? hit.master_id ?? idx}`}
                  type="button"
                  className={`omnibar-row${idx === activeIndex ? ' active' : ''}`}
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={() => activateHit(hit)}
                >
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
                      {hit.kind === 'page' ? (
                        <BookOpen size={14} strokeWidth={1.75} style={{ color: 'var(--accent-prussian)' }} />
                      ) : (
                        <FileText size={14} strokeWidth={1.75} style={{ color: 'var(--accent-prussian)' }} />
                      )}
                      <span style={{ fontWeight: 600, color: 'var(--ink-primary)' }}>{hit.name}</span>
                      <span className="badge">{typeLabel}</span>
                      {hit.book_code && <span className="badge mono">{hit.book_code}</span>}
                      {hit.master_id && <span className="badge edition-2e mono">{hit.master_id}</span>}
                    </div>
                    {hit.snippet && (
                      <div
                        style={{
                          fontSize: '0.8rem',
                          color: 'var(--ink-secondary)',
                          marginTop: 3,
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          display: '-webkit-box',
                          WebkitLineClamp: 2,
                          WebkitBoxOrient: 'vertical',
                        }}
                      >
                        {hit.snippet.replace(/<\/?mark>/g, '')}
                      </div>
                    )}
                  </div>
                  <CornerDownLeft size={14} strokeWidth={1.75} style={{ color: 'var(--ink-muted)', flexShrink: 0, marginTop: 3 }} />
                </button>
              );
            })}
        </div>

        <div
          style={{
            padding: '8px 14px',
            borderTop: '1px solid var(--border-hairline)',
            background: 'var(--bg-subtle)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            fontSize: '0.75rem',
            color: 'var(--ink-muted)',
          }}
        >
          <span>
            Filter: <strong>{edition === 'all' ? 'All Editions' : edition.toUpperCase()}</strong> ·{' '}
            <strong>{mode === 'rectified' ? 'Rectified' : 'RAW'}</strong>
          </span>
          <span className="mono">↑↓ Navigate · Enter Open · Esc Close</span>
        </div>
      </div>
    </div>
  );
}
