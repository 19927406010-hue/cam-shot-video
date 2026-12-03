/* ==========================================================
   确定性时间轴渲染器
   ----------------------------------------------------------
   __seek(ms) 是纯函数：同一个 ms 永远渲染出同一帧。
   渲染脚本逐帧调用它 + 截屏，所以这里禁止任何 transition/动画。
   ========================================================== */

let SHOT        = 4000;   // 每个镜头时长（boot 时会被 manifest.shotMs 覆盖）
const ENTER_AT  = 550;    // 卡片开始弹出
const ENTER_DUR = 620;    // 弹出时长
const SHUTTER   = 1450;   // 咔嚓（原片：卡片落定后几乎立刻按快门）
const ART_AT    = 1490;   // 显影开始（紧跟快门）
const ART_DUR   = 400;    // 显影时长（原片实测约 0.35s，整窗溶解）
// 原片实测：快门瞬间没有白闪，亮度是随显影平滑抬升的（YAVG 87→101）。
// 这里只留一层极轻的点击感，设 0 即完全关掉。
const FLASH_MAX = 0.12;
const FLASH_IN  = 40;
const FLASH_OUT = 110;

const $ = (s) => document.querySelector(s);
const bgEl   = $('#bg');
const card   = $('#card');
const inner  = $('#cardInner');
const artEl  = $('#art');
const flash  = $('#flash');
const title  = $('#camTitle');

let M = null;          // manifest
let curShot = -1;
let curArtSrc = '';

const clamp01 = (v) => v < 0 ? 0 : v > 1 ? 1 : v;
const easeOutCubic = (p) => 1 - Math.pow(1 - p, 3);
function easeOutBack(p) {
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(p - 1, 3) + c1 * Math.pow(p - 1, 2);
}

function setShot(i, shot) {
  if (i === curShot) return;
  curShot = i;
  bgEl.style.backgroundImage = `url("${shot.bg}")`;

  const src = shot.art || shot.bg;
  if (src !== curArtSrc) {
    artEl.src = src;
    curArtSrc = src;
  }
  artEl.classList.toggle('is-filtered', !shot.art);
}

window.__seek = function (ms) {
  if (!M) return;
  const i = Math.min(M.shots.length - 1, Math.floor(ms / SHOT));
  const shot = M.shots[i];
  const t = ms - i * SHOT;
  setShot(i, shot);

  /* ---------- 背景 ----------
     默认完全静止：照片就是照片，取景框在动、画面不跟着动。
     想要缓慢推近（Ken Burns）就在 manifest 里设 "bgMotion": true，或用 --bg-motion。 */
  if (M.bgMotion) {
    const bk = clamp01(t / SHOT);
    bgEl.style.transform = `scale(${(1.03 + 0.075 * bk).toFixed(5)}) ` +
                           `translate3d(0, ${(-10 + 20 * bk).toFixed(2)}px, 0)`;
  } else {
    bgEl.style.transform = 'none';
  }

  /* ---------- 卡片：弹出 / 浮动 / 震动 ---------- */
  const rot0 = (shot.rot !== undefined ? shot.rot : -6) * 2.2;   // 起手更歪
  const rot1 = (shot.rot !== undefined ? shot.rot : -6);

  let op = 0, scale = 0.80, rot = rot0, y = 46;

  if (t >= ENTER_AT) {
    const p = clamp01((t - ENTER_AT) / ENTER_DUR);
    const e = easeOutBack(p);
    scale = 0.80 + 0.20 * e;
    rot = rot0 + (rot1 - rot0) * e;
    y = 46 * (1 - e);
    op = clamp01(p / 0.28);
  }

  // 入场完成后叠加手持微晃
  const sinceIn = t - (ENTER_AT + ENTER_DUR);
  if (sinceIn > 0) {
    const w = sinceIn / 4200 * Math.PI * 2;
    rot += 0.55 * Math.sin(w);
    y   += 7 * Math.sin(w + 1.1);
  }

  // 快门震动
  const s = t - SHUTTER;
  if (s >= 0 && s < 340) {
    const k = Math.exp(-s / 85);
    rot += 1.7 * k * Math.sin(s / 24);
    scale += 0.026 * k;
    y -= 5 * k;
  }

  card.style.opacity = op.toFixed(4);
  card.style.transform =
    `translate3d(0, ${y.toFixed(2)}px, 0) rotate(${rot.toFixed(3)}deg) scale(${scale.toFixed(4)})`;

  /* ---------- 窗口显影 ---------- */
  // 纯透明度溶解：显影图不缩放，否则窗内画面会有「回缩」的位移感
  const pa = clamp01((t - ART_AT) / ART_DUR);
  artEl.style.opacity = pa.toFixed(4);
  artEl.style.transform = 'none';

  /* ---------- 快闪 ---------- */
  let fl = 0;
  const a = t - SHUTTER;
  if (a >= 0 && a < FLASH_IN) fl = a / FLASH_IN;
  else if (a >= FLASH_IN && a < FLASH_IN + FLASH_OUT) fl = 1 - (a - FLASH_IN) / FLASH_OUT;
  flash.style.opacity = (fl * FLASH_MAX).toFixed(4);
};

async function boot() {
  // 慢速兜底模式会把 manifest 内联进来（file:// 下不能 fetch）
  M = window.__MANIFEST__ || await (await fetch('manifest.json')).json();

  // 每镜时长以 manifest 为准，否则 --shot-ms 会失效（帧数按新时长截，镜头仍按 4000 切）
  if (M.shotMs) SHOT = M.shotMs;

  title.textContent = M.title || '2026 高光时刻';

  // 字号自适应：文案长了就缩
  const len = title.textContent.length;
  if (len > 9) title.setAttribute('font-size', String(Math.max(34, Math.round(50 * 9 / len))));

  // 预载全部素材，否则截帧会拍到缺图
  const files = new Set();
  M.shots.forEach((s) => { if (s.bg) files.add(s.bg); if (s.art) files.add(s.art); });
  await Promise.all([...files].map((f) => new Promise((res, rej) => {
    const im = new Image();
    im.onload = res;
    im.onerror = () => rej(new Error('图片加载失败: ' + f));
    im.src = f;
  })).map((p) => p.catch((e) => { console.error(e.message); })));

  // 字体就绪，避免文字跳字
  if (document.fonts && document.fonts.ready) await document.fonts.ready;

  window.__seek(0);

  // 慢速兜底模式：?t=1234 直接定格到某一毫秒
  const tp = new URLSearchParams(location.search).get('t');
  if (tp !== null) window.__seek(Number(tp));

  window.__ready = true;
}

boot();
