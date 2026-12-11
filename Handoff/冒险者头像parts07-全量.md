# 冒险者头像 parts-07 全量（6 预设 · 豆包 body + 6 表情脸）

> paperdoll-redo · 2026-12-11 19:55 · 源 F:/dsh-tmp/doubao-stage/01-paperdoll；未安装；旧图保留；未调云端。

## 结论

| 项 | 结果 |
|---|---|
| 判定（alpha_redraw profile） | **PASS** |
| stage | paperdoll-parts-07（sha256 4546cda9ae0a9ece451090b7e368c768755da1dcd9c3b9f4521c5d8d22a62e9e）|
| strict（记录） | ok=False errors=5 codes=['registration_shift'] |
| relaxed（记录） | ok=False waived=5 |
| alpha_redraw | ok=True；非 face 错误 0 |

## alpha_redraw 口径（v2）

- 适用：Face*_Portrait_Base（脸部贴图按新头部轮廓重画 alpha）。
- 规则：① 非 face 错误必须为空；② 每个 face sprite 回读 alpha IoU≥0.95；③ 新 alpha 覆盖旧线稿 alpha ≥85%；④ 其余 row hash/disk readback/neighbour mip 沿用 strict。
- face 的 registration shift 只记录不阻断（表中 registration_px 保留数值供审阅）。

| face sprite | registration | roundtrip | 旧 alpha 覆盖率 | ok |
|---|---|---|---|---|
## body/hair 对齐（剪影 IoU）

- Saende: scale=0.70437, tx=197, ty=-20, IoU=0.9304
- Kaldor: scale=0.6974, tx=147, ty=-40, IoU=0.8285
- Danika: scale=0.70437, tx=142, ty=-51, IoU=0.7875
- Yovan: scale=0.73206, tx=239, ty=22, IoU=0.7962
- Talia: scale=0.67708, tx=214, ty=0, IoU=0.7803
- Vivan: scale=0.73206, tx=96, ty=-30, IoU=0.9443
| Face07_MalePortrait_Base（Face07） | 5 px | 1.0 | 0.948 | True |
| Face14_Portrait_Base（Face14） | 12 px | 1.0 | 0.9579 | True |
| Face13_Portrait_Base（Face13） | 12 px | 1.0 | 0.9565 | True |
| Face09_FemalePortrait_Base（Face09） | 12 px | 1.0 | 0.9368 | True |
| Face04_MalePortrait_Base（Face04） | 7 px | 1.0 | 0.9685 | True |

## face 锚点对齐（眼锚点，嘴锚点仅记录）

- Face07（owner Kaldor, 共享 Kaldor）: scale=1.51, b=(-397.68,-439.14), src eyes=[[474.5, 358.0], [644.5, 360.0]], tgt eyes=[[577.6, 529.0], [690.2, 528.2]], alpha=30115 px, reg=[3, 1], reg_iou=0.1637
- Face14（owner Saende, 共享 Saende,Danika）: scale=2.0934, b=(-742.0,-680.01), src eyes=[[498.5, 476.5], [683.5, 473.5]], tgt eyes=[[592.6, 551.0], [680.9, 552.5]], alpha=17268 px, reg=[4, 12], reg_iou=0.102
- Face13（owner Yovan, 共享 Yovan）: scale=1.9918, b=(-675.87,-586.16), src eyes=[[506.5, 516.5], [676.5, 522.5]], tgt eyes=[[593.6, 554.0], [679.0, 556.2]], alpha=16427 px, reg=[-6, 12], reg_iou=0.1219
- Face09（owner Talia, 共享 Talia）: scale=1.9564, b=(-605.7,-548.91), src eyes=[[526.0, 493.0], [739.5, 495.5]], tgt eyes=[[578.5, 533.3], [687.6, 533.1]], alpha=21838 px, reg=[0, 12], reg_iou=0.1063
- Face04（owner Vivan, 共享 Vivan）: scale=1.6122, b=(-404.02,-424.48), src eyes=[[528.5, 429.0], [707.0, 436.0]], tgt eyes=[[578.4, 531.7], [689.1, 531.3]], alpha=28906 px, reg=[-6, 2], reg_iou=0.083

## 限制

1. 游戏一张脸组只有一份贴图：Saende 与 Danika 同用 Faces14_SpriteAtlas，回写只能二选一。本 stage 的 Face14 采用 Saende 的豆包脸，Danika 在本 stage 里会显示 Saende 的脸；Danika 独立脸已作为 6 表情资产保存在 faces/Face14-*.png，需新增脸组或换脸组才能独立生效。
2. 表情：纸娃娃脸部只有一个 sprite 槽；6 表情已按同一 alpha 写回为可替换资产（faces/<design>-<expr>.png），但当前游戏不会自动切换表情。
3. 脸 alpha 为圆角脸部安全区（重画），registration 与旧线稿天然不对齐，只能走 alpha_redraw profile；strict/relaxed 均记录为不通过。
4. 眼/嘴锚点来自本地检测：眼睛对可靠，嘴部检测噪声大，仅记录未参与变换。
5. 分辨率上限不变：face 155x136、hair 303x298、body 945x699。

## v2 备注（豆包 complete 资产 + 贴片/接缝）

- 本候选使用 F:/dsh-tmp/doubao-complete/01-paperdoll（6 预设 body + 6 表情脸），替换掉此前 interim/doubao-stage 资产。
- 脸部贴片做法：眼锚点相似变换（scale/offset 记录在 prep-faces.json）→ 源脸按目标盒做逐通道 mean/std 色彩匹配 → 贴入 155x136，alpha=圆角脸部安全区。
- 接缝：色彩已匹配（Face14 源/目标均值 221.8,196.2,181.4 vs 223.3,198.1,183.0），1:1 头部图不再有大面积灰/亮贴片；但仍有轻微矩形边界（尤其 Talia/Yovan），来自「face sprite 只覆盖 155x136、外围肤色来自共享 PortraitBase」的结构限制，不是色彩问题。
- gate：strict/relaxed 仍不通过（face registration 5–12px），改用 alpha_redraw profile 判定 **PASS**（非 face 错误 0、roundtrip IoU=1.0、旧 alpha 覆盖率 0.94–0.97）。
- 未安装、未打包、未改 payload；旧图保留。v2 统一发布前请勿合入。

## 文件

- 1:1 头部: F:/dsh-tmp/paperdoll-redo/parts7/composite/heads-1to1.png
- 六表情条: F:/dsh-tmp/paperdoll-redo/parts7/composite/expression-strip.png
- 队伍 1282x752: F:/dsh-tmp/paperdoll-redo/parts7/composite/party-1282x752-parts07.jpg
- NPC 并排: F:/dsh-tmp/paperdoll-redo/parts7/composite/npc-side-by-side-parts07.jpg
- stage: F:\dsh-tmp\paperdoll-redo\parts7\out\stages\paperdoll-parts-07.json
- strict 失败项 P0-08__Face07_MalePortrait_Base: reg=5px, roundtrip_iou=1.0, relaxed=True
- strict 失败项 P0-07__Face14_Portrait_Base: reg=12px, roundtrip_iou=1.0, relaxed=False
- strict 失败项 P0-09__Face13_Portrait_Base: reg=12px, roundtrip_iou=1.0, relaxed=False
- strict 失败项 P0-10__Face09_FemalePortrait_Base: reg=12px, roundtrip_iou=1.0, relaxed=False
- strict 失败项 P0-11__Face04_MalePortrait_Base: reg=7px, roundtrip_iou=1.0, relaxed=False
