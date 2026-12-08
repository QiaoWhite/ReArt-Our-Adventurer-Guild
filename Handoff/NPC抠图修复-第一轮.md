# NPC 抠图修复 · 第一轮

2026-12-08 · 子任务【NPC 抠图与局部修复 P0】· 全部 CPU，零 GPU 提交，零可见窗口，未改动真实游戏目录

本文对应 `Handoff/DeepSeek-Harness-接手入口-2026-12-08.md` 第 2.2 节的完成条件。所有产物的原图、遮罩、对比图、脚本与哈希在 `F:/dsh-tmp/npc-fix/`（`MANIFEST.json` 收录 256 个文件的 sha256）。本文只做**现有原图的 CPU 返工**，不生成任何新图。

---

## 0. 结论速览

| 样例 | 诊断 | 本轮处理 | 判定 |
|---|---|---|---|
| **Eden / Worried** | 白袍与发丝被旧管线吃掉，根因已定位到具体判据 | 新 Alpha，白袍/头发/发辫完整恢复，原像素保留 | **通过**（残留 137 px 边缘，见 §3.4） |
| **Luana / Angry** | 生成图自带细矩形白框，旧抠图保留框线 | 长直线检测 + 人物保护区截断，框线清除 99.7%，裁切框重算 | **通过**（交叠处残留 23 px，见 §4.4） |
| **Misasa / Normal** | 不是「发缝孔洞」：是**透明区残留洋红 RGB** + **换装/换色/换构图** | 量化残留 + 原版/替换版比例量测 | **需返修**（返回美术，非遮罩问题） |
| **Barret / Normal** | 干净对照 | 同管线重抠，只改边缘 | **通过（无误修）** alpha 一致 99.78% |
| **Tavi / Normal, Happy** | 源图造型漂移确认；口型锚点画在**头饰上** | 逐帧诊断 + 母版与定位方案 | **需返修**（需新母版 + 改锚点算法） |
| **Yu / Normal, Custom** | 源图清白；脸部洞来自 **matte-v2 + 2K 放大** | 从源图重抠，脸部完整恢复 | **遮罩层可修**（造型仍需母版决议） |

**一句话**：旧管线的两个真实缺陷判据是 `near_white` 直接删除 与 `distance < 0.75·tolerance` 无条件删除；去掉它们、改用「人物分割定轮廓 + 色键连通性只做背景否决 + 只在轮廓环内按混合模型解 alpha」之后，Eden 的白袍/发辫、Yu 的脸、Luana 的白甲全部保住，而干净图几乎不动。

---

## 1. 环境与基线

```
OS      Windows, 工作目录 F:/Program Files/Steam/steamapps/common/Our Adventurer Guild
Python  3.12.10  numpy 2.5.5  Pillow 12.3.0  scipy 1.18.1  (项目 python, 未装 rembg)
隔离环境 F:/dsh-tmp/npc-fix/venv-rembg   rembg 2.0.89 + onnxruntime 1.32.0 (CPU) + pymatting 1.1.16 + scikit-image 0.26.0
GPU     继续暂停, 本轮 0 次 ComfyUI 提交
游戏目录 只读。所有取图走 GuildRepaint/tools/qc_sheet.py:AtlasSource (UnityFS 只读解码), 无写入
```

复现命令见 §9。哈希清单 `F:/dsh-tmp/npc-fix/MANIFEST.json`。

### 1.1 旧管线复现（已做到逐像素一致）

```
matte_keyed(F:/dsh-tmp/npc-art/anime-new/Eden/Worried.png, key="magenta", tolerance=80.0)
  -> 与已装抠图 anime-new-matted/Eden/Worried-00-doubao.png 逐像素相同, 差异 0 px
```

参数来自 `tools/comfy_batch_gen.py:--key-tolerance` 默认 80.0（`matte_keyed` 自身默认 105 不是实际使用值）。Eden 的提示卡写的是洋红幕，实图边界中位色是 **(101, 243, 181)** 薄荷绿 —— 与交接文档一致。

### 1.2 旧管线的两个真凶（Eden，逐项归因）

`background_mask` 的构成拆开后：

