# 手绘相机取景短片 · cam-shot-video

**3 张照片 → 12 秒 9:16 竖屏短片。**

举起一台手绘纸相机取景 → 咔嚓 → 取景窗里的现实显影成手绘漫画 → 硬切下一张。

![效果示例](docs/preview.jpg)

▶ **[看 12 秒演示成片](examples/demo.mp4)**（1080×1920，由本仓库自带的示例素材渲染，不含真人画面）

一个 WorkBuddy / CodeBuddy Skill，核心脚本也可以当普通命令行工具单独跑（Python + Node，无前端构建、无 npm 依赖、无云服务）。

```bash
git clone https://github.com/19927406010-hue/cam-shot-video.git
cd cam-shot-video
pip install -r requirements.txt
python scripts/check_env.py                 # 六项依赖体检（含 Chrome 能否真启动），缺什么会告诉你补法

# 用自带的示例素材跑一遍（不是真人，纯程序绘制的日落/夜城/森林）
python scripts/make_video.py \
  --images examples/assets/1_photo.jpg examples/assets/2_photo.jpg examples/assets/3_photo.jpg \
  --art    examples/assets/1_art.jpg   examples/assets/2_art.jpg   examples/assets/3_art.jpg \
  --out demo.mp4
```

换成自己的照片就把 `--images` / `--art` 指向本地文件，其余不动。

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

**底图一动不动。** 整支片子里只有相机卡片在弹入、微晃、快门震动；照片本身不推近、不漂移。这不是偷懒：窗内外是同一处取景，底图一缩放，观众就能看出「照片被人推了一下」，镂空感立刻破功。需要 Ken Burns 才加 `--bg-motion`。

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
python scripts/prep_art.py win --images me.jpg --scale 2
# → art_out/1_win.jpg，就是 1.45s 后窗里会出现的那块画面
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
pip install -r requirements.txt        # Pillow + imageio-ffmpeg（自带 ffmpeg，免去单独安装）
node -v                                # 必须 ≥ 22，否则没有内置 WebSocket
python scripts/check_env.py            # 六项依赖逐条体检，缺什么直接告诉你补法
```

`check_env.py` 会检查 Python / Pillow / Node / Chrome / **Chrome 能否真正启动** / ffmpeg，逐条给出版本与路径，退出码 1 表示有阻塞项：

```
环境自检  cam-shot-video
──────────────────────────────────────────────────────────────
[OK  ] Python         3.12.8
[OK  ] Pillow         11.0.0
[OK  ] Node.js        v22.12.0  (C:\Program Files\nodejs\node.exe)
[OK  ] Chrome / Edge  C:\Program Files\Google\Chrome\Application\chrome.exe
[OK  ] ffmpeg         ffmpeg version 7.0.2  (…/imageio_ffmpeg/binaries/ffmpeg-win64.exe)
──────────────────────────────────────────────────────────────
全部就绪，直接跑：python scripts/make_video.py --images a.jpg b.jpg c.jpg --out out.mp4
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

喂给模型的不该是整张 9:16 照片，而是**取景窗那一块**（补成 3:2）。整帧丢进去，模型会把脸画在画面正中，缩放裁切后窗里只剩半个下巴。这个换算交给 `prep_art.py`：

```bash
# 1) 裁出窗口区域并补到 3:2（1536×1024）→ art_src/1.jpg 2.jpg 3.jpg
python scripts/prep_art.py crop --images a.jpg b.jpg c.jpg --outdir art_src

# 2) 逐张跑图生图（提示词见 references/imagegen-prompt.md），结果放 gen/，
#    再裁回窗口比例 1.19:1（1180×988）
python scripts/prep_art.py back --images gen/1.jpg gen/2.jpg gen/3.jpg --outdir art

# 3) 渲染
python scripts/make_video.py \
  --images a.jpg b.jpg c.jpg \
  --art art/1.jpg art/2.jpg art/3.jpg \
  --out cam-shot.mp4
```

两个子命令都吃任意比例的输入：`crop` 先按 9:16 铺满再裁窗（窗口 1.19:1 比 3:2 瘦，左右各补 75px 凑数）；`back` 认出 3:2 就居中裁掉补边，已是 1.19:1 就直接缩放，其余比例按 cover 兜底。

### 4.3 竖版人像：先把人摆进取景窗

人像按**接近 1:1 的原生比例**摆放（不糊），头部正对取景窗中心，四周用**边缘像素外延 + 模糊**补成同色背景：

```bash
python scripts/compose_bg.py --photo me.jpg --out bg1.jpg --head "0.556,0.2385,0.46"
#                                                        └ 头部中心x, 头部中心y, 头部高度（0~1 相对照片）
```

生成后必须裁一次窗口确认是脸：

```bash
python scripts/prep_art.py win --images bg1.jpg --scale 2
```

两个容易搞反的点：

- **`cy` 调大 = 人像整体上移**。窗口位置固定，人往上走，窗里反而露出更靠下的部分；`h` 调大 = 头变小。
- **暗图要把 `--dim` 提上去**。默认 `0.78` 是给正常曝光的图压暗背景、衬出白色卡片的；夜拍或室内素材压在 0.78 会把人物糊成一团，用 `--dim 0.95~1.0`。

