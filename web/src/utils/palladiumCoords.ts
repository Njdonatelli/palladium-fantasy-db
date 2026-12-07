/**
 * Deep module for the Palladium Cartographic Reference System (PCRS-1) and USGS-style
 * spatial querying across aggregated Palladium Fantasy maps.
 *
 * Coordinate Datum (PCRS-1 — Tristine Meridian & Parallel Grid):
 *   - Linear unit: Palladium Miles (mi), 1 mi = 1.60934 km.
 *   - Angular scale: 60 Palladium Miles = 1° (1 arcminute = 1 Palladium Mile).
 *   - Origin (0°00'N, 0°00'E) = (0 mi E, 0 mi N): Lopan–Scarlet Axis.
 *   - Known World extent: X in [-1800, +1800] mi (30°W..30°E, 3,600 mi E–W),
 *     Y in [-1800, +2400] mi (30°S..40°N, 4,200 mi N–S, including Great Ice Shelf).
 *   - Survey Quadrangles: 5° × 5° (300 mi × 300 mi) USGS-style grid (Q-N10-E05, etc.).
 *
 * Invariants:
 *   - Pure, deterministic math with zero DOM or network dependencies.
 *   - Extra-dimensional maps (scale_tier === 'extradimensional') never falsely match
 *     overland spatial queries unless explicitly requested via includeExtradimensional.
 */

export const PCRS_DATUM_NAME = 'PCRS-1 (Tristine Meridian & Parallel Grid)';
export const MILES_PER_DEGREE = 60;
export const KM_PER_MILE = 1.60934;
export const QUAD_SIZE_DEG = 5;
export const QUAD_SIZE_MI = QUAD_SIZE_DEG * MILES_PER_DEGREE; // 300 mi

export interface BBox {
  min_x_mi: number;
  min_y_mi: number;
  max_x_mi: number;
  max_y_mi: number;
}

export const WORLD_BOUNDS: Readonly<BBox> = {
  min_x_mi: -1800,
  min_y_mi: -1800,
  max_x_mi: 1800,
  max_y_mi: 2400,
};

export const CORE_CONTINENT_BOUNDS: Readonly<BBox> = {
  min_x_mi: -1650,
  min_y_mi: -1500,
  max_x_mi: 1650,
  max_y_mi: 1380,
};

export const TRAVEL_RATES_MI_PER_DAY = {
  foot: 24,
  horse: 48,
  ship: 96,
} as const;

export type MapScaleTier =
  | 'world'
  | 'regional'
  | 'local_area'
  | 'city_town'
  | 'dungeon_interior'
  | 'extradimensional';

export interface SpatialMapLike extends BBox {
  slug: string;
  title: string;
  book_code: string;
  edition: string;
  scale_tier: MapScaleTier | string;
  region_slug: string;
  center_x_mi: number;
  center_y_mi: number;
  is_color?: number | boolean;
}

export interface SpatialQueryOptions {
  /** Extra capture radius in miles for point queries so tight city/dungeon footprints are clickable when zoomed out. */
  pointToleranceMi?: number;
  /** Filter to specific scale tiers (empty/undefined = all spatial tiers). */
  scaleTiers?: ReadonlyArray<string>;
  /** Filter by book code (e.g. 'B06'). */
  bookCode?: string;
  /** Filter by edition ('2e' | '1e' | 'all'). */
  edition?: string;
  /** Whether to include scale_tier === 'world' maps in point/area hits (default true). */
  includeWorldMaps?: boolean;
  /** Whether to include scale_tier === 'extradimensional' (default false for spatial queries). */
  includeExtradimensional?: boolean;
}

export interface RankedMapMatch<T extends SpatialMapLike = SpatialMapLike> {
  map: T;
  relation: 'contains_point' | 'near_point' | 'inside_aoi' | 'overlaps_aoi' | 'encloses_aoi';
  distanceToCenterMi: number;
  footprintAreaSqMi: number;
  overlapRatio: number;
}

const TIER_SPECIFICITY_RANK: Readonly<Record<string, number>> = {
  dungeon_interior: 1,
  city_town: 2,
  local_area: 3,
  regional: 4,
  world: 5,
  extradimensional: 6,
};

