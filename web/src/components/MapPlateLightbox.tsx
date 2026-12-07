import { useCallback, useEffect, useRef, useState } from 'react';
import {
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Maximize2,
  RotateCw,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { getMapImageUrl } from '../api/client';
import type { WorldMapRecord } from '../types/compendium';
import { formatCoords } from '../utils/palladiumCoords';

interface MapPlateLightboxProps {
  map: WorldMapRecord;
  index: number;
  total: number;
  onClose: () => void;
  onPrev?: () => void;
  onNext?: () => void;
  onOpenPage: (masterRef: string | number) => void;
}

export function MapPlateLightbox({
  map,
  index,
  total,
  onClose,
  onPrev,
  onNext,
  onOpenPage,
}: MapPlateLightboxProps) {
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [imgError, setImgError] = useState(false);
  const dragRef = useRef<{ startX: number; startY: number; origX: number; origY: number } | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);

  // Reset transform when stepping to another map
  useEffect(() => {
    setZoom(1);
    setRotation(0);
    setPan({ x: 0, y: 0 });
    setImgError(false);
  }, [map.slug]);

  // Keyboard shortcuts: Esc, Left/Right arrows, +/-, R to rotate
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      } else if (e.key === 'ArrowLeft' && onPrev) {
        e.preventDefault();
        onPrev();
      } else if (e.key === 'ArrowRight' && onNext) {
        e.preventDefault();
        onNext();
      } else if (e.key === '+' || e.key === '=') {
        e.preventDefault();
        setZoom((z) => Math.min(5, Number((z * 1.25).toFixed(2))));
      } else if (e.key === '-' || e.key === '_') {
        e.preventDefault();
        setZoom((z) => Math.max(0.5, Number((z * 0.8).toFixed(2))));
      } else if (e.key === '0') {
        e.preventDefault();
        setZoom(1);
        setPan({ x: 0, y: 0 });
      } else if (e.key.toLowerCase() === 'r') {
        e.preventDefault();
        setRotation((r) => (r + 90) % 360);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, onPrev, onNext]);

  // Native non-passive wheel zoom on the lightbox stage
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.18 : 0.85;
      setZoom((z) => Math.max(0.5, Math.min(5, Number((z * factor).toFixed(3)))));
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  const handlePointerDown = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (e.button !== 0) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      dragRef.current = {
        startX: e.clientX,
        startY: e.clientY,
        origX: pan.x,
        origY: pan.y,
      };
    },
    [pan.x, pan.y],
  );

  const handlePointerMove = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragRef.current) return;
    const dx = e.clientX - dragRef.current.startX;
    const dy = e.clientY - dragRef.current.startY;
    setPan({ x: dragRef.current.origX + dx, y: dragRef.current.origY + dy });
  }, []);

  const handlePointerEnd = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    if (dragRef.current) {
      try {
        e.currentTarget.releasePointerCapture(e.pointerId);
      } catch {
        // ignore if not captured
      }
      dragRef.current = null;
    }
  }, []);

  const coords = formatCoords(map.center_x_mi, map.center_y_mi);

  return (
    <div
      className="map-lightbox-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={`Map plate viewer: ${map.title}`}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="map-lightbox-shell">
        <header className="map-lightbox-header">
          <div className="map-lightbox-title-wrap">
            <h2 className="map-lightbox-title">{map.title}</h2>
            <div className="map-lightbox-meta mono">
              <span>{map.book_code} · {map.book_short_title}</span>
              <span>PDF p.{map.src_pdf_page}{map.printed_page ? ` (Pr. p.${map.printed_page})` : ''}</span>
              <span>{map.master_ref}</span>
              <span>{map.quad_code} · {coords.dms}</span>
              {map.printed_scale_text && <span>Scale: {map.printed_scale_text}</span>}
            </div>
          </div>

          <div className="map-lightbox-actions">
            {total > 1 && (
              <div className="map-lightbox-nav">
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={onPrev}
                  disabled={!onPrev}
                  title="Previous matching map (Left Arrow)"
                >
                  <ChevronLeft size={14} /> Prev
                </button>
                <span className="mono" style={{ fontSize: '0.76rem', color: 'var(--ink-secondary)' }}>
                  {index + 1} / {total}
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={onNext}
                  disabled={!onNext}
                  title="Next matching map (Right Arrow)"
                >
                  Next <ChevronRight size={14} />
                </button>
              </div>
            )}

            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z * 0.8).toFixed(2))))}
              aria-label="Zoom out map plate"
              title="Zoom Out (-)"
            >
              <ZoomOut size={14} />
            </button>
            <span className="mono" style={{ fontSize: '0.76rem', minWidth: 42, textAlign: 'center' }}>
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setZoom((z) => Math.min(5, Number((z * 1.25).toFixed(2))))}
              aria-label="Zoom in map plate"
              title="Zoom In (+)"
            >
              <ZoomIn size={14} />
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                setZoom(1);
                setPan({ x: 0, y: 0 });
              }}
              title="Reset Zoom & Pan (0)"
            >
              <Maximize2 size={13} /> Fit
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setRotation((r) => (r + 90) % 360)}
              title="Rotate 90° clockwise (R)"
            >
              <RotateCw size={13} /> Rotate
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                onClose();
                onOpenPage(map.master_ref);
              }}
              title="Open verbatim book text drawer"
            >
              <BookOpen size={13} /> Text {map.master_ref}
            </button>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={onClose}
              aria-label="Close map plate viewer"
            >
              <X size={14} /> Close
            </button>
          </div>
        </header>

        <div
          ref={stageRef}
          className="map-lightbox-stage"
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerEnd}
          onPointerCancel={handlePointerEnd}
        >
          {imgError ? (
            <div className="empty-state" style={{ color: '#e2e8f0' }}>
              <p>Scanned map plate could not be loaded from the local server.</p>
            </div>
          ) : (
            <img
              src={getMapImageUrl(map.slug, 'full')}
              alt={`${map.title} (${map.book_code} PDF p.${map.src_pdf_page})`}
              className="map-lightbox-img"
              draggable={false}
              onError={() => setImgError(true)}
              style={{
                transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom}) rotate(${rotation}deg)`,
              }}
            />
          )}
        </div>

        <footer className="map-lightbox-footer">
          <span>Scroll to zoom · Drag to pan · Press R to rotate · ← / → to step through query matches</span>
          <span className="mono">{map.region_name} · {map.scale_tier.replace(/_/g, ' ')}</span>
        </footer>
      </div>
    </div>
  );
}
