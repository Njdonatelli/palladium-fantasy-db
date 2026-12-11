import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { CompendiumStore, StoreError } from './compendium_store.ts';

const SERVER_DIR = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_VISUAL_PAGES_PATH = path.resolve(SERVER_DIR, '..', 'data', 'staging', 'visual_pages.json');
const DEFAULT_MAP_IMAGES_DIR = path.resolve(SERVER_DIR, '..', 'data', 'map_images');
const SAFE_IMAGE_ID_RE = /^[a-z0-9-]+$/;

export interface CompendiumServerOptions {
  store: CompendiumStore;
  webDistDir?: string;
  visualPagesPath?: string;
  mapImagesDir?: string;
  logger?: (message: string, err?: unknown) => void;
}

const MAX_STATIC_FILE_BYTES = 16 * 1024 * 1024;

const SECURITY_HEADERS: Readonly<Record<string, string>> = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Resource-Policy': 'same-origin',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
  'Content-Security-Policy':
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
};

const MIME_TYPES: Readonly<Record<string, string>> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.ico': 'image/x-icon',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.txt': 'text/plain; charset=utf-8',
};

function applySecurityHeaders(res: http.ServerResponse): void {
  for (const [k, v] of Object.entries(SECURITY_HEADERS)) {
    res.setHeader(k, v);
  }
}

function sendJson(
  res: http.ServerResponse,
  status: number,
  payload: unknown,
  headOnly: boolean,
  extraHeaders?: Record<string, string>,
): void {
  const body = JSON.stringify(payload);
  applySecurityHeaders(res);
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('Content-Length', Buffer.byteLength(body));
  if (extraHeaders) {
    for (const [k, v] of Object.entries(extraHeaders)) {
      res.setHeader(k, v);
    }
  }
  res.writeHead(status);
  if (headOnly) {
    res.end();
  } else {
    res.end(body);
  }
}

function parseOptionalInt(raw: string | null): number | undefined {
  if (raw === null || raw.trim() === '') return undefined;
  if (!/^-?\d+$/.test(raw.trim())) {
    throw new StoreError(400, 'INVALID_INTEGER', 'Numeric query parameter must be an integer.');
  }
  return Number.parseInt(raw.trim(), 10);
}

function parseOptionalFloat(raw: string | null): number | undefined {
  if (raw === null || raw.trim() === '') return undefined;
  if (!/^-?\d+(?:\.\d+)?$/.test(raw.trim())) {
    throw new StoreError(400, 'INVALID_NUMBER', 'Coordinate query parameter must be a finite number.');
  }
  const n = Number.parseFloat(raw.trim());
  if (!Number.isFinite(n)) {
    throw new StoreError(400, 'INVALID_NUMBER', 'Coordinate query parameter must be a finite number.');
  }
  return n;
}

function parseBoolFlag(params: URLSearchParams, ...keys: string[]): boolean {
  for (const key of keys) {
    const val = params.get(key);
    if (val !== null) {
      const lower = val.trim().toLowerCase();
      if (lower === '1' || lower === 'true' || lower === 'yes') return true;
      if (lower === '0' || lower === 'false' || lower === 'no' || lower === '') return false;
      throw new StoreError(400, 'INVALID_BOOLEAN', `Invalid boolean value for '${key}'.`);
    }
  }
  return false;
}

function decodeSegment(segment: string): string {
  try {
    const decoded = decodeURIComponent(segment);
    if (decoded.includes('\0')) {
      throw new StoreError(400, 'INVALID_PATH', 'Invalid path segment.');
    }
    return decoded;
  } catch (err) {
    if (err instanceof StoreError) throw err;
    throw new StoreError(400, 'INVALID_PATH', 'Malformed URL encoding.');
  }
}