| 判据 | 贡献像素 | 说明 |
|---|---|---|
| 边界连通候选（含 `near_white`） | 651,904 | |
| 去掉 `near_white` 后 | 566,568 | |
| **因 `near_white` 多删** | **85,336** | 中位色 (233,249,247)，94.2% 亮像素，bbox x71..366 y429..1159 = **白袍左片与下摆** |
| 无条件 `d < 0.75·tol`（d<60）额外删 | 5,315 | |
| `strong` 洋红族 | 17 | 背景是绿的，该分支对 Eden 几乎不触发 |

```python
near_white = (rgb.min(axis=2) > 226) & ((rgb.max(axis=2) - rgb.min(axis=2)) < 26)   # <- 白衣全中
candidate  = (distance < tolerance) | near_white | strong
background_mask |= distance < tolerance * 0.75     # <- 无条件, 不看连通性
```

`near_white` 本意是去掉「贴地的白色阴影」，但它把**所有白衣**拉进了候选集；白袍又通过抗锯齿边与画布边缘连通，于是整片被判成背景。`distance < 0.75·tol` 则是无条件删除，只要是「像背景的颜色」就删，不看连通性。**这两条正是交接文档要求取消的「全图颜色删像素」。**

证据：`compare/eden-01-damage.jpg`（红=被 near_white 删掉的白袍，蓝=despill 改写过的保留像素）

---

## 2. 新管线（本轮的核心交付）

文件：`F:/dsh-tmp/npc-fix/scripts/npc_matte.py`（实现）+ `sample_lib.py`（单样本流水线）

```
1. 背景估计   estimate_key(): 画布边界环中位色
2. 背景证据   background_evidence(): 逐通道 log 色比
              luma = mean(log((rgb+1)/(key+1))), chroma = std(...)
              like = (chroma <= 0.075) & (luma >= -0.85); 取与画布边缘连通的 like 块
              -> 背景自带的软阴影仍算背景; 白袍/发丝/深色衣料因 chroma 大而不会误判
3. 人物轮廓   rembg isnet-anime (CPU) 概率图 P
4. 永久前景   fg_hard = P>=128 且 距轮廓外沿 > 5px 且 非背景证据   <- 原 RGB 原样保留
5. 背景硬判   bg_hard  = 距轮廓内沿 > 5px, 或 色键拓扑一票否决 (P>=128 但确属画面背景)
6. 边缘 ring   rim = 轮廓内 5px 环 + 轮廓外 5px 环
              ring 内解两色混合模型 C = a*F + (1-a)*B, F=最近永久前景像素色, B=键色
              a = clamp(dot(C-B, F-B)/|F-B|^2); |C - (aF+(1-a)B)| > 55 视为模型失效, 退回分割结论
7. 去溢色     F = (C - (1-a)B)/a, 仅 ring 内 0<a<255 的像素
8. 审计       hole_audit() 报封闭透明孔; 交裁切; 可选写回 BC3 往返
```

**硬约束落实**：`alpha==255` 的像素 RGB 与原图**逐字节相同**（脚本可验，见 §3.3）。没有全图阈值删除、没有最大连通块、没有按亮度/饱和度删像素。

可选第二份证据：`rembg[cpu]` `isnet-anime`，实测见 §8。

---

## 3. Eden / Worried（主样板）

原图 `F:/dsh-tmp/npc-art/anime-new/Eden/Worried.png` · 832×1216 · sha256 `76b32d04…9b58`
背景 (101,243,181)，环内 MAD 3.0

### 3.1 处理
新管线一次过，无补画、无局部修。

### 3.2 结果

| 指标 | 旧 | 新 |
|---|---|---|
| 前景占比 | 35.04% | **43.05%** |
| 可见占比 | 35.04% | 44.30% |
| alpha 级数 | **2（纯二值）** | **256** |
| 软边像素 | 0 | 12,668 |
| 裁切 | 715×1202 | 726×1208 |
| 封闭透明孔 | 大量（脸部/头发满是小孔） | 2 个（242 px, 95 px） |
| 被改写的保留像素 | 9,997（despill 溢出到袍内） | 6,333（全部在 ring 内） |

恢复量：旧管线吃掉而新管线保住的 = **101,867 px**，其中 **80,349 px 是白袍**（`reports/eden_rootcause.json`）。

> 两个"白袍像素数"的口径不同，不要混用：**85,336** = 在旧 mask 内部、"去掉 `near_white` 判据就会少删"的像素（§1.2 的归因口径）；**80,349** = "新管线保留但旧管线删掉、且属 `near_white`"的像素（§3.2 的恢复口径）。两者都含白袍，前者含被 `d<80` 同样会删掉的部分。

