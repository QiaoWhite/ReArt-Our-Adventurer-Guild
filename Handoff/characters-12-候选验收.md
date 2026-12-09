# characters-12 候选独立验收（独立子代理 release-verify-c12）

- 验收时间：2026-12-09 21:52–23:15（+08:00）
- 验收人：release-verify-c12 子代理（独立复验；**只读真实游戏**；未启动游戏；未开可见窗口/浏览器；未 commit/push；未使用 GPU）
- 工作目录：F:/dsh-tmp/verify-c12（脚本 / 日志 / JSON 证据 / 隔离副本均在 F:，test_distribution 的干净夹具与安装器副本在 C: SSD）
- 基线：真实游戏 = characters-12 候选安装态（主 bundle 01c6b16c…、DLC d475241f…、3 个 resS 合并哈希）；repo = characters-11（未提升）
- 口径：按 c11 独立验收同口径（payload 自洽 / EXE 内嵌逐文件 / 安装态文件级 / test_distribution 矩阵 / QC 复核 / B 缺陷复现）

## 0. 结论速览

| 项目 | 结果 | 关键数字 |
|---|---|---|
| 1) payload 自洽 | **PASS** | 503/503 行双向 XOR；patch 24,853 缺 0 / 余 0；18+3 段连续；8 个目标文件派生安装态哈希与声明一致；升级模拟 474 unchanged + 14 legacy + 15 direct |
| 2) EXE 内嵌 payload 逐文件 | **PASS** | release-work12 构建输入 24,879/24,879 全等；repo c11 24,834 未变全等，16 处内容变更 + 29 个新增文件 **与预期集合精确一致**；内嵌 manifest 503 行、stages 逐字节相同 |
| 3) 安装态文件级 | **PASS** | 主/DLC bundle 未变；3 个 resS 与 5 个未触碰文件全部 MATCH；503/503 行安装态 = new；肖像 MATCH；无事务日志残留 |
| 4) test_distribution 升级矩阵 | **PASS**（见 §5） | c11 EXE 安装 → c12 EXE 升级；原版 → c12；还原；重复安装幂等；状态全文件哈希与 503 行逐项断言 |
| 5) QC 复核 | **PASS** | 6 冒险者 + 6 战棋职业：独立复算/重跑均 0 unchanged / 0 blank；12 张 Release 回读图与 qc 证据一致、非空白 |
| 6) B 缺陷复现 | **PASS（结论成立）** | 独立解码 11 页：缺陷版目标区域仍≈零售（changed 0/160/…/30454，与包方声明逐页相同）；c12 目标区与交付 PNG MAE 3.54–8.55；c12 页段与 B 修正版 **9/11 逐字节相同**、与缺陷版 11/11 均不同；块行垂直镜像关系已复现 |
| 候选 EXE | 冻结 | 660,727,513 B / b1d14b3e24f4c44fd79fab894e123933b2e695d48ae18a7657b0b3908bd52c9d |
| 真实游戏目录（本子代理） | **未写入** | 只读核对为 characters-12 候选安装态；矩阵/升级测试全部在隔离临时副本执行 |

**总判定：PASS — characters-12 候选通过独立文件级 + 安装器级 + 证据复核验收，可提升进 repo（promotion 本身需 lead 执行并单独提交）；美术实机验收、B 上游元数据缺陷、仓库未提升状态见 §9。**

---

## 1. 冻结输入与基线

### 1.1 候选对象（独立复核）

| 对象 | 值 |
|---|---|
| EXE | F:/dsh-tmp/release-c12/release-work12/release/GuildRepaint-Setup.exe |
| 大小 / sha256 | **660,727,513 B** / **b1d14b3e24f4c44fd79fab894e123933b2e695d48ae18a7657b0b3908bd52c9d** |
| payload | F:/dsh-tmp/release-c12/work/tools/payload：**24,878 文件 / 652,020,977 B**；manifest sha256 **0cf9a3d1…**（119,716 B / 503 行）；legacy_versions sha256 **e8f3709f…**；patches **24,853** |
| stages | F:/dsh-tmp/release-c12/work/tools/stages.json sha256 **da037c1b…**（与 repo 相同）；主链 18 段 + DLC 3 段，regions 合计 **24,324** |
| 包方报告 | GuildRepaint/Handoff/characters-12-候选打包报告.md；flag F:/dsh-tmp/release-c12-done.flag |

### 1.2 基线

