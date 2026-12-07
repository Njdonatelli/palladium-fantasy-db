import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Search,
  X,
} from 'lucide-react';
import { fetchPage } from '../api/client';
import type { BookPage, VisualPagesCatalog } from '../types/compendium';
import { humanizeCode } from '../config/views';
import { reflowArchivalText } from '../utils/textReflow';

interface PageDrawerProps {
  masterRef: string | number | null;
  visualPages?: VisualPagesCatalog | null;
  onClose: () => void;
  onNavigatePage: (masterPage: number) => void;
}

function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

export function PageDrawer({ masterRef, visualPages, onClose, onNavigatePage }: PageDrawerProps) {
  const [page, setPage] = useState<BookPage | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [findTerm, setFindTerm] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (masterRef === null) return;
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    fetchPage(masterRef, ctrl.signal)
      .then((data) => {
        setPage(data);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Unable to load verbatim page.');
        setLoading(false);
      });
    return () => ctrl.abort();
  }, [masterRef]);

  useEffect(() => {
    if (masterRef === null) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [masterRef, onClose]);

  const visualInfo = useMemo(() => {
    if (!page || !visualPages?.pages) return null;
    return visualPages.pages.find((vp) => vp.master_page === page.master_page) ?? null;
  }, [page, visualPages]);

  const highlightedNodes = useMemo(() => {
    const content = reflowArchivalText(page?.text_content ?? '');
    const q = findTerm.trim();
    if (!q) return content;
    const re = new RegExp(`(${escapeRegExp(q)})`, 'gi');
    const parts = content.split(re);
    return parts.map((part, idx) =>
      part.toLowerCase() === q.toLowerCase() ? <mark key={idx}>{part}</mark> : part,
    );
  }, [page?.text_content, findTerm]);

  if (masterRef === null) return null;

  const handleCopyCitation = async () => {
    if (!page) return;
    const cite = `${page.book_code}${page.printed_page ? ` p.${page.printed_page}` : ''} (${page.master_id})`;
    try {
      await navigator.clipboard.writeText(cite);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // clipboard unavailable
    }
  };

  return (
    <div
      className="drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Verbatim Compendium Page"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside className="page-drawer">
        <div className="drawer-header">
          <div style={{ minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span className="badge edition-2e mono">
                <BookOpen size={12} strokeWidth={1.75} aria-hidden="true" />
                {page?.master_id ?? String(masterRef)}
              </span>
              {page?.book_code && <span className="badge mono">{page.book_code}</span>}
              {page?.edition && <span className="badge">{page.edition}</span>}
              {visualInfo && (
                <span className="badge edition-2e">
                  {humanizeCode(visualInfo.visual_type)}
                </span>
              )}
              {Boolean(page?.megaverse_leak_flag) && (
                <span className="badge quarantine">
                  <AlertTriangle size={12} strokeWidth={1.75} aria-hidden="true" />
                  Megaverse Leak Flagged
                </span>
              )}
            </div>
            <h2
              className="folio-title"
              style={{ fontSize: '1.08rem', marginTop: 6 }}
            >
              {page?.book_title ?? page?.book_short_title ?? 'Master Compendium Verbatim Page'}
            </h2>
            {page && (
              <div style={{ fontSize: '0.78rem', color: 'var(--ink-secondary)', marginTop: 3 }}>
                <span className="mono">
                  Printed p.{page.printed_page ?? '—'} · Source PDF p.{page.src_pdf_page ?? '—'} · Master #{page.master_page}
                </span>
              </div>
            )}
          </div>
          <button
            type="button"
            className="btn btn-sm"
            onClick={onClose}
            aria-label="Close verbatim page drawer"
          >
            <X size={15} strokeWidth={1.75} />
          </button>
        </div>

        <div
          style={{
            padding: '8px 18px',
            borderBottom: '1px solid var(--border-hairline)',
            background: 'var(--bg-subtle)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 8,
            flexWrap: 'wrap',
          }}
        >
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!page?.prev_master_page || loading}
              onClick={() => page?.prev_master_page && onNavigatePage(page.prev_master_page)}
            >
              <ChevronLeft size={14} strokeWidth={1.75} />
              Prev
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!page?.next_master_page || loading}
              onClick={() => page?.next_master_page && onNavigatePage(page.next_master_page)}
            >
              Next
              <ChevronRight size={14} strokeWidth={1.75} />
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!page}
              onClick={handleCopyCitation}
            >
              {copied ? <Check size={13} strokeWidth={1.75} /> : <Copy size={13} strokeWidth={1.75} />}
              {copied ? 'Copied' : 'Copy Ref'}
            </button>
          </div>
          <div className="search-input-wrap" style={{ flex: '1 1 160px', maxWidth: 230 }}>
            <Search size={13} strokeWidth={1.75} className="search-input-icon" aria-hidden="true" />
            <input
              type="search"
              className="input-field"
              style={{ height: 28, fontSize: '0.8rem' }}
              placeholder="Highlight on page..."
              value={findTerm}
              onChange={(e) => setFindTerm(e.target.value)}
              aria-label="Highlight text on page"
            />
          </div>
        </div>

        <div className="drawer-body">
          {visualInfo && (
            <div className="callout" style={{ background: 'var(--accent-prussian-tint)', borderColor: 'var(--accent-prussian-border)' }}>
              <div>
                <strong>Visual Plate Detected: {humanizeCode(visualInfo.visual_type)}</strong>
                {visualInfo.is_color ? ' · Full Color' : ' · Monochrome'}
                {visualInfo.is_landscape ? ' · Landscape' : ''}
                {` · ${Math.round(visualInfo.ink_ratio * 100)}% ink · ${visualInfo.word_count} words`}
                {visualInfo.caption ? <div style={{ marginTop: 3, color: 'var(--ink-secondary)' }}>{visualInfo.caption}</div> : null}
              </div>
            </div>
          )}

          {Boolean(page?.megaverse_leak_flag) && (
            <div className="callout quarantine">
              <AlertTriangle size={16} strokeWidth={1.75} style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <strong>Megaverse Quarantine Warning:</strong> This page contains cross-system terminology
                {page?.megaverse_terms ? ` (${page.megaverse_terms})` : ' (Rifts / M.D.C. / Megaverse reference)'}.
                Verify S.D.C. conversion before tabletop use in Palladium Fantasy.
              </div>
            </div>
          )}

          {loading && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="skeleton-line" style={{ width: '80%' }} />
              <div className="skeleton-line" style={{ width: '96%' }} />
              <div className="skeleton-line" style={{ width: '92%' }} />
              <div className="skeleton-line" style={{ width: '88%' }} />
              <div className="skeleton-line" style={{ width: '74%' }} />
            </div>
          )}

          {error && !loading && (
            <div className="callout quarantine">
              <AlertTriangle size={16} strokeWidth={1.75} style={{ flexShrink: 0 }} />
              <div>
                <strong>Page unavailable:</strong> {error}
              </div>
            </div>
          )}

          {!loading && !error && page && (
            <div className="drawer-verbatim">
              {page.text_content.trim()
                ? highlightedNodes
                : '(No extracted text layer on this master page — likely a divider plate, map, or scanned illustration.)'}
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
