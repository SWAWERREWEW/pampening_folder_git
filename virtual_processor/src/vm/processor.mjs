import { GPR_NAMES } from './constants.mjs';
import { createFlags, setAllFlagsOne, clearFlags, updateFlagsFromResult } from './flags.mjs';
import { Memory } from './memory.mjs';
import { parseAssembly } from './parser.mjs';

export class ArtemisProcessor {
  constructor(options = {}) {
    this.memory = new Memory(options.memorySize ?? 64 * 1024);
    this.registers = { r0: 0n, r1: 0n, r2: 0n, r3: 0n };
    this.ip = 0n;
    this.flags = createFlags();
    this.halted = false;
    this.stdout = [];
    this.maxSteps = options.maxSteps ?? 1_000_000;
  }

  reset() {
    this.registers = { r0: 0n, r1: 0n, r2: 0n, r3: 0n };
    this.ip = 0n;
    this.flags = createFlags();
    this.halted = false;
    this.stdout = [];
    this.memory = new Memory(this.memory.buffer.length);
  }

  resolveOperand(op) {
    if (op.kind === 'reg') {
      return { value: this.registers[op.name], isReg: true, reg: op.name };
    }
    if (op.kind === 'imm') {
      return { value: op.value, isReg: false };
    }
    if (op.kind === 'addr') {
      return { value: this.memory.readUint64(op.address), isReg: false, address: op.address };
    }
    throw new Error(`Bad operand: ${JSON.stringify(op)}`);
  }

  writeOperand(op, value) {
    const v = BigInt.asUintN(64, BigInt(value));
    if (op.kind === 'reg') {
      this.registers[op.name] = v;
      return;
    }
    if (op.kind === 'addr') {
      this.memory.writeUint64(op.address, v);
      return;
    }
    throw new Error(`Cannot write to operand: ${JSON.stringify(op)}`);
  }

  readMemoryValue(op, { fromMemory = false } = {}) {
    if (op.kind === 'reg') {
      const v = this.registers[op.name];
      return fromMemory ? this.memory.readUint64(v) : v;
    }
    if (op.kind === 'imm') {
      return fromMemory ? this.memory.readUint64(op.value) : op.value;
    }
    if (op.kind === 'addr') {
      return this.memory.readUint64(op.address);
    }
    throw new Error(`Cannot read operand: ${JSON.stringify(op)}`);
  }

  findInstruction(program, ip) {
    return program.find((i) => i.address === ip);
  }

  addressByLabel(program, labels, name) {
    const key = name.toLowerCase();
    if (labels.has(key)) {
      return labels.get(key);
    }
    const insn = program.find((i) => i.mnemonic === key);
    return insn?.address;
  }

  shouldJump(mnemonic) {
    const { zf, cf } = this.flags;
    switch (mnemonic) {
      case 'je':
        return zf === 1;
      case 'jne':
        return zf === 0;
      case 'jgt':
        return zf === 0 && cf === 1;
      case 'jlt':
        return zf === 0 && cf === 0;
      case 'jge':
        return zf === 1 || cf === 1;
      case 'jle':
        return (zf === 1 && cf === 0) || (zf === 0 && cf === 1);
      default:
        return false;
    }
  }

