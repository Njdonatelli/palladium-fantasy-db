import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BookOpen,
  Compass,
  Crop,
  Crosshair,
  Eye,
  Globe,
  Grid3X3,
  Hand,
  Image as ImageIcon,
  Layers,
  MapPin,
  Maximize2,
  RotateCcw,
  Ruler,
  Search,
  Sparkles,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { fetchWorldAtlas, getBasemapImageUrl, getBasemapTileUrl, getMapImageUrl } from '../api/client';
import type {
  EditionFilter,
  EntityType,
  MapImageSize,
  WorldAtlasPayload,
  WorldBasemapMeta,
  WorldMapRecord,
  WorldRegionRecord,
} from '../types/compendium';
import {
  CORE_CONTINENT_BOUNDS,
  KM_PER_MILE,
  MILES_PER_DEGREE,
  QUAD_SIZE_MI,
  WORLD_BOUNDS,
  bboxAreaSqMi,
  computeQuadCode,
  computeRepresentativeScale,
  distanceBetweenMiles,
  formatCoords,
  formatDMS,
  normalizeBBox,
  queryMapsByArea,
  queryMapsByPoint,
  type BBox,
  type RankedMapMatch,
} from '../utils/palladiumCoords';
import { CitationBadge } from './CitationBadge';
import { MapPlateLightbox } from './MapPlateLightbox';

interface WorldAtlasViewProps {
  edition: EditionFilter;
  initialFocusSlug: string | null;
  onSelectSlug: (slug: string | null, opts?: { replace?: boolean; label?: string }) => void;
  onNavigateEntity: (type: EntityType, slug: string, label?: string) => void;
  onOpenPage: (masterRef: string | number) => void;
  onActiveLabelChange: (label: string) => void;
}

type SurveyTool = 'point' | 'area' | 'pan' | 'measure';
type InspectorTab = 'spatial' | 'planar' | 'datum';

interface ViewBoxState {
  x: number;
  y: number;
  w: number;
  h: number;
}

const DEFAULT_VIEWBOX: ViewBoxState = {
  x: CORE_CONTINENT_BOUNDS.min_x_mi - 140,
  y: -(CORE_CONTINENT_BOUNDS.max_y_mi + 140),
  w: CORE_CONTINENT_BOUNDS.max_x_mi - CORE_CONTINENT_BOUNDS.min_x_mi + 280,
  h: CORE_CONTINENT_BOUNDS.max_y_mi - CORE_CONTINENT_BOUNDS.min_y_mi + 280,
};

const FULL_WORLD_VIEWBOX: ViewBoxState = {
  x: WORLD_BOUNDS.min_x_mi - 120,
  y: -(WORLD_BOUNDS.max_y_mi + 120),
  w: WORLD_BOUNDS.max_x_mi - WORLD_BOUNDS.min_x_mi + 240,
  h: WORLD_BOUNDS.max_y_mi - WORLD_BOUNDS.min_y_mi + 240,
};

const TIER_META: Record<string, { label: string; short: string; color: string }> = {
  dungeon_interior: { label: 'Dungeon / Floor Plan', short: 'Dungeon', color: '#7D3B68' },
  city_town: { label: 'City / Town Map', short: 'City/Town', color: '#B4432C' },
  local_area: { label: 'Local Area / Island', short: 'Local Area', color: '#8C4F0E' },
  regional: { label: 'Regional / Kingdom', short: 'Regional', color: '#1D6644' },
  world: { label: 'Known World', short: 'World', color: '#155E63' },
  extradimensional: { label: 'Extra-Dimensional', short: 'Planar', color: '#6E4A8C' },
};

const RELATION_LABELS: Record<RankedMapMatch['relation'], string> = {
  contains_point: 'Covers Point',
  near_point: 'Near Pin',
  inside_aoi: 'Inside Area',
  overlaps_aoi: 'Overlaps Area',
  encloses_aoi: 'Encloses Area',
};

// Topographic mountain peak marker positions (PCRS-1 miles) matching canonical Palladium ranges
const MOUNTAIN_PEAKS: Array<[number, number]> = [
  // Red Mountains (Land of the Damned border)
  [-920, 480], [-860, 560], [-790, 650], [-710, 740], [-630, 830], [-560, 910],
  // Algor Mountains & Bruu-ga-Belimar
  [700, 840], [820, 880], [950, 860], [1070, 820], [1160, 760], [880, 720], [1010, 690],
  // Old Kingdom Mountains
  [-60, -240], [70, -210], [200, -230], [320, -270], [450, -340], [560, -420],
  // Mount Nimro & Mount Nimrod
  [-240, -680], [-180, -760], [-300, -780],
  // Baalgor Mountains
  [-580, -820], [-470, -830], [-370, -800],
  // Western Empire Southern Ridge
  [-1160, -40], [-1020, -140], [-760, -190], [-640, -150],
];

function toSvgPoints(poly: Array<[number, number]>): string {
  return poly.map(([x, y]) => `${x},${-y}`).join(' ');
}

function pickScaleBarMiles(pxPerMile: number): number {
  const safePx = Number.isFinite(pxPerMile) && pxPerMile > 0 ? pxPerMile : 0.22;
  const targetMi = 135 / safePx;
  // Sub-mile steps let the bar stay meaningful at street and floor-plan zoom.
  const steps = [
    0.005, 0.01, 0.02, 0.025, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 300, 400, 500, 600, 800, 1000,
    1500,
  ];
  let best = steps[steps.length - 1];
  let bestDiff = Infinity;
  for (const s of steps) {
    const px = s * safePx;
    if (px >= 76 && px <= 195) {
      const diff = Math.abs(s - targetMi);
      if (diff < bestDiff) {
        bestDiff = diff;
        best = s;
      }
    }
  }
  if (bestDiff < Infinity) return best;
  for (const s of steps) {
    if (s >= targetMi) return s;
  }
  return steps[steps.length - 1];
}

function formatScaleDistance(miles: number): string {
  if (miles >= 1) return `${miles} mi (${Math.round(miles * KM_PER_MILE * 10) / 10} km)`;
  return `${Math.round(miles * 5280).toLocaleString('en-US')} ft (${Math.round(miles * KM_PER_MILE * 1000)} m)`;
}

function formatScaleTick(miles: number): string {
  return miles >= 1 ? String(miles) : `${Math.round(miles * 5280).toLocaleString('en-US')}′`;
}

// Closest zoom: ~160 ft across, enough to read a single building on a 150 DPI city plate.
const MIN_VIEW_W_MI = 0.03;

function formatRegionMapLabel(name: string): string {
  const base = name.replace(/^The /, '').replace(/ \(.*\)$/, '');
  if (base.startsWith('Isles of Phi & Lopan')) return 'Phi & Lopan';
  return base.replace(/ & .*$/, '');
}

