import { BookOpen } from 'lucide-react';

interface CitationBadgeProps {
  masterId?: string | null;
  masterPage?: number | null;
  bookCode?: string | null;
  printedPage?: number | null;
  onOpenPage: (masterRef: string | number) => void;
}

export function CitationBadge({
  masterId,
  masterPage,
  bookCode,
  printedPage,
  onOpenPage,
}: CitationBadgeProps) {
  const displayId =
    masterId && masterId.trim()
      ? masterId.trim()
      : typeof masterPage === 'number' && masterPage > 0
        ? `M-${String(masterPage).padStart(4, '0')}`
        : null;

  if (!displayId) {
    return <span className="badge mono">—</span>;
  }

  const refTarget = typeof masterPage === 'number' && masterPage > 0 ? masterPage : displayId;
  const parts = [bookCode, printedPage ? `p.${printedPage}` : null, displayId].filter(Boolean);
  const title = `Inspect verbatim source page (${parts.join(' · ')})`;

  return (
    <button
      type="button"
      className="citation-chip"
      title={title}
      onClick={(e) => {
        e.stopPropagation();
        onOpenPage(refTarget);
      }}
    >
      <BookOpen size={12} strokeWidth={1.75} aria-hidden="true" />
      <span>{displayId}</span>
    </button>
  );
}
