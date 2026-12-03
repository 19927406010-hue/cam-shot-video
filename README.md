# 手绘相机取景短片 · cam-shot-video

**3 张照片 → 12 秒 9:16 竖屏短片。**

举起一台手绘纸相机取景 → 咔嚓 → 取景窗里的现实显影成手绘漫画 → 硬切下一张。

![效果示例](docs/preview.jpg)

▶ **[看 12 秒演示成片](examples/demo.mp4)**（1080×1920，由本仓库自带的示例素材渲染，不含真人画面）

一个 WorkBuddy / CodeBuddy Skill，核心脚本也可以当普通命令行工具单独跑（Python + Node，无前端构建、无 npm 依赖、无云服务）。

---

## 1. 玩法

### 观众看到什么

每张照片走同一套动作，每镜 4 秒：

| 时间 | 画面 |
|---|---|
| 0 – 0.55s | 纯实拍，相机还没出现 |
| 0.55 – 1.17s | 手绘纸相机斜着「弹」进画面，`easeOutBack` 过冲回弹 |
| 1.17 – 1.45s | 举着相机取景，卡片轻微手抖（±0.5°，4.2s 周期） |
| **1.45s** | 咔嚓：快门声 + 卡片震动 + 极轻白闪（`FLASH_MAX=0.12`） |
| 1.49 – 1.89s | 窗内画面**整窗溶解**成手绘漫画，四边同时变 |
| 1.89 – 4.00s | 定住看画，然后硬切下一镜 |

**爽感来自后半段那 2 秒静止**——不是靠更多动效，而是靠「拍到了」这件事被确认。

### 为什么成立：不是给照片套框，是真镂空

```
┌─ 底图   .bg      整帧照片，铺满 1080×1920
├─ 相机   .card    SVG 画的纸相机，机身中间用 mask 挖了一个洞
└─ 显影层 .art     AI 手绘漫画，被 .win（洞的位置）以 overflow:hidden 裁住
```

洞是真挖的，所以取景时窗里透出的就是底图本身，「举着相机」在物理上成立；咔嚓后 `.art` 淡入盖住窗口，观感就成了「相机把现实拍成了画」。

这同时解决了图生图的硬伤：**AI 重绘不可能像素级复现原构图，但只要它只出现在挖好的洞里，错位就被蒙版吃掉了。** 所以 `--art` 只需要「构图大致相同」，不需要像素级对齐。

三镜并排（窗外是实拍，窗内是手绘）：

![三镜分镜](docs/storyboard.jpg)

## 2. 输入要求

### 照片

| 项 | 要求 | 不满足会怎样 |
|---|---|---|
| 数量 | 2~6 张，推荐 **3 张** | 3 张 = 12 秒，正好一个短视频节奏 |
| 方向 | 竖构图优先（横图也可，会居中裁切） | 横图裁成 9:16 会损失两侧 |
| 分辨率 | 宽度 **≥ 1080px** | 取景窗要放大 2 倍，低于 1080 会糊 |
| 黑边 | **必须先裁掉** | 带黑边的素材会被一起画进手绘层 |
| 顺序 | 传入顺序 = 成片顺序 | 顺序错了成片得重渲 |

**最关键的一条——主体必须落在取景窗里。**

取景窗在画面纵向 **42.7% ~ 68.4%** 这一段（中心 55.6%）。竖版人像的脸通常在 25%~30%，直接铺满 9:16 的话窗里看到的是**脖子，不是脸**。

自检一条命令：

```bash
# 把照片按 9:16 铺满后，看看取景窗里到底是什么
python -c "from PIL import Image; im=Image.open('me.jpg').convert('RGB'); w,h=im.size; s=max(1080/w,1920/h); im=im.resize((round(w*s),round(h*s))); l=(im.width-1080)//2; t=(im.height-1920)//2; im.crop((l+164,t+820,l+754,t+1314)).save('win.jpg')"
```