### 4.4 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--images` | 必填 | 2~6 张原图，顺序即成片顺序 |
| `--art` | — | 与 `--images` 一一对应的显影图 |
| `--out` | — | 输出 mp4 路径 |
| `--build` | 临时目录 | 保留中间产物；**复跑请换新目录** |
| `--fps` | 30 | 帧率 |
| `--shot-ms` | 4000 | 每镜时长（毫秒），3 镜 × 4000 = 12 秒 |
| `--bg-motion` | **关** | 底图缓慢推近（Ken Burns）。默认关：底图完全静止，只有相机卡片动 |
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

### 4.6 复现文档图

README 里的 `docs/preview.jpg`（同一镜的三个阶段）和 `docs/storyboard.jpg`（三镜分镜）都是脚本产物，改完样式可以直接重新生成：

```bash
python scripts/make_docs.py                       # 从 examples/demo.mp4 抽帧拼图
python scripts/make_docs.py --video out.mp4 --outdocs docs
```

时间点取自实际成片：0–0.55s 还没出现卡片、1.45s 按快门、1.85s 显影结束，所以三阶段取 1.30 / 1.68 / 3.20s；分镜取每镜起点 + 3.2s（显影已定住）。换了 `--shot-ms` 要同步改 `--shot-ms` 参数。

## 5. 目录结构

```
cam-shot-video/
├── SKILL.md                      完整 Skill 文档（触发条件、视觉规范、13 条排错表）
├── requirements.txt              Pillow + imageio-ffmpeg
├── assets/                       渲染模板
│   ├── stage.html                DOM 骨架
│   ├── stage.css                 卡片与取景窗几何
│   └── stage.js                  时间轴 → 样式的纯函数（__seek(ms)）
├── scripts/
│   ├── make_video.py             主入口：素材 → 渲染 → 编码
│   ├── check_env.py              环境自检（六项，含 Chrome 启动实测）
│   ├── prep_art.py               图生图前后处理（裁窗 / 补 3:2 / 裁回 / 看窗口）
│   ├── compose_bg.py             竖版人像摆进取景窗 + 背景补全
│   ├── make_docs.py              生成 README 的预览图与分镜图
│   ├── install.sh                装成 WorkBuddy / CodeBuddy Skill
│   └── render_frames.mjs         CDP 逐帧截图（零依赖）
├── examples/
│   ├── gen_demo_assets.py        生成演示场景（无真人素材）
│   ├── assets/                   演示用图（photo / art 各 3 张）
│   └── demo.mp4                  12 秒演示成片
├── references/
│   └── imagegen-prompt.md        图生图提示词与参数
└── docs/
    ├── preview.jpg               一镜三阶段（取景 / 显影中 / 完成）
    └── storyboard.jpg            三镜分镜对照
```

脚本之间的关系：

```
check_env.py      体检 → 缺依赖就去装
      │
      ▼
prep_art.py crop  ──► 图生图 ──►  prep_art.py back  ─┐
      │                                              │
      │（人像构图不对时）                              ▼
compose_bg.py ──► prep_art.py win（确认窗里是脸）──► make_video.py ──► mp4
                                                         │
                                                         ▼
                                                  make_docs.py（文档图）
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

**在 Docker / 云端 agent 里跑，卡在「Chrome DevTools 未就绪」？**
root 身份下 Chrome 会拒绝启动——它依赖的沙箱机制在 root 下不安全，进程直接 exit，调试端口根本不开。加 `--no-sandbox` 即可。本仓库的 `render_frames.mjs` 和慢速兜底路径已默认带上，本机想保留沙箱设 `CAMSHOT_SANDBOX=1`。如果还失败，`check_env.py` 会打出 Chrome 的原始 stderr，常见是缺 `libnss3` 等运行库。

**底图为什么不动？能推近吗？**
默认静止，要推近加 `--bg-motion`。但一般不建议：窗内外是同一处取景，底图缩放会让窗缘露出对不上的内容，镂空感会在那一瞬间消失。

**换个卡片比例要注意什么？**
`assets/stage.css` 的 `.win` 四个百分比、`scripts/make_video.py` 的 `WIN_BOX`、`scripts/compose_bg.py` 的取景窗位置，三处必须同步改，否则窗内外会错位。

## 7. 作为 WorkBuddy / CodeBuddy Skill 安装

```bash
bash scripts/install.sh                 # 复制到 ~/.workbuddy/skills/cam-shot-video
bash scripts/install.sh --link          # 建软链（改代码即时生效，适合改模板）
bash scripts/install.sh --target ~/.claude/skills   # 装到别处
bash scripts/install.sh --force         # 覆盖同名 skill
```

脚本只带运行需要的文件（`SKILL.md` `assets/` `scripts/` `references/`），不会把 `.git` 和示例素材一起塞进去。装完**新开一个对话**，技能列表里才会出现——当前会话不会热加载。

手工安装也行：把整个目录放进 `~/.workbuddy/skills/cam-shot-video/`。`SKILL.md` 的 frontmatter 已符合 Skill 规范。

## 8. 许可

[MIT](LICENSE)。可自由商用、修改、闭源再分发，保留版权声明即可。

取景窗显影这一效果的创意来自参考短片，本项目只做了机制还原与技术实现。