### 3.3 原像素保留证明

```
opaque_px                              = 435,533
opaque_px_rgb_identical_to_source       = 435,533
opaque_px_rgb_changed                  = 0        <- alpha==255 的像素一个字节都没动
changed_px_total                       = 6,333     (全部是 ring 内的半透明边)
```

### 3.4 通过 / 待核

**通过**：白袍完整（左片+下摆+金边全在）、发辫连续、发丝不破碎、脸部无孔、袖口完整。见 `compare/eden-04-overview.jpg`、`compare/eden-05-inset-coat.jpg`、`compare/eden-06-inset-braid.jpg`。

**待核（已量化，不隐瞒）**：可见但颜色仍近键色的边缘像素 **137 px（占画幅 0.013%）**，分布 y=1215 共 45 px（画布最底一行）+ 发丝抗锯齿处零散。原因是 Eden 的浅绿发丝与薄荷绿背景同色，抗锯齿像素本身就是两者混合，混合模型在这里给出 a≈1。**在 960×1656 游戏尺寸下不可见。** 判定：可进 frame/stage，登记为已知残留。

### 3.5 交付核对

`compare/eden-09-delivery.jpg` = 原图 / 游戏尺寸 960×1656 深底 / 浅底 / BC3 回写解码。BC3(DXT5) 编码-解码往返：alpha 平均绝对差 **0.141/255**，可见区 RGB 平均绝对差 **4.072**，新增可见像素 42 px，丢失 83 px → 压缩未引入新的白边。

---
## 4. Luana / Angry（白框）

原图 `F:/dsh-tmp/npc-art/anime-new/Luana/Angry.png` · 832×1216 · sha256 `51a19c8e…7bcaa`
背景 **(44,140,134)** 深青，环内 MAD 3.0

### 4.1 框线检测（`scripts/frame_removal.py`）

不按「删除所有白色」（白甲/白靴/白袜与框线同色），而是找**细、长、轴对齐的直线段**：

```
白前提: min(rgb) >= 200 且 max-min <= 30
长度门槛: 水平段 >= 0.30 * 画幅宽, 垂直段 >= 0.30 * 画幅高
厚度门槛: 同一带内相邻行/列 <= 6
实测: 矩形 x 40..788, y 28..1136, 线宽 3..4 px, 共 13,808 px
```

**框线被人物切断的两处**（这正是文档要求「过人物区域复核」的地方）：
- 底边 y1132..1135 断成 x40..346 与 x434..788 —— 脚踩住了框线
- 右边 x784..787 断成 y29..279 与 y287..1135 —— 剑尖压过框线

### 4.2 清除规则

```
person   = rembg 概率 >= 128
protect  = dilate(person, 3)
kill     = frame_mask & ~protect        <- 先把白框掩码按人物截断
extra_bg = kill                         <- 只把 kill 作为背景证据送进新管线
```

结果：**框线 13,808 px → 清除 13,765 px（99.69%），人物保护区内保留 43 px**。

### 4.3 结果

| 指标 | 旧 | 新 |
|---|---|---|
| 裁切 | 750×1159（= 框线外接框） | **700×1155**（= 人物外接框） |
| 框线 | 完整保留（深底一眼可见） | 已清 |
| 前景占比 | 25.97% | 19.51% |
| alpha 级数 | 2 | 256 |
| 软边 | 0 | 14,532 |
| alpha==255 像素 RGB 改动 | 有 | **0** |

`compare/luana-01-frame.jpg`（检测+清除+裁切）、`compare/luana-02-crossings.jpg`（两处交叠放大 x3）

### 4.4 通过 / 待核

**通过**：白甲、白靴、双剑、裙摆、发丝全部保留；框线在人物外全部清除；裁切框由「框线外接框」改为「人物外接框」。

**待核**：两处交叠点残留 **23 px** 白色框线碎点（x342..346 / x433..437，y1132..1135，紧贴靴底）。这是「保护人物」与「清除框线」的取舍：我选择不啃人物边缘。已登记，若要清零需逐像素判定靴底轮廓。

