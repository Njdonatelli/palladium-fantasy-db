import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { CompendiumStore } from './compendium_store.ts';
import { createCompendiumServer } from './http_server.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const projectRoot = path.resolve(__dirname, '..');

const HOST = '127.0.0.1';
const rawPort = Number.parseInt(process.env.PORT ?? '4173', 10);
const PORT = Number.isInteger(rawPort) && rawPort > 0 && rawPort < 65536 ? rawPort : 4173;
const DB_PATH = process.env.PALLADIUM_DB_PATH
  ? path.resolve(process.env.PALLADIUM_DB_PATH)
  : path.join(projectRoot, 'data', 'palladium_fantasy.db');
const WEB_DIST_DIR = process.env.PALLADIUM_WEB_DIST
  ? path.resolve(process.env.PALLADIUM_WEB_DIST)
  : path.join(projectRoot, 'web', 'dist');

const store = new CompendiumStore(DB_PATH);
const server = createCompendiumServer({
  store,
  webDistDir: WEB_DIST_DIR,
  logger: (msg, err) => {
    const detail = err instanceof Error ? err.message : String(err ?? '');
    console.error(`[palladium-server] ${msg}${detail ? `: ${detail}` : ''}`);
  },
});

server.listen(PORT, HOST, () => {
  console.log(`[palladium-server] Listening on http://${HOST}:${PORT}`);
});

function shutdown(signal: string): void {
  console.log(`[palladium-server] Received ${signal}, shutting down...`);
  server.close(() => {
    store.close();
    process.exit(0);
  });
}

process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));
