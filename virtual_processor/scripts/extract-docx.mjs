import fs from 'fs';
import path from 'path';
import { execFileSync } from 'child_process';
import os from 'os';

const root = path.resolve(import.meta.dirname, '..');
const docx = fs.readdirSync(root).find((f) => f.endsWith('.docx'));
if (!docx) {
  console.error('No .docx found');
  process.exit(1);
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'vp_docx_'));
const zipPath = path.join(tmp, 'd.zip');
const outDir = path.join(tmp, 'out');
fs.copyFileSync(path.join(root, docx), zipPath);
execFileSync(
  'powershell',
  ['-NoProfile', '-Command', `Expand-Archive -LiteralPath '${zipPath}' -DestinationPath '${outDir}' -Force`],
  { stdio: 'inherit' }
);

const xml = fs.readFileSync(path.join(outDir, 'word', 'document.xml'), 'utf8');
const paras = xml
  .split(/<w:p[ >]/)
  .slice(1)
  .map((p) => [...p.matchAll(/<w:t[^>]*>([^<]*)<\/w:t>/g)].map((m) => m[1]).join(''))
  .filter(Boolean);

console.log(paras.join('\n'));