**新 alpha 有 5 个封闭透明孔**（最大 1,981 px @ x514..580 y155..202，发丝间的背景窗；790 px @ 手肘内侧；373/276/103 px）。它们由色键连通性判定为背景 —— 即这些发缝/臂间空隙**本来就应该透**，符合「封闭发缝可保留」。

---

## 5. Misasa（发缝孔洞 + 比例）

**取图方式**：从**实际在用游戏容器只读解码**（`qc_sheet.AtlasSource`），不是历史阶段的中间产物。Misasa 在三个容器里都存在，且**三份完全相同**（778×1734，内容一致）：`main-bundle` / `dlc-bundle` / `top:resources.assets`。所以「不同容器不同裁切」对 Misasa 不成立。

### 5.1 用户报告的「紫发马尾附近背景孔残留」—— 真因不是孔

| 指标 | 实装解码值 |
|---|---|
| 不透明但近键色 (d<30) | 25 px |
| 不透明但近键色 (d<70) | 1,241 px（中位色 [247,154,156] 等 = 肤色高光，非背景） |
| **alpha<=8 且强洋红分量** | **6,402 px** ← 完全透明区里留着洋红 RGB |
| **8<alpha<200 且强洋红分量** | **2,045 px** ← 半透明区里的洋红，**肉眼可见的雾状边** |
| alpha>=200 且强洋红分量 | 54 px |

Misasa 源图背景是**洋红 (242,169,208)**（环内 MAD 1.0）。透明像素的 RGB 在 BC3 压缩与双线性采样时会被混进邻近可见像素，形成洋红/灰色晕。**这就是「背景孔残留」的实际机理**，而且它同时解释了为什么只在马尾这类细碎边界上明显。

证据：`compare/misasa-02-magenta-residue.jpg`（品红=全透明区洋红 RGB，橙=半透明区）

### 5.2 比例量测（与**原版游戏精灵**同画布对比，778×1734）

| 指标 | 原版 | 替换版 |
|---|---|---|
| 内容框 | 774×1730（占画幅 99.5% / 99.8%） | 657×1647（84.4% / 95.0%） |
| 头宽 head_w | **622 px** | **344 px**（同画布下小 45%） |
| 头/肩 | 0.951 | 0.798 |
| 腰/臀 | 0.786 | **0.485**（腰过细） |
| 重心（距内容顶） | 56.28% | 44.16% |
| 中段半宽中位（肢体粗细） | 79.81 px | **32.89 px**（过细） |
| heads_tall（眼到下巴推算） | 构图是半身裁切，该指标不可比 | **5.99** |

判定准则说明：原版是**半身裁切**（头到大腿），替换版是**全身立绘**。同一精灵矩形下，替换版人物整体缩小约 45%，腰/臀比 0.485、肢体半宽 32.9 px 两项明显偏离原版 → **「全身比例诡异」在原图上就成立**，不是后工序造成的。见 `compare/misasa-03-orig-vs-new.jpg`、`compare/misasa-04-proportions.jpg`。

### 5.3 造型漂移（如实记录）

| 项 | 原版 | 替换版 |
|---|---|---|
| 发色 | **亮品红/粉** | **深紫** |
| 发式 | 低发髻 | 高马尾垂到腿 |
| 服装 | 绿色无袖束腰外衣 + 毛边 + 褐色皮护腕 | 绿色短上衣 + 短裤 + 无护腕 |
| 姿势 | 双手交叠身前 | 右手绕到脑后 |
| 地面阴影 | 无 | **保留了一整块不透明黑色投影** |

### 5.4 判定

**需返修，且返修点是美术不是遮罩。** 遮罩侧可做的只有两项（低成本、可立即做）：
1. 透明区 RGB 清洗（把 alpha<=8 的像素 RGB 填成最近的不透明色或中性色），消 6,402 px 的压缩晕；
2. 半透明边缘重新去溢色，消 2,045 px 的洋红雾。

造型/比例/服装/发色四项需要**换母版或局部改画**，超出「CPU 返工现有原图」的范围，转美术决议。

---

## 6. 干净对照 Barret / Normal

原图 `anime-new/Barret/Normal.png` · 832×1216 · 背景 (139,215,136)

| 指标 | 值 |
|---|---|
| 新旧 alpha 逐像素一致率 | **99.779%** |
| 差异位置 | 全部在轮廓 1–2 px 边带（旧=二值硬边，新=软边） |
| 新 alpha==255 像素 RGB 改动 | **0**（281,102 px 全部与原图逐字节相同） |
| 封闭透明孔 | 0 |
| 被改写的像素总数 | 6,324（纯边缘） |

