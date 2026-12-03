# 显影图生成规范（ImageGen 图生图）

目标：把用户的实拍照片转成**同一构图的手绘漫画**，用作相机取景窗里"咔嚓后显影"的画面。

## 调用方式

```
ImageGen(
  image1 = "<取景窗裁图：从 bgN.jpg 裁 (164,820,590,494) 后向外补到 3:2 的图>",
  prompt = <下面的提示词>,
  size = "1536x1024",          # 横向 3:2，因为取景窗是 1.19:1 的横图
  quality = "high",
  input_fidelity = "high"      # 关键：越高越保构图
)
```

- **一张图一次调用**，不要一次塞三张（`image1/image2/image3` 是给"多图参考融合"用的，会把三张混在一起）
- `size` 必须是**横向** `1536x1024`。取景窗 590×494 是横的，喂竖版会被模型重新构图，裁回窗口就错位
- 喂进去的**不是整张原图**，是窗口那一块补到 3:2 的裁图 —— 这样模型不需要判断"画面哪部分是重点"
- 生成后按记录的矩形裁回 ≈1.19:1，转存成 `art1.jpg / art2.jpg / art3.jpg`，顺序对齐原图
- 生成图右下角通常带「AI生成」水印，裁回窗口范围后正好落在裁切线外，不用额外处理

## 提示词模板（直接复制改主体）

```
把这张照片完整重绘成日系手绘漫画插画，严格保持原来的构图、机位、人物/物体的位置比例和朝向不变。
风格：彩色铅笔 + 蜡笔淡彩，柔和的奶油纸底色，干净的深棕色勾线（线条略有手绘抖动），
平涂上色，颜色比原图更明亮通透，保留原图的主要色相。
不要出现：写实照片质感、3D 渲染、过度阴影、油画画笔肌理、文字、水印、边框、贴纸。
画面边缘不要留白，整张图铺满。
```

英文版（模型对英文更稳，二选一）：

```
Redraw this photo as a Japanese hand-drawn comic illustration. Keep the exact same composition,
camera angle, and the position/scale/orientation of every subject — do not crop, zoom, or rearrange.
Style: colored pencil and pastel, warm cream paper tone, clean dark-brown ink outlines with slight
hand-drawn wobble, flat color fills, colors brighter and more translucent than the photo but keeping
the original hues.
Avoid: photorealistic texture, 3D render, heavy shadows, oil-paint strokes, text, watermark, borders,
stickers. Fill the entire frame, no white margins.
```

## input_fidelity 怎么定

| 取值 | 效果 | 什么时候用 |
|---|---|---|
| `high` | 几乎不改编排，只换画风 | **默认**。人物脸、商品、宠物必须认得出 |
| `medium` | 允许轻微美化/重排 | 原图背景杂乱、想让人物更突出 |
| `low` | 大幅改写，容易换人 | 只要"那张照片的氛围"，不要具体内容时 |

三张图**必须用同一个 fidelity**，否则三个镜头风格会跳。

## 验收标准（生成后自己看一遍）

1. 主体位置和原图对得上（把两张图并排比一眼）
2. 没有多出/少掉主体（尤其合影人数、桌上的东西）
3. 三张的线条粗细、纸底色、饱和度基本一致
4. 没有文字、水印、四边留白

不合格就调 `input_fidelity` 或加一句 "keep the layout identical, only change the rendering style" 重出。

## 成本

单张约 5-10 积分。3 张约 15-30 积分。**调用前必须先告知用户张数和大致积分，得到同意再生成。**
