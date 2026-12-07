import { useMemo } from 'react';
import { parseStructuredBlocks } from '../utils/structuredText';

interface StructuredProseProps {
  text: string;
}

export function StructuredProse({ text }: StructuredProseProps) {
  const blocks = useMemo(() => parseStructuredBlocks(text), [text]);

  if (blocks.length === 0) return null;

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
              <span className="structured-field-value">{block.value}</span>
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
                      <strong className="structured-list-label">{item.label}:</strong> {item.text}
                    </>
                  ) : (
                    item.text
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
            {block.text}
          </p>
        );
      })}
    </div>
  );
}