**结论：管线不会误修干净图。** 反而旧遮罩在脸和胡子上有大量椒盐噪点（`compare/barret-01-control.jpg` 的 D 图），新遮罩是干净的。

---
## 7. Tavi / Yu（造型漂移 + 口型定位）

### 7.1 Tavi/Normal vs Happy —— 源图造型漂移（源级，非后工序）

实装回读（1231×1671，同画布）：

| 项 | Normal | Happy |
|---|---|---|
| 头饰 | 尖锐星形/火焰状（黄绿） | **花瓣状花朵**（黄绿） |
| 服装 | 深蓝长袍 + 腰带 + 长靴 | **深蓝短裙 + 黄边 + 袖口黄饰** |
| 轮廓 bbox（组内 4 帧稳定） | x258..973 | x267..964 |

两组之间的差异不是表情差异，是**整套设计差异**。`compare/installed-01-overview.jpg`、`compare/tavi-02-landmarks.jpg`

### 7.2 口型锚点：画在头饰上（本轮最硬的发现）

现行 `tools/anime_mouth_frames.py`：

```python
def face_box(art):      # <- 定义了, 但 main() 里从未调用（死代码）
    ...

# main():
fallback = (int(art.width * args.mouth_x_frac),   # 默认 0.50
            int(art.height * args.mouth_y_frac)) # 默认 0.135
fw = max(1, int(art.width * args.face_w_frac))    # 默认 0.16
point = (fallback[0], fallback[1] + offset)
```

即：**嘴的位置 = 裁切后画布的固定比例**，与真实脸/嘴无关。

实测口型帧差分（实装解码，Tavi 40 帧）：

| 组 | 只改嘴的帧 | 变化 bbox | 中心 | 换算 |
|---|---|---|---|---|
| Normal03 | 125 px | [608,291,622,303] | (615,297) | 50.0%w / 17.8%h |
| Smiling03 | 108 px | [608,293,621,303] | (614,298) | 50.0%w / 17.8%h |
| Eyeroll03 | 85 px | [609,293,622,303] | (615,298) | 50.0%w / 17.8%h |
| Confident02 | 56 px | [362,293,376,299] | (369,296) | 30.0%w / 17.7%h |
| DrunkenSmiling04 | 199 px | [608,290,624,306] | (616,298) | 50.0%w / 17.8%h |
| **Yu/Normal03** | 158 px | [485,324,504,340] | (494,332) | 49.9%w / 17.8%h |

把 (615,297) 打到 Tavi/Normal01 上（`compare/tavi-01-head-grid.jpg`）：**十字正落在头顶黄绿星形头饰里**，离脸还有半个头。Yu 的 (494,332) 同理落在头顶发髻上。

**这就是「头顶深色点随帧变化」**：合成的嘴椭圆被画在头饰上，逐帧变化时看起来就是头顶有个点在闪。

### 7.3 另一个独立问题：同组口型帧不是同一张母版

| 组 | 与首帧差异 > 8 灰阶的像素 |
|---|---|
| Tavi/Normal | 02: 87,840 px, 04: 101,346 px（覆盖整幅）；03: 125 px（仅嘴） |
| Tavi/Happy | 02: 67,318 / 03: 90,317 / 04: 90,341（全部覆盖整幅） |
| Tavi/Sad | 03: 66,243（整幅）；02: 51 / 04: 129（局部） |

逐帧 alpha bbox 在**组内完全一致**，所以不是裁切漂移；是**RGB 底图不同**（可见区平均差 2.5 灰阶）。即同组内存在两套底图/两套重采样，违反「同一姿势只精抠一次，整组口型复用同一张母版」。**这会让口型帧之间出现非嘴部的细微闪动**，必须一并修。

### 7.4 Yu：脸不是源图问题（追溯完成）

