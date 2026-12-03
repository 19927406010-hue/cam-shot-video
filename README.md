# 手绘相机取景短片 · cam-shot-video

**3 张照片 → 12 秒 9:16 竖屏短片。**

举起一台手绘纸相机取景 → 咔嚓 → 取景窗里的现实显影成手绘漫画 → 硬切下一张。

这是一个 WorkBuddy / CodeBuddy Skill，核心脚本也可以当普通命令行工具单独使用（Python + Node，无前端构建）。

---

## 效果长什么样

| 时间 | 画面 |
|---|---|
| 0 – 0.55s | 纯实拍，相机还没出现 |
| 0.55 – 1.45s | 手绘纸相机斜着「弹」进画面，带过冲回弹，随后轻微手抖 |
| 0.2 – 1.45s | 举着相机取景：**取景窗是真空的**，窗里看到的就是窗外那张照片本身 |
| 1.45s | 咔嚓（快门声由 WebAudio 现合成，无音频文件）+ 卡片轻微震动 |
| 1.45 – 1.85s | 窗内画面**整窗溶解**成手绘漫画，约 0.4 秒 |
| 1.85 – 4.0s | 定住看画，然后硬切下一镜 |

每镜 4 秒，3 镜正好 12 秒；改成 2~6 张即得 8~24 秒。

## 原理：两层图 + 一个真镂空的洞

这个效果**不是「给照片套个框」**，而是「你真的举着一台纸相机在看世界」。区别在于取景窗必须是**真镂空**的：

```
┌─ 底图  .bg           整帧照片，铺满 1080×1920
├─ 相机卡片  .card     SVG 画的纸相机，机身中间用 mask 挖了一个洞
└─ 显影层  .art        AI 手绘漫画，被 .win（洞的位置）以 overflow:hidden 裁住
```

因为洞是真挖的，取景时窗里透出的就是底图本身，「举着相机」在物理上成立；咔嚓后 `.art` 淡入盖住窗口，观感就成了「相机把现实拍成了画」。

这也顺便解决了图生图的硬伤：**AI 重绘不可能像素级复现原构图，但只要它只出现在挖好的洞里，错位就被蒙版吃掉了**。所以 `--art` 传入的手绘图只需「构图大致相同」，不需要像素级对齐。

## 为什么是逐帧渲染，不是录屏

CSS 动画不可控：帧率、时长、清晰度都随机器变，WebAudio 的声音也对不上帧。

所以整套动效写成了**「时间 → 样式」的纯函数**：

```
stage.js 的 window.__seek(ms)                同一个 ms 永远渲染同一帧
        ↓
render_frames.mjs 用 CDP 逐帧调它并截图       Node ≥22 自带 WebSocket，零依赖
        ↓
ffmpeg 编码 1080×1920 / 30fps / H.264 / bt709
```

好处：每帧可复现、不吃显卡、改节奏只改一个常量。代价是一次要渲染 360 帧（约 1 分钟）。

## 快速开始

### 依赖

| 依赖 | 版本 | 说明 |
|---|---|---|
| Python | 3.9+ | 素材处理与合成 |
| Pillow | — | `pip install pillow` |
| Node.js | **≥ 22** | 需要内置 WebSocket / fetch |
| Chrome 或 Edge | — | 无头渲染，脚本自动探测 |
| ffmpeg | — | 编码；装了 `imageio-ffmpeg` 会自动用自带的 |

```bash
pip install pillow imageio-ffmpeg     # imageio-ffmpeg 可选，但有它就不用单独装 ffmpeg
node -v                               # 确认 ≥ 22
```

Chrome/Edge、ffmpeg 找不到时，用 `CHROME_PATH` / `FFMPEG_PATH` 环境变量指定。

### 最简用法

```bash
python scripts/make_video.py \
  --images a.jpg b.jpg c.jpg \
  --out cam-shot.mp4
```

不给 `--art` 时，脚本会自动给窗内画面叠一层手绘描边当显影层——能用，但只是「描边定妆照」，没有真正的漫画感。

### 带 AI 手绘的完整用法

