export const WORD_BITS = 64n;
export const WORD_MASK = (1n << WORD_BITS) - 1n;
export const SIGNED_MAX = (1n << (WORD_BITS - 1n)) - 1n;
export const SIGNED_MIN = -(1n << (WORD_BITS - 1n));

export const GPR_NAMES = ['r0', 'r1', 'r2', 'r3'];

export const DATA_SIZES = {
  db: 1,
  dw: 2,
  dd: 4,
  dq: 8,
};