| 对象 | 值 |
|---|---|
| characters-11 EXE | F:/dsh-tmp/release-c12/backup/GuildRepaint-Setup-characters11.exe：**658,396,284 B / 6d948489f23888cb8463006f86daf02774d6314e81668f4fceab39bcf88a19c2** |
| characters-11 安装态（3 resS 备份） | resources.assets.resS **847786ae…**；sharedassets1.assets.resS **03bff7fa…**；sharedassets2.assets.resS **488553e4…** |
| 干净原版夹具 | F:/dsh-tmp/guild-clean：主包 **d0c08dd8…**（696,559,134 B）、DLC 包 **5e2aa62c…**（249,465,964 B）；resS eff17504… / d95c53a3… / a8ea7ec8…；5 个其余目标文件 8da30d4d… / 9e29a58e… / 66c8b6d9… / 9e41da63… / a8728d4d… |
| repo（characters-11） | payload 24,849 文件 / 649,571,332 B，目录聚合 **7bf87635…**（= 备份）；manifest **ddca8fdb…**（488 行）；legacy_versions **ae069c98…**；stages **da037c1b…**；Release EXE **6d948489…** / 658,396,284 B；HEAD eca1b5ea（工作树：1 个上游文档 M + 打包报告 / 本验收报告 / 12 张回读图未跟踪；payload/stages/Release EXE 未变） |
| 真实游戏（只读） | 见 §4；未写入 |

- release-work12 目录**没有**保留 payload 副本（仅 build/release/spec）；其 spec 的 datas 指向 F:/dsh-tmp/release-c12/work/tools/payload。因此本报告把该目录视为 release-work12 的构建输入；与 c11（release-work11 保留 payload）的这一结构差异见 §8。

## 2. 任务 1：payload 自洽（PASS）

脚本：F:/dsh-tmp/verify-c12/scripts/payload_selfcheck.py；日志 logs/payload-selfcheck.log；证据 evidence/payload_selfcheck.json。

- **清单**：503 行，唯一 (file, offset)，8 个目标文件，行区间无重叠；24,878 文件 / 652,020,977 B 与包方一致。
- **503/503 行双向 XOR**：clean 区间 sha == old_sha → zlib 补丁解码长度 == size → XOR 得 new_sha → 反向 XOR 回 old_sha；合计校验 **730,352,601 B**，0 错误。
- **patch 引用完备**：manifest 键 + 两条链 region 键 + legacy.json（2 条）+ legacy_versions（24 个映射值）的并集 = **24,853**，与 patches 目录文件数相同，**missing 0 / unused 0**。
- **阶段链**：主链 18 段、DLC 3 段，前段 new = 后段 old；链首 old = 干净整包哈希；链尾 **01c6b16c… / d475241f…**；21 个 stage JSON 与 repo（c11）逐字节相同；stages.json 与 repo 相同。
- **legacy**：24 个映射全部可解（clean XOR legacy = 历史哈希）；其中本次新增 14 个 legacy 补丁与 repo c11 旧补丁**逐字节相同**，且 legacy 键 = c11 安装态区间哈希；历史 10 个映射未动。
- **c11 → c12 升级模拟（全部 503 行）**：474 行 already-new、14 行走 legacy→patch、15 行走直接补丁，全部命中 new_sha。
- **派生安装态整文件哈希**：由 c11 安装态 + 全部 row 覆盖计算，3 个 resS = **399f6c2e… / 2adbaac0… / 513e3d72…**；另 5 个文件 = **7a6ef094… / b1d05fff… / 41904f27… / 9581384d… / e9c2027d…**，与包方声明的 8 个期望值**全部一致**。
- 行更新分类独立复算：基线 488 行中 **14 行原地更新**、**474 行未变**、**15 行新增**（与包方 14 update + 15 append 一致）。

## 3. 任务 2：EXE 内嵌 payload 逐文件核对（PASS）

脚本：F:/dsh-tmp/verify-c12/scripts/exe_payload_check.py；证据 evidence/exe_payload_check.json；日志 logs/exe-payload-check.log。静态读取 PyInstaller CArchive（**未执行 EXE**）：归档成员 25,873，其中 payload/ 与根 stages.json 成员 24,879；一次性解包计算大小+sha256，再对两组参考源逐文件比对。

| 参考源 | 期望成员 | checked_ok | missing | mismatch | extras | 内嵌 manifest | stages 相同 |
|---|---:|---:|---:|---:|---:|---|---|
| **release-work12 构建输入**（work/tools/payload + stages.json） | 24,879 | **24,879** | 0 | **0** | 0 | 503 行 / sha 0cf9a3d1… | true |
| **repo（characters-11）** tools/payload + tools/stages.json | 24,850 | 24,834 | **0** | **16** | **29** | 503（repo 488） | true |