  executeInstruction(insn, program, labels) {
    const [dst, src] = insn.operands ?? [];

    switch (insn.kind) {
      case 'halt':
        this.halted = true;
        return;

      case 'move': {
        const value = this.readMemoryValue(src);
        this.writeOperand(dst, value);
        const after =
          dst.kind === 'reg' ? this.registers[dst.name] : this.memory.readUint64(dst.address);
        updateFlagsFromResult(this.flags, after);
        break;
      }

      case 'load': {
        if (dst.kind !== 'reg') throw new Error('LOAD destination must be a register');
        const value = this.readMemoryValue(src, { fromMemory: true });
        this.registers[dst.name] = BigInt.asUintN(64, value);
        updateFlagsFromResult(this.flags, this.registers[dst.name]);
        break;
      }

      case 'save': {
        if (src.kind !== 'reg') {
          throw new Error('SAVE source must be a register');
        }
        const regVal = this.registers[src.name];
        this.writeOperand(dst, regVal);
        updateFlagsFromResult(this.flags, regVal);
        break;
      }

      case 'add':
      case 'sub':
      case 'mul':
      case 'div':
      case 'and':
      case 'or': {
        if (dst.kind !== 'reg' || src.kind !== 'reg') {
          throw new Error(`${insn.kind}: both operands must be registers`);
        }
        const a = this.registers[dst.name];
        const b = this.registers[src.name];

        if (insn.kind === 'div' && b === 0n) {
          setAllFlagsOne(this.flags);
          break;
        }

        let result;
        if (insn.kind === 'add') result = a + b;
        else if (insn.kind === 'sub') result = a - b;
        else if (insn.kind === 'mul') result = a * b;
        else if (insn.kind === 'div') result = a / b;
        else if (insn.kind === 'and') result = a & b;
        else if (insn.kind === 'or') result = a | b;

        this.registers[dst.name] = BigInt.asUintN(64, result);

        if (insn.kind === 'and' || insn.kind === 'or') {
          updateFlagsFromResult(this.flags, this.registers[dst.name]);
        } else {
          updateFlagsFromResult(this.flags, this.registers[dst.name], {
            op: insn.kind,
            a,
            b,
          });
        }
        break;
      }

      case 'not': {
        const op = insn.operands[0];
        if (op.kind !== 'reg') throw new Error('NOT operand must be a register');
        const v = ~this.registers[op.name];
        this.registers[op.name] = BigInt.asUintN(64, v);
        updateFlagsFromResult(this.flags, this.registers[op.name]);
        break;
      }

      case 'jmp':
      case 'je':
      case 'jne':
      case 'jgt':
      case 'jlt':
      case 'jge':
      case 'jle': {
        const target = insn.operands[0];
        const doJump = insn.kind === 'jmp' || this.shouldJump(insn.kind);
        if (doJump) {
          let addr;
          if (target.kind === 'addr') {
            addr = target.address;
          } else if (target.kind === 'reg') {
            addr = this.registers[target.name];
          } else {
            throw new Error('Invalid jump target');
          }
          this.ip = addr;
          return { jumped: true };
        }
        break;
      }

      default:
        throw new Error(`Unimplemented instruction: ${insn.kind}`);
    }
    return { jumped: false };
  }

  loadProgram(parsed) {
    const { labels, data, program } = parsed;
    for (const d of data) {
      this.memory.reserveData(d.address, d.directive, d.value);
    }
    this.labels = labels;
    this.program = program;
    if (program.length > 0) {
      this.ip = program[0].address;
    } else {
      this.ip = 0n;
    }
    return { labels, data, program };
  }

  step() {
    if (this.halted) return false;

    const insn = this.findInstruction(this.program, this.ip);
    if (!insn) {
      throw new Error(`No instruction at IP=${this.ip}`);
    }

    const { jumped } = this.executeInstruction(insn, this.program, this.labels) ?? {};

    if (!jumped && !this.halted) {
      const idx = this.program.findIndex((i) => i.address === this.ip);
      if (idx < 0 || idx >= this.program.length - 1) {
        this.halted = true;
      } else {
        this.ip = this.program[idx + 1].address;
      }
    }
    return !this.halted;
  }

  run() {
    let steps = 0;
    while (!this.halted && steps < this.maxSteps) {
      this.step();
      steps++;
    }
    if (!this.halted && steps >= this.maxSteps) {
      throw new Error(`Execution limit exceeded (${this.maxSteps} steps)`);
    }
    return this.getState();
  }

  getState() {
    const regs = {};
    for (const name of GPR_NAMES) {
      regs[name] = `0x${this.registers[name].toString(16)}`;
      regs[`${name}_dec`] = this.registers[name].toString();
    }
    return {
      halted: this.halted,
      ip: `0x${this.ip.toString(16)}`,
      registers: regs,
      flags: { ...this.flags },
      stdout: [...this.stdout],
    };
  }
}

/**
 * Parse and run assembly source in an isolated VM instance.
 * @param {string} source
 * @param {object} [options]
 * @returns {{ ok: true, state: object } | { ok: false, error: string }}
 */
export function runAssembly(source, options = {}) {
  const cpu = new ArtemisProcessor(options);
  try {
    const parsed = parseAssembly(source);
    cpu.loadProgram(parsed);
    const state = cpu.run();
    return { ok: true, state };
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : String(err) };
  }
}
