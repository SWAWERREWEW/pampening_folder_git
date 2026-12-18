import fs from 'fs';
import path from 'path';
import { execFileSync } from 'child_process';
import { createRequire } from 'module';
import { fileURLToPath } from 'url';

const require = createRequire(import.meta.url);

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const certsDir = path.join(root, 'certs');
const keyPath = path.join(certsDir, 'server.key');
const certPath = path.join(certsDir, 'server.crt');

fs.mkdirSync(certsDir, { recursive: true });

if (fs.existsSync(keyPath) && fs.existsSync(certPath)) {
  console.log('Certificates already exist in certs/');
  process.exit(0);
}

function generateWithOpenSSL() {
  execFileSync(
    'openssl',
    [
      'req',
      '-x509',
      '-newkey',
      'rsa:2048',
      '-keyout',
      keyPath,
      '-out',
      certPath,
      '-days',
      '365',
      '-nodes',
      '-subj',
      '/CN=localhost',
    ],
    { stdio: 'inherit' }
  );
}

function generateWithSelfsigned() {
  const mod = require('selfsigned');
  const generate = mod.generate ?? mod.default?.generate;
  const attrs = [{ name: 'commonName', value: 'localhost' }];
  const pems = generate(attrs, {
    days: 365,
    keySize: 2048,
    algorithm: 'sha256',
  });
  fs.writeFileSync(keyPath, pems.private);
  fs.writeFileSync(certPath, pems.cert);
}

try {
  generateWithOpenSSL();
  console.log('Created certificates with OpenSSL');
} catch {
  try {
    generateWithSelfsigned();
    console.log('Created certificates with selfsigned (dev only)');
  } catch (err) {
    console.error('Failed to generate TLS certificates:', err.message);
    process.exit(1);
  }
}

console.log(keyPath);
console.log(certPath);