- repo 的 16 处 mismatch = payload/manifest.json、payload/legacy_versions.json + **14 个更新补丁**；29 个 extras = **15 个新增补丁 + 14 个 legacy 补丁**；与 merge 证据（14 update / 15 append / legacy 14）**精确一致**，无其它差异。其余 **24,834** 个 repo 文件与 EXE 内嵌逐字节相同。
- 说明：repo 仍是 characters-11（manifest 488 行 / EXE 6d948489…），因此与 c12 EXE 的差异是**预期版本差**，不是打包缺陷；c12 的 24,879 个内嵌成员与构建输入全等。EXE 自身 sha256 = b1d14b3e…（见 §1.1）。

## 4. 任务 3：安装态文件级核对（PASS，真实游戏只读）

脚本：F:/dsh-tmp/verify-c12/scripts/installed_state.py；日志 logs/installed-state.log；证据 evidence/installed_state.json。只读读取真实游戏，未做任何写入。

| 校验项 | 实测 | 期望 | 结果 |
|---|---|---|---|
| 主 bundle | 01c6b16c5ad01415… | 01c6b16c…（c11 链尾，c12 未推链） | MATCH |
| DLC bundle | d475241f7f242daa… | d475241f… | MATCH |
| resources.assets.resS | **399f6c2e…** | 399f6c2e… | MATCH |
| sharedassets1.assets.resS | **2adbaac0…** | 2adbaac0… | MATCH |
| sharedassets2.assets.resS | **513e3d72…** | 513e3d72… | MATCH |
| 未触碰 5 文件 | resources.assets 7a6ef094…、sharedassets0.resS b1d05fff…、sharedassets1.assets 41904f27…、sharedassets2.assets 9581384d…、sharedassets3.resS e9c2027d… | 同左 | 全部 MATCH |
| 肖像 | a4565754… | payload portrait a4565754… | MATCH |
| 503 行安装态 | **503/503 = new_sha，bad 0** | 503 | PASS |
| 事务状态 | .guild-repaint 仅 lock；无 transaction.json / old-* | 无残留 | PASS |

旁证：安装前（21:26 生成）的 c11-ref 快照中 5 个未触碰文件的哈希与当前真实游戏**完全相同**，说明 c12 安装未改写它们；5 个文件的 clean→live 字节差异全部落在 manifest 行内（sharedassets3 的一处 50 B 区间跨两行边界，经核对是相邻行连续覆盖，非异常）。

## 5. 任务 4：test_distribution 升级矩阵（PASS）

- 运行时间：**2026-12-09 22:43:18–23:05:15（21.9 min）**，退出码 0。
- 工具：repo 的 test_distribution.py（sha256 **b703d50f…**，与 c11 验收同版本）+ bundle_install.py（**bf5c181f…**，与 repo 相同）的**适配副本** F:/dsh-tmp/verify-c12/scripts/test_distribution_c12.py（**eaf84f63…**）。适配仅三点并在脚本内注释：
  1. c12 **不推进 UnityFS 链**（两包未变），c11 安装后主包已在 c12 链尾；stock 的“历史安装器必须停在非链尾阶段”断言按设计会拒绝该场景，适配允许“链尾或历史阶段”；
  2. 增加 **10 个文件全量期望哈希断言**（c11 状态 / c12 状态）、升级必须至少变更 3 个文件、每次安装后无 journal 残留；
  3. 跳过重复的 check_frozen_payload（任务 2 已独立完成 EXE↔payload 全量核对）。
- **隔离**：干净夹具 C:/dsh-tmp/verify-c12/clean-game（由 F:/dsh-tmp/guild-clean 复制的 10 个目标文件 + EXE，干净包哈希 d0c08dd8…/5e2aa62c…）；c11/c12 安装器副本在 C:；TEMP/TMP = C:/dsh-tmp/verify-c12/temp-td；**真实游戏目录未参与**。安装器 EXE 在临时目录真实执行（headless CLI），结束后临时目录自动删除。

运行记录（UTF-8 转写；中文原文为 GBK 日志）：