function resolveStaticFile(webDistDir: string, pathname: string): string | null {
  let decodedPath: string;
  try {
    decodedPath = decodeURIComponent(pathname);
  } catch {
    throw new StoreError(400, 'INVALID_PATH', 'Malformed URL encoding.');
  }

  if (decodedPath.includes('\0') || decodedPath.includes('\\')) {
    throw new StoreError(400, 'INVALID_PATH', 'Invalid request path.');
  }

  // Reject any explicit traversal segments before resolving.
  const segments = decodedPath.split('/');
  if (segments.some((s) => s === '..')) {
    throw new StoreError(403, 'FORBIDDEN_PATH', 'Path traversal is not permitted.');
  }

  const rootResolved = path.resolve(webDistDir);
  if (!fs.existsSync(rootResolved)) return null;
  const rootReal = fs.realpathSync(rootResolved);

  const relative = decodedPath.replace(/^\/+/, '');
  const candidate = path.resolve(rootReal, relative || 'index.html');
  if (candidate !== rootReal && !candidate.startsWith(rootReal + path.sep)) {
    throw new StoreError(403, 'FORBIDDEN_PATH', 'Path traversal is not permitted.');
  }

  const verifyRealFile = (filePath: string): string | null => {
    if (!fs.existsSync(filePath)) return null;
    const real = fs.realpathSync(filePath);
    if (real !== rootReal && !real.startsWith(rootReal + path.sep)) {
      throw new StoreError(403, 'FORBIDDEN_PATH', 'Path traversal is not permitted.');
    }
    const stat = fs.statSync(real);
    if (!stat.isFile()) return null;
    if (stat.size > MAX_STATIC_FILE_BYTES) {
      throw new StoreError(413, 'PAYLOAD_TOO_LARGE', 'Static asset exceeds maximum allowed size.');
    }
    return real;
  };

  const direct = verifyRealFile(candidate);
  if (direct) return direct;

  // SPA fallback for client-side routes (paths without a file extension).
  const hasExt = path.extname(relative) !== '';
  if (!hasExt) {
    return verifyRealFile(path.join(rootReal, 'index.html'));
  }

  return null;
}

