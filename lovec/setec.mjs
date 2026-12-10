// Сетек: цените се вчитуваат со JavaScript, па страницата ја отвораме во вистински
// прелистувач (без екран), чекаме да се појават цените и ги читаме како обичен посетител.
// Резултат: lovec/setec.json (го чита shops.py). Се стартува од GitHub Actions.
import { chromium } from 'playwright';
import { writeFileSync } from 'node:fs';

const OUT = new URL('./setec.json', import.meta.url);
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function pagesToRead() {
  const list = ['https://setec.mk/'];
  try {
    const xml = await (await fetch('https://setec.mk/api/sitemap.xml')).text();
    const now = Date.now();
    const urls = [...xml.matchAll(/<loc>([^<]+)<\/loc>\s*<lastmod>([^<]+)<\/lastmod>/g)]
      .map(m => ({ u: m[1], t: Date.parse(m[2]) }))
      .filter(x => x.u !== 'https://setec.mk/' && now - x.t < 45 * 864e5)   // акции менувани во последните 45 дена
      .sort((a, b) => b.t - a.t).slice(0, 10).map(x => x.u);
    list.push(...urls);
  } catch (e) { console.error('sitemap', e.message); }
  return list;
}

const items = new Map();
let ok = 0, err = '';
const debug = [];
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 1000 } });
await page.route(/\.(png|jpe?g|webp|gif|svg|woff2?)(\?|$)/, r => r.abort());
for (const u of await pagesToRead()) {
  try {
    await page.goto(u, { waitUntil: 'networkidle', timeout: 90000 });
    for (let i = 0; i < 6; i++) { await page.mouse.wheel(0, 2500); await sleep(800); }
    await sleep(1500);
    // секоја цена во „ден“ → најблиската „картичка“ околу неа што има линк до производ
    const cards = await page.evaluate(() => {
      const out = [], seen = new Set();
      // елементи чиј текст е само цена, пр. „29.999 ден“ (и кога бројот и „ден“ се во посебни делови)
      const priceEls = [...document.querySelectorAll('body *')].filter(e => e.children.length <= 3 && /^\s*\d{1,3}(?:[.,\s]\d{3})*\s*(?:ден|МКД|MKD)\.?\s*$/i.test(e.innerText || ''));
      for (const pe of priceEls) {
        let el = pe.parentElement;
        for (let i = 0; i < 8 && el; i++, el = el.parentElement) {
          const a = el.querySelector('a[href]') || el.closest('a[href]');
          const t = el.innerText || '';
          if (a && t.length > 20 && t.length < 700) {
            if (!seen.has(el)) { seen.add(el); { const im = el.querySelector('img'); out.push({ href: a.href, text: t, alt: (im || {}).alt || '', img: im ? (im.currentSrc || im.src || im.dataset.src || '') : '' }); } }
            break;
          }
        }
      }
      return out;
    });
    for (const c of cards) {
      const clean = c.text.replace(/\d+\s*[xх×]\s*[\d.,]+\s*(?:ден|МКД|MKD)\.?/gi, ' ');   // без рати (24 x 792 ден)
      const lab = re => { const m = clean.match(re); return m ? parseInt(m[1].replace(/[.,\s]/g, ''), 10) : null; };
      const club = lab(/Клуб цена:?\s*([\d.,\s]+?)\s*ден/i), reg = lab(/Редовна цена:?\s*([\d.,\s]+?)\s*ден/i);
      const ps = [...new Set([...clean.matchAll(/(\d{1,3}(?:[.,]\d{3})+|\d{3,7})\s*(?:ден|МКД|MKD)/gi)].map(m => parseInt(m[1].replace(/[.,]/g, ''), 10)))].filter(x => x >= 50);
      if (!ps.length || ps.length > 3) continue;
      const lines = c.text.split('\n').map(s => s.trim()).filter(s => s.length > 8 && !/ден|%|рати|кошничка|цена|залиха|шифра/i.test(s));
      const name = (lines.sort((a, b) => b.length - a.length)[0] || c.alt || '').slice(0, 120);
      if (!name) continue;
      const price = club || Math.min(...ps), old = reg || (ps.length > 1 ? Math.max(...ps) : null);
      const prev = items.get(c.href);
      if (!prev || price < prev.price) items.set(c.href, { name, price, old: old && old > price ? old : null, url: c.href, img: /^https:/.test(c.img) ? c.img : '' });
    }
    ok++;
    const body = await page.evaluate(() => document.body.innerText.replace(/\s+/g, ' ').slice(0, 160));
    const txt = await page.evaluate(() => document.body.innerText);
    const di = txt.search(/ден|МКД/i);
    debug.push({ u, cards: cards.length, denCount: (txt.match(/ден/g) || []).length, around: di >= 0 ? txt.slice(Math.max(0, di - 120), di + 40).replace(/\s+/g, ' ') : txt.slice(0, 200).replace(/\s+/g, ' '), sample: cards.slice(0, 2).map(c => c.text.replace(/\s+/g, ' ').slice(0, 160)) });
    console.error('setec', u, cards.length, '|', body);
  } catch (e) { err = e.message.slice(0, 80); console.error('setec', u, err); }
  await sleep(3000);
}
await browser.close();
const list = [...items.values()];
writeFileSync(OUT, JSON.stringify({
  updated: new Date().toISOString(), pages: ok, items: list, debug,
  st: list.length ? '✅ ' + list.length + ' производи' : (ok ? '⚠️ страниците се отворија, но не најдов цени' : '❌ не се отвора: ' + err),
}));
console.error('setec вкупно', list.length);