~~~text
SKIP check_frozen_payload (verified separately)
安装完成，已核对 488 项顶层资源、21 段 UnityFS 增量。      <- c11 EXE 安装（C11 状态全文件哈希断言通过）
安装完成，已核对 503 项顶层资源、21 段 UnityFS 增量。      <- c12 EXE 原地升级
PASS: previous installer upgrade (files changed: 3, resources.assets.resS, sharedassets1.assets.resS, sharedassets2.assets.resS)
还原完成，已核对 503 项顶层资源、21 段 UnityFS 增量。      <- 还原 → 干净状态（全文件哈希通过）
还原完成，已核对 503 项顶层资源、21 段 UnityFS 增量。      <- 对原版再还原（无副作用）
安装完成，已核对 503 项顶层资源、21 段 UnityFS 增量。      <- 原版 → c12（全文件哈希通过）
安装完成，已核对 503 项顶层资源、21 段 UnityFS 增量。      <- 重复安装（幂等，快照逐文件相同）
还原完成，已核对 503 项顶层资源、21 段 UnityFS 增量。      <- 还原 → 干净
安装完成，已核对 503 项顶层资源、21 段 UnityFS 增量。      <- 再次安装 → c12（快照 = 首次安装状态）
PASS: 503 manifest ranges, 21 UnityFS stages, 842 bundle objects, 10 complete file hashes
~~~

- **覆盖确认**：c11 EXE 安装 → c12 EXE 升级（**3 个 resS 改变**，503 行 new、bundle 不变、肖像一致）；原版 → c12；还原 ×2；重复安装幂等；还原 → 安装；**8 次真实 EXE 运行**全部通过，10 个完整文件哈希在每个状态均与期望一致，503 行区间与两条链尾哈希逐步断言，无 journal 残留。日志：logs/test-distribution.log（原 GBK）与 logs/test-distribution-utf8.log。

## 6. 任务 5：QC 复核（PASS）

