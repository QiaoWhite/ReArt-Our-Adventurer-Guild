# NPC 母版规范化 + 写回 v2 · 第一轮

2026-12-10 · 子代理 npc-registry · 候选（未安装 / 未 git commit / 未改真实游戏与 repo payload / 未开窗口与游戏）

## 0. 结论速览

| 项 | 结果 |
|---|---|
| canonical registry | F:/dsh-tmp/npc-registry/registry.json + frame-plan.json；**28/30 角色、434/477 帧**入册 |
| 母版优先级 | npc-style 修复 > npc-art/anime-2k-v2 > anime-final > npc-rebuild/matte(anime-new 遮罩修复) > npc-final/frames |
| 入册来源 | npc-rebuild/matte 375 帧 · anime-2k-v2 55 帧 · npc-style 4 帧 |
| alpha 门 | 434/434 四角 alpha=0；434/434 无矩形边线；434/434 透明区饱和键色残留 0 |
| 候选 stage | 14 批，干净副本链 **a766fa77… → 76d3e2fd…**（full 76d3e2fd39eb4a4c9dce74b8014cd4542c3914668df0fb70b0c9ad7281127ff5） |
| Gate | 行哈希 58/58 PASS；顶层 mip 32 页 0 失败；bundle 72 页 rect 外 0、72/72 sha 回读 PASS |
| 帧回读 | 434 帧 mean|Δ| **1.394**（旧 1.753）；四角异常 0 帧、矩形边线 0 帧 |
| 视觉 | dialogue-mock-v2（Misasa=2k / Fiola=2k+新抠 / Barret=去底）与 28 角色板见 §4 |
| 安装 | **未安装**；只在工作副本 F:/dsh-tmp/npc-registry-ws/ |

## 1. 做了什么

1. 逐角色按优先级解析母版（139 情绪组）：Fiola Serious 用 npc-style 新抠 4 帧；其余重走 mouth_anchor.py → anime_mouth_frames_v2.py → 2030px（LANCZOS+unsharp）；单 sprite 组直接取母版。
2. 逐帧 alpha/matte 校验（四角、行/列不透明矩形、透明区饱和键色）；先透明区 RGB 归零 + 半透明 despill；对边缘贴画布者加 2% 透明边后复验。
3. 沿用 npc-writeback 的 char_build/char_art 装配与写回逻辑，在干净副本（真实游戏安装态副本 + repo payload）追加 14 个 stage；逐批旧→新哈希链验证。
4. 重出 dialogue-mock-v2 与 28 角色一览板（均取自 stage 读回帧，非源图）。

## 2. Registry 覆盖与差异清单

- 图集帧名 vs registry：**缺失 0 / 多余 0**（逐名对齐 container-scan sprite_rects）。
- 角色 28/30；帧 434/477（旧 447 帧 PASS 集合内，本次另修好 Emily 重复帧问题）。
- 缺口角色：Tavi（REJECTED 母版漂移）、Saintess（34 帧 REJECTED，母版本身未去底 alpha0<10%）。

## 3. REJECTED 清单（不静默替换）

| 角色 | 帧数 | 原因 |
|---|---|---|
| Tavi | 40 | 母版造型漂移(成人女装→chibi童装)+口型锚点落头饰，沿用前一版决议 |
| Saintess | 34 | npc-rebuild/matte 的 DrunkenHappy/DrunkenSad 等母版未去底（corner alpha 246、alpha0 3-18%），需重跑 matte_v2 |
| Selene | 3 | Smiling 3 帧：2k 母版左下角 alpha=255 贴边，加边后仍判矩形 |
| Shen | 3 | Normal 3 帧：2k 母版角部不透明，同上 |
| Tsuki | 3 | Happy 3 帧：母版边缘不透明，同上 |

## 4. 产物

- registry：F:/dsh-tmp/npc-registry/{registry.json, frame-plan.json, frames/, art/, anchors.json, anchors.jpg}
- 候选：F:/dsh-tmp/npc-registry-ws/{payload/, game/, stages.json, builds/*.json, gate-report-v2.json}
- 视觉：dialogue-mock-v2.jpg、boards/npc-roster-v2.jpg（同目录副本已放入 npc-registry/）

## 5. 限制 / 未做

1. **未安装**：候选只在 F:/dsh-tmp/npc-registry-ws/；真实游戏与 repo payload 未改。
2. 口型锚点：Astrid/Cecilia 等 7 组肤色检测失败走固定比例回退（anchors.json 记 pending_human），口型可能偏移；需看 anchors.jpg 后人工复核定稿。
3. DXT5/BC3 有损：帧回读 mean|Δ| 1.394、alpha 0.04–0.31/255；透明区 RGB 非 0 属格式固有。
4. 源帧仍含可见绿色像素（Astrid/Eden/Cecilia/Gilbert 等）：与源基线同量级（如 Eden 296k vs 源 324k），属原画绿色元素/半透明残留，非矩形底；已确认无四角/边线不透明。
5. Saintess 34 帧与 Selene/Shen/Tsuki 各 3 帧缺册，需母版级修复后重跑 registry.py。
6. 无实机对话截图；mock 为合成图。未做人工美术签收。
