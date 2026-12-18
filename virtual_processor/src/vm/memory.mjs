import { DATA_SIZES } from './constants.mjs';

/** Unified memory: byte array; instructions and data share the address space. */
export class Memory {
  constructor(sizeBytes = 64 * 1024) {
    this.buffer = new Uint8Array(sizeBytes);
  }

  readUint64(address) {
    const view = new DataView(this.buffer.buffer, this.buffer.byteOffset, this.buffer.byteLength);
    return view.getBigUint64(Number(address), true);
  }

  writeUint64(address, value) {
    const view = new DataView(this.buffer.buffer, this.buffer.byteOffset, this.buffer.byteLength);
    view.setBigUint64(Number(address), BigInt.asUintN(64, BigInt(value)), true);
  }

  readSized(address, sizeBytes) {
    let value = 0n;
    for (let i = 0; i < sizeBytes; i++) {
      value |= BigInt(this.buffer[Number(address) + i]) << BigInt(8 * i);
    }
    return value;
  }

  writeSized(address, sizeBytes, value) {
    const v = BigInt.asUintN(8 * sizeBytes, BigInt(value));
    for (let i = 0; i < sizeBytes; i++) {
      this.buffer[Number(address) + i] = Number((v >> BigInt(8 * i)) & 0xffn);
    }
  }

  reserveData(address, directive, numericValue) {
    const size = DATA_SIZES[directive];
    if (!size) {
      throw new Error(`Unknown data directive: ${directive}`);
    }
    this.writeSized(address, size, numericValue);
    return address + BigInt(size);
  }
}
