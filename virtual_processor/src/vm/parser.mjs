import { GPR_NAMES, DATA_SIZES } from './constants.mjs';

const REGISTER_RE = /^r[0-3]$/i;
const HEX_RE = /^0x[0-9a-f]+$/i;
const DEC_RE = /^-?\d+$/;
const LABEL_DEF_RE = /^([A-Za-z_][\w]*)\s*:/;
const LABEL_ONLY_RE = /^([A-Za-z_][\w]*):$/;

function stripComment(line) {
  const idx = line.indexOf(';');
  return (idx >= 0 ? line.slice(0, idx) : line).trim();
}

function parseNumber(token) {
  if (HEX_RE.test(token)) {
    return BigInt(token);
  }
  if (DEC_RE.test(token)) {
    return BigInt(token);
  }
  throw new Error(`Invalid numeric literal: ${token}`);
}

function parseOperand(token, labels) {
  const lower = token.toLowerCase();
  if (REGISTER_RE.test(lower)) {
    return { kind: 'reg', name: lower };
  }
  if (HEX_RE.test(token) || DEC_RE.test(token)) {
    return { kind: 'imm', value: parseNumber(token) };
  }
  if (labels.has(lower)) {
    return { kind: 'addr', address: labels.get(lower) };
  }
  if (LABEL_ONLY_RE.test(token) || /^[A-Za-z_][\w]*$/.test(token)) {
    throw new Error(`Unknown label: ${token}`);
  }
  throw new Error(`Invalid operand: ${token}`);
}

function tokenizeOperands(rest) {
  return rest
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

/**
 * @param {string} source
 * @returns {{ labels: Map<string, bigint>, data: Array, program: Array }}
 */
export function parseAssembly(source) {
  const rawLines = source.split(/\r?\n/);
  const lines = [];
  const labels = new Map();
  let address = 0n;

  // Pass 1: labels and data layout
  for (let i = 0; i < rawLines.length; i++) {
    let line = stripComment(rawLines[i]);
    if (!line) continue;

    const labelInline = line.match(LABEL_DEF_RE);
    if (labelInline) {
      labels.set(labelInline[1].toLowerCase(), address);
      line = line.slice(labelInline[0].length).trim();
      if (!line) continue;
    }

    const labelOnly = line.match(LABEL_ONLY_RE);
    if (labelOnly) {
      labels.set(labelOnly[1].toLowerCase(), address);
      continue;
    }

    const lower = line.toLowerCase();
    const dataMatch = lower.match(/^(db|dw|dd|dq)\s+(.+)$/);
    if (dataMatch) {
      const directive = dataMatch[1];
      const size = DATA_SIZES[directive];
      const value = parseNumber(dataMatch[2].trim().split(/\s+/)[0]);
      lines.push({ type: 'data', directive, value, address });
      address += BigInt(size);
      continue;
    }

    lines.push({ type: 'code', text: line, address });
    address += 8n; // 64-bit instruction slot
  }

  // Pass 2: instructions
  const program = [];
  const data = [];

  for (const entry of lines) {
    if (entry.type === 'data') {
      data.push(entry);
      continue;
    }

    const lower = entry.text.toLowerCase();
    const parts = lower.split(/\s+/);
    const mnemonic = parts[0];
    const rest = entry.text.slice(entry.text.toLowerCase().indexOf(mnemonic) + mnemonic.length).trim();
    const operands = rest ? tokenizeOperands(rest) : [];

    const insn = { mnemonic, address: entry.address, operands: [] };

    const arith = ['add', 'sub', 'mul', 'div', 'and', 'or'];
    const mem = ['load', 'save'];
    const move = ['move'];
    const unary = ['not', 'jmp', 'je', 'jne', 'jgt', 'jlt', 'jge', 'jle'];
    const halt = ['halt'];

    if (halt.includes(mnemonic)) {
      if (operands.length) throw new Error(`${mnemonic} takes no operands`);
      program.push({ ...insn, kind: 'halt' });
      continue;
    }

    if (arith.includes(mnemonic)) {
      if (operands.length !== 2) throw new Error(`${mnemonic} requires two operands`);
      insn.kind = mnemonic;
      insn.operands = operands.map((t) => parseOperand(t, labels));
      program.push(insn);
      continue;
    }

    if (mnemonic === 'not') {
      if (operands.length !== 1) throw new Error('not requires one operand');
      insn.kind = 'not';
      insn.operands = [parseOperand(operands[0], labels)];
      program.push(insn);
      continue;
    }

    if (mem.includes(mnemonic) || move.includes(mnemonic)) {
      if (operands.length !== 2) throw new Error(`${mnemonic} requires two operands`);
      insn.kind = mnemonic;
      insn.operands = operands.map((t) => parseOperand(t, labels));
      program.push(insn);
      continue;
    }

    if (['jmp', 'je', 'jne', 'jgt', 'jlt', 'jge', 'jle'].includes(mnemonic)) {
      if (operands.length !== 1) throw new Error(`${mnemonic} requires one operand`);
      const op = parseOperand(operands[0], labels);
      if (op.kind !== 'addr' && op.kind !== 'reg') {
        throw new Error(`Jump target must be label or register: ${operands[0]}`);
      }
      insn.kind = mnemonic;
      insn.operands = [op];
      program.push(insn);
      continue;
    }

    throw new Error(`Unknown mnemonic: ${mnemonic}`);
  }

  return { labels, data, program };
}