export function WorldAtlasView({
  edition,
  initialFocusSlug,
  onSelectSlug,
  onNavigateEntity,
  onOpenPage,
  onActiveLabelChange,
}: WorldAtlasViewProps) {
  const [atlas, setAtlas] = useState<WorldAtlasPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [tool, setTool] = useState<SurveyTool>('point');
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>('spatial');
  const [viewBox, setViewBox] = useState<ViewBoxState>(DEFAULT_VIEWBOX);

  // Layer toggles & actual scanned map imagery
  const [showQuadGrid, setShowQuadGrid] = useState(true);
  const [showFootprints, setShowFootprints] = useState(true);
  const [includeWorldMaps, setIncludeWorldMaps] = useState(true);
  const [basemapId, setBasemapId] = useState<string>('vector');
  const [basemapOpacity, setBasemapOpacity] = useState<number>(0.92);
  const [overlaySelectedMap, setOverlaySelectedMap] = useState<boolean>(false);
  const [showPlates, setShowPlates] = useState<boolean>(true);
  const [overlayOpacity, setOverlayOpacity] = useState<number>(0.85);
  const [lightboxMapSlug, setLightboxMapSlug] = useState<string | null>(null);

  // Spatial query state
  const [queryPoint, setQueryPoint] = useState<{ x: number; y: number } | null>(null);
  const [queryArea, setQueryArea] = useState<BBox | null>(null);
  const [selectedRegionSlug, setSelectedRegionSlug] = useState<string | null>(null);
  const [measurePts, setMeasurePts] = useState<Array<{ x: number; y: number }>>([]);

  // Drag state
  const [dragAoi, setDragAoi] = useState<{ startX: number; startY: number; curX: number; curY: number } | null>(null);
  const panDragRef = useRef<{
    startClientX: number;
    startClientY: number;
    startVb: ViewBoxState;
    milesPerPx: number;
    moved: boolean;
  } | null>(null);
  const suppressNextClickRef = useRef(false);

  // Catalog filters & selection
  const [searchQ, setSearchQ] = useState('');
  const [tierFilter, setTierFilter] = useState<string>('all');
  const [bookFilter, setBookFilter] = useState<string>('all');
  const [editionOverride, setEditionOverride] = useState<'global' | 'all'>('all');
  const [hoveredMapSlug, setHoveredMapSlug] = useState<string | null>(null);
  const [selectedMapSlug, setSelectedMapSlug] = useState<string | null>(initialFocusSlug);

  // Live cursor telemetry & real SVG pixel metrics for cartographically exact scale bar
  const [cursorCoords, setCursorCoords] = useState<{ x: number; y: number } | null>(null);
  const [svgMetrics, setSvgMetrics] = useState<{ widthPx: number; pxPerMile: number }>({
    widthPx: 820,
    pxPerMile: 0.22,
  });
  const svgRef = useRef<SVGSVGElement | null>(null);
  const appliedInitialSlugRef = useRef<string | null>(null);

  const loadAtlas = useCallback(() => {
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    fetchWorldAtlas(ctrl.signal)
      .then((data) => {
        setAtlas(data);
        if (data.map_images?.available && data.map_images.basemaps.length > 0) {
          setBasemapId((cur) => (cur === 'vector' ? data.map_images!.basemaps[0].id : cur));
        }
        setLoading(false);
      })
      .catch((err: unknown) => {
        if ((err as { name?: string })?.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Unable to load World Atlas data.');
        setLoading(false);
      });
    return () => ctrl.abort();
  }, []);

  useEffect(() => loadAtlas(), [loadAtlas]);

  // Apply deep-linked map slug when atlas loads or hash navigation changes (including Back -> null)
  useEffect(() => {
    if (!atlas) return;
    if (!initialFocusSlug) {
      if (appliedInitialSlugRef.current !== null) {
        appliedInitialSlugRef.current = null;
        setSelectedMapSlug(null);
      }
      return;
    }
    if (appliedInitialSlugRef.current === initialFocusSlug) return;
    const found = atlas.maps.find((m) => m.slug === initialFocusSlug);
    if (found) {
      appliedInitialSlugRef.current = initialFocusSlug;
      setSelectedMapSlug(found.slug);
      onActiveLabelChange(found.title);
      if (found.scale_tier === 'extradimensional') {
        setInspectorTab('planar');
      } else {
        // Tight fit so a deep-linked plate is big enough on screen to show its numbered labels.
        const padX = (found.max_x_mi - found.min_x_mi) * 0.15;
        const padY = (found.max_y_mi - found.min_y_mi) * 0.15;
        setViewBox({
          x: found.min_x_mi - padX,
          y: -(found.max_y_mi + padY),
          w: found.max_x_mi - found.min_x_mi + padX * 2,
          h: found.max_y_mi - found.min_y_mi + padY * 2,
        });
      }
    }
  }, [atlas, initialFocusSlug, onActiveLabelChange]);

  const effectiveEdition = editionOverride === 'all' ? 'all' : edition;

  // Convert client mouse/pointer coordinates to exact PCRS-1 miles using SVG CTM
  const clientToWorldMiles = useCallback((clientX: number, clientY: number): { x: number; y: number } | null => {
    const svg = svgRef.current;
    if (!svg) return null;
    const ctm = svg.getScreenCTM();
    if (!ctm) return null;
    const pt = svg.createSVGPoint();
    pt.x = clientX;
    pt.y = clientY;
    const svgPt = pt.matrixTransform(ctm.inverse());
    return { x: svgPt.x, y: -svgPt.y };
  }, []);

  const zoomAround = useCallback((factor: number, centerX?: number, centerY?: number) => {
    setViewBox((vb) => {
      const minScale = Math.max(MIN_VIEW_W_MI / vb.w, (MIN_VIEW_W_MI * 0.8) / vb.h);
      const maxScale = Math.min(4800 / vb.w, 5400 / vb.h);
      const effFactor = Math.max(minScale, Math.min(maxScale, factor));
      const nextW = vb.w * effFactor;
      const nextH = vb.h * effFactor;
      const cx = centerX !== undefined ? centerX : vb.x + vb.w / 2;
      const cy = centerY !== undefined ? -centerY : vb.y + vb.h / 2;
      const rx = (cx - vb.x) / vb.w;
      const ry = (cy - vb.y) / vb.h;
      return {
        x: cx - rx * nextW,
        y: cy - ry * nextH,
        w: nextW,
        h: nextH,
      };
    });
  }, []);

  // Keep live SVG pxPerMile & widthPx synchronized with ResizeObserver and viewBox changes
  const measureSvgMetrics = useCallback(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const ctm = svg.getScreenCTM();
    if (rect.width > 0 && ctm && ctm.a > 0) {
      setSvgMetrics((prev) => {
        if (Math.abs(prev.widthPx - rect.width) < 0.5 && Math.abs(prev.pxPerMile - ctm.a) < 1e-5) {
          return prev;
        }
        return { widthPx: rect.width, pxPerMile: ctm.a };
      });
    }
  }, []);

  useEffect(() => {
    measureSvgMetrics();
    const svg = svgRef.current;
    if (!svg || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => measureSvgMetrics());
    ro.observe(svg);
    return () => ro.disconnect();
  }, [measureSvgMetrics, viewBox, loading]);

  // Attach native non-passive wheel listener so wheel-zooming prevents page scroll without console warnings
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onNativeWheel = (e: WheelEvent) => {
      e.preventDefault();
      const worldPt = clientToWorldMiles(e.clientX, e.clientY);
      const factor = e.deltaY > 0 ? 1.18 : 0.85;
      zoomAround(factor, worldPt?.x, worldPt?.y);
    };
    svg.addEventListener('wheel', onNativeWheel, { passive: false });
    return () => svg.removeEventListener('wheel', onNativeWheel);
  }, [clientToWorldMiles, zoomAround, loading]);

  const focusBox = useCallback((box: BBox, minSpan = 340) => {
    const norm = normalizeBBox(box);
    const bw = Math.max(minSpan, (norm.max_x_mi - norm.min_x_mi) * 1.65);
    const bh = Math.max(minSpan * 0.8, (norm.max_y_mi - norm.min_y_mi) * 1.65);
    const cx = (norm.min_x_mi + norm.max_x_mi) / 2;
    const cy = (norm.min_y_mi + norm.max_y_mi) / 2;
    setViewBox({
      x: cx - bw / 2,
      y: -(cy + bh / 2),
      w: bw,
      h: bh,
    });
  }, []);

  const clearSpatialQuery = useCallback(() => {
    setQueryPoint(null);
    setQueryArea(null);
    setSelectedRegionSlug(null);
    setMeasurePts([]);
  }, []);

  const handlePointerDown = useCallback(
    (e: React.PointerEvent<SVGSVGElement>) => {
      if (e.button !== 0 && e.button !== 1) return;
      const worldPt = clientToWorldMiles(e.clientX, e.clientY);
      if (!worldPt) return;

      // Middle click or Pan mode -> start dragging viewport
      if (e.button === 1 || tool === 'pan') {
        e.currentTarget.setPointerCapture(e.pointerId);
        const ctm = svgRef.current?.getScreenCTM();
        const milesPerPx = ctm && ctm.a > 0 ? 1 / ctm.a : viewBox.w / Math.max(1, e.currentTarget.getBoundingClientRect().width);
        suppressNextClickRef.current = false;
        panDragRef.current = {
          startClientX: e.clientX,
          startClientY: e.clientY,
          startVb: viewBox,
          milesPerPx,
          moved: false,
        };
        return;
      }

      if (tool === 'area') {
        e.currentTarget.setPointerCapture(e.pointerId);
        setDragAoi({ startX: worldPt.x, startY: worldPt.y, curX: worldPt.x, curY: worldPt.y });
        return;
      }

      if (tool === 'point') {
        setQueryPoint(worldPt);
        setQueryArea(null);
        setSelectedRegionSlug(null);
        setInspectorTab('spatial');
        return;
      }

      if (tool === 'measure') {
        setMeasurePts((prev) => (prev.length >= 2 ? [worldPt] : [...prev, worldPt]));
      }
    },
    [clientToWorldMiles, tool, viewBox],
  );

  const handlePointerMove = useCallback(
    (e: React.PointerEvent<SVGSVGElement>) => {
      const worldPt = clientToWorldMiles(e.clientX, e.clientY);
      if (worldPt) setCursorCoords(worldPt);

      if (panDragRef.current) {
        const { startClientX, startClientY, startVb, milesPerPx } = panDragRef.current;
        const dxPx = e.clientX - startClientX;
        const dyPx = e.clientY - startClientY;
        if (!panDragRef.current.moved && Math.hypot(dxPx, dyPx) > 5) {
          panDragRef.current.moved = true;
          suppressNextClickRef.current = true;
        }
        setViewBox({
          ...startVb,
          x: startVb.x - dxPx * milesPerPx,
          y: startVb.y - dyPx * milesPerPx,
        });
        return;
      }

      if (dragAoi && worldPt) {
        setDragAoi((prev) => (prev ? { ...prev, curX: worldPt.x, curY: worldPt.y } : null));
      }
    },
    [clientToWorldMiles, dragAoi],
  );

  const handlePointerUp = useCallback(
    (e: React.PointerEvent<SVGSVGElement>) => {
      if (panDragRef.current) {
        const wasMoved = panDragRef.current.moved;
        panDragRef.current = null;
        if (wasMoved) {
          // Clear suppression on next microtask after any trailing click event fires
          window.setTimeout(() => {
            suppressNextClickRef.current = false;
          }, 0);
        }
        try {
          e.currentTarget.releasePointerCapture(e.pointerId);
        } catch {
          // ignore if not captured
        }
        return;
      }
      if (dragAoi) {
        const box = normalizeBBox({
          min_x_mi: dragAoi.startX,
          min_y_mi: dragAoi.startY,
          max_x_mi: dragAoi.curX,
          max_y_mi: dragAoi.curY,
        });
        setDragAoi(null);
        try {
          e.currentTarget.releasePointerCapture(e.pointerId);
        } catch {
          // ignore
        }
        // If user barely dragged (< 20 mi), treat as a point click!
        if (box.max_x_mi - box.min_x_mi < 20 && box.max_y_mi - box.min_y_mi < 20) {
          setQueryPoint({
            x: (box.min_x_mi + box.max_x_mi) / 2,
            y: (box.min_y_mi + box.max_y_mi) / 2,
          });
          setQueryArea(null);
        } else {
          setQueryArea(box);
          setQueryPoint(null);
        }
        setSelectedRegionSlug(null);
        setInspectorTab('spatial');
      }
    },
    [dragAoi],
  );

  const handlePointerCancel = useCallback((e: React.PointerEvent<SVGSVGElement>) => {
    panDragRef.current = null;
    suppressNextClickRef.current = false;
    setDragAoi(null);
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      // ignore if not captured
    }
  }, []);

  const handleSelectRegion = useCallback(
    (region: WorldRegionRecord) => {
      if (tool !== 'pan' || suppressNextClickRef.current) return;
      setSelectedRegionSlug(region.slug);
      setQueryArea({
        min_x_mi: region.min_x_mi,
        min_y_mi: region.min_y_mi,
        max_x_mi: region.max_x_mi,
        max_y_mi: region.max_y_mi,
      });
      setQueryPoint(null);
      setInspectorTab('spatial');
    },
    [tool],
  );

  // Separate overland/maritime maps vs planar maps
  const planarMaps = useMemo(
    () => (atlas?.maps ?? []).filter((m) => m.scale_tier === 'extradimensional'),
    [atlas],
  );

  const spatialMaps = useMemo(
    () => (atlas?.maps ?? []).filter((m) => m.scale_tier !== 'extradimensional'),
    [atlas],
  );

  const availableBooks = useMemo(() => {
    if (!atlas) return [];
    const seen = new Map<string, string>();
    for (const m of atlas.maps) {
      if (!seen.has(m.book_code)) seen.set(m.book_code, m.book_short_title);
    }
    return Array.from(seen.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  }, [atlas]);

  // Execute active spatial query + attribute filters
  const rankedMatches = useMemo<Array<RankedMapMatch<WorldMapRecord>>>(() => {
    if (!atlas) return [];
    const opts = {
      pointToleranceMi: viewBox.w * 0.028,
      scaleTiers: tierFilter === 'all' ? undefined : [tierFilter],
      bookCode: bookFilter === 'all' ? undefined : bookFilter,
      edition: effectiveEdition,
      includeWorldMaps,
      includeExtradimensional: false,
    };

    let base: Array<RankedMapMatch<WorldMapRecord>>;
    if (queryPoint) {
      base = queryMapsByPoint(spatialMaps, queryPoint.x, queryPoint.y, opts);
    } else if (queryArea) {
      base = queryMapsByArea(spatialMaps, queryArea, opts);
    } else {
      base = spatialMaps
        .filter((m) => {
          if (!includeWorldMaps && m.scale_tier === 'world') return false;
          if (tierFilter !== 'all' && m.scale_tier !== tierFilter) return false;
          if (bookFilter !== 'all' && m.book_code !== bookFilter) return false;
          if (effectiveEdition !== 'all') {
            if (effectiveEdition === '2e' && m.edition !== '2e') return false;
            if (effectiveEdition === '1e' && m.edition !== '1e' && m.edition !== '1e_revised') return false;
          }
          return true;
        })
        .map((m) => ({
          map: m,
          relation: 'overlaps_aoi' as const,
          distanceToCenterMi: 0,
          footprintAreaSqMi: bboxAreaSqMi(m),
          overlapRatio: 1,
        }));
    }

    const q = searchQ.trim().toLowerCase();
    if (!q) return base;
    return base.filter(({ map }) => {
      const hay = `${map.title} ${map.book_code} ${map.book_short_title} ${map.region_name} ${map.quad_code} ${map.printed_scale_text ?? ''} ${map.locations.map((l) => l.name).join(' ')}`.toLowerCase();
      return hay.includes(q);
    });
  }, [
    atlas,
    spatialMaps,
    queryPoint,
    queryArea,
    tierFilter,
    bookFilter,
    effectiveEdition,
    includeWorldMaps,
    searchQ,
    viewBox.w,
  ]);

  const selectedMap = useMemo(
    () => (atlas?.maps ?? []).find((m) => m.slug === selectedMapSlug) ?? null,
    [atlas, selectedMapSlug],
  );

  const visibleRegions = useMemo(
    () =>
      (atlas?.regions ?? []).filter(
        (r) => r.slug !== 'known-world' && r.region_kind !== 'extradimensional' && r.polygon.length >= 3,
      ),
    [atlas],
  );

  const measurement = useMemo(() => {
    if (measurePts.length < 2) return null;
    return distanceBetweenMiles(measurePts[0].x, measurePts[0].y, measurePts[1].x, measurePts[1].y);
  }, [measurePts]);

  // Graticule lines (every 5° = 300 mi; add 1° = 60 mi minor lines when zoomed in closely)
  const gridLines = useMemo(() => {
    const majorStep = QUAD_SIZE_MI; // 300 mi = 5°
    const xs: number[] = [];
    for (let x = WORLD_BOUNDS.min_x_mi; x <= WORLD_BOUNDS.max_x_mi; x += majorStep) xs.push(x);
    const ys: number[] = [];
    for (let y = WORLD_BOUNDS.min_y_mi; y <= WORLD_BOUNDS.max_y_mi; y += majorStep) ys.push(y);
    const minorStep = viewBox.w <= 1200 ? MILES_PER_DEGREE : 0;
    const minorXs: number[] = [];
    const minorYs: number[] = [];
    if (minorStep > 0) {
      const startX = Math.max(WORLD_BOUNDS.min_x_mi, Math.floor(viewBox.x / minorStep) * minorStep);
      const endX = Math.min(WORLD_BOUNDS.max_x_mi, Math.ceil((viewBox.x + viewBox.w) / minorStep) * minorStep);
      for (let x = startX; x <= endX; x += minorStep) {
        if (x % majorStep !== 0) minorXs.push(x);
      }
      const startY = Math.max(WORLD_BOUNDS.min_y_mi, Math.floor((-viewBox.y - viewBox.h) / minorStep) * minorStep);
      const endY = Math.min(WORLD_BOUNDS.max_y_mi, Math.ceil(-viewBox.y / minorStep) * minorStep);
      for (let y = startY; y <= endY; y += minorStep) {
        if (y % majorStep !== 0) minorYs.push(y);
      }
    }
    return { xs, ys, minorXs, minorYs };
  }, [viewBox]);

  const activeScaleMiles = pickScaleBarMiles(svgMetrics.pxPerMile);
  const scaleBarWidthPx = Math.max(48, Math.min(240, Math.round(activeScaleMiles * svgMetrics.pxPerMile)));
  const visibleWidthMiles = svgMetrics.pxPerMile > 0 ? svgMetrics.widthPx / svgMetrics.pxPerMile : viewBox.w;
  const repScale = computeRepresentativeScale(visibleWidthMiles, svgMetrics.widthPx);
  // Sizes are in map miles, so they scale with the view to stay a constant size on screen.
  const strokeUnit = viewBox.w / 620;
  const fontUnit = Math.min(48, viewBox.w / 60);
  const pxPerMile = svgMetrics.pxPerMile > 0 ? svgMetrics.pxPerMile : svgMetrics.widthPx / viewBox.w;
  const dpr = typeof window !== 'undefined' ? Math.min(2, window.devicePixelRatio || 1) : 1;
  const viewMinX = viewBox.x;
  const viewMaxX = viewBox.x + viewBox.w;
  const viewMinY = -(viewBox.y + viewBox.h);
  const viewMaxY = -viewBox.y;

  if (loading) {
    return (
      <div className="scroll-workspace">
        <div className="workspace-header">
          <div>
            <h1 className="page-title">Palladium World Cartographic Atlas</h1>
            <p className="page-subtitle">Loading aggregated source maps and PCRS-1 coordinate datum…</p>
          </div>
        </div>
        <div className="skeleton-card" style={{ height: 420 }} />
      </div>
    );
  }

  if (error || !atlas) {
    return (
      <div className="scroll-workspace">
        <div className="empty-state">
          <p>{error ?? 'World Atlas dataset unavailable.'}</p>
          <button type="button" className="btn btn-primary" onClick={loadAtlas}>
            Retry Load
          </button>
        </div>
      </div>
    );
  }

  const activeAoiBox = dragAoi
    ? normalizeBBox({
        min_x_mi: dragAoi.startX,
        min_y_mi: dragAoi.startY,
        max_x_mi: dragAoi.curX,
        max_y_mi: dragAoi.curY,
      })
    : queryArea;

  const cursorTelemetry = cursorCoords ? formatCoords(cursorCoords.x, cursorCoords.y) : null;
  const hasMapImages = Boolean(atlas.map_images?.available);
  const availableBasemaps: WorldBasemapMeta[] = atlas.map_images?.basemaps ?? [];
  const activeBasemap: WorldBasemapMeta | null =
    hasMapImages && basemapId !== 'vector'
      ? availableBasemaps.find((b) => b.id === basemapId) ?? null
      : null;

  // Raster pyramid: pick the coarsest level that still gives >= 1 image pixel per screen pixel,
  // then request only the tiles intersecting the view. The flat image stays underneath as a fallback.
  const basemapTiles: Array<{ key: string; href: string; x: number; y: number; w: number; h: number }> = [];
  if (activeBasemap?.pyramid && activeBasemap.pyramid.levels.length > 0) {
    const b = activeBasemap.bounds;
    const bwMi = b.max_x_mi - b.min_x_mi;
    const bhMi = b.max_y_mi - b.min_y_mi;
    const neededPx = bwMi * pxPerMile * dpr;
    const levels = activeBasemap.pyramid.levels;
    const level = levels.find((l) => l.width >= neededPx) ?? levels[levels.length - 1];
    if (level.width > activeBasemap.width) {
      const tile = activeBasemap.pyramid.tile;
      const miPerPxX = bwMi / level.width;
      const miPerPxY = bhMi / level.height;
      const c0 = Math.max(0, Math.floor((viewMinX - b.min_x_mi) / (tile * miPerPxX)));
      const c1 = Math.min(level.cols - 1, Math.floor((viewMaxX - b.min_x_mi) / (tile * miPerPxX)));
      const r0 = Math.max(0, Math.floor((b.max_y_mi - viewMaxY) / (tile * miPerPxY)));
      const r1 = Math.min(level.rows - 1, Math.floor((b.max_y_mi - viewMinY) / (tile * miPerPxY)));
      for (let r = r0; r <= r1; r++) {
        for (let c = c0; c <= c1; c++) {
          const tw = Math.min(tile, level.width - c * tile);
          const th = Math.min(tile, level.height - r * tile);
          basemapTiles.push({
            key: `${level.z}-${c}-${r}`,
            href: getBasemapTileUrl(activeBasemap.id, level.z, c, r),
            x: b.min_x_mi + c * tile * miPerPxX,
            y: -(b.max_y_mi - r * tile * miPerPxY),
            w: tw * miPerPxX,
            h: th * miPerPxY,
          });
        }
      }
    }
  }

  // In-context plates: every non-world map whose footprint is big enough on screen is drawn inside
  // its footprint, choosing thumb / mid / full by on-screen size. Small maps draw last, on top.
  const plateLayers: Array<{ map: WorldMapRecord; size: MapImageSize; screenW: number }> = [];
  if (hasMapImages && showPlates) {
    for (const { map } of rankedMatches) {
      if (map.scale_tier === 'world' || map.scale_tier === 'extradimensional') continue;
      // Legacy footprints are placement guesses, not measured extents; draping a page scan over
      // one would misstate its size, so only calibrated maps get a plate.
      if ((map.footprint_source ?? 'legacy') === 'legacy') continue;
      if (map.max_x_mi < viewMinX || map.min_x_mi > viewMaxX || map.max_y_mi < viewMinY || map.min_y_mi > viewMaxY) {
        continue;
      }
      const screenW = (map.max_x_mi - map.min_x_mi) * pxPerMile;
      if (screenW < 56) continue;
      const px = screenW * dpr;
      plateLayers.push({ map, size: px <= 360 ? 'thumb' : px <= 900 ? 'mid' : 'full', screenW });
    }
    // Larger first so smaller plates sit on top; the selected map always draws last.
    plateLayers.sort(
      (a, b) =>
        Number(a.map.slug === selectedMapSlug) - Number(b.map.slug === selectedMapSlug) || b.screenW - a.screenW,
    );
    plateLayers.splice(0, Math.max(0, plateLayers.length - 48));
  }
  const plateSlugs = new Set(plateLayers.map((pl) => pl.map.slug));
  const overlapShare = (a: WorldMapRecord, b: WorldMapRecord): number => {
    const w = Math.min(a.max_x_mi, b.max_x_mi) - Math.max(a.min_x_mi, b.min_x_mi);
    const h = Math.min(a.max_y_mi, b.max_y_mi) - Math.max(a.min_y_mi, b.min_y_mi);
    return w > 0 && h > 0 ? (w * h) / ((a.max_x_mi - a.min_x_mi) * (a.max_y_mi - a.min_y_mi)) : 0;
  };
  // A plate mostly hidden under a later one (another edition of the same town) would scatter
  // circles that match nothing visible, so only uncovered plates show labels.
  const labelledPlates = plateLayers.filter(
    (pl, i) =>
      pl.screenW >= 300 &&
      (pl.map.labels?.length ?? 0) > 0 &&
      !plateLayers.slice(i + 1).some((top) => overlapShare(pl.map, top.map) > 0.5),
  );

  const activeLightboxPool: WorldMapRecord[] =
    inspectorTab === 'planar' ? planarMaps : rankedMatches.map((m) => m.map);
  const lightboxIdx = lightboxMapSlug
    ? activeLightboxPool.findIndex((m) => m.slug === lightboxMapSlug)
    : -1;
  const lightboxMap =
    lightboxIdx >= 0
      ? activeLightboxPool[lightboxIdx]
      : lightboxMapSlug
        ? atlas.maps.find((m) => m.slug === lightboxMapSlug) ?? null
        : null;

  return (
    <div className="atlas-workbench">
      {/* Top USGS-style Cartographic Toolbar */}
      <div className="atlas-toolbar">
        <div className="atlas-toolbar-title">
          <h1 className="codex-heading" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Globe size={18} strokeWidth={1.75} aria-hidden="true" />
            Palladium World Cartographic Atlas
          </h1>
          <span className="badge badge-prussian mono">
            {atlas.datum.code} · 1° = {atlas.datum.miles_per_degree} mi
          </span>
          <span className="badge mono">
            {atlas.summary.maps_total} Maps · {atlas.summary.books_with_maps} Books
          </span>
        </div>

        <div className="atlas-toolbar-controls">
          {/* Survey Tool Segmented Control */}
          <div className="seg-group" role="group" aria-label="Map survey tools">
            <button
              type="button"
              className={`seg-btn${tool === 'point' ? ' active' : ''}`}
              onClick={() => setTool('point')}
              title="Click any point on the world map to find covering maps"
            >
              <Crosshair size={13} strokeWidth={1.8} /> Point Query
            </button>
            <button
              type="button"
              className={`seg-btn${tool === 'area' ? ' active' : ''}`}
              onClick={() => setTool('area')}
              title="Click and drag a box to highlight an area and find intersecting maps"
            >
              <Crop size={13} strokeWidth={1.8} /> Highlight Area
            </button>
            <button
              type="button"
              className={`seg-btn${tool === 'pan' ? ' active' : ''}`}
              onClick={() => setTool('pan')}
              title="Drag to pan and click regions to filter"
            >
              <Hand size={13} strokeWidth={1.8} /> Pan / Region
            </button>
            <button
              type="button"
              className={`seg-btn${tool === 'measure' ? ' active' : ''}`}
              onClick={() => {
                setTool('measure');
                setMeasurePts([]);
              }}
              title="Click two points to measure miles, km, bearing, and travel days"
            >
              <Ruler size={13} strokeWidth={1.8} /> Caliper
            </button>
          </div>

          {/* Layer & Zoom Controls */}
          <div className="atlas-layer-btns">
            {hasMapImages && availableBasemaps.length > 0 && (
              <div className="atlas-basemap-control">
                <ImageIcon size={13} aria-hidden="true" style={{ color: 'var(--accent-prussian)', flexShrink: 0 }} />
                <select
                  className="select-field atlas-basemap-select"
                  value={basemapId}
                  onChange={(e) => setBasemapId(e.target.value)}
                  aria-label="World map basemap layer"
                  title="Switch between actual scanned Palladium World maps and vector schematic"
                >
                  {availableBasemaps.map((bm) => (
                    <option key={bm.id} value={bm.id}>
                      {bm.label}
                    </option>
                  ))}
                  <option value="vector">Vector Schematic</option>
                </select>
                {activeBasemap && (
                  <input
                    type="range"
                    min={20}
                    max={100}
                    value={Math.round(basemapOpacity * 100)}
                    onChange={(e) => setBasemapOpacity(Number(e.target.value) / 100)}
                    aria-label="Basemap opacity"
                    title={`Basemap opacity: ${Math.round(basemapOpacity * 100)}%`}
                    className="atlas-opacity-slider"
                  />
                )}
              </div>
            )}
            <button
              type="button"
              className={`btn btn-sm${showQuadGrid ? ' btn-primary' : ''}`}
              onClick={() => setShowQuadGrid((v) => !v)}
              title="Toggle 5° USGS Survey Quadrangle Grid"
            >
              <Grid3X3 size={13} /> Grid
            </button>
            <button
              type="button"
              className={`btn btn-sm${showFootprints ? ' btn-primary' : ''}`}
              onClick={() => setShowFootprints((v) => !v)}
              title="Toggle USGS-style map footprint overlays"
            >
              <Layers size={13} /> Footprints
            </button>
            {hasMapImages && (
              <button
                type="button"
                className={`btn btn-sm${showPlates ? ' btn-primary' : ''}`}
                onClick={() => setShowPlates((v) => !v)}
                title="Draw scanned map plates in place as you zoom in (double-click a plate to open it)"
              >
                <ImageIcon size={13} /> Plates
              </button>
            )}
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => zoomAround(0.75)}
              aria-label="Zoom in"
              title="Zoom In"
            >
              <ZoomIn size={13} />
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => zoomAround(1.33)}
              aria-label="Zoom out"
              title="Zoom Out"
            >
              <ZoomOut size={13} />
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setViewBox(DEFAULT_VIEWBOX)}
              title="Fit Core Continent"
            >
              <Maximize2 size={13} /> Core
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setViewBox(FULL_WORLD_VIEWBOX)}
              title="Fit Full World including Great Ice Shelf"
            >
              Full + Ice Shelf
            </button>
            {(queryPoint || queryArea || measurePts.length > 0) && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={clearSpatialQuery}
                title="Clear active point, highlighted box, or caliper"
              >
                <RotateCcw size={13} /> Clear
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main Split: Interactive 2D USGS Viewport + Right Catalog Inspector */}
      <div className="atlas-split">
        <div className="atlas-viewport-col">
          <div className="atlas-canvas-wrap">
            <svg
              ref={svgRef}
              className={`atlas-svg tool-${tool}`}
              viewBox={`${viewBox.x} ${viewBox.y} ${viewBox.w} ${viewBox.h}`}
              preserveAspectRatio="xMidYMid meet"
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerCancel}
              onPointerLeave={() => setCursorCoords(null)}
              role="application"
              aria-label="Interactive 2D Palladium World Cartographic Map"
            >
              <defs>
                <pattern id="atlas-water-hatch" width="32" height="32" patternUnits="userSpaceOnUse">
                  <path d="M0 16 H32" stroke="#B9D2D8" strokeWidth="0.6" strokeDasharray="6 10" opacity="0.55" />
                </pattern>
                <pattern id="atlas-ice-hatch" width="24" height="24" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
                  <line x1="0" y1="0" x2="0" y2="24" stroke="#FFFFFF" strokeWidth="2.5" opacity="0.5" />
                </pattern>
              </defs>

              {/* Ocean Background */}
              <rect
                x={WORLD_BOUNDS.min_x_mi - 2000}
                y={-(WORLD_BOUNDS.max_y_mi + 2000)}
                width={7600}
                height={8200}
                fill="#DCE8EB"
              />
              <rect
                x={WORLD_BOUNDS.min_x_mi}
                y={-WORLD_BOUNDS.max_y_mi}
                width={WORLD_BOUNDS.max_x_mi - WORLD_BOUNDS.min_x_mi}
                height={WORLD_BOUNDS.max_y_mi - WORLD_BOUNDS.min_y_mi}
                fill="url(#atlas-water-hatch)"
                stroke="#8BAAB3"
                strokeWidth={strokeUnit * 1.4}
              />

              {/* Actual Scanned World Map Basemap (registered in PCRS-1 miles) */}
              {activeBasemap && (
                <image
                  href={getBasemapImageUrl(activeBasemap.id)}
                  x={activeBasemap.bounds.min_x_mi}
                  y={-activeBasemap.bounds.max_y_mi}
                  width={activeBasemap.bounds.max_x_mi - activeBasemap.bounds.min_x_mi}
                  height={activeBasemap.bounds.max_y_mi - activeBasemap.bounds.min_y_mi}
                  preserveAspectRatio="none"
                  opacity={basemapOpacity}
                  pointerEvents="none"
                />
              )}
              {activeBasemap && basemapTiles.length > 0 && (
                <g opacity={basemapOpacity} pointerEvents="none">
                  {basemapTiles.map((t) => (
                    <image key={t.key} href={t.href} x={t.x} y={t.y} width={t.w} height={t.h} preserveAspectRatio="none" />
                  ))}
                </g>
              )}

              {/* Edge of the World Polar Arc (Book 16 Bizantium p.78) */}
              <path
                d="M -1720 -2240 Q 0 -2420 1720 -2240"
                fill="none"
                stroke="#3E5C6B"
                strokeWidth={strokeUnit * 1.6}
                strokeDasharray={`${strokeUnit * 8} ${strokeUnit * 5}`}
                opacity="0.7"
              />
              <text
                x={0}
                y={-2275}
                textAnchor="middle"
                fill="#2E4A59"
                fontSize={fontUnit * 0.9}
                fontWeight={600}
                letterSpacing={strokeUnit * 1.5}
              >
                EDGE OF THE WORLD (40°00&apos;N · +2,400 MI)
              </text>

              {/* USGS-Style 5° Quadrangle Grid & 1° Minor Graticule */}
              {showQuadGrid && (
                <g className="atlas-grid-layer" pointerEvents="none">
                  {gridLines.minorXs.map((x) => (
                    <line
                      key={`mx-${x}`}
                      x1={x}
                      y1={-WORLD_BOUNDS.max_y_mi}
                      x2={x}
                      y2={-WORLD_BOUNDS.min_y_mi}
                      stroke="#A9C2C8"
                      strokeWidth={strokeUnit * 0.35}
                      opacity="0.45"
                    />
                  ))}
                  {gridLines.minorYs.map((y) => (
                    <line
                      key={`my-${y}`}
                      x1={WORLD_BOUNDS.min_x_mi}
                      y1={-y}
                      x2={WORLD_BOUNDS.max_x_mi}
                      y2={-y}
                      stroke="#A9C2C8"
                      strokeWidth={strokeUnit * 0.35}
                      opacity="0.45"
                    />
                  ))}
                  {gridLines.xs.map((x) => (
                    <g key={`gx-${x}`}>
                      <line
                        x1={x}
                        y1={-WORLD_BOUNDS.max_y_mi}
                        x2={x}
                        y2={-WORLD_BOUNDS.min_y_mi}
                        stroke={x === 0 ? '#155E63' : '#85A3AC'}
                        strokeWidth={x === 0 ? strokeUnit * 1.15 : strokeUnit * 0.6}
                        strokeDasharray={x === 0 ? undefined : `${strokeUnit * 4} ${strokeUnit * 4}`}
                        opacity={x === 0 ? 0.55 : 0.65}
                      />
                      <text
                        x={x + strokeUnit * 4}
                        y={-WORLD_BOUNDS.min_y_mi - strokeUnit * 6}
                        fill="#3F5961"
                        fontSize={fontUnit * 0.72}
                        fontFamily="var(--font-mono)"
                      >
                        {formatDMS(x, 'lon')}
                      </text>
                    </g>
                  ))}
                  {gridLines.ys.map((y) => (
                    <g key={`gy-${y}`}>
                      <line
                        x1={WORLD_BOUNDS.min_x_mi}
                        y1={-y}
                        x2={WORLD_BOUNDS.max_x_mi}
                        y2={-y}
                        stroke={y === 0 ? '#155E63' : '#85A3AC'}
                        strokeWidth={y === 0 ? strokeUnit * 1.15 : strokeUnit * 0.6}
                        strokeDasharray={y === 0 ? undefined : `${strokeUnit * 4} ${strokeUnit * 4}`}
                        opacity={y === 0 ? 0.55 : 0.65}
                      />
                      <text
                        x={WORLD_BOUNDS.min_x_mi + strokeUnit * 6}
                        y={-y - strokeUnit * 4}
                        fill="#3F5961"
                        fontSize={fontUnit * 0.72}
                        fontFamily="var(--font-mono)"
                      >
                        {formatDMS(y, 'lat')}
                      </text>
                    </g>
                  ))}
                </g>
              )}

              {/* Sea & Ocean Regions (subtle labeled zones) */}
              {visibleRegions
                .filter((r) => r.region_kind === 'sea_ocean')
                .map((r) => (
                  <g key={r.slug} onClick={() => handleSelectRegion(r)}>
                    <polygon
                      points={toSvgPoints(r.polygon)}
                      fill={r.color_hex}
                      fillOpacity={selectedRegionSlug === r.slug ? 0.22 : activeBasemap ? 0.02 : 0.08}
                      stroke={r.color_hex}
                      strokeOpacity={activeBasemap ? 0.22 : 0.35}
                      strokeWidth={strokeUnit * 0.7}
                      strokeDasharray={`${strokeUnit * 4} ${strokeUnit * 4}`}
                    />
                    {!activeBasemap && (
                      <text
                        x={r.center_x_mi}
                        y={-r.center_y_mi}
                        textAnchor="middle"
                        fill="#295261"
                        fontSize={fontUnit * 0.85}
                        fontStyle="italic"
                        fontWeight={600}
                        pointerEvents="none"
                      >
                        {r.name.replace(/,.*$/, '')}
                      </text>
                    )}
                  </g>
                ))}

              {/* Landmasses, Kingdoms, Islands & Polar Ice Shelf */}
              {visibleRegions
                .filter((r) => r.region_kind !== 'sea_ocean')
                .map((r) => {
                  const isSel = selectedRegionSlug === r.slug;
                  const isIce = r.region_kind === 'polar_ice';
                  return (
                    <g key={r.slug} onClick={() => handleSelectRegion(r)}>
                      {/* Outer bathymetric coastal glow */}
                      {!activeBasemap && (
                        <polygon
                          points={toSvgPoints(r.polygon)}
                          fill="none"
                          stroke="#9EBDC6"
                          strokeWidth={strokeUnit * 5.2}
                          strokeLinejoin="round"
                          opacity="0.45"
                          pointerEvents="none"
                        />
                      )}
                      {/* Primary topographic land fill */}
                      <polygon
                        points={toSvgPoints(r.polygon)}
                        fill={r.color_hex}
                        fillOpacity={
                          isIce
                            ? 0.35
                            : isSel
                              ? activeBasemap
                                ? 0.28
                                : 0.56
                              : activeBasemap
                                ? 0.03
                                : 0.32
                        }
                        stroke={isSel ? '#155E63' : activeBasemap ? 'rgba(255,255,255,0.45)' : '#3A4642'}
                        strokeWidth={isSel ? strokeUnit * 2.4 : activeBasemap ? strokeUnit * 0.7 : strokeUnit * 1.1}
                        strokeLinejoin="round"
                        style={{ cursor: tool === 'pan' ? 'pointer' : undefined }}
                      />
                      {isIce && (
                        <polygon
                          points={toSvgPoints(r.polygon)}
                          fill="url(#atlas-ice-hatch)"
                          pointerEvents="none"
                        />
                      )}
                    </g>
                  );
                })}

              {/* Topographic Mountain Chevrons (vector schematic mode) */}
              {!activeBasemap && (
                <g pointerEvents="none" opacity="0.65">
                  {MOUNTAIN_PEAKS.map(([mx, my], idx) => {
                    const sz = Math.max(14, strokeUnit * 7);
                    return (
                      <path
                        key={idx}
                        d={`M ${mx - sz} ${-my + sz * 0.5} L ${mx} ${-my - sz * 0.65} L ${mx + sz} ${-my + sz * 0.5}`}
                        fill="none"
                        stroke="#4E4237"
                        strokeWidth={strokeUnit * 0.9}
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    );
                  })}
                </g>
              )}

              {/* Region Labels (hidden on labeled Color Atlas basemap, visible on Vector & Unlabeled Relief) */}
              {(!activeBasemap || activeBasemap.id === 'b26-relief') && (
                <g pointerEvents="none">
                  {visibleRegions
                    .filter((r) => r.region_kind !== 'sea_ocean')
                    .map((r) => {
                      const shortLabel = formatRegionMapLabel(r.name);
                      return (
                        <g key={`lbl-${r.slug}`}>
                          <text
                            x={r.center_x_mi}
                            y={-r.center_y_mi}
                            textAnchor="middle"
                            fill="#FFFFFF"
                            stroke="#FFFFFF"
                            strokeWidth={strokeUnit * 2.8}
                            strokeLinejoin="round"
                            fontSize={fontUnit * 0.95}
                            fontWeight={700}
                            fontFamily="var(--font-display)"
                            opacity="0.82"
                          >
                            {shortLabel}
                          </text>
                          <text
                            x={r.center_x_mi}
                            y={-r.center_y_mi}
                            textAnchor="middle"
                            fill="#1A201E"
                            fontSize={fontUnit * 0.95}
                            fontWeight={700}
                            fontFamily="var(--font-display)"
                          >
                            {shortLabel}
                          </text>
                        </g>
                      );
                    })}
                </g>
              )}

              {/* In-context scanned plates (raster LOD) */}
              {plateLayers.length > 0 && (
                <g className="atlas-plates-layer">
                  {plateLayers.map(({ map, size }) => (
                    <g key={`plate-${map.slug}`}>
                      <rect
                        x={map.min_x_mi}
                        y={-map.max_y_mi}
                        width={map.max_x_mi - map.min_x_mi}
                        height={map.max_y_mi - map.min_y_mi}
                        fill="#FFFFFF"
                        opacity={overlayOpacity}
                      />
                      <image
                        href={getMapImageUrl(map.slug, size)}
                        x={map.min_x_mi}
                        y={-map.max_y_mi}
                        width={map.max_x_mi - map.min_x_mi}
                        height={map.max_y_mi - map.min_y_mi}
                        preserveAspectRatio="none"
                        opacity={overlayOpacity}
                        style={{ cursor: 'pointer' }}
                        onDoubleClick={(ev) => {
                          ev.stopPropagation();
                          setLightboxMapSlug(map.slug);
                        }}
                      />
                    </g>
                  ))}
                </g>
              )}

              {/* Selected Map Plate Georeferenced Overlay on World Footprint */}
              {hasMapImages &&
                overlaySelectedMap &&
                selectedMap &&
                selectedMap.scale_tier !== 'extradimensional' && (
                  <g pointerEvents="none">
                    <image
                      href={getMapImageUrl(selectedMap.slug, 'full')}
                      x={selectedMap.min_x_mi}
                      y={-selectedMap.max_y_mi}
                      width={selectedMap.max_x_mi - selectedMap.min_x_mi}
                      height={selectedMap.max_y_mi - selectedMap.min_y_mi}
                      preserveAspectRatio="xMidYMid meet"
                      opacity={overlayOpacity}
                    />
                  </g>
                )}

              {/* USGS-Style Map Footprint Overlays */}
              {showFootprints && (
                <g className="atlas-footprints-layer">
                  {rankedMatches.map(({ map }) => {
                    const meta = TIER_META[map.scale_tier] ?? TIER_META.regional;
                    const isHovered = hoveredMapSlug === map.slug;
                    const isSelected = selectedMapSlug === map.slug;
                    const isHighlighted = isHovered || isSelected;
                    const bw = Math.max(strokeUnit * 6, map.max_x_mi - map.min_x_mi);
                    const bh = Math.max(strokeUnit * 6, map.max_y_mi - map.min_y_mi);
                    const isPinScale = map.scale_tier === 'city_town' || map.scale_tier === 'dungeon_interior';

                    if (map.scale_tier === 'world' && !isHighlighted) {
                      return null; // Avoid obscuring canvas with 11 stacked full-world rectangles unless hovered/selected
                    }

                    return (
                      <g
                        key={map.slug}
                        onClick={(ev) => {
                          if (tool === 'pan' && !suppressNextClickRef.current) {
                            ev.stopPropagation();
                            setSelectedMapSlug(map.slug);
                            onSelectSlug(map.slug, { label: map.title });
                          }
                        }}
                        onMouseEnter={() => setHoveredMapSlug(map.slug)}
                        onMouseLeave={() => setHoveredMapSlug((cur) => (cur === map.slug ? null : cur))}
                      >
                        <rect
                          x={map.min_x_mi}
                          y={-map.max_y_mi}
                          width={bw}
                          height={bh}
                          fill={meta.color}
                          fillOpacity={plateSlugs.has(map.slug) ? 0 : isHighlighted ? 0.28 : isPinScale ? 0.16 : 0.05}
                          stroke={meta.color}
                          strokeWidth={isHighlighted ? strokeUnit * 2.4 : strokeUnit * 0.85}
                          strokeDasharray={map.scale_tier === 'world' ? `${strokeUnit * 6} ${strokeUnit * 4}` : undefined}
                        />
                        {isPinScale && (
                          <circle
                            cx={map.center_x_mi}
                            cy={-map.center_y_mi}
                            r={isHighlighted ? strokeUnit * 5.2 : strokeUnit * 2.8}
                            fill={meta.color}
                            stroke="#FFFFFF"
                            strokeWidth={strokeUnit * 0.9}
                          />
                        )}
                        {isHighlighted && (
                          <text
                            x={map.center_x_mi}
                            y={-map.max_y_mi - strokeUnit * 6}
                            textAnchor="middle"
                            fill="#1A201E"
                            stroke="#FFFFFF"
                            strokeWidth={strokeUnit * 2.5}
                            paintOrder="stroke"
                            fontSize={fontUnit * 0.92}
                            fontWeight={700}
                            pointerEvents="none"
                          >
                            {map.title} ({map.book_code})
                          </text>
                        )}
                      </g>
                    );
                  })}
                </g>
              )}

              {/* Numbered key labels on visible plates, linked to their articles */}
              {labelledPlates.length > 0 && (
                <g className="atlas-plate-labels">
                  {labelledPlates.map(({ map }) => {
                    const w = map.max_x_mi - map.min_x_mi;
                    const h = map.max_y_mi - map.min_y_mi;
                    return (map.labels ?? []).map((lb, idx) => {
                      const cx = map.min_x_mi + lb.x * w;
                      const cy = -map.max_y_mi + lb.y * h;
                      const linked = Boolean(lb.entity_slug && lb.entity_type);
                      const r = strokeUnit * 7;
                      return (
                        <g
                          key={`${map.slug}-lb-${lb.n}-${idx}`}
                          style={{ cursor: linked ? 'pointer' : 'help' }}
                          onPointerDown={(ev) => ev.stopPropagation()}
                          onClick={(ev) => {
                            ev.stopPropagation();
                            if (linked) onNavigateEntity(lb.entity_type as EntityType, lb.entity_slug as string, lb.name ?? undefined);
                          }}
                        >
                          <title>{`${lb.n}. ${lb.name ?? 'Unlisted in key'}${linked ? ' (open article)' : ''}`}</title>
                          <circle
                            cx={cx}
                            cy={cy}
                            r={r}
                            fill={linked ? '#155E63' : '#B4432C'}
                            fillOpacity={0.18}
                            stroke={linked ? '#155E63' : '#B4432C'}
                            strokeWidth={strokeUnit * 1.4}
                          />
                        </g>
                      );
                    });
                  })}
                </g>
              )}

              {/* Highlighted Area of Interest (AOI) Box */}
              {activeAoiBox && (
                <g pointerEvents="none">
                  <rect
                    x={activeAoiBox.min_x_mi}
                    y={-activeAoiBox.max_y_mi}
                    width={Math.max(strokeUnit * 2, activeAoiBox.max_x_mi - activeAoiBox.min_x_mi)}
                    height={Math.max(strokeUnit * 2, activeAoiBox.max_y_mi - activeAoiBox.min_y_mi)}
                    fill="#155E63"
                    fillOpacity="0.14"
                    stroke="#155E63"
                    strokeWidth={strokeUnit * 2.2}
                    strokeDasharray={`${strokeUnit * 7} ${strokeUnit * 4}`}
                  />
                  <text
                    x={(activeAoiBox.min_x_mi + activeAoiBox.max_x_mi) / 2}
                    y={-activeAoiBox.max_y_mi - strokeUnit * 7}
                    textAnchor="middle"
                    fill="#155E63"
                    stroke="#FFFFFF"
                    strokeWidth={strokeUnit * 2.6}
                    paintOrder="stroke"
                    fontSize={fontUnit * 0.92}
                    fontWeight={700}
                    fontFamily="var(--font-mono)"
                  >
                    AOI: {Math.round(activeAoiBox.max_x_mi - activeAoiBox.min_x_mi)} ×{' '}
                    {Math.round(activeAoiBox.max_y_mi - activeAoiBox.min_y_mi)} mi
                  </text>
                </g>
              )}

              {/* Active Point Query Survey Reticle */}
              {queryPoint && (
                <g pointerEvents="none">
                  <circle
                    cx={queryPoint.x}
                    cy={-queryPoint.y}
                    r={viewBox.w * 0.028}
                    fill="#155E63"
                    fillOpacity="0.12"
                    stroke="#155E63"
                    strokeWidth={strokeUnit * 1.1}
                    strokeDasharray={`${strokeUnit * 4} ${strokeUnit * 3}`}
                  />
                  <line
                    x1={queryPoint.x - strokeUnit * 12}
                    y1={-queryPoint.y}
                    x2={queryPoint.x + strokeUnit * 12}
                    y2={-queryPoint.y}
                    stroke="#992626"
                    strokeWidth={strokeUnit * 1.8}
                  />
                  <line
                    x1={queryPoint.x}
                    y1={-queryPoint.y - strokeUnit * 12}
                    x2={queryPoint.x}
                    y2={-queryPoint.y + strokeUnit * 12}
                    stroke="#992626"
                    strokeWidth={strokeUnit * 1.8}
                  />
                  <circle
                    cx={queryPoint.x}
                    cy={-queryPoint.y}
                    r={strokeUnit * 4}
                    fill="#992626"
                    stroke="#FFFFFF"
                    strokeWidth={strokeUnit * 1.2}
                  />
                </g>
              )}

              {/* Measure Caliper Line */}
              {measurePts.length >= 1 && (
                <g pointerEvents="none">
                  {measurePts.map((pt, idx) => (
                    <circle
                      key={idx}
                      cx={pt.x}
                      cy={-pt.y}
                      r={strokeUnit * 4.2}
                      fill="#8C4F0E"
                      stroke="#FFFFFF"
                      strokeWidth={strokeUnit * 1.2}
                    />
                  ))}
                  {measurePts.length === 2 && measurement && (
                    <>
                      <line
                        x1={measurePts[0].x}
                        y1={-measurePts[0].y}
                        x2={measurePts[1].x}
                        y2={-measurePts[1].y}
                        stroke="#8C4F0E"
                        strokeWidth={strokeUnit * 2.2}
                        strokeDasharray={`${strokeUnit * 6} ${strokeUnit * 4}`}
                      />
                      <text
                        x={(measurePts[0].x + measurePts[1].x) / 2}
                        y={-(measurePts[0].y + measurePts[1].y) / 2 - strokeUnit * 8}
                        textAnchor="middle"
                        fill="#8C4F0E"
                        stroke="#FFFFFF"
                        strokeWidth={strokeUnit * 3}
                        paintOrder="stroke"
                        fontSize={fontUnit * 0.95}
                        fontWeight={700}
                        fontFamily="var(--font-mono)"
                      >
                        {Math.round(measurement.miles).toLocaleString()} mi ({Math.round(measurement.km).toLocaleString()} km) ·{' '}
                        {Math.round(measurement.bearingDeg)}° {measurement.cardinal}
                      </text>
                    </>
                  )}
                </g>
              )}
            </svg>

            {/* Floating Compass Rose & Dynamic Graphic Scale Bar Overlay */}
            <div className="atlas-compass-badge" aria-hidden="true">
              <Compass size={16} strokeWidth={1.75} />
              <span className="mono">N ↑</span>
            </div>

            <div className="atlas-scale-overlay" aria-hidden="true">
              <div className="atlas-scale-bar-label mono">
                0 — {formatScaleTick(activeScaleMiles / 2)} — {formatScaleDistance(activeScaleMiles)}
              </div>
              <div className="atlas-scale-bar-track" style={{ width: `${scaleBarWidthPx}px` }}>
                <span className="atlas-scale-seg dark" />
                <span className="atlas-scale-seg light" />
                <span className="atlas-scale-seg dark" />
                <span className="atlas-scale-seg light" />
              </div>
            </div>
          </div>

          {/* Bottom USGS Telemetry Strip */}
          <div className="atlas-telemetry-bar">
            <div className="atlas-telemetry-item">
              <span className="atlas-telemetry-key">Cursor DMS</span>
              <span className="mono">{cursorTelemetry ? cursorTelemetry.dms : 'Move cursor over map'}</span>
            </div>
            <div className="atlas-telemetry-item">
              <span className="atlas-telemetry-key">PCRS-1 Miles</span>
              <span className="mono">{cursorTelemetry ? cursorTelemetry.miles : '—'}</span>
            </div>
            <div className="atlas-telemetry-item">
              <span className="atlas-telemetry-key">Survey Quad</span>
              <span className="mono">{cursorTelemetry ? cursorTelemetry.quad : '—'}</span>
            </div>
            <div className="atlas-telemetry-item">
              <span className="atlas-telemetry-key">View Scale</span>
              <span className="mono">{repScale}</span>
            </div>
            {measurement && (
              <div className="atlas-telemetry-item atlas-telemetry-measure">
                <span className="atlas-telemetry-key">Travel Time</span>
                <span className="mono">
                  Foot {measurement.daysFoot.toFixed(1)}d · Horse {measurement.daysHorse.toFixed(1)}d · Ship {measurement.daysShip.toFixed(1)}d
                </span>
              </div>
            )}
          </div>
        </div>

        {/* Right Side: USGS TopoView Map Catalog & Query Results Inspector */}
        <aside className="atlas-inspector-col" aria-label="Aggregated map query results">
          {/* Inspector Sub-Tabs */}
          <div className="atlas-tab-bar" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={inspectorTab === 'spatial'}
              className={`atlas-tab-btn${inspectorTab === 'spatial' ? ' active' : ''}`}
              onClick={() => setInspectorTab('spatial')}
            >
              <MapPin size={13} /> Spatial Maps ({rankedMatches.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={inspectorTab === 'planar'}
              className={`atlas-tab-btn${inspectorTab === 'planar' ? ' active' : ''}`}
              onClick={() => setInspectorTab('planar')}
            >
              <Sparkles size={13} /> Planar ({planarMaps.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={inspectorTab === 'datum'}
              className={`atlas-tab-btn${inspectorTab === 'datum' ? ' active' : ''}`}
              onClick={() => setInspectorTab('datum')}
            >
              <Compass size={13} /> PCRS-1 Datum
            </button>
          </div>

          {inspectorTab === 'spatial' && (
            <>
              {/* Active Spatial Query Banner */}
              <div className="atlas-query-banner">
                {queryPoint ? (
                  <>
                    <div className="atlas-query-banner-text">
                      <strong>Point Query:</strong>{' '}
                      <span className="mono">{formatCoords(queryPoint.x, queryPoint.y).dms}</span>{' '}
                      <span className="badge mono">{computeQuadCode(queryPoint.x, queryPoint.y)}</span>
                    </div>
                    <button type="button" className="btn btn-sm" onClick={clearSpatialQuery}>
                      <X size={12} /> Reset
                    </button>
                  </>
                ) : queryArea ? (
                  <>
                    <div className="atlas-query-banner-text">
                      <strong>
                        {selectedRegionSlug
                          ? atlas.regions.find((r) => r.slug === selectedRegionSlug)?.name ?? 'Region'
                          : 'Highlighted Area'}
                        :
                      </strong>{' '}
                      <span className="mono">
                        {Math.round(queryArea.max_x_mi - queryArea.min_x_mi)} ×{' '}
                        {Math.round(queryArea.max_y_mi - queryArea.min_y_mi)} mi (
                        {Math.round(bboxAreaSqMi(queryArea)).toLocaleString()} sq mi)
                      </span>
                    </div>
                    <button type="button" className="btn btn-sm" onClick={clearSpatialQuery}>
                      <X size={12} /> Reset
                    </button>
                  </>
                ) : (
                  <div className="atlas-query-banner-text">
                    Click any point or drag a highlight box on the map to filter{' '}
                    <strong>{spatialMaps.length}</strong> georeferenced Palladium World maps.
                  </div>
                )}
              </div>

              {/* Filter Strip */}
              <div className="atlas-filters">
                {!hasMapImages && (
                  <div className="atlas-local-plates-note">
                    Scanned book map plates (292 maps) are served on the local app server for copyright protection;
                    static mode shows interactive PCRS-1 footprints and citations.
                  </div>
                )}
                <div className="search-input-wrap">
                  <Search size={14} className="search-input-icon" aria-hidden="true" />
                  <input
                    type="search"
                    className="input-field"
                    value={searchQ}
                    onChange={(e) => setSearchQ(e.target.value)}
                    placeholder="Filter maps by title, city, book, or quad…"
                    aria-label="Filter maps"
                  />
                </div>
                <div className="atlas-filter-row">
                  <select
                    className="select-field"
                    value={tierFilter}
                    onChange={(e) => setTierFilter(e.target.value)}
                    aria-label="Filter by scale tier"
                  >
                    <option value="all">All Scale Tiers</option>
                    <option value="city_town">City / Town ({atlas.summary.by_scale_tier.city_town ?? 0})</option>
                    <option value="dungeon_interior">Dungeon / Floor Plan ({atlas.summary.by_scale_tier.dungeon_interior ?? 0})</option>
                    <option value="local_area">Local Area / Island ({atlas.summary.by_scale_tier.local_area ?? 0})</option>
                    <option value="regional">Regional / Kingdom ({atlas.summary.by_scale_tier.regional ?? 0})</option>
                    <option value="world">Known World ({atlas.summary.by_scale_tier.world ?? 0})</option>
                  </select>
                  <select
                    className="select-field"
                    value={bookFilter}
                    onChange={(e) => setBookFilter(e.target.value)}
                    aria-label="Filter by source book"
                  >
                    <option value="all">All {availableBooks.length} Source Books</option>
                    {availableBooks.map(([code, title]) => (
                      <option key={code} value={code}>
                        {code} — {title}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="atlas-toggle-row">
                  <label className="atlas-check-label">
                    <input
                      type="checkbox"
                      checked={includeWorldMaps}
                      onChange={(e) => setIncludeWorldMaps(e.target.checked)}
                    />
                    Include full-world maps
                  </label>
                  <label className="atlas-check-label">
                    <input
                      type="checkbox"
                      checked={editionOverride === 'all'}
                      onChange={(e) => setEditionOverride(e.target.checked ? 'all' : 'global')}
                    />
                    All editions ({editionOverride === 'all' ? '1e + 2e' : edition})
                  </label>
                </div>
              </div>

              {/* Ranked Map Results List */}
              <div className="atlas-results-list">
                {rankedMatches.length === 0 ? (
                  <div className="empty-state" style={{ padding: '28px 16px' }}>
                    <p>No maps intersect this query location with the current filters.</p>
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      onClick={() => {
                        clearSpatialQuery();
                        setTierFilter('all');
                        setBookFilter('all');
                        setSearchQ('');
                        setIncludeWorldMaps(true);
                      }}
                    >
                      Reset Filters & Query
                    </button>
                  </div>
                ) : (
                  rankedMatches.map(({ map, relation }) => {
                    const meta = TIER_META[map.scale_tier] ?? TIER_META.regional;
                    const isSel = selectedMap?.slug === map.slug;
                    const coords = formatCoords(map.center_x_mi, map.center_y_mi);
                    return (
                      <article
                        key={map.slug}
                        className={`atlas-map-card${isSel ? ' selected' : ''}`}
                        onMouseEnter={() => setHoveredMapSlug(map.slug)}
                        onMouseLeave={() => setHoveredMapSlug((cur) => (cur === map.slug ? null : cur))}
                      >
                        <div className="atlas-map-card-row">
                          {hasMapImages && (
                            <button
                              type="button"
                              className="atlas-map-thumb-btn"
                              onClick={() => {
                                setSelectedMapSlug(map.slug);
                                onSelectSlug(map.slug, { label: map.title });
                                setLightboxMapSlug(map.slug);
                              }}
                              title={`Inspect full map plate: ${map.title}`}
                            >
                              <img
                                src={getMapImageUrl(map.slug, 'thumb')}
                                alt={map.title}
                                className="atlas-map-thumb-img"
                                loading="lazy"
                                decoding="async"
                              />
                            </button>
                          )}
                          <div className="atlas-map-card-main">
                            <div className="atlas-map-card-top">
                              <button
                                type="button"
                                className="atlas-map-title-btn"
                                onClick={() => {
                                  setSelectedMapSlug(map.slug);
                                  onSelectSlug(map.slug, { label: map.title });
                                  focusBox(map);
                                }}
                              >
                                {map.title}
                              </button>
                              <span
                                className="atlas-tier-pill"
                                style={{ borderColor: meta.color, color: meta.color }}
                              >
                                {meta.short}
                              </span>
                            </div>

                            <div className="atlas-map-meta">
                              <span className="mono">{map.book_code}</span>
                              <span>{map.book_short_title}</span>
                              <span className="mono">PDF p.{map.src_pdf_page}</span>
                              {map.printed_page !== null && <span className="mono">Pr. p.{map.printed_page}</span>}
                              <CitationBadge
                                masterId={map.master_ref}
                                masterPage={map.master_page}
                                bookCode={map.book_code}
                                printedPage={map.printed_page}
                                onOpenPage={onOpenPage}
                              />
                            </div>

                            <div className="atlas-map-coords">
                              <span className="badge mono">{map.quad_code}</span>
                              <span className="mono">{coords.dms}</span>
                              {(queryPoint || queryArea) && (
                                <span className="badge badge-prussian">{RELATION_LABELS[relation]}</span>
                              )}
                              {map.is_color && <span className="badge badge-verified">Color</span>}
                            </div>
                          </div>
                        </div>

                        {map.printed_scale_text && (
                          <div className="atlas-map-scale mono">Scale: {map.printed_scale_text}</div>
                        )}

                        {map.locations.length > 0 && (
                          <div className="atlas-loc-chips">
                            {map.locations.slice(0, 5).map((loc) => (
                              <button
                                key={loc.slug}
                                type="button"
                                className="atlas-loc-chip"
                                onClick={() => onNavigateEntity('locations', loc.slug, loc.name)}
                                title={`Open Gazetteer entry: ${loc.name}`}
                              >
                                <BookOpen size={11} /> {loc.name}
                              </button>
                            ))}
                          </div>
                        )}

                        {isSel && (
                          <div className="atlas-map-detail-box">
                            {hasMapImages && (
                              <button
                                type="button"
                                className="atlas-detail-plate-preview"
                                onClick={() => setLightboxMapSlug(map.slug)}
                                title="Click to open zoomable full-resolution map plate"
                              >
                                <img
                                  src={getMapImageUrl(map.slug, 'thumb')}
                                  alt={`Preview of ${map.title}`}
                                  loading="lazy"
                                  decoding="async"
                                />
                                <span className="atlas-detail-plate-cta">
                                  <Eye size={13} /> Inspect Full Map Plate
                                </span>
                              </button>
                            )}
                            <div className="atlas-detail-kv mono">
                              <span>
                                Bounds: {formatDMS(map.min_y_mi, 'lat')}..{formatDMS(map.max_y_mi, 'lat')} ·{' '}
                                {formatDMS(map.min_x_mi, 'lon')}..{formatDMS(map.max_x_mi, 'lon')}
                              </span>
                              <span>Region: {map.region_name}</span>
                              <span>Anchor: {map.coord_confidence.replace(/_/g, ' ')}</span>
                            </div>
                            <p className="atlas-excerpt">{map.raw_excerpt}</p>
                            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                              {hasMapImages && (
                                <button
                                  type="button"
                                  className="btn btn-sm btn-primary"
                                  onClick={() => setLightboxMapSlug(map.slug)}
                                >
                                  <Eye size={13} /> View Full Map
                                </button>
                              )}
                              {hasMapImages && map.scale_tier !== 'extradimensional' && (
                                <button
                                  type="button"
                                  className={`btn btn-sm${overlaySelectedMap ? ' btn-primary' : ''}`}
                                  onClick={() => {
                                    setOverlaySelectedMap((v) => !v);
                                    focusBox(map);
                                  }}
                                  title="Project this map plate directly onto its footprint on the 2D world map"
                                >
                                  <Layers size={13} /> {overlaySelectedMap ? 'Hide Overlay' : 'Overlay on World'}
                                </button>
                              )}
                              {hasMapImages && overlaySelectedMap && (
                                <input
                                  type="range"
                                  min={20}
                                  max={100}
                                  value={Math.round(overlayOpacity * 100)}
                                  onChange={(e) => setOverlayOpacity(Number(e.target.value) / 100)}
                                  aria-label="Map overlay opacity"
                                  title={`Overlay opacity: ${Math.round(overlayOpacity * 100)}%`}
                                  className="atlas-opacity-slider"
                                />
                              )}
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => focusBox(map)}
                              >
                                Zoom to Footprint
                              </button>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => onOpenPage(map.master_ref)}
                              >
                                Source Text {map.master_ref}
                              </button>
                            </div>
                          </div>
                        )}
                      </article>
                    );
                  })
                )}
              </div>
            </>
          )}

          {inspectorTab === 'planar' && (
            <div className="atlas-results-list" style={{ padding: 12 }}>
              <p className="atlas-datum-note">
                Extra-dimensional realms cataloged in <strong>Book 12: Library of Bletherad (B18)</strong> lie outside
                the material Palladium World plane and are indexed separately so they never collide with overland spatial queries.
              </p>
              {planarMaps.map((map) => (
                <article key={map.slug} className="atlas-map-card">
                  <div className="atlas-map-card-row">
                    {hasMapImages && (
                      <button
                        type="button"
                        className="atlas-map-thumb-btn"
                        onClick={() => setLightboxMapSlug(map.slug)}
                        title={`Inspect full map plate: ${map.title}`}
                      >
                        <img
                          src={getMapImageUrl(map.slug, 'thumb')}
                          alt={map.title}
                          className="atlas-map-thumb-img"
                          loading="lazy"
                          decoding="async"
                        />
                      </button>
                    )}
                    <div className="atlas-map-card-main">
                      <div className="atlas-map-card-top">
                        <button
                          type="button"
                          className="atlas-map-title-btn"
                          onClick={() => hasMapImages && setLightboxMapSlug(map.slug)}
                        >
                          {map.title}
                        </button>
                        <span className="atlas-tier-pill" style={{ borderColor: '#6E4A8C', color: '#6E4A8C' }}>
                          Planar
                        </span>
                      </div>
                      <div className="atlas-map-meta">
                        <span className="mono">{map.book_code}</span>
                        <span>{map.book_short_title}</span>
                        <span className="mono">PDF p.{map.src_pdf_page}</span>
                        <CitationBadge
                          masterId={map.master_ref}
                          masterPage={map.master_page}
                          bookCode={map.book_code}
                          printedPage={map.printed_page}
                          onOpenPage={onOpenPage}
                        />
                      </div>
                    </div>
                  </div>
                  <p className="atlas-excerpt">{map.raw_excerpt}</p>
                </article>
              ))}
            </div>
          )}

          {inspectorTab === 'datum' && (
            <div className="atlas-results-list" style={{ padding: 14 }}>
              <h2 className="panel-title" style={{ marginBottom: 8 }}>
                PCRS-1 — Tristine Meridian &amp; Parallel Grid
              </h2>
              <p className="atlas-datum-note">
                A fictional USGS-style cartographic coordinate system calibrated directly to the printed scale bars and
                canonical distances of the Palladium Fantasy RPG corpus.
              </p>
              <dl className="atlas-datum-dl">
                <dt>Angular / Linear Parity</dt>
                <dd className="mono">1° = 60 Palladium Miles · 1&apos; (arcminute) = 1.0 mi (1.609 km)</dd>
                <dt>Origin (0°00&apos;N, 0°00&apos;E)</dt>
                <dd>Lopan–Scarlet Sea Axis (Prime Meridian through Bizantium, Wolfen Heartlands, Lopan &amp; Old Kingdom)</dd>
                <dt>Known World Span</dt>
                <dd className="mono">3,600 mi E–W (30°W..30°E) × 4,200 mi N–S (30°S..40°N)</dd>
                <dt>Survey Quadrangles</dt>
                <dd className="mono">5° × 5° (300 × 300 mi) USGS-style tiles (e.g. Q-N10-E05)</dd>
                <dt>Canonical Scale Anchors</dt>
                <dd>
                  • Known World Scale Bar 0–200–400–600 mi (B01 p.287, B25 p.7, B27 p.244)<br />
                  • Western Empire ~1,200 mi west-to-east (B14 p.12)<br />
                  • Great Ice Shelf 800 mi north of Bizantium, 1,200 × 380 mi (B25 p.78)
                </dd>
                <dt>Travel Speed Caliper</dt>
                <dd className="mono">On Foot: 24 mi/day · Horseback: 48 mi/day · Sailing Ship: 96 mi/day</dd>
              </dl>
            </div>
          )}
        </aside>
      </div>

      {lightboxMap && hasMapImages && (
        <MapPlateLightbox
          map={lightboxMap}
          index={lightboxIdx >= 0 ? lightboxIdx : 0}
          total={lightboxIdx >= 0 ? activeLightboxPool.length : 1}
          onClose={() => setLightboxMapSlug(null)}
          onPrev={
            lightboxIdx > 0
              ? () => {
                  const prevMap = activeLightboxPool[lightboxIdx - 1];
                  setLightboxMapSlug(prevMap.slug);
                  setSelectedMapSlug(prevMap.slug);
                }
              : undefined
          }
          onNext={
            lightboxIdx >= 0 && lightboxIdx < activeLightboxPool.length - 1
              ? () => {
                  const nextMap = activeLightboxPool[lightboxIdx + 1];
                  setLightboxMapSlug(nextMap.slug);
                  setSelectedMapSlug(nextMap.slug);
                }
              : undefined
          }
          onOpenPage={onOpenPage}
        />
      )}
    </div>
  );
}