窗里是肩膀或空白，就走 `scripts/compose_bg.py` 重排构图（见 4.3）。

### 显影图（可选，但决定像不像原片）

每张照片配一张**同构图的手绘漫画**，这是「咔嚓后变画」的唯一来源。

| 项 | 要求 |
|---|---|
| 构图 | 主体位置、大小、朝向与原图一致（靠图生图的 `input_fidelity` 约束） |
| 风格 | 多张必须统一，否则三个镜头像三个画师画的 |
| 尺寸 | 比例 **1.19:1**（如 1180×988），或整帧 9:16 让脚本自己裁 |
| 数量 | 顺序必须与 `--images` 一一对应 |

不传 `--art` 时脚本会退化成「原色 + 描边」，干净但没有漫画感——**真正的同款必须靠图生图**，参数见 [`references/imagegen-prompt.md`](references/imagegen-prompt.md)。

## 3. 依赖与配置

| 依赖 | 版本 | 用途 |
|---|---|---|
| Python | 3.9+ | 素材处理与合成 |
| Pillow | ≥ 9 | 图片裁切、缩放、滤镜 |
| Node.js | **≥ 22** | 内置 WebSocket，用来驱动 CDP |
| Chrome / Edge | 任意近代版本 | 无头渲染 |
| ffmpeg | 任意近代版本 | 编码成 mp4 |

```bash
pip install pillow imageio-ffmpeg     # imageio-ffmpeg 可选，装了就不用单独装 ffmpeg
node -v                                # 必须 ≥ 22，否则没有内置 WebSocket
```

自动探测顺序：`ffmpeg` 先找 `imageio-ffmpeg` 自带的，再找 `PATH`；浏览器按 Chrome → Edge 依次找 Windows / macOS / Linux 的默认路径。

找不到时用环境变量指定：

```bash
export CHROME_PATH="/path/to/chrome"
export FFMPEG_PATH="/path/to/ffmpeg"
```

## 4. 使用方法

### 4.1 最短路径

```bash
python scripts/make_video.py \
  --images a.jpg b.jpg c.jpg \
  --out cam-shot.mp4
```

全程约 1 分钟（360 帧）。成功时输出：

```json
{"ok": true, "video": "cam-shot.mp4", "duration": 12.0, "fps": 30, "shots": 3, "sizeMB": 4.52}
```

### 4.2 带 AI 手绘

```bash
# 1) 每张图单独跑一次图生图，得到 art1/2/3（参数见 references/imagegen-prompt.md）
# 2) 渲染
python scripts/make_video.py \
  --images a.jpg b.jpg c.jpg \
  --art art/art1.jpg art/art2.jpg art/art3.jpg \
  --out cam-shot.mp4
```

### 4.3 竖版人像：先把人摆进取景窗

人像按**接近 1:1 的原生比例**摆放（不糊），头部正对取景窗中心，四周用**边缘像素外延 + 模糊**补成同色背景：

```bash
python scripts/compose_bg.py --photo me.jpg --out bg1.jpg --head "0.556,0.2385,0.46"
#                                                        └ 头部中心x, 头部中心y, 头部高度（0~1 相对照片）
```

生成后必须裁一次窗口确认是脸：

```bash
python -c "from PIL import Image; Image.open('bg1.jpg').crop((164,820,754,1314)).save('win.jpg')"
```

### 4.4 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--images` | 必填 | 2~6 张原图，顺序即成片顺序 |
| `--art` | — | 与 `--images` 一一对应的显影图 |
| `--out` | — | 输出 mp4 路径 |
| `--build` | 临时目录 | 保留中间产物；**复跑请换新目录** |
| `--fps` | 30 | 帧率 |
| `--shot-ms` | 4000 | 每镜时长（毫秒），3 镜 × 4000 = 12 秒 |
| `--title` | `2026 高光时刻` | 卡片上印的文字（超 9 字自动缩字号） |
| `--rot` | `-7,5,-4` | 每镜倾角，逗号分隔，不足会循环 |
| `--audio` | — | 背景音乐；传入后会盖掉快门声 |
| `--no-sound` | false | 完全不合成快门声 |