| 阶段 | 路径 | 最大封闭透明孔 | 纯黑不透明 px |
|---|---|---|---|
| 源图 | `npc-art/anime/Yu/Normal.png` | **0** | 16 |
| matte **v1** | `anime-matted-v1/Yu/Normal-00-doubao.png` | **5** | 1,810 |
| matte **v2** | `anime-matted-v2/Yu/…` | **3,822** | 3,320 |
| 2K | `anime-2k/Yu/Normal-00-doubao_2k.png` | **9,814** | 36,171 |
| 2K-v2 | `anime-2k-v2/Yu/…` | **14,358** | 46,653 |
| **实装解码** | `main-bundle Yu_Normal01` | **10,895**（@x458..548 y281..364） | **50,890**（9.8% 不透明像素） |

结论：**源图清白；洞是 matte-v2 引入的（v1 只有 5 px），2K 放大把它放大了 2.5–3.8 倍，纯黑随之膨胀。**

从源图重跑新管线：最大封闭孔 **320 px**，脸完整，`alpha==255` 像素 RGB 改动 **0**。见 `compare/yu-01-eye-pattern.jpg`、`compare/yu-02-orig-vs-new.jpg`、`compare/yu-03-new-matte.jpg`

**系统级结论：2K 放大步骤会放大遮罩缺陷 2.5–4 倍。2K 件不能作为交付基线，只能作为显示放大件；交付必须回到 1× 原图重抠。**

### 7.5 母版与定位方案（先不生成新图）

**母版选择**

| 角色 | 建议母版 | 理由 |
|---|---|---|
| Tavi | **Normal**（星形头饰 + 长袍 + 长靴） | 与游戏内 Normal01 的既有设计最接近；Happy 的花朵头饰与短裙是另一套设计，需重生成或整组改画 |
| Yu | **Normal** | 源图干净、身份特征（白袍/蓝带/黑长发/发簪）齐全；Custom 待与 Normal 并排后再定 |
| Misasa | 不建议在本批继续 | 换色换装换构图，等于重做；需美术决议 |

**定位方案（替代固定比例）**

1. 锚点存**母版坐标**，不存画布比例。每条记录：`{character, pose, master_sha256, lip:{cx,cy,half_w,half_h}, chin_y, eye_y, occluders}`
2. 测量流程（人可复核）：
   - 脸部 = 母版上部 45% 内、水平中段 70% 的最大肤色连通块；
   - 眼线 = 脸框内深色行密度最大处；
   - 下巴 = 脸框下沿；
   - 唇心 y = 眼线 + 0.62×(下巴 − 眼线)（动漫常用比例，需逐角色校准一次）；
   - 唇宽 = 脸宽 × 0.18（同上，逐角色校准）；
   - 遮挡范围 = 母版上该唇框内 alpha<255 的像素集合，逐帧沿用，不得扩张。
3. 生成时把嘴画在母版坐标里，再与母版一起做**同一次**缩放/对位 —— 保证整组共用同一变换。
4. 差分验收：整组帧之间差异必须 **100% 落在唇框内**；落在框外即失败。Tavi 现状 02/04 帧有 87k–101k px 落在框外 → 直接可判失败。

---

## 8. rembg[cpu] isnet-anime 实测（可选第二证据）

隔离 venv，未污染项目 python。

| 项 | 值 |
|---|---|
| 版本 | rembg 2.0.89 / onnxruntime 1.32.0 (CPU) / 单会话 |
| 首次 import + 模型下载 + 建会话 | 43.5 s（第二次起 0.7 s） |
| 单张 832×1216 推理 | **1.11 – 1.25 s**（8 张平均 1.19 s） |
| 批次 | 8 张全部成功，见 `reports/seg-batch.json` |

**质量（Eden 实测）**

- 边界连通的纯键色背景上，rembg 判 BG 的比例 **98.15%**（误判 FG 仅 10,185 px）
- 它保住了**颜色与背景完全相同的浅绿发辫**（旧色键做不到），这是本轮修好 Eden 的关键
- 唯一系统性漏判：两脚之间那一整块背景被当成人物（**单块 10,176 px**，x366..467 y1053..1215），由色键拓扑一票否决正确纠正

**证据冲突三分图**：轮廓内 5px 环 ∪ 轮廓外 5px 环 = 三分图 unknown 带（Eden 46,058 px），环内解混合模型，环外 FG/BG 硬判。三分图落盘 `out/<sample>/<sample>-trimap.png`。两份证据只在「环内」才需要合成，环外直接采信分割+拓扑，避免「两份都不信」的中间态。

---

## 9. 复现命令

