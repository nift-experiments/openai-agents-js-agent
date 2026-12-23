#!/usr/bin/env node
// Regenerate TypeDoc API reference Markdown for the selected SDK package group.
// The upstream TypeDoc toolchain is retained; declaration files are emitted with
// the pinned TypeScript compiler into the restored workspace package symlinks.
import { Application, TSConfigReader } from 'typedoc';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import fs from 'node:fs';

const root = path.resolve(import.meta.dirname, '..');
const upstream = path.join(root, 'upstream');
const outRoot = path.join(root, 'generated', 'typedoc');

const GROUPS = {
  agents: {
    packages: ['agents'],
    configs: [
      { out: 'openai/agents', entry: 'packages/agents/src/index.ts', tsconfig: 'packages/agents/tsconfig.json' },
      { out: 'openai/agents/realtime', entry: 'packages/agents/src/realtime/index.ts', tsconfig: 'packages/agents/tsconfig.json' },
    ],
  },
  core: {
    packages: ['agents-core'],
    configs: [{ out: 'openai/agents-core', entry: 'packages/agents-core/src/index.ts', tsconfig: 'packages/agents-core/tsconfig.json' }],
  },
  openai: {
    packages: ['agents-openai'],
    configs: [{ out: 'openai/agents-openai', entry: 'packages/agents-openai/src/index.ts', tsconfig: 'packages/agents-openai/tsconfig.json' }],
  },
  realtime: {
    packages: ['agents-realtime'],
    configs: [{ out: 'openai/agents-realtime', entry: 'packages/agents-realtime/src/index.ts', tsconfig: 'packages/agents-realtime/tsconfig.json' }],
  },
  extensions: {
    packages: ['agents-extensions'],
    configs: [
      { out: 'openai/agents-extensions', entry: 'packages/agents-extensions/src/index.ts', tsconfig: 'packages/agents-extensions/tsconfig.json' },
      { out: 'openai/agents-extensions/a2a', entry: 'packages/agents-extensions/src/a2a/index.ts', tsconfig: 'packages/agents-extensions/tsconfig.json' },
    ],
  },
};

const args = process.argv.slice(2);
const groups = args.length ? args : Object.keys(GROUPS);
for (const g of groups) if (!GROUPS[g]) throw new Error(`Unknown API group: ${g}`);

function ensureDeclarations(pkgs) {
  const tsc = path.join(root, 'node_modules', '.bin', 'tsc');
  for (const pkg of pkgs) {
    const tsconfig = path.join(upstream, 'packages', pkg, 'tsconfig.json');
    const marker = path.join(upstream, 'packages', pkg, 'dist', 'index.d.ts');
    const proc = spawnSync(tsc, ['-p', tsconfig, '--emitDeclarationOnly'], { cwd: root, encoding: 'utf8' });
    if (!fs.existsSync(marker)) {
      throw new Error(`Declaration emit failed for ${pkg}: ${proc.stdout}\n${proc.stderr}`);
    }
  }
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
  plugin: ['typedoc-plugin-markdown', 'typedoc-plugin-frontmatter', 'typedoc-plugin-zod'],
};

for (const group of groups) {
  const info = GROUPS[group];
  ensureDeclarations(info.packages);
  for (const c of info.configs) {
    const outDir = path.join(outRoot, c.out);
    fs.rmSync(outDir, { recursive: true, force: true });
    fs.mkdirSync(outDir, { recursive: true });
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
}
