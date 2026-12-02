// Reusable still previews of the exact composition that will be rendered.
const fs = require('fs');
const path = require('path');
const {pathToFileURL} = require('url');

async function main() {
  const [workspace, scriptFile, output] = process.argv.slice(2);
  const script = JSON.parse(fs.readFileSync(scriptFile, 'utf8'));
  const puppeteer = require(process.env.PHONGBAN_PUPPETEER);
  const browser = await puppeteer.launch({
    executablePath: process.env.PHONGBAN_CHROME, headless: true,
    args: ['--no-sandbox', '--allow-file-access-from-files'], protocolTimeout: 60000,
  });
  fs.mkdirSync(output, {recursive: true});
  try {
    const page = await browser.newPage();
    await page.setViewport({width: 1080, height: 1920, deviceScaleFactor: 1});
    await page.goto(pathToFileURL(path.join(workspace, 'index.html')).href, {waitUntil: 'load'});
    const fontsLoaded = await page.evaluate(async () => {
      const faces = await document.fonts.load('600 24px "Be Vietnam Pro"', 'Tiếng Việt');
      return faces.length > 0 && faces.every(face => face.status === 'loaded');
    });
    const times = script.scenes.map(s => s.start + Math.min(1.5, (s.end - s.start) / 2));
    const subtitles = await page.evaluate(() => [...document.querySelectorAll('.subtitle')]
      .map(el => Number(el.dataset.start) + Number(el.dataset.duration) / 2));
    const samples = [...new Set([...times, ...subtitles])].sort((a, b) => a - b);
    const frames = [];
    for (const [i, time] of samples.entries()) {
      const data = await page.evaluate(async time => {
        window.__timelines.main.seek(time);
        const waits = [];
        for (const el of document.querySelectorAll('.clip')) {
          const start = Number(el.dataset.start), end = start + Number(el.dataset.duration);
          const active = time >= start && time < end;
          el.style.visibility = active ? 'visible' : 'hidden';
          if (el.tagName === 'VIDEO' && active) {
            waits.push(new Promise((resolve, reject) => {
              const timer = setTimeout(() => reject(new Error('Video seek timed out')), 10000);
              const done = () => { clearTimeout(timer); resolve(); };
              el.addEventListener('seeked', done, {once: true});
              const target = time - start + Number(el.dataset.mediaStart || 0);
              if (Math.abs(el.currentTime - target) < 0.001 && el.readyState >= 2) done();
              else el.currentTime = target;
            }));
          }
        }
        await Promise.all(waits);
        const rect = el => {
          const r = el.getBoundingClientRect();
          return {x: r.x, y: r.y, width: r.width, height: r.height};
        };
        const text = [...document.querySelectorAll('.subtitle, #hook')]
          .filter(el => el.style.visibility === 'visible')
          .map(el => ({text: el.textContent, rect: rect(el),
            overflow: el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1}));
        const logo = document.querySelector('#logo');
        return {time, logo: logo ? rect(logo) : null, logoLoaded: !!logo && logo.complete && logo.naturalWidth > 0,
          text};
      }, time);
      const image = path.join(output, `layout-${String(i).padStart(3, '0')}.png`);
      await page.screenshot({path: image});
      frames.push({...data, fontsLoaded, image});
    }
    fs.writeFileSync(path.join(output, 'layout.json'), JSON.stringify({frames}, null, 2));
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error.message); process.exit(1); });
