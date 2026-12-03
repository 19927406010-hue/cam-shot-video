#!/usr/bin/env node
/* ==========================================================
   逐帧渲染器：驱动无头 Chrome，把 stage 页面按固定时间步长截成序列帧
   ----------------------------------------------------------
   用法：
     node render_frames.mjs --dir <build> --out <frames> [--fps 30] [--chrome <path>]
   前置：
     <build>/stage.html  <build>/manifest.json  以及素材图
   输出：
     <frames>/frame_00000.jpg ...
   依赖：
     Node >= 22（内置 WebSocket / fetch），系统已安装 Chrome
   ========================================================== */

import http from 'node:http';
import { spawn } from 'node:child_process';
import { mkdir, writeFile, rm, readFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import net from 'node:net';

/* ---------- 参数 ---------- */
const argv = process.argv.slice(2);
const arg = (k, d) => {
  const i = argv.indexOf('--' + k);
  return i >= 0 ? argv[i + 1] : d;
};
const DIR   = path.resolve(arg('dir', '.'));
const OUT   = path.resolve(arg('out', 'frames'));
const FPS   = Number(arg('fps', 30));
const CHROME = arg('chrome', '');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.png': 'image/png', '.webp': 'image/webp',
  '.svg': 'image/svg+xml', '.mp4': 'video/mp4',
};

/* ---------- 工具 ---------- */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function freePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.once('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const p = srv.address().port;
      srv.close(() => resolve(p));
    });
  });
}

function staticServer(root) {
  return new Promise((resolve) => {
    const srv = http.createServer(async (req, res) => {
      try {
        const url = decodeURIComponent(req.url.split('?')[0]);
        const file = path.join(root, url === '/' ? '/stage.html' : url);
        if (!file.startsWith(root)) { res.writeHead(403).end(); return; }
        const buf = await readFile(file);
        res.writeHead(200, {
          'Content-Type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream',
          'Cache-Control': 'no-store',
        });
        res.end(buf);
      } catch {
        res.writeHead(404).end('not found');
      }
    });
    srv.listen(0, '127.0.0.1', () => resolve(srv));
  });
}

function findChrome(explicit) {
  const cands = [
    explicit,
    process.env.CHROME_PATH,
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ].filter(Boolean);
  return cands.find((p) => existsSync(p));
}

/* ---------- 极简 CDP 客户端 ---------- */
class CDP {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    ws.addEventListener('message', (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
      }
    });
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    const payload = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;
    this.ws.send(JSON.stringify(payload));
    return new Promise((resolve, reject) => this.pending.set(id, { resolve, reject }));
  }
}

function connect(url) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url);
    ws.addEventListener('open', () => resolve(new CDP(ws)));
    ws.addEventListener('error', (e) => reject(new Error('DevTools 连接失败: ' + (e.message || ''))));
  });
}

/* ---------- 主流程 ---------- */
async function main() {
  if (typeof WebSocket !== 'function') {
    console.error('NODE_NO_WEBSOCKET');
    process.exit(2);
  }

  const chrome = findChrome(CHROME);
  if (!chrome) {
    console.error('找不到 Chrome，请用 --chrome 指定路径或设置 CHROME_PATH');
    process.exit(3);
  }

  await rm(OUT, { recursive: true, force: true });
  await mkdir(OUT, { recursive: true });

  // 读 manifest 算总帧数
  const manifest = JSON.parse(await readFile(path.join(DIR, 'manifest.json'), 'utf8'));
  const shotMs = manifest.shotMs || 4000;
  const totalMs = shotMs * manifest.shots.length;
  const totalFrames = Math.round(totalMs / 1000 * FPS);

  const srv = await staticServer(DIR);
  const webPort = srv.address().port;

  const devPort = await freePort();
  const profile = path.join(os.tmpdir(), 'camshot-' + Date.now());

  const proc = spawn(chrome, [
    '--headless=new',
    '--hide-scrollbars',
    '--mute-audio',
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-extensions',
    '--disable-background-timer-throttling',
    '--disable-renderer-backgrounding',
    '--disable-dev-shm-usage',
    '--force-device-scale-factor=1',
    '--window-size=1080,1920',
    `--user-data-dir=${profile}`,
    `--remote-debugging-port=${devPort}`,
    'about:blank',
  ], { stdio: 'ignore' });

  let cdp = null;
  try {
    // 等 DevTools 起来
    let ver = null;
    for (let i = 0; i < 80; i++) {
      try {
        ver = await (await fetch(`http://127.0.0.1:${devPort}/json/version`)).json();
        if (ver && ver.webSocketDebuggerUrl) break;
      } catch { /* 还没起来 */ }
      await sleep(250);
    }
    if (!ver) throw new Error('Chrome DevTools 未就绪');

    cdp = await connect(ver.webSocketDebuggerUrl);

    const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
    const S = sessionId;

    await cdp.send('Page.enable', {}, S);
    await cdp.send('Runtime.enable', {}, S);
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: 1080, height: 1920, deviceScaleFactor: 1, mobile: true,
    }, S);
    await cdp.send('Emulation.setVisibleSize', { width: 1080, height: 1920 }, S).catch(() => {});

    const url = `http://127.0.0.1:${webPort}/stage.html`;
    await cdp.send('Page.navigate', { url }, S);

    // 等素材全部加载
    let ready = false;
    for (let i = 0; i < 120; i++) {
      const r = await cdp.send('Runtime.evaluate', {
        expression: 'window.__ready === true', returnByValue: true,
      }, S).catch(() => null);
      if (r && r.result && r.result.value === true) { ready = true; break; }
      await sleep(250);
    }
    if (!ready) throw new Error('页面未就绪（素材加载失败？请检查 manifest 里的图片路径）');

    // 逐帧
    const pad = (n) => String(n).padStart(5, '0');
    for (let f = 0; f < totalFrames; f++) {
      const t = f * 1000 / FPS;
      // 先 seek，再等两帧 rAF，确保真机上已合成
      await cdp.send('Runtime.evaluate', {
        expression: `new Promise(r=>{window.__seek(${t.toFixed(2)});requestAnimationFrame(()=>requestAnimationFrame(r));})`,
        awaitPromise: true,
      }, S);

      const shot = await cdp.send('Page.captureScreenshot', {
        format: 'jpeg', quality: 95, fromSurface: true, captureBeyondViewport: false,
      }, S);

      await writeFile(path.join(OUT, `frame_${pad(f)}.jpg`), Buffer.from(shot.data, 'base64'));

      if (f % 30 === 0 || f === totalFrames - 1) {
        process.stderr.write(`  帧 ${f + 1}/${totalFrames}\r`);
      }
    }
    process.stderr.write('\n');

    console.log(JSON.stringify({
      ok: true, frames: totalFrames, fps: FPS,
      duration: totalMs / 1000, dir: OUT,
    }));
  } finally {
    try { if (cdp) cdp.ws.close(); } catch {}
    try { proc.kill(); } catch {}
    try { srv.close(); } catch {}
    await sleep(150);
    try { await rm(profile, { recursive: true, force: true }); } catch {}
  }
}

main().catch((e) => {
  console.error('RENDER_FAILED: ' + e.message);
  process.exit(1);
});
