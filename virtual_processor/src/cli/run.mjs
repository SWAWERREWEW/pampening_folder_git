import fs from 'fs';
import path from 'path';
import { runAssembly } from '../vm/index.mjs';

const file = process.argv[2];
if (!file) {
  console.error('Usage: node src/cli/run.mjs <program.asm>');
  process.exit(1);
}

const source = fs.readFileSync(path.resolve(file), 'utf8');
const result = runAssembly(source);

if (!result.ok) {
  console.error('Error:', result.error);
  process.exit(1);
}

const { state } = result;
console.log('Execution finished. Registers:');
for (const reg of ['r0', 'r1', 'r2', 'r3']) {
  console.log(`  ${reg} = ${state.registers[`${reg}_dec`]} (${state.registers[reg]})`);
}
console.log('Flags:', state.flags);
console.log('IP:', state.ip);
