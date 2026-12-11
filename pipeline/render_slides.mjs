// 用 headless chromium 把幻灯片规格渲染成 1280x720 PNG。输入 JSON：[{slide, ctx, out}]；输出溢出报告。
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '../../tools/package.json'));
const { chromium } = require('playwright');
const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
await page.goto(pathToFileURL(path.join(here, 'slide.html')).href);
const report = [];
for (const j of jobs) {
  await page.evaluate(([s, c]) => window.show(s, c), [j.slide, j.ctx]);
  const ov = await page.evaluate(() => window.overflow());
  if (ov > 2) report.push({ out: j.out, overflow: ov });
  await page.screenshot({ path: j.out });
}
await browser.close();
console.log(JSON.stringify(report));