export function milesToDegrees(miles: number): number {
  return miles / MILES_PER_DEGREE;
}

export function degreesToMiles(degrees: number): number {
  return degrees * MILES_PER_DEGREE;
}

export function formatDMS(miles: number, axis: 'lat' | 'lon'): string {
  if (!Number.isFinite(miles)) return '—';
  const hemi = axis === 'lat' ? (miles >= 0 ? 'N' : 'S') : miles >= 0 ? 'E' : 'W';
  const totalMinutes = Math.round(Math.abs(miles)); // 1 arcminute == 1 Palladium Mile
  const deg = Math.floor(totalMinutes / 60);
  const min = totalMinutes % 60;
  return `${String(deg).padStart(2, '0')}°${String(min).padStart(2, '0')}'${hemi}`;
}

export function computeQuadCode(xMi: number, yMi: number, scaleTier?: string): string {
  if (scaleTier === 'extradimensional') return 'Q-PLANAR';
  if (scaleTier === 'world') return 'Q-WORLD';
  if (!Number.isFinite(xMi) || !Number.isFinite(yMi)) return 'Q-UNK';
  const latDeg = Math.floor(milesToDegrees(yMi) / QUAD_SIZE_DEG) * QUAD_SIZE_DEG;
  const lonDeg = Math.floor(milesToDegrees(xMi) / QUAD_SIZE_DEG) * QUAD_SIZE_DEG;
  const ns = latDeg >= 0 ? 'N' : 'S';
  const ew = lonDeg >= 0 ? 'E' : 'W';
  return `Q-${ns}${String(Math.abs(latDeg)).padStart(2, '0')}-${ew}${String(Math.abs(lonDeg)).padStart(2, '0')}`;
}

export function formatCoords(xMi: number, yMi: number): {
  dms: string;
  latDms: string;
  lonDms: string;
  miles: string;
  km: string;
  quad: string;
} {
  const latDms = formatDMS(yMi, 'lat');
  const lonDms = formatDMS(xMi, 'lon');
  const xSign = xMi >= 0 ? '+' : '';
  const ySign = yMi >= 0 ? '+' : '';
  const xKm = Math.round(xMi * KM_PER_MILE);
  const yKm = Math.round(yMi * KM_PER_MILE);
  return {
    dms: `${latDms}, ${lonDms}`,
    latDms,
    lonDms,
    miles: `${xSign}${Math.round(xMi)} mi E, ${ySign}${Math.round(yMi)} mi N`,
    km: `${xKm >= 0 ? '+' : ''}${xKm} km E, ${yKm >= 0 ? '+' : ''}${yKm} km N`,
    quad: computeQuadCode(xMi, yMi),
  };
}

export function normalizeBBox(box: BBox): BBox {
  return {
    min_x_mi: Math.min(box.min_x_mi, box.max_x_mi),
    min_y_mi: Math.min(box.min_y_mi, box.max_y_mi),
    max_x_mi: Math.max(box.min_x_mi, box.max_x_mi),
    max_y_mi: Math.max(box.min_y_mi, box.max_y_mi),
  };
}

export function bboxAreaSqMi(box: BBox): number {
  const w = Math.max(0, box.max_x_mi - box.min_x_mi);
  const h = Math.max(0, box.max_y_mi - box.min_y_mi);
  return w * h;
}

export function pointInBBox(xMi: number, yMi: number, box: BBox, toleranceMi = 0): boolean {
  const tol = Math.max(0, toleranceMi);
  return (
    xMi >= box.min_x_mi - tol &&
    xMi <= box.max_x_mi + tol &&
    yMi >= box.min_y_mi - tol &&
    yMi <= box.max_y_mi + tol
  );
}

export function bboxIntersects(a: BBox, b: BBox): boolean {
  return (
    a.min_x_mi <= b.max_x_mi &&
    a.max_x_mi >= b.min_x_mi &&
    a.min_y_mi <= b.max_y_mi &&
    a.max_y_mi >= b.min_y_mi
  );
}

