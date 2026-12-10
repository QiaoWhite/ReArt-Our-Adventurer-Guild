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


---

## 8. v3 修订（用户复核反馈 2026-12-10 22:08）

用户指出 dialogue-mock-v2 两个问题：Fiola 左侧灰色弧线/边缘残留；Fiola 925×1920 vs Misasa 1280×1920 vs Barret 790×2030 画布不一致导致并排偏小。v3 已修复并重跑：

1. **更严格边缘 matte/despill（全 434 帧）**：alpha≤32 置 0；alpha 硬掩码≥170 保留主连通域+8px 内邻接块；3px 软边仅保留硬掩码邻域；alpha 1px 腐蚀（MinFilter 3）；半透明键色去染；resize 后再次透明区 RGB 归零。
2. **Fiola 背景道具清除**：2k 母版自带背景（左侧灰色门板/吊灯、左上橙色火苗、右下绿色块）在 v3 中按区域+低饱和/绿色判据剔除，Angry 4 帧额外清除左缘半透明灰线；逐帧四角/左右边缘复核。
3. **画布统一**：全部入册帧 alpha bbox 高度 → **1920**（宽度按比例），canvas 高度一致；mock-v3 从 stage 读回帧按 alpha bbox 等高合成（470px），Misasa/Barret/Fiola 头身同高。
4. **registry 更新**：F:/dsh-tmp/npc-registry/registry.json（version=3，含 normalization/cleanup_v3/alpha 记录），v2 备份 registry-v2.json；帧在 frames-v3/，plan 在 frame-plan-v3.json。

| 项 | v2 | v3 |
|---|---|---|
| 帧 alpha 门 | 434/434 | **434/434 四角=0、434/434 无矩形边线、434/434 透明区键色残留 0** |
| Fiola 左缘低α灰残留 | 未定量 | 读回 **259 px**（含 1px 边，已无门板/弧线） |
| 帧回读 mean\|Δ\| | 1.394 | **1.253** |
| 候选链 | a766fa77→76d3e2fd | **a766fa77 → 17a2357586619305bcc5bcfaa4c379fec40ecd172c2dccecda06ca0e84c2713c**（14 批） |
| Gate | rows 58/58, mip 0, bundle 72/72 | rows **58/58**, mip **0/32**, bundle **0/72 且 72/72 sha**, corner 0, rect 0 |
| mock / 板 | v2 保留 | dialogue-mock-v3.jpg / npc-roster-v3.jpg（v2 均保留） |

限制：Fiola 2k 原画为宽裙动态姿势（bbox 宽高比 0.5），retail 图集位 541×1696，游戏内 fit_art 仍会 width-limit 缩到 ~0.56（mock 已按 alpha bbox 等高合成）；Custom01 的爆炸特效笔画属原画内容未删；其余见 §5/§6（Tavi/Saintess 等 REJECTED 未变）。


---

## 9. v4 小范围修正（用户复核 2026-12-10 23:28）

只替换 Fiola 的 Serious 4 帧，其余 Fiola 与所有角色不动：

- 来源：npc-style/fiola-serious-v3/Fiola_Serious01-04.png（921×1920，手臂/手完整、背景干净）→ 按 registry 规范 alpha bbox 高度→1920 归一（924×1920），走 v3 严格 matte（alpha≤32 置 0、1px 腐蚀、despill、透明区 RGB 归零）。
- registry version=4：Fiola_Serious01-04 记录 batch=npc-style/fiola-serious-v3；434/434 帧四角=0、无矩形边线、透明区键色残留 0。
- stage：新增补丁 stage bundle-npc-registry-v4-01.json（仅 Fiola 图集 1 个 bundle 页 / 1 个顶层行），链尾 17a23575… → 56bdba2b4d6ac36f82db458a3b7357b476c61955b463cdb9d2f6b4ec5f776e54。
- Gate v4（BEFORE=v3 快照 game-before-v4，AFTER=应用补丁后）：行哈希 1/1 PASS、mip 1/1 页 0 失败、bundle 1/1 页 sha PASS、rect 外 0；434 帧回读 mean|Δ| 1.252、四角异常 0、矩形边线 0、Fiola 左缘低α灰 351px（含 1px 边）。
- 视觉：dialogue-mock-v4.jpg 中 Fiola 用 Serious01 读回帧，手臂/手完整、与 Misasa/Barret 同高；npc-roster-v4.jpg 为 v4 全景板；v2/v3 mock 与板均保留。
- 未安装、未 commit；真实游戏与 repo payload 未改（只在 ws3 工作副本链上追加 1 个 stage）。
