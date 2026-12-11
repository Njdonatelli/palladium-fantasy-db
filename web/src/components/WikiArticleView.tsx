import { useEffect, useMemo, useState } from 'react';
import { Map as MapIcon, Maximize2 } from 'lucide-react';
import { fetchWorldAtlas, getMapImageUrl } from '../api/client';
import type { EntityType, WikiArticle, WorldMapRecord } from '../types/compendium';
import type { InlineLinkTarget } from '../utils/wikiGraph';
import { MapPlateLightbox } from './MapPlateLightbox';
import { StructuredProse } from './StructuredProse';

interface WikiArticleViewProps {
  article: WikiArticle;
  title: string;
  bookLabel: string | null;
  wikiLinks: InlineLinkTarget[];
  onNavigateEntity: (type: EntityType, slug: string, label?: string) => void;
  onOpenPage: (masterRef: string | number) => void;
  onOpenAtlasMap?: (mapSlug: string, label: string) => void;
}

const ROLE_LABEL: Record<string, string> = {
  primary_subject: 'Map',
  depicted: 'Also shown on',
  labelled: 'Marked on',
  in_section: 'Printed with this entry',
};

function slugifyHeading(text: string, idx: number): string {
  return `wiki-h-${idx}-${text.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 40)}`;
}

function masterRef(page: number): string {
  return `M-${String(page).padStart(4, '0')}`;
}