export function bboxContains(outer: BBox, inner: BBox): boolean {
  return (
    outer.min_x_mi <= inner.min_x_mi &&
    outer.max_x_mi >= inner.max_x_mi &&
    outer.min_y_mi <= inner.min_y_mi &&
    outer.max_y_mi >= inner.max_y_mi
  );
}

export function bboxIntersectionArea(a: BBox, b: BBox): number {
  const ix0 = Math.max(a.min_x_mi, b.min_x_mi);
  const ix1 = Math.min(a.max_x_mi, b.max_x_mi);
  const iy0 = Math.max(a.min_y_mi, b.min_y_mi);
  const iy1 = Math.min(a.max_y_mi, b.max_y_mi);
  if (ix1 < ix0 || iy1 < iy0) return 0;
  return (ix1 - ix0) * (iy1 - iy0);
}

export function distanceBetweenMiles(
  ax: number,
  ay: number,
  bx: number,
  by: number,
): {
  miles: number;
  km: number;
  bearingDeg: number;
  cardinal: string;
  daysFoot: number;
  daysHorse: number;
  daysShip: number;
} {
  const dx = bx - ax;
  const dy = by - ay;
  const miles = Math.hypot(dx, dy);
  const km = miles * KM_PER_MILE;
  // Compass bearing: 0° = North (+Y), 90° = East (+X)
  const rad = Math.atan2(dx, dy);
  const bearingDeg = ((rad * 180) / Math.PI + 360) % 360;
  const dirs = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  const cardinal = dirs[Math.round(bearingDeg / 45) % 8];
  return {
    miles,
    km,
    bearingDeg,
    cardinal,
    daysFoot: miles / TRAVEL_RATES_MI_PER_DAY.foot,
    daysHorse: miles / TRAVEL_RATES_MI_PER_DAY.horse,
    daysShip: miles / TRAVEL_RATES_MI_PER_DAY.ship,
  };
}

function matchesCommonFilters(map: SpatialMapLike, options?: SpatialQueryOptions): boolean {
  if (!options) return map.scale_tier !== 'extradimensional';
  if (map.scale_tier === 'extradimensional' && !options.includeExtradimensional) return false;
  if (map.scale_tier === 'world' && options.includeWorldMaps === false) return false;
  if (options.scaleTiers && options.scaleTiers.length > 0 && !options.scaleTiers.includes(map.scale_tier)) {
    return false;
  }
  if (options.bookCode && map.book_code !== options.bookCode) return false;
  if (options.edition && options.edition !== 'all') {
    const ed = (map.edition || '').toLowerCase();
    if (options.edition === '2e' && ed !== '2e') return false;
    if (options.edition === '1e' && ed !== '1e' && ed !== '1e_revised') return false;
  }
  return true;
}

/**
 * USGS-style Point Query: find all maps covering (xMi, yMi), ranked most specific first.
 */
export function queryMapsByPoint<T extends SpatialMapLike>(
  maps: ReadonlyArray<T>,
  xMi: number,
  yMi: number,
  options?: SpatialQueryOptions,
): Array<RankedMapMatch<T>> {
  const tol = Math.max(0, options?.pointToleranceMi ?? 25);
  const hits: Array<RankedMapMatch<T>> = [];

  for (const map of maps) {
    if (!matchesCommonFilters(map, options)) continue;
    const exact = pointInBBox(xMi, yMi, map, 0);
    // Apply click-capture tolerance only for tight local/city/dungeon footprints so distant regions don't bleed in
    const isTight =
      map.scale_tier === 'dungeon_interior' ||
      map.scale_tier === 'city_town' ||
      map.scale_tier === 'local_area';
    const near = !exact && isTight && pointInBBox(xMi, yMi, map, tol);
    if (!exact && !near) continue;

    const dist = Math.hypot(map.center_x_mi - xMi, map.center_y_mi - yMi);
    hits.push({
      map,
      relation: exact ? 'contains_point' : 'near_point',
      distanceToCenterMi: dist,
      footprintAreaSqMi: bboxAreaSqMi(map),
      overlapRatio: 1,
    });
  }

  hits.sort((a, b) => {
    const rankDiff =
      (TIER_SPECIFICITY_RANK[a.map.scale_tier] ?? 9) -
      (TIER_SPECIFICITY_RANK[b.map.scale_tier] ?? 9);
    if (rankDiff !== 0) return rankDiff;
    if (a.relation !== b.relation) return a.relation === 'contains_point' ? -1 : 1;
    if (Math.abs(a.footprintAreaSqMi - b.footprintAreaSqMi) > 1e-3) {
      return a.footprintAreaSqMi - b.footprintAreaSqMi;
    }
    if (Math.abs(a.distanceToCenterMi - b.distanceToCenterMi) > 1e-3) {
      return a.distanceToCenterMi - b.distanceToCenterMi;
    }
    return a.map.title.localeCompare(b.map.title);
  });

  return hits;
}