```bash
cd F:/dsh-tmp/npc-fix

# 0) 旧管线逐像素复现（应输出 identical_to_saved: true / n_diff_px: 0）
python scripts/repro_eden.py

# 1) 旧管线损伤归因（near_white 贡献 85,336 px）
python scripts/rootcause_eden.py

# 2) 人物分割（隔离 venv）
./venv-rembg/Scripts/python.exe scripts/seg_batch.py

# 3) 从实际在用游戏容器只读取出实装精灵与全部口型帧
python scripts/extract_installed.py
python scripts/extract_frames.py

# 4) 重跑新管线：Eden / Luana(白框) / Barret(干净对照)
python scripts/run_samples.py

# 5) Yu 源图重抠（验证脸部洞可修）
python scripts/run_yu.py

# 6) 逐帧口型诊断 + 比例量测 + 洋红残留量测
python scripts/diag_frames.py
python scripts/prop_misasa.py
python scripts/residue_misasa.py

# 7) 重建全部证据图
python scripts/cmp_eden.py && python scripts/inset_eden.py && python scripts/deliv_eden.py
python scripts/cmp_luana_barret.py && python scripts/inset_luana.py
python scripts/cmp_misasa.py && python scripts/zoom_misasa.py
python scripts/grid_tavi.py && python scripts/grid2_tavi.py
python scripts/cmp_yu.py && python scripts/yu_clean.py

# 8) 汇总与清单
python scripts/summary.py
```

---
## 10. 证据图索引（`F:/dsh-tmp/npc-fix/compare/`）

| 文件 | 内容 |
|---|---|
| `eden-01-damage.jpg` | 旧管线损伤定位（红=白袍被 near_white 删除 85,336 px；蓝=despill 改写保留像素） |
| `eden-02-rembg-raw.jpg` | rembg isnet-anime 原始 mask 与深/浅底 |
| `eden-03-evidence-conflict.jpg` | 色键拓扑 vs 分割的冲突定位 |
| `eden-04-overview.jpg` | 原图 / 旧 / 新 × 深底浅底 + 旧遮罩/新遮罩/三分图 |
| `eden-05-inset-coat.jpg` | 左袍摆与下摆 x2 深底（旧=镂空，新=完整） |
| `eden-06-inset-braid.jpg` | 发辫与头部 x2（旧=碎裂，新=连续） |
| `eden-07-inset-foot.jpg` | 脚部与底边 x6（残留量化处） |
| `eden-08-bgevidence.jpg` | 背景证据与轮廓冲突定位（品红=背景证据，红=一票否决） |
| `eden-09-delivery.jpg` | 原图 / 游戏尺寸 960×1656 深·浅底 / BC3 回写解码 |
| `luana-01-frame.jpg` | 白框检测（红=框线 橙=可删 绿=人物保护区）+ 清除 + 新裁切 |
| `luana-02-crossings.jpg` | 底部过脚 / 右侧过剑 交叠处 x3 |
| `misasa-01-ponytail.jpg` | 马尾区深/浅底封闭发缝核对 |
| `misasa-02-magenta-residue.jpg` | 洋红残留定位（品红=全透明区 6,402 px；橙=半透明区 2,045 px） |
| `misasa-03-orig-vs-new.jpg` | 原版 vs 替换版同画布对比 + 两者 alpha |
| `misasa-04-proportions.jpg` | 比例量测（内容框/眼线/下巴标注） |
| `tavi-01-head-grid.jpg` | 头饰上的现行嘴锚点（x2 + 网格） |
| `tavi-02-landmarks.jpg` | Tavi Normal/Happy 与 Yu 全文网格定位 |
| `yu-01-eye-pattern.jpg` | Yu 源图脸 vs 实装脸 |
| `yu-02-orig-vs-new.jpg` | Yu 原版游戏精灵 vs 替换版 + 替换版 alpha（脸上有洞） |
| `yu-03-new-matte.jpg` | 新管线从源图重抠，脸完整 |
| `barret-01-control.jpg` | 干净对照，新旧 alpha 一致 99.78% |
| `installed-01-overview.jpg` | 实装回读：Misasa 三容器 / Yu 两容器 / Tavi Normal vs Happy |

产物目录 `F:/dsh-tmp/npc-fix/out/<sample>/` 各含：`-source.png`（原图副本）、`-new-alpha.png`、`-new-rgba-full.png`（原坐标系，便于核验）、`-new-rgba-crop.png`、`-trimap.png`、`-game-<w>x<h>.png`（真实精灵矩形）、`-writeback-decode.png`（BC3 往返）。

