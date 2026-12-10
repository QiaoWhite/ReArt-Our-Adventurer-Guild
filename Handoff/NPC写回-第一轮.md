# NPC 立绘写回候选 · 第一轮（28 角色 / 447 帧）

2026-12-10 · 子代理 npc-writeback · **PASS（候选 stage，未安装）**
未开窗口/游戏；真实游戏与 repo payload 未改；未 git commit。全部写回在 disposable 副本：F:/dsh-tmp/npc-writeback/。

## 0. 结论速览

| 项 | 结果 |
|---|---|
| 基线 | 真实游戏 characters-16 安装态 + monsters-17（主 bundle **a766fa77**，manifest 545 行；sharedassets2 69ef2bf9、sharedassets1.assets.resS 46a3dd2c）。简报写主 bundle 01c6b16c，实际链尾已被 19:13 monsters-17 推进到 a766fa77（19:26 已安装），按其上追加 |
| 输入 | frame-plan-all.json 注册 PASS 28 角色 / 447 帧（Emily FAIL、Tavi REJECTED、Misasa 4 帧 approved） |
| 构建 | 14 个候选 stage：bundle-npc-writeback-01a1 + 01b01…01b13；链 **a766fa77 → e9cefc84**（尾 stage sha256 e9cefc8469ca3b80…） |
| 图集 | 顶层页 44（resources.assets 19 / sharedassets1.assets 20 / sharedassets2.assets 5）全部更新；bundle 内页 80（扫描 84）更新；bundle-only 图集 15、顶层图集 14 双写 |
| 顶层行 | manifest 545 → **583 行**（新增 38：Seran/Tsuki 等首次装图集的页/网格行）；update-with-legacy 走 legacy_versions.json + 历史 patch 副本 |
| Gate | 73/73 行（44 页 + 29 mesh）forward/reverse 0 fail；44 顶层页 mip 外块 0 变化；80 bundle 页 rect 外块 0、80/80 sha 回读 PASS |
| 帧回读 | 447/447 帧 rect 像素差 mean\|Δ\| **1.753**（每角色 0.94–3.99，DXT5 有损）；alpha mean\|Δ\| 0.038–0.309/255 |
| 产物 | F:/dsh-tmp/npc-writeback/{gate-report.json, boards/npc-atlas-before-after.jpg, dialogue-mock-writeback.jpg, payload/, game/}；14 个 *-build.json |

## 1. 写回工具与最小适配

- 用 repo 的 char_build / char_art（未改 repo）：主 bundle stage + 顶层 AssetsFile 页/网格行 + verify_old_ranges + rebuild_bundle 往返。
- **适配 1（容器索引）**：Handoff/base-assets.csv 只有零售图集，24 个重绘图集不在其中；扫描真实游戏 7 个 .assets + bundle CAB 生成 container-scan.json（29 图集：顶层 14、bundle 27、Seran/Tsuki 仅顶层），替代 top_level_index。
- **适配 2（内存分批）**：447 帧 RGBA ≈3GB，单进程一次构建 MemoryError（16GB 机器）；拆 14 批（≤41 帧/批，峰值 ~6.5GB），每批 60–261s，阶段链式旧→新校验。
- **分页写回**：bundle stage 写 bundle 内图集页（splice_stream 仅 mip 内 rect 覆盖块）；顶层 AssetsFile 写 .assets 页 + sprite mesh 矩形；同图集两处并存时双写（与历史 8 图集口径一致）。

## 2. Gate 证据（gate-report.json）

1. 行哈希/磁盘回读：73 行 after==new、before==old 全 PASS（含 8 个历史已装图集 update-with-legacy 行）。
2. 邻页/mip：44 顶层页每层 rect 覆盖块外 0 变化；80 bundle 页 rect 外 0 变化；bundle 页 80/80 最终 bundle 回读 sha 与 stage 记录一致。
3. 帧 rect：28 角色逐帧回读裁剪 vs char_art.fit_art 源帧；总 mean 1.753、max 4.18（Saintess 3.99 最高，BC3/DXT5 有损所致）。
4. alpha/键色：源帧 despill 后透明区键色残留 0（despill-report 477 帧）；页回读 alpha mean|Δ| ≤0.31/255；绿色突出像素 after 与源基线同量级（个别差 10²–10³ px，属压缩伪影，非键色残留）。BC3 透明区 RGB 非 0 是格式固有（透明像素 RGB 与 alpha 独立压缩）。
5. 视觉：boards/npc-atlas-before-after.jpg（8 图集 before/after）、dialogue-mock-writeback.jpg（Fiola/Misasa/Barret 回读帧重合成）。

## 3. 限制（不隐瞒）

1. **未安装**：候选只在 F:/dsh-tmp/npc-writeback/；真实游戏未动，是否提升由主代理裁决。
2. **DXT5 有损**：帧 rect mean 1.75、alpha 0.04–0.31；深 mip 页级外溢不可避免（已按 rect 覆盖块最小化）。
3. **素材缺口（非写回引入）**：Alissa、Fiola 源帧 alpha0=0（白底/带背景），写回忠实但游戏内会显示矩形底；Misasa/Saintess/Selene/Shen/WitchAlternate/Yu alpha 正常。需 npc-final 重做母版 alpha/背景。
4. **分批 stage**：14 个 stage 而非单 stage；安装器按链应用。
5. **legacy**：历史 patch 已复制为 legacy-<hash>-<key> 并记录 legacy_versions.json；char_art.build 不向 legacy.json 增键（只更新 manifest 行），如实报告。
6. 未实机：无游戏内对话截图；mock 为合成图。

## 4. 下一步

1. 复核 before/after 板与 mock；Alissa/Fiola 母版补透明底后重注册、重跑本流程。
2. 主代理裁决是否提升 stage 链与 manifest 到 repo payload / EXE，并在实机对话抽帧签收。
