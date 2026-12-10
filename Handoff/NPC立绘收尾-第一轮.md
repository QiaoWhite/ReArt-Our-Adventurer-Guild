# NPC 对话立绘收尾 · 第一轮

2026-12-10 · 子代理 npc-final · 未开窗口/游戏，未改真实游戏与 repo payload，未 git commit，0 次 GPU 生成（ComfyUI 被 class-batch2 独占，flag 至 19:28 未出现）

## 0. 结论速览

| 项 | 结果 |
|---|---|
| 基线 | 干净副本 30 个 NPC 专属图集 / **517 精灵**（assets/characters，台账 §2 一致） |
| 已重绘母版 | **149 张**：anime-final 19 + anime-new 130；**30/30 角色都有母版**，无「零覆盖」角色 |
| 已生成帧 | 517 帧（anime-frames-10 24 角色 452 帧 + npc-frames 2 系 6 角色 65 帧） |
| 本轮注册 | **29 角色 / 477 帧** 装入 `F:/dsh-tmp/npc-final/frames`，`frame-plan-all.json` 用 **char_build.load_frames 实代码校验** |
| 注册 PASS | **28 角色 / 447 帧** |
| 注册 FAIL | Emily（Happy 组存在逐字节重复帧，char_build 契约拒绝） |
| REJECTED | Tavi（40 帧基于已否决母版，见 §3） |
| 去溢色 | 透明区键色残留 **242,344,200 → 0 px**；半透明残留 2,713,259 → 981,315（-64%）；alpha 改动 **0/477**，alpha≥250 像素 RGB 改动 **0/477** |
| 实机已装 | 8 图集 / **128 帧**（占 517 的 24.8%）；本轮不装（任务禁改真实游戏） |
| 对话 mock | `F:/dsh-tmp/npc-final/dialogue-mock.jpg`（1280×720，Fiola 台词 + Misasa/Barret 同框 + 口型帧条） |

## 1. 覆盖盘点（以 clean 导出为基准）

- 30 角色按 sprite 数排序：Falken 41 / Tavi 40 / Fiola 37 / Saintess 34 / Emily 30 / Nora 28 / Cecilia 25 / Eden 24 / Misasa 4 / Merchant 2 / Witch 2 …（逐角色帧数见 `register-report.json` 的 frames 字段）。
- 母版按「每情绪组 1 张」计：干净副本 30 角色共 **90 个组**，母版覆盖 **90/90**；帧按 sprite 粒度补齐 **517/517**。
- **已重绘**：全部 30 角色（母版级）。**未重绘**：0。真正缺口不是「缺角色」而是「未注册进图集 / 未实机」——517 帧中 389 帧从未进入游戏。
- 已装 8 图集：Alissa 12、Fiola 37、Misasa 4、Saintess 34、Selene 10、Shen 6、WitchAlternate 19、Yu 6。

## 2. 本轮做了什么（CPU）

1. `inventory_npc.py` → `inventory.json`：30 角色 × (组数/精灵数/母版/抠图/帧/已装)。
2. `register_frames.py`：按 **anime-frames-fix(4 角色修版) > npc-frames(6 锚点) > anime-frames-10(24)** 的优先级合并为单一 frame-plan；帧名与 clean sprite 名**逐名相等（0 缺失 0 多余）**；硬链接落盘 477 帧。
3. `despill_fast.py` → `despill-report.json`：透明区 RGB 归零 + 半透明通道抑制；**alpha 与不透明像素零改动**。
4. `final_register.py` → `register-report.json`：逐角色调用 char_build.load_frames。
5. `make_mock.py` → 对话截图 mock；`review-board.jpg` / `review-tavi.jpg` 为视觉审查证据。

## 3. Tavi：REJECTED（等 GPU，母版必须重画）

视觉对照 `review-tavi.jpg`：干净副本 Tavi = **成年女性**（紫发、红橙连衣裙+棕围裙、双手叉腰、写实比例）；现有母版 = **chibi 儿童**（尖刺紫发+荧光绿叶冠、深蓝制服、1:4 头身），且口型锚点落在叶冠上（历史报告已记）。属身份与比例双重漂移，不能靠抠图/改色收口，**需 img2img 新母版**（成人比例 + 干净无头饰的唇心）。GPU 未取得（见 §5），故 40 帧不注册、不计入 PASS。

## 4. Misasa：母版已修，注册就绪，未实机

`misasa-approved/` 已有 1280×1920 赛璐璐母版 + 4 帧（cel 预览 `Misasa-Cel-Preview.jpg`），透明区键色残留仅 640 px（旧管线同项为百万级），比例/配色与 `review-board.jpg` 右侧旧装束对比明显修正。4 帧已注册（PASS）。**仍装的是旧版 778×1734**，替换属发行写回，任务禁止改动真实游戏。

## 5. 限制（不隐瞒）

1. **0 次 GPU**：ComfyUI 全程被 class-batch2（怪物批次，98% util、单 job ~167 s）占用；`/f/dsh-tmp/class-batch2-done.flag` 至 19:28 仍未出现，按约束不抢卡。Tavi 重设计未执行。
2. **未实机**：无窗口/游戏，无游戏内对话截图；mock 为合成图。
3. **风格一致性未量化**：仅做了 1 张 7 联视觉对照板；23 个 anime-new 角色未逐张跑 style-audit 指标（S/线稿/hf 口径见 AI美术风格规范 §2）。
4. Emily 重复帧、Tavi 母版两处是**内容问题**，非管线可修，需重生成。
5. 未写 payload/bundle：注册止于帧文件 + frame-plan，char_build 全链路（建 stage/装/回读）未跑。

## 6. 下一步（建议顺序）

1. Tavi：img2img 新母版（成年女性/红橙裙/无叶冠）→ mouth_anchor → anime_mouth_frames_v2 → 40 帧。
2. Emily Happy：补 1 帧唯一口型 → 重跑注册。
3. 28 角色 447 帧 → char_build（一次性 stage）→ 安装 → 实机对话抽帧签收。
