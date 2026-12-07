import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, ChevronRight, Clock, X } from 'lucide-react';
import {
  VIEW_LABELS,
  canGoBack,
  canGoForward,
  type NavHistoryState,
} from '../utils/navigationHistory';

interface PathHistoryBarProps {
  history: NavHistoryState;
  onBack: () => void;
  onForward: () => void;
  onJump: (index: number) => void;
}

const MAX_VISIBLE_TRAIL = 5;

export function PathHistoryBar({
  history,
  onBack,
  onForward,
  onJump,
}: PathHistoryBarProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  const hasBack = canGoBack(history);
  const hasForward = canGoForward(history);
  const prevEntry = hasBack ? history.entries[history.index - 1] : null;
  const nextEntry = hasForward ? history.entries[history.index + 1] : null;

  // Close history popover on outside click or Escape
  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [menuOpen]);

  // Visible breadcrumb slice up to the current index
  const activeSliceEnd = history.index + 1;
  const sliceStart = Math.max(0, activeSliceEnd - MAX_VISIBLE_TRAIL);
  const hiddenCount = sliceStart;
  const trailItems = history.entries
    .slice(sliceStart, activeSliceEnd)
    .map((entry, offset) => ({ entry, realIndex: sliceStart + offset }));

  return (
    <nav className="history-bar" aria-label="Navigation path history">
      <div className="history-nav-btns">
        <button
          type="button"
          className="history-icon-btn"
          disabled={!hasBack}
          onClick={onBack}
          title={prevEntry ? `Back to ${prevEntry.label} (Alt+←)` : 'No previous page'}
          aria-label={prevEntry ? `Back to ${prevEntry.label}` : 'Back'}
        >
          <ArrowLeft size={14} strokeWidth={1.85} aria-hidden="true" />
        </button>
        <button
          type="button"
          className="history-icon-btn"
          disabled={!hasForward}
          onClick={onForward}
          title={nextEntry ? `Forward to ${nextEntry.label} (Alt+→)` : 'No next page'}
          aria-label={nextEntry ? `Forward to ${nextEntry.label}` : 'Forward'}
        >
          <ArrowRight size={14} strokeWidth={1.85} aria-hidden="true" />
        </button>
      </div>

      <ol className="history-trail">
        {hiddenCount > 0 && (
          <li className="history-trail-item">
            <button
              type="button"
              className="history-crumb history-crumb-ellipsis"
              onClick={() => setMenuOpen((prev) => !prev)}
              title={`Show ${hiddenCount} earlier ${hiddenCount === 1 ? 'page' : 'pages'}`}
              aria-label={`Show ${hiddenCount} earlier pages in history`}
            >
              … +{hiddenCount}
            </button>
            <ChevronRight size={12} strokeWidth={1.75} className="history-sep" aria-hidden="true" />
          </li>
        )}

        {trailItems.map(({ entry, realIndex }, idx) => {
          const isCurrent = realIndex === history.index;
          const viewPrefix = entry.slug ? `${VIEW_LABELS[entry.view]}: ` : '';
          return (
            <li key={`${entry.view}-${entry.slug ?? entry.rulesTab}-${realIndex}`} className="history-trail-item">
              {isCurrent ? (
                <span className="history-crumb current" aria-current="page" title={`${viewPrefix}${entry.label}`}>
                  {entry.slug && (
                    <span className="history-crumb-view">{VIEW_LABELS[entry.view]}</span>
                  )}
                  <span className="history-crumb-label">{entry.label}</span>
                </span>
              ) : (
                <button
                  type="button"
                  className="history-crumb"
                  onClick={() => onJump(realIndex)}
                  title={`Return to ${viewPrefix}${entry.label}`}
                >
                  {entry.slug && (
                    <span className="history-crumb-view">{VIEW_LABELS[entry.view]}</span>
                  )}
                  <span className="history-crumb-label">{entry.label}</span>
                </button>
              )}
              {idx < trailItems.length - 1 && (
                <ChevronRight size={12} strokeWidth={1.75} className="history-sep" aria-hidden="true" />
              )}
            </li>
          );
        })}
      </ol>

      <div className="history-menu-wrap" ref={menuRef}>
        <button
          type="button"
          className={`history-menu-trigger${menuOpen ? ' open' : ''}`}
          onClick={() => setMenuOpen((prev) => !prev)}
          aria-expanded={menuOpen}
          aria-haspopup="menu"
          title="View session navigation history"
        >
          <Clock size={13} strokeWidth={1.75} aria-hidden="true" />
          <span className="history-menu-label">History</span>
          <span className="history-menu-count mono">{history.entries.length}</span>
        </button>

        {menuOpen && (
          <div className="history-popover" role="menu" aria-label="Session path history">
            <div className="history-popover-header">
              <span>Session Path ({history.entries.length})</span>
              <button
                type="button"
                className="history-icon-btn"
                style={{ width: 22, height: 22 }}
                onClick={() => setMenuOpen(false)}
                aria-label="Close history menu"
              >
                <X size={12} strokeWidth={1.85} />
              </button>
            </div>
            <div className="history-popover-list">
              {[...history.entries]
                .map((entry, realIndex) => ({ entry, realIndex }))
                .reverse()
                .map(({ entry, realIndex }) => {
                  const isCurrent = realIndex === history.index;
                  const isForward = realIndex > history.index;
                  return (
                    <button
                      key={`hist-${realIndex}`}
                      type="button"
                      role="menuitem"
                      className={`history-popover-item${isCurrent ? ' current' : ''}${isForward ? ' forward' : ''}`}
                      onClick={() => {
                        onJump(realIndex);
                        setMenuOpen(false);
                      }}
                    >
                      <span className="history-popover-step mono">{realIndex + 1}</span>
                      <span className="history-popover-main">
                        <span className="history-popover-name">{entry.label}</span>
                        <span className="history-popover-meta">
                          {VIEW_LABELS[entry.view]}
                          {isCurrent ? ' · Current' : isForward ? ' · Forward' : ''}
                        </span>
                      </span>
                    </button>
                  );
                })}
            </div>
          </div>
        )}
      </div>
    </nav>
  );
}