证据：F:/dsh-tmp/release-c12/qc/qc_c12.json、qc/*.jpg；Release 12 张回读图；脚本 F:/dsh-tmp/verify-c12/scripts/qc_review.py、battle_qc_independent.py、qc_paperdoll_rerun.py（scratch 输出）。

- **Release 12 张图与 qc 证据一致**：12/12 存在，尺寸与 qc 源相同；与 qc 源 JPEG 的像素 MAE 0.107–0.39（Release 为二次 JPEG 保存）、64px 缩略相关 ≥0.99993；全部非空白（std 36–64）。文件映射见 evidence/qc_review.json。
- **战棋 6 职业页独立复算**（独立实现：UnityPy 解码安装态/干净原版，B 投影像素映射为数据输入，阈值 >4 与 qc 同口径）：6/6 unit 的 unique / samples **与 qc_c12.json 完全相等**（Knight-M 40208/293760、Knight-F 39238/288291、Archer-F 17955/174404、Mage-F 27662/355633、Priest-M 26465/341476、Priest-F 26644/342951）；**0 unchanged / 0 blank**。
- **冒险者 6 卡独立重跑**（同一渲染管线，输出到 scratch，不覆盖证据）：6/6 卡 changed1300 / changed64 **与包方 5 位小数完全一致**（如 Saende 0.0597/0.0542、Yivan 0.07986/0.07104）；**0 unchanged / 0 blank**。
- **人工目视抽样**：paperdoll-six-panel（retail 上 / c12 下）、Saende 单卡、Knight-M 6 页对比——人物完整、无空页/错位；差异集中在材质明暗与重画区域，符合 A（mask-lock）与 B（职业重画）声明。证据图：F:/dsh-tmp/release-c12/qc/paperdoll-six-panel-characters12.jpg、battle-Knight-M-characters12.jpg。
- 限制：这是**资产层像素回读**，不是实机对话/战斗画面验收（见 §9）。

## 7. 任务 6：B 缺陷判断的独立复现（PASS，结论成立）

脚本：F:/dsh-tmp/verify-c12/scripts/b_defect_proof.py；证据 evidence/b_defect_proof.json；日志 logs/b-defect-proof.log。对 5 个变体（干净原版、c11 安装态、c12 安装态、B 缺陷 candidate 63d3459f…、B 修正 candidate df7ab315…）各自用 UnityPy 独立解码 11 页，并与 B 交付页 PNG 逐像素/逐块比较。

### 7.1 缺陷复现（目标区域仍≈零售）

11 页缺陷版相对干净原版的整页 changed px（max|Δ|>0）为 **0 / 160 / 1,574 / 16,981 / 4,965 / 1,955 / 18,240 / 30,454 / 32 / 0 / 0**，与包方报告 §4 的逐页值**完全相同**；缺陷版**目标区域**（B 交付 PNG 相对零售有差异的像素集合）中仍为零售的比例：8 页 = **1.000**，另 sactx-20/21 = 0.974/0.963，sactx-2 = 0.878（该页与 A 重叠，目标区被 A 改动部分影响）。而 c12 同区域仅 0.000–0.048 仍为零售，>24 变化占 46–79%。

### 7.2 c12 使用的是“修正块映射后的页面”

| 证据 | 数值 |
|---|---|
| c12 页段 vs B 修正 candidate 页段 | **9/11 逐字节相同**；仅 2 个 A/B 重叠页（sactx-2、sactx-7）因 A 内容不同而不同（差异 479,555 / 737,848 B） |
| c12 页段 vs B 缺陷 candidate 页段 | **11/11 全部不同**（1,003–739,235 B 差异） |
| c12 页段 sha vs merge 记录 final_sha256 | **11/11 相同** |
| c11 安装态页段 vs 干净原版 | 11/11 相同（B 目标页未被 c11 改过） |
| c12 目标区 vs B 交付 PNG | on-mask mean abs **3.54 / 4.90 / 5.90 / 3.77 / 5.27 / 4.55 / 4.80 / 4.48 / 6.74 / 8.55 / 4.24**（与 B finalize 自检的 3.54–8.55 一致；BC3 量化级） |
| 缺陷版目标区 vs 交付 PNG | on-mask mean abs **15.6–41.7**（远大于 c12） |
| 块级垂直镜像 | 缺陷版 top-mip 改动块经“raw 行 bh-1-by”映射后，**10/11 页全部落入 c12 改动块集合**（mapped−c12 = 0；仅 sactx-21 有 1 个块在 c12 中未出现，属字节级重编码巧合）；4 页集合完全相等，其余非重叠页 c12 侧多出 1–65 个块（重编码量化），2 个重叠页多出 28,327 / 41,694 个块（A 改动）；复现了“改动块写在垂直镜像 raw 行、目标区域仍是零售”的机制 |

结论：c12 的 B 部分确实是**用 B 交付页 PNG + 修正后的块行映射重新编码**的页面，**不是原始 candidate 字节**；原始 candidate 字节即使安装也不可见（目标区≈零售）。

### 7.3 上游状态变化（与包方报告的时间差）

- 包方报告（21:47）时 B candidate = 63d3459f…（缺陷版）。本次验收发现 B 负责人已在 21:50–21:51 修复 finalize_redraw.py（raw block row = bh-1-by + 目标区自检），把缺陷版保留为 delivery/candidate-defective-blockrow/resources.assets.resS.defective，并重生成修正版 candidate **df7ab315…**。
- 这与包方“用交付页修正编码”的处理不冲突：c12 的 9 个 B-only 页段与 B 修正版 candidate **逐字节相同**，说明两条独立修正路径结果一致；2 个重叠页因 c12 叠加了 A 的改动而与 B 修正版不同。
- 上游小观察（不影响 c12）：B v2 的 manifest 字段 blocks_actually_modified 仍按 image 行而非镜像 raw 行统计（例如 sactx-0 报 3，实际 284），仅为元数据错误；其解码目标区自检与本次独立验证均通过。建议 B 负责人顺手修正该统计。

## 8. 与包方声明的差异 / 补充

1. **release-work12 没有 payload 副本**：与 c11 的 release-work11 不同；spec 的 datas 指向 work/tools/payload，本验收按该构建输入核对（24,879/24,879 全等）。若要求构建目录自包含，属打包产物完整性问题（低风险，建议后续 release 保留 payload 副本或在报告中注明）。
2. **test_distribution 未在包方报告覆盖**（报告限制 §8.7）：本次已执行（见 §5），并额外加入全文件哈希与 journal 断言。
3. **B candidate 时间线**：包方报告记录缺陷版 63d3459f…；实际 B 在报告后已修 finalize 并重发 df7ab315…（见 §7.3）。c12 内容不受影响，且与修正版页段一致。
4. **repo 仍是 characters-11**：payload 聚合 7bf87635…、manifest 488 行 ddca8fdb…、stages da037c1b…、Release EXE 6d948489… 全部未变；工作树只有 1 个上游 handoff 文档 M（B 负责人同期更新）、c12 报告与 12 张回读图为未跟踪文件，**无发布对象被改**。
5. **包方 QC 数字与独立复核**：战棋 unique/samples、冒险者 changed_fraction、缺陷页 changed 计数均**逐项一致**；未发现夸大或错报。

## 9. 风险与限制（如实记录）

1. **未实机**：未启动游戏、未截图；QC 为资产层像素回读（页面裁切/纸娃娃合成），不是实机对话/战斗/面板呈现，也不等于电影级/美术终验。
2. **EXE 运行态**：EXE 只做静态 CArchive 逐文件核对；矩阵测试在**隔离临时游戏副本**中真实执行 c11/c12 安装器 EXE（每次 onefile 自解压），**未对真实游戏目录运行 EXE**；未观察杀软/GUI/首次运行等行为。
3. **verify_bundle 未重跑**：两条 bundle 链本次完全未变（文件哈希 + 21 个 stage JSON 与 c11 逐字节相同），c11 验收已覆盖正向/反向；本次以 stages/payload 级连续性 + 安装态 bundle 哈希覆盖。
4. **test_distribution 适配**：c12 不推进 UnityFS 链，c11 安装后主包已位于 c12 链尾，stock 脚本的“历史安装器必须停在非链尾阶段”断言按设计会拒绝该场景；适配副本仅放宽该断言（允许链尾）+ 增加 8 文件全量期望哈希、升级至少变更 3 个文件、journal 残留断言，其余流程/断言保持 stock 不变；同时按任务 2 已独立完成 EXE↔payload 全量核对，故矩阵运行时跳过重复的 check_frozen_payload（SKIP_FROZEN_CHECK=1，脚本内注明）。
5. **repo 未提升**：候选 payload/EXE 仍在 work/release-work12；提升到 repo（tools/payload、tools/stages.json、Release/GuildRepaint-Setup.exe）与 git commit 需 lead 决定并执行，本子代理未改 repo 发布对象、未 commit/push。
6. **B 上游元数据缺陷**（见 §7.3）与 B 交付页复用：c12 的 B 内容来自 B 交付 PNG（修正映射），若 lead 要求严格使用 B candidate 字节，则应改用 B 修正版 df7ab315… 重打包（两者 9/11 页段一致，2 个重叠页需重新合并 A+B）。
7. **并行负载**：验收期间其它子代理在跑 GPU/磁盘任务（ComfyUI、场景批次等），部分哈希/复制耗时偏长；所有断言均通过，未发现干扰导致的不一致。

## 10. 证据索引

| 内容 | 路径 |
|---|---|
| 验证工作区 | F:/dsh-tmp/verify-c12（scripts / logs / evidence / scratch） |
| payload 自洽 | evidence/payload_selfcheck.json；logs/payload-selfcheck.log |
| EXE 内嵌逐文件 | evidence/exe_payload_check.json；logs/exe-payload-check.log |
| 安装态 | evidence/installed_state.json；logs/installed-state-final.log（矩阵后复核 logs/final-game-state-postmatrix.log） |
| repo 未变 | evidence/repo_state.json；logs/repo-state.log |
| 输入快照 | evidence/inputs.json、evidence/bundles.json、evidence/final_game_state.json |
| 升级矩阵 | logs/test-distribution.log（GBK 原稿）、logs/test-distribution-utf8.log；证据 expected_c11/c12.json（见 §5） |
| QC 复核 | evidence/qc_review.json、evidence/battle_qc_independent.json；logs/battle-qc.log、logs/qc-paperdoll-rerun.log |
| B 缺陷复现 | evidence/b_defect_proof.json；logs/b-defect-proof.log |
| 包方证据 | F:/dsh-tmp/release-c12/{verify,qc,logs}、GuildRepaint/Handoff/characters-12-候选打包报告.md |

## 11. 检查清单

- [x] 503 行 XOR（正/反）、patch 缺余、引用一致、阶段链连续/与 repo 相同、legacy 语义、c11→c12 升级模拟、8 文件派生哈希；
- [x] EXE 内嵌 payload vs release-work12 构建输入（24,879/24,879）与 repo c11（24,834/24,850，16+29 预期差异）；
- [x] 安装态 3 resS / 5 未触碰 / 主/DLC bundle / 503 行 / 肖像 / journal；
- [x] c11 EXE 安装 → c12 EXE 升级、原版 → c12、还原、重复安装幂等（状态全文件哈希）；
- [x] 6 冒险者 + 6 战棋职业 QC：独立复算/重跑 0 unchanged / 0 blank；Release 图与证据一致；
- [x] B 11 页缺陷复现 + c12 使用修正映射而非 candidate 字节；
- [x] 矩阵后真实游戏 11 个文件再复核全部 MATCH、journal 缺失；
- [x] 真实游戏只读、repo 发布对象未变、未 commit。