/**
 * USGS-style Area Highlight Query: find all maps intersecting or falling inside the highlighted AOI box.
 */
export function queryMapsByArea<T extends SpatialMapLike>(
  maps: ReadonlyArray<T>,
  rawAoi: BBox,
  options?: SpatialQueryOptions,
): Array<RankedMapMatch<T>> {
  const aoi = normalizeBBox(rawAoi);
  const aoiCx = (aoi.min_x_mi + aoi.max_x_mi) / 2;
  const aoiCy = (aoi.min_y_mi + aoi.max_y_mi) / 2;
  const aoiArea = Math.max(1, bboxAreaSqMi(aoi));
  const hits: Array<RankedMapMatch<T>> = [];

  for (const map of maps) {
    if (!matchesCommonFilters(map, options)) continue;
    if (!bboxIntersects(aoi, map)) continue;

    const mapArea = bboxAreaSqMi(map);
    const interArea = bboxIntersectionArea(aoi, map);
    let relation: RankedMapMatch<T>['relation'] = 'overlaps_aoi';
    if (bboxContains(aoi, map)) {
      relation = 'inside_aoi';
    } else if (bboxContains(map, aoi)) {
      relation = 'encloses_aoi';
    }

    const overlapRatio = mapArea > 0 ? Math.min(1, interArea / Math.min(aoiArea, mapArea)) : 1;
    const dist = Math.hypot(map.center_x_mi - aoiCx, map.center_y_mi - aoiCy);
    hits.push({
      map,
      relation,
      distanceToCenterMi: dist,
      footprintAreaSqMi: mapArea,
      overlapRatio,
    });
  }

  const relOrder: Record<RankedMapMatch<T>['relation'], number> = {
    inside_aoi: 1,
    overlaps_aoi: 2,
    encloses_aoi: 3,
    contains_point: 1,
    near_point: 2,
  };

  hits.sort((a, b) => {
    const rDiff = relOrder[a.relation] - relOrder[b.relation];
    if (rDiff !== 0) return rDiff;
    const tierDiff =
      (TIER_SPECIFICITY_RANK[a.map.scale_tier] ?? 9) -
      (TIER_SPECIFICITY_RANK[b.map.scale_tier] ?? 9);
    if (tierDiff !== 0) return tierDiff;
    if (Math.abs(a.footprintAreaSqMi - b.footprintAreaSqMi) > 1e-3) {
      return a.footprintAreaSqMi - b.footprintAreaSqMi;
    }
    return a.map.title.localeCompare(b.map.title);
  });

  return hits;
}

/**
 * Compute USGS-style representative scale string (e.g. "1:4,000,000") given miles across viewport.
 * Assumes ~96 CSS pixels per inch (1 mile = 63,360 inches).
 */
export function computeRepresentativeScale(viewportWidthMiles: number, viewportWidthPx: number): string {
  if (!Number.isFinite(viewportWidthMiles) || !Number.isFinite(viewportWidthPx) || viewportWidthPx <= 0) {
    return '1:10,000,000';
  }
  const inchesOnScreen = viewportWidthPx / 96;
  const inchesInWorld = Math.max(0.01, viewportWidthMiles) * 63360;
  const rawRatio = inchesInWorld / Math.max(0.1, inchesOnScreen);
  // Snap to clean cartographic rounding
  const mag = Math.pow(10, Math.max(0, Math.floor(Math.log10(rawRatio)) - 1));
  const rounded = Math.max(1000, Math.round(rawRatio / mag) * mag);
  return `1:${rounded.toLocaleString('en-US')}`;
}
