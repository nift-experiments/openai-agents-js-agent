#!/usr/bin/env node
// Extract the upstream Starlight sidebar configuration as JSON.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(import.meta.dirname, '..');
const cfg = fs.readFileSync(path.join(root, 'upstream/docs/astro.config.mjs'), 'utf8');
const start = cfg.indexOf('const sidebar = [');
if (start < 0) throw new Error('sidebar declaration not found');
let i = cfg.indexOf('[', start);
let depth = 0, quote = null, end = -1;
for (let p = i; p < cfg.length; p++) {
  const ch = cfg[p];
  if (quote) {
    if (ch === quote && cfg[p - 1] !== '\\') quote = null;
    continue;
  }
  if (ch === "'" || ch === '"' || ch === '`') { quote = ch; continue; }
  if (ch === '[') depth++;
  else if (ch === ']') { depth--; if (depth === 0) { end = p + 1; break; } }
}
if (end < 0) throw new Error('sidebar array not terminated');
const literal = cfg.slice(i, end);
const placeholders = {};
const names = [
  'mainTypeDocSidebarGroup', 'mainRealtimeTypeDocSidebarGroup',
  'coreTypeDocSidebarGroup', 'openaiTypeDocSidebarGroup',
  'realtimeTypeDocSidebarGroup', 'extensionsTypeDocSidebarGroup',
  'a2aTypeDocSidebarGroup',
];
for (const n of names) {
  placeholders[n] = { __typedoc_group__: n };
  if (literal.includes(n)) {
    // Replace bare identifier with a JSON sentinel expression
  }
}
let transformed = literal;
// quoted string keys are fine JS; evaluate with placeholders in context
const sidebar = vm.runInNewContext(`(${transformed})`, placeholders, { timeout: 1000 });
process.stdout.write(JSON.stringify(sidebar));