### 4.5 生成演示素材

仓库自带的示例场景（日落 / 夜城 / 森林）由代码绘制，可随时重新生成，也用来跑冒烟测试：

```bash
python examples/gen_demo_assets.py --out examples/assets
python scripts/make_video.py \
  --images examples/assets/1_photo.jpg examples/assets/2_photo.jpg examples/assets/3_photo.jpg \
  --art    examples/assets/1_art.jpg   examples/assets/2_art.jpg   examples/assets/3_art.jpg \
  --out examples/demo.mp4
```

## 5. 目录结构

```
cam-shot-video/
├── SKILL.md                      完整 Skill 文档（触发条件、视觉规范、13 条排错表）
├── assets/                       渲染模板
│   ├── stage.html                DOM 骨架
│   ├── stage.css                 卡片与取景窗几何
│   └── stage.js                  时间轴 → 样式的纯函数（__seek(ms)）
├── scripts/
│   ├── make_video.py             主入口：素材 → 渲染 → 编码
│   ├── render_frames.mjs         CDP 逐帧截图（零依赖）
│   └── compose_bg.py             竖版人像摆进取景窗 + 背景补全
├── examples/
│   ├── gen_demo_assets.py        生成演示场景（无真人素材）
│   └── assets/                   演示用图
├── references/
│   └── imagegen-prompt.md        图生图提示词与参数
└── docs/preview.jpg              效果示例
```

几何常数分布在三处，改卡片比例时必须同步：`assets/stage.css` 的 `.win` 四个百分比、`scripts/make_video.py` 的 `WIN_BOX`、`scripts/compose_bg.py` 的取景窗位置。

## 6. 常见问题

**为什么是逐帧渲染，不是录屏？**
CSS 动画不可控：帧率、时长、清晰度都随机器变，声音也对不上帧。这里把动效写成「时间 → 样式」的纯函数，逐帧调 `window.__seek(ms)` 再截图，同一毫秒永远渲染同一帧。

**显影图和背景对不齐怎么办？**
必须按取景窗在 1080×1920 里的真实矩形 `(164, 820, 590, 494)` 裁。第一版直接 `cover` 裁整图，窗里窗外同一只玩偶对不上，一眼穿帮。

**复跑报错「安全删除被拦截」？**
渲染器启动会清空 `build/frames`，帧数多时会被拦下。换个新的 `--build` 目录即可。

**颜色偏了？**
JPEG 序列帧是全彩域，编码时显式转 `out_color_matrix=bt709:out_range=tv`，否则部分播放器偏色。脚本已内置。

**为什么快门没有白闪？**
原片实测逐帧 YAVG 是 87→101 平滑上升，**没有白闪**，画面变亮是奶油纸底显影造成的。第一版加的满屏白闪是臆想的，还会糊掉显影过程。

**滤镜能代替 AI 手绘吗？**
不能。试过 posterize、调色板量化、DoG 描边，前两种会把照片搞成脏色块。兜底方案是「保留原色 + 只叠一层勾线」，干净但不等于漫画感。

**换个卡片比例要注意什么？**
`assets/stage.css` 的 `.win` 四个百分比、`scripts/make_video.py` 的 `WIN_BOX`、`scripts/compose_bg.py` 的取景窗位置，三处必须同步改，否则窗内外会错位。

## 7. 作为 WorkBuddy / CodeBuddy Skill 安装

整个目录放进 `~/.workbuddy/skills/cam-shot-video/`，新开一个对话即可在技能列表里看到。`SKILL.md` 的 frontmatter 已符合 Skill 规范。

## 8. 许可

[MIT](LICENSE)。可自由商用、修改、闭源再分发，保留版权声明即可。

取景窗显影这一效果的创意来自参考短片，本项目只做了机制还原与技术实现。
