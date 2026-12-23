#!/usr/bin/env node
// Regenerate TypeDoc API reference Markdown for selected entry configurations.
// Usage: node scripts/extract_api.mjs [--only=<out>]... [group...]
// TypeDoc uses the upstream toolchain and restores nothing itself: workspace
// declarations are emitted separately by prepare.py with `tsc --noCheck`.
import { Application, TSConfigReader } from 'typedoc';
import path from 'node:path';
import fs from 'node:fs';

const root = path.resolve(import.meta.dirname, '..');
const upstream = path.join(root, 'upstream');
const outRoot = path.join(root, 'generated', 'typedoc');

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
const ALL_OUTS = Object.values(GROUPS).flat().map((c) => c.out);
const args = process.argv.slice(2);
const only = new Set();
const groups = [];
for (const a of args) {
  if (a.startsWith('--only=')) only.add(a.slice('--only='.length));
  else if (!a.startsWith('--')) groups.push(a);
}
for (const g of groups) if (!GROUPS[g]) throw new Error(`Unknown API group: ${g}`);

function cleanExceptNested(outDir, nestedOuts) {
  if (!fs.existsSync(outDir)) return;
  const preserve = nestedOuts.filter((o) => o !== path.relative(outRoot, outDir) && o.startsWith(path.relative(outRoot, outDir) + '/'));
  const keepRoots = preserve.map((o) => path.join(outRoot, o));
  function walk(dir) {
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, ent.name);
      if (keepRoots.some((k) => k === full || k.startsWith(full + '/'))) continue;
      if (ent.isDirectory()) {
        walk(full);
        try { fs.rmdirSync(full); } catch {}
      } else {
        try { fs.unlinkSync(full); } catch {}
      }
    }
  }
  walk(outDir);
}

const base = {
  skipErrorChecking: true,
  excludeInternal: true,
  excludePrivate: true,
  excludeProtected: true,
  githubPages: false,
  readme: 'none',
  hideBreadcrumbs: true,
  hidePageHeader: true,
  hidePageTitle: true,
  useCodeBlocks: true,
  parametersFormat: 'htmlTable',
  propertyMembersFormat: 'htmlTable',
  disableSources: true,
  cleanOutputDir: false,
  plugin: ['typedoc-plugin-markdown', 'typedoc-plugin-frontmatter', 'typedoc-plugin-zod'],
};

const selected = [];
const groupNames = groups.length ? groups : Object.keys(GROUPS);
for (const g of groupNames) {
  for (const c of GROUPS[g]) {
    if (only.size === 0 || only.has(c.out)) selected.push({ group: g, ...c });
  }
}
if (only.size) {
  for (const o of only) {
    if (!ALL_OUTS.includes(o)) throw new Error(`Unknown TypeDoc output: ${o}`);
    if (!selected.some((s) => s.out === o)) {
      for (const [g, cs] of Object.entries(GROUPS)) {
        for (const c of cs) if (c.out === o) selected.push({ group: g, ...c });
      }
    }
  }
  selected.sort((a, b) => ALL_OUTS.indexOf(a.out) - ALL_OUTS.indexOf(b.out));
}

for (const c of selected) {
  const outDir = path.join(outRoot, c.out);
  fs.mkdirSync(outDir, { recursive: true });
  cleanExceptNested(outDir, ALL_OUTS);
  const app = await Application.bootstrapWithPlugins({
    ...base,
    entryPoints: [path.join(upstream, c.entry)],
    tsconfig: path.join(upstream, c.tsconfig),
    outputs: [{ name: 'markdown', path: outDir }],
  });
  app.options.addReader(new TSConfigReader());
  const project = await app.convert();
  if (!project) throw new Error(`TypeDoc conversion failed for ${c.out}`);
  await app.generateOutputs(project);
  console.log(`extracted ${c.out}`);
}
