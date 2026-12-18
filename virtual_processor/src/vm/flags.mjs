import { WORD_MASK } from './constants.mjs';

/** 8-bit register; bits 0–3: zf, pf, cf, of */
export function createFlags() {
  return { zf: 0, pf: 0, cf: 0, of: 0 };
}

export function flagsToByte(flags) {
  return (
    (flags.zf & 1) |
    ((flags.pf & 1) << 1) |
    ((flags.cf & 1) << 2) |
    ((flags.of & 1) << 3)
  );
}

export function setAllFlagsOne(flags) {
  flags.zf = 1;
  flags.pf = 1;
  flags.cf = 1;
  flags.of = 1;
}

export function clearFlags(flags) {
  flags.zf = 0;
  flags.pf = 0;
  flags.cf = 0;
  flags.of = 0;
}

function toUint64(value) {
  return BigInt.asUintN(64, BigInt(value));
}

function parityEven(value) {
  const n = Number(value & WORD_MASK);
  let ones = 0;
  let v = n;
  while (v) {
    ones += v & 1;
    v >>>= 1;
  }
  return ones % 2 === 0 ? 1 : 0;
}

export function updateFlagsFromResult(flags, result, { op, a, b } = {}) {
  const r = toUint64(result);
  flags.zf = r === 0n ? 1 : 0;
  flags.pf = parityEven(r);

  if (op === 'add') {
    const ua = toUint64(a);
    const ub = toUint64(b);
    flags.cf = r < ua ? 1 : 0;
    const sa = BigInt.asIntN(64, ua);
    const sb = BigInt.asIntN(64, ub);
    const sr = BigInt.asIntN(64, r);
    flags.of = (sa > 0n && sb > 0n && sr < 0n) || (sa < 0n && sb < 0n && sr > 0n) ? 1 : 0;
  } else if (op === 'sub') {
    const ua = toUint64(a);
    const ub = toUint64(b);
    flags.cf = ua < ub ? 1 : 0;
    const sa = BigInt.asIntN(64, ua);
    const sb = BigInt.asIntN(64, ub);
    const sr = BigInt.asIntN(64, r);
    flags.of = (sa > 0n && sb < 0n && sr < 0n) || (sa < 0n && sb > 0n && sr > 0n) ? 1 : 0;
  } else if (op === 'mul') {
    const product = BigInt(a) * BigInt(b);
    flags.cf = product > WORD_MASK ? 1 : 0;
    const sr = BigInt.asIntN(64, r);
    const expected = BigInt.asIntN(64, BigInt(a)) * BigInt.asIntN(64, BigInt(b));
    flags.of = sr !== expected ? 1 : 0;
  } else if (op === 'div') {
    flags.cf = 0;
    const quotient = BigInt.asIntN(64, r);
    flags.of = quotient < 0n || quotient < 1n ? 1 : 0;
  } else {
    flags.cf = 0;
    flags.of = 0;
  }
}
