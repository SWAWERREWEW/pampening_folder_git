import fs from 'fs';
import https from 'https';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const host = process.env.SERVER_HOST || 'localhost';
const port = Number(process.env.SERVER_PORT) || 5443;
const asmFile = process.argv[2] || path.join(__dirname, 'sum1to10.asm');

const code = fs.readFileSync(path.resolve(asmFile), 'utf8');
const body = JSON.stringify({ code });

const req = https.request(
  {
    hostname: host,
    port,
    path: '/execute',
    method: 'POST',
    rejectUnauthorized: false,
    headers: {
      'Content-Type': 'application/json',
      'Content-Length': Buffer.byteLength(body),
    },
  },
  (res) => {
    let data = '';
    res.on('data', (chunk) => {
      data += chunk;
    });
    res.on('end', () => {
      const parsed = JSON.parse(data);
      if (!parsed.ok) {
        console.error('Server error:', parsed.error);
        process.exit(1);
      }
      console.log(parsed.summary);
      console.log(JSON.stringify(parsed.state, null, 2));
    });
  }
);

req.on('error', (err) => {
  console.error('Request failed:', err.message);
  process.exit(1);
});

req.write(body);
req.end();
