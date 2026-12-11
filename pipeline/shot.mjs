// 预览截图：node shot.mjs <url> <out.png> [宽] [高] [fullPage 0/1]
import { createRequire } from 'node:module';
import path from 'node:path'; import { fileURLToPath } from 'node:url';
const require = createRequire(path.join(path.dirname(fileURLToPath(import.meta.url)), '../../tools/package.json'));
const { chromium } = require('playwright');
const [url, out, w = 1280, hgt = 900, full = '1'] = process.argv.slice(2);
const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: +w, height: +hgt } });
const errs = []; p.on('pageerror', (e) => errs.push(e.message)); p.on('console', (m) => m.type() === 'error' && errs.push(m.text()));
await p.goto(url, { waitUntil: 'networkidle' }); await p.waitForTimeout(500);
await p.screenshot({ path: out, fullPage: full === '1', type: 'jpeg', quality: 70 });
console.log(errs.length ? 'ERRORS: ' + errs.join(' | ') : 'no errors'); await b.close();