export function createCompendiumServer(options: CompendiumServerOptions): http.Server {
  const {
    store,
    webDistDir,
    visualPagesPath = DEFAULT_VISUAL_PAGES_PATH,
    mapImagesDir = DEFAULT_MAP_IMAGES_DIR,
    logger,
  } = options;

  const server = http.createServer((req, res) => {
    const method = (req.method ?? 'GET').toUpperCase();
    const headOnly = method === 'HEAD';

    if (method !== 'GET' && method !== 'HEAD') {
      sendJson(
        res,
        405,
        { error: 'Method not allowed', code: 'METHOD_NOT_ALLOWED' },
        false,
        { Allow: 'GET, HEAD' },
      );
      return;
    }

    try {
      const rawUrl = req.url ?? '/';
      // Reject raw traversal tokens before URL normalization can collapse them.
      if (rawUrl.includes('\0') || /(?:^|\/)\.\.(?:\/|\?|#|$)|%2e%2e|%5c/i.test(rawUrl)) {
        sendJson(res, 403, { error: 'Forbidden path', code: 'FORBIDDEN_PATH' }, headOnly);
        return;
      }

      const parsedUrl = new URL(rawUrl, 'http://127.0.0.1');
      const pathname = parsedUrl.pathname;
      const qp = parsedUrl.searchParams;

      if (pathname.startsWith('/api/')) {
        handleApiRoute(pathname, qp, store, res, headOnly, visualPagesPath, mapImagesDir);
        return;
      }

      if (webDistDir) {
        const staticFile = resolveStaticFile(webDistDir, pathname);
        if (staticFile) {
          const ext = path.extname(staticFile).toLowerCase();
          const mime = MIME_TYPES[ext] ?? 'application/octet-stream';
          const content = fs.readFileSync(staticFile);
          applySecurityHeaders(res);
          res.setHeader('Content-Type', mime);
          res.setHeader(
            'Cache-Control',
            ext === '.html' ? 'no-cache' : 'public, max-age=31536000, immutable',
          );
          res.setHeader('Content-Length', content.byteLength);
          res.writeHead(200);
          res.end(headOnly ? undefined : content);
          return;
        }
      }

      sendJson(res, 404, { error: 'Not found', code: 'NOT_FOUND' }, headOnly);
    } catch (err) {
      if (err instanceof StoreError) {
        sendJson(res, err.status, { error: err.message, code: err.code }, headOnly);
        return;
      }
      if (logger) {
        logger('Unhandled request error', err);
      }
      sendJson(res, 500, { error: 'Internal server error', code: 'INTERNAL_ERROR' }, headOnly);
    }
  });

  server.requestTimeout = 30_000;
  server.headersTimeout = 10_000;
  server.keepAliveTimeout = 5_000;

  return server;
}

function readMapImagesMetadata(mapImagesDir: string): {
  available: boolean;
  count: number;
  basemaps: unknown[];
} {
  const manifestPath = path.join(mapImagesDir, 'manifest.json');
  if (!fs.existsSync(manifestPath)) {
    return { available: false, count: 0, basemaps: [] };
  }
  try {
    const parsed = JSON.parse(fs.readFileSync(manifestPath, 'utf-8')) as {
      rendered_images?: number;
      basemaps?: unknown[];
    };
    const count = typeof parsed.rendered_images === 'number' ? parsed.rendered_images : 0;
    const basemaps = Array.isArray(parsed.basemaps) ? parsed.basemaps : [];
    return { available: count > 0 || basemaps.length > 0, count, basemaps };
  } catch {
    return { available: false, count: 0, basemaps: [] };
  }
}

function sendMapWebpFile(
  res: http.ServerResponse,
  mapImagesDir: string,
  subdir: 'thumbs' | 'mid' | 'full' | 'basemaps',
  id: string,
  headOnly: boolean,
): void {
  if (!SAFE_IMAGE_ID_RE.test(id)) {
    throw new StoreError(400, 'INVALID_IMAGE_ID', 'Map image identifier must contain lowercase letters, digits, or hyphens.');
  }
  const rootResolved = path.resolve(mapImagesDir);
  if (!fs.existsSync(rootResolved)) {
    sendJson(res, 404, { error: 'Map images not rendered locally yet', code: 'NOT_FOUND' }, headOnly);
    return;
  }
  const rootReal = fs.realpathSync(rootResolved);
  const target = path.resolve(rootReal, subdir, `${id}.webp`);
  if (!target.startsWith(rootReal + path.sep)) {
    throw new StoreError(403, 'FORBIDDEN_PATH', 'Path traversal is not permitted.');
  }
  if (!fs.existsSync(target)) {
    sendJson(res, 404, { error: 'Map image not found', code: 'NOT_FOUND' }, headOnly);
    return;
  }
  const realTarget = fs.realpathSync(target);
  if (!realTarget.startsWith(rootReal + path.sep)) {
    throw new StoreError(403, 'FORBIDDEN_PATH', 'Path traversal is not permitted.');
  }
  const stat = fs.statSync(realTarget);
  if (!stat.isFile() || stat.size > MAX_STATIC_FILE_BYTES) {
    sendJson(res, 404, { error: 'Map image unavailable', code: 'NOT_FOUND' }, headOnly);
    return;
  }
  const buf = fs.readFileSync(realTarget);
  applySecurityHeaders(res);
  res.setHeader('Content-Type', 'image/webp');
  res.setHeader('Cache-Control', 'public, max-age=86400');
  res.setHeader('Content-Length', buf.byteLength);
  res.writeHead(200);
  res.end(headOnly ? undefined : buf);
}

function handleApiRoute(
  pathname: string,
  qp: URLSearchParams,
  store: CompendiumStore,
  res: http.ServerResponse,
  headOnly: boolean,
  visualPagesPath: string,
  mapImagesDir: string,
): void {
  const trimmed = pathname.length > 1 && pathname.endsWith('/') ? pathname.slice(0, -1) : pathname;
  const parts = trimmed.split('/').filter(Boolean);

  // Expect /api/v1/...
  if (parts.length < 3 || parts[0] !== 'api' || parts[1] !== 'v1') {
    sendJson(res, 404, { error: 'Not found', code: 'NOT_FOUND' }, headOnly);
    return;
  }

  const resource = parts[2];

  if (resource === 'health' && parts.length === 3) {
    sendJson(res, 200, { ok: true }, headOnly);
    return;
  }

  if (resource === 'stats' && parts.length === 3) {
    sendJson(res, 200, store.getStats(), headOnly);
    return;
  }

  if (resource === 'sources' && parts.length === 3) {
    const edition = qp.get('edition') ?? undefined;
    sendJson(res, 200, { items: store.listSources(edition) }, headOnly);
    return;
  }

  if (resource === 'entities' && parts.length === 4) {
    const type = decodeSegment(parts[3]);
    const result = store.listEntities(type, {
      edition: qp.get('edition') ?? undefined,
      mode: qp.get('mode') ?? undefined,
      q: qp.get('q') ?? undefined,
      book: qp.get('book') ?? undefined,
      category: qp.get('category') ?? undefined,
      hideLeaks: parseBoolFlag(qp, 'hide_leaks', 'exclude_leaks'),
      sort: qp.get('sort') ?? undefined,
      limit: parseOptionalInt(qp.get('limit')),
      offset: parseOptionalInt(qp.get('offset')),
    });
    sendJson(res, 200, result, headOnly);
    return;
  }

  if (resource === 'entities' && parts.length === 5) {
    const type = decodeSegment(parts[3]);
    const slug = decodeSegment(parts[4]);
    const mode = qp.get('mode') ?? 'raw';
    const entity = store.getEntity(type, slug, mode);
    if (!entity) {
      sendJson(res, 404, { error: 'Entity not found', code: 'NOT_FOUND' }, headOnly);
      return;
    }
    sendJson(res, 200, entity, headOnly);
    return;
  }

  if (resource === 'search' && parts.length === 3) {
    const q = qp.get('q') ?? '';
    const result = store.search({
      q,
      edition: qp.get('edition') ?? undefined,
      mode: qp.get('mode') ?? undefined,
      hideLeaks: parseBoolFlag(qp, 'hide_leaks', 'exclude_leaks'),
      limit: parseOptionalInt(qp.get('limit')),
    });
    sendJson(res, 200, result, headOnly);
    return;
  }

  if (resource === 'pages' && parts.length === 4) {
    const masterRef = decodeSegment(parts[3]);
    const page = store.getPage(masterRef);
    if (!page) {
      sendJson(res, 404, { error: 'Page not found', code: 'NOT_FOUND' }, headOnly);
      return;
    }
    sendJson(res, 200, page, headOnly);
    return;
  }

  if (resource === 'issues' && parts.length === 3) {
    const items = store.getIssues({
      severity: qp.get('severity') ?? undefined,
      category: qp.get('category') ?? undefined,
      status: qp.get('status') ?? undefined,
      q: qp.get('q') ?? undefined,
    });
    sendJson(res, 200, { items }, headOnly);
    return;
  }

  if (resource === 'issues' && parts.length === 4) {
    const issueCode = decodeSegment(parts[3]);
    const matches = store.getIssues({ issueCode });
    if (matches.length === 0) {
      sendJson(res, 404, { error: 'Issue not found', code: 'NOT_FOUND' }, headOnly);
      return;
    }
    sendJson(res, 200, matches[0], headOnly);
    return;
  }

  if (resource === 'visual-pages' && parts.length === 3) {
    if (!fs.existsSync(visualPagesPath)) {
      sendJson(res, 404, { error: 'Visual pages catalog not generated yet', code: 'NOT_FOUND' }, headOnly);
      return;
    }
    const payload = JSON.parse(fs.readFileSync(visualPagesPath, 'utf-8'));
    sendJson(res, 200, payload, headOnly);
    return;
  }

  if (resource === 'maps' && parts.length === 3) {
    const atlas = store.getWorldAtlas({
      x: parseOptionalFloat(qp.get('x')),
      y: parseOptionalFloat(qp.get('y')),
      tol: parseOptionalFloat(qp.get('tol')),
      minX: parseOptionalFloat(qp.get('min_x')),
      minY: parseOptionalFloat(qp.get('min_y')),
      maxX: parseOptionalFloat(qp.get('max_x')),
      maxY: parseOptionalFloat(qp.get('max_y')),
      region: qp.get('region') ?? undefined,
      scaleTier: qp.get('scale_tier') ?? undefined,
      book: qp.get('book') ?? undefined,
      edition: qp.get('edition') ?? undefined,
      q: qp.get('q') ?? undefined,
    });
    sendJson(
      res,
      200,
      {
        ...atlas,
        map_images: readMapImagesMetadata(mapImagesDir),
      },
      headOnly,
    );
    return;
  }

  if (resource === 'maps' && parts.length === 7 && parts[3] === 'tiles') {
    const basemapId = decodeSegment(parts[4]);
    const z = decodeSegment(parts[5]);
    const tile = decodeSegment(parts[6]);
    if (!SAFE_IMAGE_ID_RE.test(basemapId) || !/^\d{1,2}$/.test(z) || !/^\d{1,3}_\d{1,3}$/.test(tile)) {
      throw new StoreError(400, 'INVALID_TILE', 'Tile path must be <basemap>/<z>/<col>_<row>.');
    }
    const tilePath = path.resolve(mapImagesDir, 'tiles', basemapId, z, `${tile}.webp`);
    if (!tilePath.startsWith(path.resolve(mapImagesDir) + path.sep) || !fs.existsSync(tilePath)) {
      sendJson(res, 404, { error: 'Tile not found', code: 'NOT_FOUND' }, headOnly);
      return;
    }
    res.writeHead(200, { 'Content-Type': 'image/webp', 'Cache-Control': 'public, max-age=86400' });
    if (headOnly) res.end();
    else fs.createReadStream(tilePath).pipe(res);
    return;
  }

  if (resource === 'maps' && parts.length === 5 && parts[3] === 'basemaps') {
    const basemapId = decodeSegment(parts[4]);
    sendMapWebpFile(res, mapImagesDir, 'basemaps', basemapId, headOnly);
    return;
  }

  if (resource === 'maps' && parts.length === 5 && parts[4] === 'image') {
    const slug = decodeSegment(parts[3]);
    const rawSize = (qp.get('size') ?? 'full').trim().toLowerCase();
    if (rawSize !== 'thumb' && rawSize !== 'mid' && rawSize !== 'full') {
      throw new StoreError(400, 'INVALID_IMAGE_SIZE', 'size must be "thumb", "mid" or "full".');
    }
    sendMapWebpFile(res, mapImagesDir, rawSize === 'thumb' ? 'thumbs' : rawSize, slug, headOnly);
    return;
  }

  if (resource === 'maps' && parts.length === 4) {
    const slug = decodeSegment(parts[3]);
    const found = store.getWorldMapBySlug(slug);
    if (!found) {
      sendJson(res, 404, { error: 'Map not found', code: 'NOT_FOUND' }, headOnly);
      return;
    }
    sendJson(res, 200, found, headOnly);
    return;
  }

  if (resource === 'wiki' && parts.length === 4) {
    const sub = parts[3];
    if (sub === 'status') {
      sendJson(res, 200, store.getWikiStatus(), headOnly);
      return;
    }
    if (sub === 'network') {
      sendJson(res, 200, store.getWikiNetwork(), headOnly);
      return;
    }
    if (sub === 'inconsistencies') {
      const items = store.getWikiInconsistencies({
        severity: qp.get('severity') ?? undefined,
        kind: qp.get('kind') ?? undefined,
        status: qp.get('status') ?? undefined,
        q: qp.get('q') ?? undefined,
      });
      sendJson(res, 200, { items }, headOnly);
      return;
    }
  }

  sendJson(res, 404, { error: 'Not found', code: 'NOT_FOUND' }, headOnly);
}
