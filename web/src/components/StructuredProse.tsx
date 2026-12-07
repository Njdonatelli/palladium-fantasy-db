import { useMemo, type ReactNode } from 'react';
import type { EntityType } from '../types/compendium';
import { parseStructuredBlocks } from '../utils/structuredText';
import {
  annotateFirstMentions,
  type InlineLinkTarget,
} from '../utils/wikiGraph';

interface StructuredProseProps {
  text: string;
  wikiLinks?: InlineLinkTarget[];
  linkedTracker?: Set<string>;
  onNavigateEntity?: (type: EntityType, slug: string, label?: string) => void;
}

function renderLinkedText(
  text: string,
  wikiLinks: InlineLinkTarget[] | undefined,
  tracker: Set<string>,
  onNavigateEntity?: (type: EntityType, slug: string, label?: string) => void,
): ReactNode {
  if (!wikiLinks || wikiLinks.length === 0 || !onNavigateEntity) {
    return text;
  }
  const segs = annotateFirstMentions(text, wikiLinks, tracker);
  if (segs.length === 1 && segs[0].kind === 'text') {
    return text;
  }
  return segs.map((seg, i) => {
    if (seg.kind === 'text') return <span key={i}>{seg.text}</span>;
    return (
      <button
        key={i}
        type="button"
        className={`wiki-inline-link${seg.target.is_first_link ? ' is-first' : ''}`}
        title={`Wiki link (${seg.target.target_type}): ${seg.target.target_name}${seg.target.is_first_link ? ' · Canonical First-Link' : ''}`}
        onClick={() =>
          onNavigateEntity(
            seg.target.target_type,
            seg.target.target_slug,
            seg.target.target_name,
          )
        }
      >
        {seg.text}
      </button>
    );
  });
}

export function StructuredProse({
  text,
  wikiLinks,
  linkedTracker,
  onNavigateEntity,
}: StructuredProseProps) {
  const blocks = useMemo(() => parseStructuredBlocks(text), [text]);

  if (blocks.length === 0) return null;

  // Fresh per-render tracker (or shared across sections of one folio) so each target is linked only on its first mention
  const tracker = linkedTracker ?? new Set<string>();

  return (
    <div className="structured-prose">
      {blocks.map((block, idx) => {
        if (block.kind === 'subheading') {
          return (
            <h4 key={idx} className="structured-subheading">
              {block.text}
            </h4>
          );
        }

        if (block.kind === 'field') {
          return (
            <div key={idx} className="structured-field">
              <span className="structured-field-label">{block.label}:</span>{' '}
              <span className="structured-field-value">
                {renderLinkedText(block.value, wikiLinks, tracker, onNavigateEntity)}
              </span>
            </div>
          );
        }

        if (block.kind === 'list') {
          return (
            <ul key={idx} className="structured-list">
              {block.items.map((item, j) => (
                <li key={j}>
                  {item.label ? (
                    <>
                      <strong className="structured-list-label">{item.label}:</strong>{' '}
                      {renderLinkedText(item.text, wikiLinks, tracker, onNavigateEntity)}
                    </>
                  ) : (
                    renderLinkedText(item.text, wikiLinks, tracker, onNavigateEntity)
                  )}
                </li>
              ))}
            </ul>
          );
        }

        if (block.kind === 'table') {
          return (
            <div key={idx} className="inline-table-wrap">
              <table className="inline-data-table">
                <thead>
                  <tr>
                    {block.headers.map((h, hi) => (
                      <th key={hi}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, ri) => (
                    <tr key={ri}>
                      {row.map((cell, ci) => (
                        <td key={ci}>{cell}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }

        return (
          <p key={idx} className="structured-para">
            {renderLinkedText(block.text, wikiLinks, tracker, onNavigateEntity)}
          </p>
        );
      })}
    </div>
  );
}
