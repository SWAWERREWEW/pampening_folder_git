import https from 'https';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { runAssembly } from '../vm/index.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, '../..');
const PORT = Number(process.env.PORT) || 5443;
const HOST = process.env.HOST || '0.0.0.0';

const keyPath = process.env.TLS_KEY || path.join(root, 'certs', 'server.key');
const certPath = process.env.TLS_CERT || path.join(root, 'certs', 'server.crt');

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', (chunk) => chunks.push(chunk));
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
    req.on('error', reject);
  });
}

function sendJson(res, statusCode, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(statusCode, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
  });
  res.end(body);
}

async function handleRequest(req, res) {
  if (req.method === 'GET' && req.url === '/health') {
    sendJson(res, 200, { status: 'ok', processor: 'Artemis' });
    return;
  }

  if (req.method === 'POST' && (req.url === '/execute' || req.url === '/api/execute')) {
    try {
      const raw = await readBody(req);
      let code = raw;

      const contentType = req.headers['content-type'] || '';
      if (contentType.includes('application/json')) {
        const parsed = JSON.parse(raw || '{}');
        code = parsed.code ?? parsed.source ?? '';
      }

      if (!code.trim()) {
        sendJson(res, 400, { ok: false, error: 'Empty program. Send assembly in body or JSON { "code": "..." }' });
        return;
      }

      const result = runAssembly(code);
      if (!result.ok) {
        sendJson(res, 422, { ok: false, error: result.error });
        return;
      }

      sendJson(res, 200, {
        ok: true,
        summary: `r0=${result.state.registers.r0_dec}`,
        state: result.state,
      });
    } catch (err) {
      sendJson(res, 500, { ok: false, error: err instanceof Error ? err.message : String(err) });
    }
    return;
  }

  sendJson(res, 404, {
    ok: false,
    error: 'Not found. Use POST /execute with assembly source, or GET /health',
  });
}

function loadTls() {
  if (!fs.existsSync(keyPath) || !fs.existsSync(certPath)) {
    console.error(`TLS certificates missing. Run: npm run generate-certs`);
    console.error(`  Expected: ${keyPath}`);
    console.error(`           ${certPath}`);
    process.exit(1);
  }
  return {
    key: fs.readFileSync(keyPath),
    cert: fs.readFileSync(certPath),
  };
}

const tls = loadTls();
const server = https.createServer(tls, (req, res) => {
  handleRequest(req, res).catch((err) => {
    sendJson(res, 500, { ok: false, error: err.message });
  });
});

server.listen(PORT, HOST, () => {
  console.log(`Artemis HTTPS server listening on https://${HOST}:${PORT}`);
  console.log('  POST /execute  — body: assembly text or JSON { "code": "..." }');
  console.log('  GET  /health');
});
