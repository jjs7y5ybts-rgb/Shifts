// Ја копира веб-апликацијата во www/ (без деловите што важат само за веб).
import { cpSync, rmSync, readFileSync, writeFileSync } from 'node:fs';
const skip = /(sw\.js|manifest\.json)$/;
rmSync('www', { recursive: true, force: true });
cpSync('../edgecheck', 'www', { recursive: true, filter: f => !skip.test(f) });
const p = 'www/index.html';
writeFileSync(p, readFileSync(p, 'utf8').replace(/<link rel="manifest"[^>]*>/, ''));