```bash
# 1. 图片顺序 = 成片顺序
# 2. 每张图单独跑一次图生图（见 references/imagegen-prompt.md），得到 art1/2/3
# 3. 渲染
python scripts/make_video.py \
  --images a.jpg b.jpg c.jpg \
  --art art/art1.jpg art/art2.jpg art/art3.jpg \
  --out cam-shot.mp4
```

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--images` | 必填 | 2~6 张原图，顺序即成片顺序 |
| `--art` | — | 与 `--images` 一一对应的显影图 |
| `--out` | — | 输出 mp4 路径 |
| `--build` | 临时目录 | 中间产物目录；复跑请换新目录（见 FAQ） |
| `--fps` | 30 | 帧率 |
| `--shot-ms` | 4000 | 每镜时长（毫秒），3 镜 × 4000 = 12 秒 |
| `--title` | `2026 高光时刻` | 卡片上印的文字 |
| `--rot` | `-7,5,-4` | 每镜倾角，逗号分隔；少于镜头数会循环 |
| `--audio` | — | 背景音乐；传入后会盖掉快门声 |
| `--no-sound` | false | 完全不合成快门声 |

## 竖版人像必读：先把人摆进取景窗

**取景窗在画面纵向是 42.7% ~ 68.4%，中心在 55.6%。** 而竖版人像的头部通常在 25%~30%——这两个数天生对不上，直接 `cover` 到 9:16，窗口里看到的是**脖子或胸口，不是脸**。

反过来硬把脸放大到窗口位置又要 3~4 倍缩放，低分辨率照片会糊。

解法是 `scripts/compose_bg.py`：人像按**接近 1:1 的原生比例**摆放（不糊），头部正对取景窗中心，四周用**边缘像素外延 + 模糊**补成同色背景。

```bash
python scripts/compose_bg.py --photo me.jpg --out bg1.jpg --head "0.556,0.2385,0.46"
# --head = 头部中心 x, 头部中心 y, 头部高度   （都是相对照片的 0~1 比例）
```

生成后用这条命令检查窗里是不是脸：

```bash
python -c "from PIL import Image; Image.open('bg1.jpg').crop((164,820,754,1314)).save('win.jpg')"
```

## 目录结构

```
cam-shot-video/
├── SKILL.md                      完整 Skill 文档（玩法/流程/视觉规范/排错表）
├── assets/                       渲染模板
│   ├── stage.html                DOM 骨架
│   ├── stage.css                 卡片与取景窗几何
│   └── stage.js                  时间轴 → 样式的纯函数
├── scripts/
│   ├── make_video.py             主入口：素材 → 渲染 → 编码
│   ├── render_frames.mjs         CDP 逐帧截图（零依赖）
│   └── compose_bg.py             竖版人像摆进取景窗 + 背景补全
└── references/
    └── imagegen-prompt.md        图生图提示词与参数
```

几何常数分布在三处，改卡片比例时必须同步：`assets/stage.css` 的 `.win` 四个百分比、`scripts/make_video.py` 的 `WIN_BOX`、`scripts/compose_bg.py` 的取景窗位置。

## 踩过的坑

**显影图必须按取景窗的真实矩形裁。** 第一版直接 `cover` 裁整张图，结果窗里窗外同一只玩偶对不上，一眼穿帮。现在按 1080×1920 里的精确矩形 `(164, 820, 590, 494)` 裁。

**滤镜假装不了手绘。** 试过 posterize、调色板量化、DoG 描边，前两种都把照片搞成脏色块。最终兜底方案是「保留原色 + 只叠一层勾线」，干净但不等于漫画感；真正的同款必须靠图生图。

**原片快门没有白闪。** 逐帧 YAVG 是 87→101 平滑上升，画面变亮是奶油纸底显影造成的。第一版加的满屏白闪是自己臆想的，还把显影过程糊掉了。

**复跑要换新的 `--build` 目录。** 渲染器启动时会清空 `build/frames`，帧数多时会被安全层拦下。

**编码要显式转 bt709 有限范围。** JPEG 序列帧是全彩域，不写 `out_color_matrix=bt709:out_range=tv` 部分播放器会偏色。

## 作为 WorkBuddy / CodeBuddy Skill 安装

把整个目录放进 `~/.workbuddy/skills/cam-shot-video/`，新开一个对话即可在技能列表里看到。`SKILL.md` 的 frontmatter 已符合 Skill 规范。

## 许可

MIT，见 [LICENSE](LICENSE)。可自由商用、修改、闭源再分发，保留版权声明即可。

取景窗显影这一效果的创意来自参考短片，本项目只做了机制还原与技术实现。