export function WikiArticleView({
  article,
  title,
  bookLabel,
  wikiLinks,
  onNavigateEntity,
  onOpenPage,
  onOpenAtlasMap,
}: WikiArticleViewProps) {
  const [maps, setMaps] = useState<WorldMapRecord[]>([]);
  const [lightboxIdx, setLightboxIdx] = useState<number | null>(null);

  useEffect(() => {
    setLightboxIdx(null);
    if (article.maps.length === 0) {
      setMaps([]);
      return;
    }
    const ctrl = new AbortController();
    fetchWorldAtlas(ctrl.signal)
      .then((atlas) => {
        const bySlug = new Map(atlas.maps.map((m) => [m.slug, m]));
        setMaps(article.maps.map((m) => bySlug.get(m.slug)).filter((m): m is WorldMapRecord => Boolean(m)));
      })
      .catch(() => setMaps([]));
    return () => ctrl.abort();
  }, [article]);

  const roleBySlug = useMemo(() => new Map(article.maps.map((m) => [m.slug, m.role])), [article.maps]);
  const headings = article.blocks
    .map((b, idx) => (b.t === 'h' ? { idx, text: b.text } : null))
    .filter((h): h is { idx: number; text: string } => h !== null);
  // One tracker per article so each linked name is linked once, at its first mention.
  const tracker = useMemo(() => new Set<string>(), [article]);
  const heroMap = maps[0] ?? null;

  return (
    <div className="wiki-article">
      {(article.facts.length > 0 || heroMap) && (
        <aside className="wiki-infobox" aria-label={`${title} at a glance`}>
          <div className="wiki-infobox-title">{title}</div>
          {heroMap && (
            <button type="button" className="wiki-infobox-figure" onClick={() => setLightboxIdx(0)}>
              <img src={getMapImageUrl(heroMap.slug, 'mid')} alt={`${heroMap.title} map`} loading="lazy" />
              <span className="wiki-figure-caption">{heroMap.title}</span>
            </button>
          )}
          {article.facts.length > 0 && (
            <table className="wiki-infobox-table">
              <tbody>
                {article.facts.map(([k, v]) => (
                  <tr key={k}>
                    <th scope="row">{k}</th>
                    <td>{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </aside>
      )}

      {headings.length >= 3 && (
        <nav className="wiki-toc" aria-label="Contents">
          <div className="wiki-toc-title">Contents</div>
          <ol>
            {headings.map((h) => (
              <li key={h.idx}>
                <a
                  href={`#${slugifyHeading(h.text, h.idx)}`}
                  onClick={(ev) => {
                    ev.preventDefault();
                    document.getElementById(slugifyHeading(h.text, h.idx))?.scrollIntoView({ behavior: 'smooth' });
                  }}
                >
                  {h.text}
                </a>
              </li>
            ))}
          </ol>
        </nav>
      )}

      <div className="wiki-body">
        {article.blocks.map((b, idx) => {
          switch (b.t) {
            case 'h':
              return (
                <h3 key={idx} id={slugifyHeading(b.text, idx)} className="wiki-h">
                  {b.text}
                </h3>
              );
            case 'p':
              return (
                <StructuredProse
                  key={idx}
                  text={b.text}
                  wikiLinks={wikiLinks}
                  linkedTracker={tracker}
                  onNavigateEntity={onNavigateEntity}
                />
              );
            case 'kv':
              return (
                <p key={idx} className="wiki-kv">
                  <strong>{b.k}:</strong> {b.v}
                </p>
              );
            case 'ol':
              return (
                <ol key={idx} className="wiki-key-list" start={b.items[0]?.n ?? 1}>
                  {b.items.map((it, j) => (
                    <li key={`${it.n}-${j}`} value={it.n}>
                      {it.text}
                    </li>
                  ))}
                </ol>
              );
            default:
              return null;
          }
        })}
      </div>

      {maps.length > 0 && (
        <section className="wiki-maps" aria-label="Maps">
          <h3 className="wiki-h">Maps</h3>
          <div className="wiki-map-grid">
            {maps.map((m, i) => (
              <figure key={m.slug} className="wiki-figure">
                <button type="button" className="wiki-figure-img" onClick={() => setLightboxIdx(i)} title="View full plate">
                  <img src={getMapImageUrl(m.slug, 'mid')} alt={`${m.title} map`} loading="lazy" />
                </button>
                <figcaption>
                  <span className="wiki-figure-role">{ROLE_LABEL[roleBySlug.get(m.slug) ?? ''] ?? 'Map'}</span>{' '}
                  {m.title} <span className="mono">({m.book_code} {m.master_ref})</span>
                  <span className="wiki-figure-actions">
                    <button type="button" className="btn btn-sm" onClick={() => setLightboxIdx(i)}>
                      <Maximize2 size={12} /> Plate
                    </button>
                    {onOpenAtlasMap && m.scale_tier !== 'extradimensional' && (
                      <button type="button" className="btn btn-sm" onClick={() => onOpenAtlasMap(m.slug, m.title)}>
                        <MapIcon size={12} /> In Atlas
                      </button>
                    )}
                  </span>
                </figcaption>
              </figure>
            ))}
          </div>
        </section>
      )}

      <footer className="wiki-sources">
        Source: {bookLabel ?? 'Sourcebook'},{' '}
        <button type="button" className="wiki-source-link mono" onClick={() => onOpenPage(article.start_page)}>
          {masterRef(article.start_page)}
        </button>
        {article.end_page > article.start_page && (
          <>
            {' '}
            to{' '}
            <button type="button" className="wiki-source-link mono" onClick={() => onOpenPage(article.end_page)}>
              {masterRef(article.end_page)}
            </button>
          </>
        )}
        . Text is the book's own wording; map-plate pages and page numbers are omitted.
        {article.confidence === 'mention' && ' This entry has no heading of its own, so the excerpt starts where it is first named.'}
      </footer>

      {lightboxIdx !== null && maps[lightboxIdx] && (
        <MapPlateLightbox
          map={maps[lightboxIdx]}
          index={lightboxIdx}
          total={maps.length}
          onClose={() => setLightboxIdx(null)}
          onPrev={lightboxIdx > 0 ? () => setLightboxIdx(lightboxIdx - 1) : undefined}
          onNext={lightboxIdx < maps.length - 1 ? () => setLightboxIdx(lightboxIdx + 1) : undefined}
          onOpenPage={onOpenPage}
        />
      )}
    </div>
  );
}
