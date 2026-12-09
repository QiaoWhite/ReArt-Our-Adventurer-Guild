# UI U1 严格回写 第一轮（paperdoll-parts-ui01）

> 子代理：GuildRepaint【UI U1 严格回写候选】（CPU）。2026-12-10 01:19–01:48 (+08:00)。
> 硬约束：GPU 被怪物批次占用；未开可见窗口/浏览器/游戏；未改真实游戏与 repo 正式 payload；未 git commit；全部产物在 F:/dsh-tmp/ui-integrate/**。
> 输入：F:/dsh-tmp/ui-gen/final/U1-01..U1-12（40 张 final）、finals.jsonl、build-summary.json、geometry-report.md、candidates.json、jobs.json、originals-inspect.json、scripts/build_finals.py、scripts/ui_lib.py；工具：F:/dsh-tmp/portrait-integrate/tools/paperdoll_rebuild.py（严格构建/gate/merge-check 机制）+ repo tools/guild_assets.py、tools/char_art.py。

## 0. 结论

| 项目 | 结果 |
|---|---|
| 40 张 final 与游戏 sprite 尺寸/rect/pivot/renderKey 对应 | 40/40 尺寸 = round(textureRect)；目标 sprite 元数据 clean vs 现网逐项一致（rect/m_Rect/tro/pivot/ppu/border 0 差异）→ target-map.json |
| 可严格回写 | 39 / 40（33 个九宫格 + 6 个 glyph 类） |
| REJECTED | 1：UIObjectivesPart4 —— 新图 flat 区右边界 773 未覆盖 Unity 拉伸中心 [176,781]，8px 图案列落在水平拉伸区；按严格规则回退原图（见 §3） |
| 候选 stage | F:/dsh-tmp/ui-integrate/payload/stages/paperdoll-parts-ui01.json，sha256 b7168c433877309e8f7312535900425702a5d2ebb09c4176ec49dfac299e320f（396,272 B） |
| stage 规模 | 39 sprites / 33 pages / 33 rows；DXT5 12 页、RGBA32 20 页、RGB24 1 页；其中 2 行是 .assets 内联纹理（sharedassets2.assets 中的 Hubscene 2048² DXT5 页，offset 直写 image_data） |
| 自有严格 gate | PASS（逐行哈希/整文件/磁盘 apply+readback+restore/邻居 mip/roundtrip 全过） |
| 官方 paperdoll gate | 1 项阈值差异：UIObjectivesPart3 roundtrip alpha IoU 0.9874 < 0.99；实测 alpha MAE 0.0004、bbox 完全相同、827/69540 像素（1.19%）因半透明边缘 α40↔36 跨 0.15 阈值，属 BC3 alpha 量化（见 §4.3） |
| 邻居审计 | 33 页共 112 个引用 sprite；0 unexpected changes、0 low-mip 泄漏、0 cross-atlas 误改 |
| 磁盘回读 | 6 个被写文件 forward/decode/reverse 全 true（含 2 个 .assets 内联行） |
| 现网只读 apply-check | 33/33 行在现网 C12 状态均为 old，unknown=0（未写真实游戏） |
| merge 清单 | 23 append + 10 update-with-legacy；全部 base_sha_ok=true、final_sha_ok=true；无 patch 区域与已发布 manifest 重叠 |
| 离线合成 | 1282×752 before/after 板、9-slice 拉伸板、边框/文字透明放大板、REJECT 证据板（§6） |
| 能否进 characters-13 | 技术条件满足，可进下一轮候选；前置：10 条 update-with-legacy 的 legacy 文件必须建（§7），UIObjectivesPart4 保持原图，补一次实机 smoke（本轮约束不能开游戏） |

## 1. 方法与写入口径

- 构建 base = 真实游戏当前安装态（characters-12，503 行 manifest）的只读数据；clean 副本 F:/dsh-tmp/guild-clean 仅用于 merge-check 的 clean-old 与精灵几何参照。构建全程只读 base，不写真实游戏。
- 写入口径沿用 paperdoll_rebuild 的顶层 .assets 行格式：[texture, file, offset, size, old_sha, new_sha, patch_key]，块级 XOR + zlib；apply/restore 与 setup.py 的 manifest 应用逻辑同构。
- 新增支持：
  - 独立 sprite 的整张纹理替换（非图集页，rect 覆盖全纹理）；
  - RGBA32/RGB24（format 4/3）无压缩纹理：level 0 像素行级 splice（只拷贝 rect 行区间，低 mip 保持原样），并校验 rect 外 0 字节变化；
  - .assets 内联 image_data 纹理（Hubscene 页）：file = sharedassets2.assets、offset = obj.byte_start + find(image_data)、size = image_data 长度；setup.py 对 manifest 行按文件+offset 通用应用，但本轮未端到端跑安装器（见 §8）。
- 未改变任何 Sprite 序列化对象：不改 rect/pivot/border/renderKey/mesh；只替换 Texture2D 像素流。已逐项对比 clean 与现网的目标 sprite 元数据（0 差异）。
- 构建入口是 F:/dsh-tmp/ui-integrate/work/ui_build.py：因为 stock paperdoll_rebuild build_stage 只按 SpriteAtlas 解析 sprite，不能处理独立纹理/内联 .assets/RGBA32，UI 批次在它之上补了通用页面解析与无压缩 splice，但严格构建的底层原语全部复用 paperdoll_rebuild（strict_splice_stream/build_rows/verify_rows/stream_file_hashes/disk_verify/alpha_metrics/registration_offset/mask_metrics）。gate / verify / merge-check 直接调用 stock 工具（带 --clean-game 指向现网 base）。

## 2. 目标核对（target-map.json）

40 条 final 全部满足：

- final 尺寸 == round(textureRect.w/h)（40/40）；UIObjectivesPart4 虽尺寸正确，但边框判定 REJECTED。
- pivot 全部 0.5/0.5；PPU 100；bones 0；renderKey 从 Sprite 对象读出并与 SpriteAtlasData render key 匹配（图集 10 个：AdventurerUIBar、UIObjectivesPart3/4/5、ProgressBarV2/Mask、FireResistanceIcon、IntelligenceIcon、FilterButtonMisc×3、ButtonPromptNormalKey 等）。
- 逐 sprite 明细表：payload/reports/ui-target-table.md；机读版：payload/reports/sprite-audit.json、payload/reports/target-map.json。

## 3. 九宫格边框审计（重点）

判据：Unity SpriteDataUtility.GetInnerUV 语义下，border 直接相对 tight 纹理；flat 安全区必须覆盖有 border 的轴上的拉伸中心 [L, W-R] × [T, H-B]（0<L+R<W / 0<T+B<H 才检查；border 总和 ≥ 尺寸视为不按该轴切片；border=0 视为整轴可拉伸、无边框可破坏）。

| sprite | 尺寸 | 文档 border [L,B,R,T] | flat 区 | 判定 | 说明 |
|---|---|---|---|---|---|
| UIObjectivesPart4 | 781×309 | [176,0,0,0] | [110,14,773,295] | REJECTED | 水平拉伸中心 [176,781]；flat 右边界 773 差 8px → 右侧 8px 图案柱会随拉伸变形；实测该列 row-std 29.1；回退原图（证据 shots/ui-reject-part4.jpg，红框=拉伸中心） |
| GeneralFrameInnerV4 | 934×273 | [320,104,320,104] | [8,8,926,265] | PASS（美术注记） | flat 远大于拉伸中心（中心 294×65 被覆盖，无 banding），但边框带被过度压平：仅保留 8px 边缘，320/104 边框区基本变成平色；不是几何破坏，属生成时的过度 flat |
| GeneralHighlightInnerV4 | 934×273 | [320,104,320,104] | [8,8,926,265] | PASS（同上） | 由 GeneralFrameInnerV4 调亮派生，同样过度压平 |
| ProgressBarV2 | 507×99 | [64,0,64,0] | [64,19,443,79] | PASS | 水平中心精确 [64,443]；纵向 border=0（不按纵向切片）；实测行内 std 平均 1.71 / 最大 4.68（轻微明暗，不构成 banding） |
| ProgressBarV2Mask | 484×76 | [51,37,53,36] | [49,28,433,48] | PASS | 白色 mask 剪影（无彩色内容可 banding）；flat 覆盖纵向中心；不透明像素 29,104 个且 RGB 全 255（white_fraction=1.0），符合 mask 语义；运行时白/黑语义本轮未在引擎内验证 |
| GeneralGuildBar | 1889×171 | [936,0,953,0] | [94,8,1795,152] | PASS（元数据退化） | L+R = 宽 1889，水平中心宽度 0（横切退化）；纵向 border 0；新图仅两端的 94px 端头保留装饰，拉伸采样落在 flat 上，无 banding |
| AdventurerUIBar | 1802×77 | [902,0,900,0] | [90,6,1712,71] | PASS（元数据退化） | 同上，L+R = 1802 |
| UIObjectivesPart3 | 915×76 | [435,0,437,0] | [46,5,869,71] | PASS | 水平中心覆盖；纵向 border 0；实测 max row-std 8.06 仅出现在第 0 行 43 个角像素 |
| UIObjectivesPart5 | 660×1172 | [0,186,0,110] | [26,110,634,986] | PASS（使用注记） | 纵向中心精确；横向 border 0。左侧 26px 装饰列沿 y 有变化（max col-std 30.7），若游戏内纵向拉伸该面板会拖影；建议查使用尺寸（当前布局按 ≤native 高度使用） |
| MainMenuButton | 1123×200 | [267,0,307,0] | [267,12,816,188] | PASS | 按 tight-rect 口径，水平中心恰为 [267,816]，与 flat 完全一致（geometry-report 的 +17/19.7 是按 full/tight 比例缩放 border 的口径，不是 Unity 实际 GetInnerUV 口径）；纵向 border 0 |
| DayLabel | 332×111 | [154,100,153.5,91.5] | [100,40,232,68] | PASS（元数据退化） | 文档纵向 border 191.5 > 图高 111，Unity 切片语义下本就退化（应为 Simple/非切片）；水平中心 [154,178.5] 被覆盖；按使用方式需确认 |
| FrameLabelV2 | 1262×338 | [150,0,150,0] | [150,29,1112,205] | PASS | 水平中心精确；纵向 border 0；顶部 5–8 行有平滑横向渐变，拉伸为平滑 ramp，无高频 banding |
| SpeechBubble | 558×322 | [136,76,95,58] | [136,58,463,246] | PASS | 四条边中心精确覆盖；拉伸实测 row/col std = 0 |
| ItemFrame×6 / MemberFrame / MemberAddFrame / PartyMemberFrame / IconFrame / SimpleIconFrame(V2) / TurnFrame / GenericFrameV2 / GenericLineFrame / FrameLabelV3 / GeneralInnerFrameLabelV2 / GeneralButtonV4Frame / GeneralButtonV4Inner / GeneralButtonV4InnerSelected | — | 各自 border | 各自 flat | PASS | flat 覆盖相应拉伸中心；GeneralButtonV4InnerSelected 为透明中心+16px 环的选中覆盖层（与原件一致，中心 α=0，需叠在 GeneralButtonV4Inner 上使用，合成图已按此叠加） |

geometry-report 的漏检：其表对 UIObjectivesPart4 给出 delta R=8 却仍标 OK；本轮按实际拉伸中心覆盖判据复检，将其判为 REJECTED。

文字区透明（合成图复核）：GeneralInnerFrameLabelV2 中心仍为透明（叠字可读）；ProgressBarV2 中心透明；ItemFrame 中心透明；FrameLabelV2/DayLabel/SpeechBubble 为不透明纸面（与原件语义一致）；无意外填实。

## 4. 候选 stage 与 gate

### 4.1 stage 构成

- sprites：39（U1 全部通过项）；pages/rows：33。
- 写文件（整文件 new 哈希）：
  - resources.assets.resS：399f6c2e… → 0e1fd1334664ccddca8fd0c88383778b2bf3606f423eaa46afdf1ea3d25858d3（改 295,854 B）
  - sharedassets0.assets.resS：b1d05fff… → 63d3f7771a914efa50d9a2a66692487c0392789ce69270d8297eebc9bdd9f0a0（4,363,269 B）
  - sharedassets1.assets.resS：2adbaac0… → 9e4635cca992d51d6ef6f7be8ab37a1f7c2bd227f81d5df8caa5391cfd28e798（4,525,004 B）
  - sharedassets2.assets（内联 2 页）：9581384d… → c27e7197b182f1c1f5b3ad67747a511d16e4eddf7b8e53b83def27309684b34b（8,634,613 B）
  - sharedassets2.assets.resS：513e3d72… → c06a7f9e0b6d1560aeeb7db99024f93bfafa3703a097e5a30d0d7db810c35695（8,285,813 B）
  - sharedassets3.assets.resS：e9c2027d… → 2f2e937d319d557e98094a358fe86b04b9636c206edf812630e5e00606582de4（959,037 B）
- patches：33 个 .z，合计 2,071,433 B；patch key 与 manifest 行一一对应。
- streams：33 个新页整段 bin（payload/streams/paperdoll-parts-ui01/），供 merge/审计独立复算。

### 4.2 自有严格 gate（PASS）

- 33/33 行：old_len/old_sha/delta_len/new_sha/forward/reverse 全 true；整文件 old≠new。
- 磁盘：6 个文件的 copy→apply→readback→restore 全通过；2 个 .assets 内联行同样通过（forward/decode/reverse true）。
- 回读：39/39 sprite 的 page_raw_sha 与行 new_sha 一致；roundtrip 相对目标图 α-IoU 中位数 1.0，最小 0.9874；质心位移全部 ≤0.45px。
- 邻居：33 页 112 个引用 sprite，0 unexpected、0 low-mip 泄漏（见 §5）。
- mip：33 页 layout total 全部 == declared size；level 0 均发生变化；decode 采样 mip 的 outside-diff 全部 0。
- 磁盘只读 apply-check（真实游戏）：33/33 行 old，unknown 0。

### 4.3 官方 paperdoll gate 的已知差异

- paperdoll_rebuild.py gate --clean-game <current base>：ok=false，仅 1 个 error：roundtrip_iou sprite UIObjectivesPart3 0.9874 < 0.99；39 个 registration_unknown warning（UI 是重设计内容，未把 vs-original 注册位移作为硬门禁）。
- 证据：UIObjectivesPart3 的 readback vs intended：α MAE 0.0004，bbox 完全相同 (0,0,915,76)，827/69,540 像素（1.19%）在 α>0.15 判定上跨阈值（intended α=40 vs decoded α=36，最大误差 29/255），集中在 1px 半透明边缘 → BC3 alpha 压缩，非几何位移。建议 lead 接受该 0.0026 的阈值差；若必须严格 ≥0.99，需要提高目标图的边缘 alpha 对比或改用不压缩格式（改动面更大）。
- paperdoll_rebuild.py verify --clean-game <current base>：RC=0，33/33 行全过。

## 5. 邻居与 mip 审计

- 33 页共 112 个引用 sprite（含同页其它 UI/图标/scene 元件）；改变块的邻居数 0；unexpected changes 0；low-mip unexpected 0；跨图集引用 0。
- 大页示例：Hubscene sactx-3 页 31 个引用（目标 2：AdventurerUIBar、UIObjectivesPart3）；FilterButtonItemAtlas 21 个引用（目标 3）；ResistancesIcon 页 10 个（目标 1）；AttributesIcon 页 7 个（目标 1）；GeneralUI 页 6 个（目标 2：ProgressBarV2/Mask，GeneralFrameV2 等 4 个未动）；GeneralButtonV4 页 4 个（目标 3：GeneralFrameV4/Inner/Highlight）；UIButtonHints 页 4 个（目标 1）；Hubscene sactx-1 页 4 个（目标 1）。
- 结论：共享页其它 UI/图标没有被误改；低 mip 也没有泄漏。

## 6. 离线合成与视觉审查（1282×752）

| 产物 | 路径 | 内容 |
|---|---|---|
| before/after 合成板 | F:/dsh-tmp/ui-integrate/shots/ui-composite-board.jpg | 上=现网，下=新图；含成员栏、公会条、目标条、装备窗、6 品质框、图标框、按钮三态、进度条、标签、对话气泡、筛选按钮、按键提示 |
| 单张 before/after | shots/ui-composite-before.png / ui-composite-after.png | 1282×752 |
| 9-slice 拉伸焦板 | shots/ui-stretch-focus.jpg（及 -0..-4 分片） | 2× 宽/1.6× 高等真实放大拉伸 |
| 边框/文字透明放大 | shots/ui-zoom-border-text.png、shots/zoom-*.png | FrameV4、气泡、LabelInner 透明中心、进度条、按钮、GuildBar |
| REJECT 证据 | shots/ui-reject-part4.jpg | 红框=Unity 拉伸中心；右侧 8px 残留列；700px 宽拉伸对比 |
| 原始/最终对照 | shots/flag-orig-vs-final.jpg、pair-*.png | 重点件目视 |

视觉结论：

1. 九宫格拉伸：SpeechBubble/GeneralFrameV4/GeneralButtonV4Frame/MainMenuButton/UIObjectivesPart3/FrameLabelV3 在 1.3–2× 拉伸下边框不花；flat 区覆盖处无 banding。GeneralFrameInnerV4 的边框花纹被过度压平（见 §3，属美术选择，非几何破坏）。
2. 描边：新图外轮廓/内侧线完整；DXT5 页面（图标/按钮页）在 1×–2× 缩放下无缺边。ItemFrame 品质色圈、通用框细线均连续。
3. 文字区透明：GeneralInnerFrameLabelV2 中心透明（叠字可读）；ProgressBarV2 中心透明；不透明标签（FrameLabelV2/DayLabel/SpeechBubble）与原件语义一致。
4. 合成观感：整体从偏蓝灰旧 UI 切到暖棕纸面；按钮三态、品质框、成员栏、HUD 条、对话气泡在 1282×752 下层级/可读性正常。UIObjectivesPart4 保持旧图（深红面板）在 after 板中可见风格差异，属预期回退。
5. 未验证项：未启动游戏，字体/九宫格在引擎里的实际缩放、mask 运行时语义、动态填充方向均未实测（见 §8）。

## 7. merge 清单（append / update-with-legacy）

merge-check（clean=guild-clean，base=真实游戏 C12，payload=repo tools/payload）：

| 分类 | 数量 | 需求 |
|---|---|---|
| append | 23 | 新增 23 行；patch key 已按 paperdoll-parts-ui01-<file>-p<id>-<offset>.z 命名 |
| update-with-legacy | 10 | 更新 10 行并保留旧升级路径：把当前 repo payload 的旧 patch 复制为 legacy-<旧key>.z；legacy_versions.json 增加 旧安装态 new 哈希 → legacy 文件的映射；manifest 行 old/new 用 merge_row 的 shipped[4]/新哈希 |
| 叠加写入 | 33 | 行级 XOR，全部 base_sha_ok / final_sha_ok；无与已发布 manifest 的行区域重叠（payload/reports/merge-summary.json 的 overlap_problems=[]） |

10 条 update-with-legacy（旧 key → legacy 文件；旧 new 哈希为 C12 安装态）：

| texture | shipped key | legacy 文件 | 旧 new（C12）→ 新 |
|---|---|---|---|
| sactx-0-512x512…UIButtonHintsAtlas | resources-210.z | legacy-resources-210.z | bea2fbc95c9e… → 6c75d499d75e… |
| sactx-0-4096x2048…GeneralUI_SpriteAtlas | sharedassets0-23.z | legacy-sharedassets0-23.z | c658f9a161c9… → 4f156748274e… |
| GeneralButtonV4（GeneralFrameV4/Inner/Highlight 页） | sharedassets1-40.z | legacy-sharedassets1-40.z | a116f091a171… → 9764b623bc7b… |
| sactx-0-512x256…FilterButtonItemAtlas | sharedassets1-71.z | legacy-sharedassets1-71.z | 803886d18304… → 1f40c164600e… |
| SimpleIconFrameV2 | sharedassets1-361.z | legacy-sharedassets1-361.z | d825d9cd62c9… → 08ffb50879ad… |
| MainMenuButton | sharedassets1-607.z | legacy-sharedassets1-607.z | 6d1ba25bd115… → 87b9c7e81ed2… |
| GenericFrameV2 | sharedassets1-667.z | legacy-sharedassets1-667.z | 9727d1fe1b20… → 39b48c635ec6… |
| GeneralButtonV4InnerSelected | sharedassets3-16.z | legacy-sharedassets3-16.z | aa82a1f4f8b7… → 0eacceca17e9… |
| GeneralButtonV4Inner | sharedassets3-59.z | legacy-sharedassets3-59.z | f4cb54cef55c… → db1421bd1565… |
| GeneralButtonV4Frame | sharedassets3-72.z | legacy-sharedassets3-72.z | ecb364027eac… → c7ccfd26128d… |

23 条 append：AttributesIcon 页、ResistancesIcon 页、6×ItemFrame、SimpleIconFrame、GenericLineFrame、FrameLabelV2、FrameLabelV3、TurnFrame、GeneralInnerFrameLabelV2、PartyMemberFrame、GeneralGuildBar、DayLabel、IconFrame、MemberFrame、SpeechBubble、MemberAddFrame，以及 2 条 Hubscene 内联行（sactx-1、sactx-3，file=sharedassets2.assets）。完整 JSON：payload/reports/merge-append.json。

## 8. 限制与风险

1. 未启动游戏（硬约束）：所有结论来自资产级写回/回读与离线合成，不是运行时验收；字体排版、Canvas 缩放、mask/填充方向需实机 smoke。
2. 官方 gate 的 1 项 IoU 阈值差：UIObjectivesPart3 0.9874 vs 0.99，已给出像素级归因（BC3 alpha 量化）；若 lead 坚持 0.99，可将该 sprite 回退或重导边缘 alpha。
3. UIObjectivesPart4 回退原图：该面板仍是旧风格；建议 art 侧把 flat 区右边界扩到 781（或把 panel 固定宽度使用）后重导。
4. 过度压平的边框：GeneralFrameInnerV4 / GeneralHighlightInnerV4 的 320/104 边框带仅剩 8px 花纹；不破坏拉伸，但窗口内框视觉会偏平，需美术确认是否接受。
5. UIObjectivesPart5 侧边装饰：26px 侧列沿 y 有变化；若游戏内纵向拉伸该面板会出现拖影。当前合成按 ≤native 使用。
6. DayLabel 元数据退化：纵向 border 191.5 > 111，Unity 切片语义下不可用；按固定/Simple 使用则应无碍，需确认 Image.type。
7. 内联 .assets 行是本轮新增能力：setup.py 按 manifest 文件+offset 通用应用，逻辑上支持；但本轮没有跑安装器/EXE 端到端，建议 characters-13 打包时加一次安装→回读验证。
8. repo/真实游戏未动：repo tools/payload、tools/stages.json、真实游戏数据、Release EXE 均未写；stage 只在 F:/dsh-tmp/ui-integrate，等待 lead 决定是否并入 characters-13。
9. 旧 finals.jsonl 的 band_delta_vs_original 等字段来自 build 阶段对 clean 图的测量；本轮 target-map 以现网 base 复核了尺寸/元数据，但未重跑调色板审查。

## 9. 建议（characters-13 前置）

1. 按 §7 把 33 行并入 C12 payload：23 append + 10 update-with-legacy（生成 10 个 legacy 文件 + legacy_versions 映射）。
2. UIObjectivesPart4 保持原图；其余 39 张进入候选。
3. 先在一份 game copy 上 paperdoll_rebuild.py apply --stage … --game <copy>，再跑安装器和实机 smoke（重点：按钮三态、进度条 mask、GeneralInnerFrameLabelV2 叠字、HUD 条拉伸、MemberFrame 成员栏）。
4. 美术侧修：GeneralFrameInnerV4/Highlight 边框花纹、UIObjectivesPart5 侧边条、UIObjectivesPart4 flat 右边界；可选把 UIObjectivesPart3 的边缘 alpha 再拉开以避免 0.99 阈值争议。
5. 若 lead 接受 §4.3 的量化归因，本批可记作“严格回写候选 PASS（1 项阈值例外）”。

## 10. 产物索引

- stage：F:/dsh-tmp/ui-integrate/payload/stages/paperdoll-parts-ui01.json（sha256 b7168c43…）
- patches：payload/patches/（33）；streams：payload/streams/paperdoll-parts-ui01/（33）
- target-map：F:/dsh-tmp/ui-integrate/target-map.json（副本 payload/reports/target-map.json）
- merge：payload/reports/merge-append.json、merge-update-with-legacy.json、merge-summary.json
- gate/verify：payload/reports/post-check.json、payload/build-summary.json、work/stock-gate.log、work/stock-verify.log、work/apply-check.log
- 表：payload/reports/ui-target-table.md、sprite-audit.json
- 合成/审查图：F:/dsh-tmp/ui-integrate/shots/（见 §6）
- flag：F:/dsh-tmp/ui-u1-done.flag
