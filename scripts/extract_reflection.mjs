#!/usr/bin/env node
// Generate TypeDoc structured reflection JSON from the pinned SDK source.
// This is an independent compiler-derived model used by verify_ts_symbols.py;
// it is not consumed by normal Nift publication builds.
// Usage: node scripts/extract_reflection.mjs --out <directory> [groups...]
import { Application, TSConfigReader } from 'typedoc';
import path from 'node:path';
import fs from 'node:fs';

const root = path.resolve(import.meta.dirname, '..');
const upstream = path.join(root, 'upstream');
const GROUPS = {
  agents: [
    { out: 'openai/agents', entry: 'packages/agents/src/index.ts', tsconfig: 'packages/agents/tsconfig.json' },
    { out: 'openai/agents/realtime', entry: 'packages/agents/src/realtime/index.ts', tsconfig: 'packages/agents/tsconfig.json' },
  ],
  core: [{ out: 'openai/agents-core', entry: 'packages/agents-core/src/index.ts', tsconfig: 'packages/agents-core/tsconfig.json' }],
  openai: [{ out: 'openai/agents-openai', entry: 'packages/agents-openai/src/index.ts', tsconfig: 'packages/agents-openai/tsconfig.json' }],
  realtime: [{ out: 'openai/agents-realtime', entry: 'packages/agents-realtime/src/index.ts', tsconfig: 'packages/agents-realtime/tsconfig.json' }],
  extensions: [
    { out: 'openai/agents-extensions', entry: 'packages/agents-extensions/src/index.ts', tsconfig: 'packages/agents-extensions/tsconfig.json' },
    { out: 'openai/agents-extensions/a2a', entry: 'packages/agents-extensions/src/a2a/index.ts', tsconfig: 'packages/agents-extensions/tsconfig.json' },
  ],
};
const args = process.argv.slice(2);
let outRoot = path.join(root, 'evidence', 'certification', 'ts-reflection');
const groups = [];
for (let i = 0; i < args.length; i++) {
  if (args[i] === '--out') { outRoot = path.resolve(args[++i]); }
  else if (args[i] === '--help' || args[i] === '-h') { console.log('Usage: node scripts/extract_reflection.mjs --out <dir> [groups...]'); process.exit(0); }
  else if (!args[i].startsWith('--')) groups.push(args[i]);
}
for (const g of groups) if (!GROUPS[g]) throw new Error(`Unknown API group: ${g}`);
const selectedGroups = groups.length ? groups : Object.keys(GROUPS);
fs.mkdirSync(outRoot, { recursive: true });
for (const g of selectedGroups) {
  for (const c of GROUPS[g]) {
    const outPath = path.join(outRoot, c.out, 'reflection.json');
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    const app = await Application.bootstrapWithPlugins({
      skipErrorChecking: true,
      excludeInternal: true,
      excludePrivate: true,
      excludeProtected: true,
      githubPages: false,
      readme: 'none',
      disableSources: true,
      plugin: ['typedoc-plugin-zod'],
      entryPoints: [path.join(upstream, c.entry)],
      tsconfig: path.join(upstream, c.tsconfig),
    });
    app.options.addReader(new TSConfigReader());
    const project = await app.convert();
    if (!project) throw new Error(`TypeDoc conversion failed for ${c.out}`);
    await app.generateJson(project, outPath);
    console.log(`reflection ${c.out} -> ${outPath}`);
  }
}