---

## 11. 可进入 frame / stage 的候选清单

前提：**只列遮罩层已通过、且不需要改美术造型的条目**。造型漂移项单列在 §7.5 / §5.3，不在此清单。

| # | 候选 | 源图 | 依赖 | 判定 | 备注 |
|---|---|---|---|---|---|
| 1 | **Eden / Worried** | `anime-new/Eden/Worried.png` | 新 alpha（本轮产物） | **可进** | 已知残留 137 px 边缘，游戏尺寸不可见 |
| 2 | **Luana / Angry** | `anime-new/Luana/Angry.png` | 新 alpha + 白框掩码 | **可进** | 交叠处 23 px 待核，不阻断 |
| 3 | **Barret / Normal** | `anime-new/Barret/Normal.png` | 新 alpha | **可进（回归基线）** | 无误修，作整批一致性锚 |
| 4 | **Yu / Normal** | `anime/Yu/Normal.png` | 新 alpha（本轮产物） | **遮罩层可进；造型待决议** | 脸已修好；是否沿用本次立绘需美术确认 |
| 5 | Barret / Sad, Worried | `anime-new/Barret/*` | 同角色同管线 | 待跑 | 建议与 #3 同批 |
| 6 | 其余 21 个 anime-new 角色 | `anime-new/<role>/*` | 同管线 | 待跑 | Eden/Luana/Barret 三项校准已确立 |

**不可进**：Misasa（造型/比例/发色需重做）、Tavi/Normal 与 Happy（两套设计 + 口型锚点未修）、所有由 **2K 件**生成的帧（洞被放大 2.5–4 倍，须回到 1× 原图重抠）。

---

## 12. 本轮没做 / 限制（如实记录）

1. **没有写正式 payload，没有碰 stage / manifest / 安装器。** 交付物只到「候选 + 证据」。
2. **没有实机验证。** 本轮不抢焦点、不开游戏，`installed-*` 全部是从 UnityFS **只读解码**得到，不是运行时截图。视觉验收（同屏、跨姿势、动作循环）仍需后续非抢焦点采样。
3. **Tavi 的同组双底图问题只诊断未修复。** 需要先确认那两套底图的来源（1× 还是 2K），再决定重生成范围。
4. **Misasa 的透明区 RGB 清洗只给方案未落地**（6,402 + 2,045 px），因为它必须和造型重做一起做。
5. **比例量测里 `heads_tall` 对 Misasa 原版不可比**（原版是半身裁切），已在该行标注。`heads_tall=5.99` 是替换版单独测得，不作为「原版 vs 替换」的差异量。
6. **唇心/唇宽的具体数值本轮没有逐角色给出。** 自动肤色/眼睛检测在 Tavi 的深紫+苍白配色上失效（`reports/face-landmarks.json` 里 Tavi/Normal01 只找到 10×19 px 假脸）。因此 §7.5 给的是**测量流程与记录格式**，数值需一次性人工在母版上标定。这比给一个错的自动值更有用。
7. **BC3 回写只是压缩往返**，不等同于真正的 bundle 重建 + 安装 + 读取。
8. **`near_white` / `clean_bottom_shadow` 的同类风险还在别的工具里**：`anime_frames_keyed.py:clean_bottom_shadow` 用同一套「min>222 & spread<28 且贴底边」删除，Luana/Barret 这类白色靴子贴底的图有误删风险。本轮未改那个工具，登记为下一轮必改项。

---

## 13. 下一轮建议（按收益排序）

1. **把 `anime_frames_keyed.py:clean_bottom_shadow` 换成新管线的边界判定**（同一缺陷类，低风险高收益）。
2. **交付链去掉 2K 依赖**：从 1× 原图重抠 → 直接按精灵矩形缩放，跳过 2K 放大件。
3. **改口型锚点**：落地 §7.5 的母版坐标方案，验收用「差异必须 100% 落在唇框内」。
4. **批量跑 anime-new 全部角色**（单张 1.2 s 分割 + 0.5 s 合成，24 角色 × 6 姿势约 4 分钟）。
5. **透明区 RGB 统一清洗**（去压缩晕）：对所有交付件把 alpha<=8 的 RGB 填成邻近不透明色。