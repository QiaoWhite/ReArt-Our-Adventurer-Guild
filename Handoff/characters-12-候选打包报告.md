# characters-12 候选打包 / 安装 / 验收报告（重跑）

- 执行时间：2026-12-09 20:42–21:50 (+08:00)
- 执行者：release-c12b 子代理（characters-12 打包/安装/验收重跑）
- 输入 A：冒险者纸娃娃 parts-04（`F:/dsh-tmp/paperdoll-img2img/out/**`，报告 `Handoff/纸娃娃回写-第三轮-身体与发型.md`）
- 输入 B：战棋职业重画第一轮（`F:/dsh-tmp/battle-redraw/delivery/**`，报告 `Handoff/战棋职业正式重画-第一轮.md`）
- 基线：真实游戏与 repo payload = characters-11（主链 18 段 `01c6b16c…`、DLC 链 3 段 `d475241f…`；repo manifest 488 行；`resources.assets.resS` `847786ae…`；EXE `6d948489…`）
- 硬约束遵守：未开可见窗口/浏览器/游戏；未用 GPU；未 `git commit/push`；先备份后操作；所有重 I/O 串行执行。

---

## 0. 结论速览

| 项目 | 结果 |
|---|---|
| 顶层 manifest | **488 → 503 行**（14 行原地更新 + 15 行新增；旧 474 行未动） |
| 合并后 resS | `resources.assets.resS` **`399f6c2ef9ab216a2204b00d80a2ef70ccc263b2e8f890d50a2274b7439b5bd7`**；`sharedassets1.assets.resS` **`2adbaac00fa13cf37b1067bb0a584759f3055e80420302ec72445044ebe7115e`**；`sharedassets2.assets.resS` **`513e3d7275fb54f79adcca244594f0e3dae7014976810ea2f5e66bc6992c8809`** |
| patch | 24,853 个（基线 24,824 + 15 新增 + 14 legacy）；**引用/文件严格一致，缺 0 / 余 0** |
| legacy | 新增 **14** 条（`legacy_versions.json` 10 → 24 个映射值；`legacy.json` 2 条原样保留） |
| payload（候选） | `F:/dsh-tmp/release-c12/work/tools/payload`，**24,878 文件 / 652,020,977 B**；manifest sha `0cf9a3d1…` |
| 安装器 EXE | `F:/dsh-tmp/release-c12/release-work12/release/GuildRepaint-Setup.exe`，**660,727,513 B**，sha256 **`b1d14b3e24f4c44fd79fab894e123933b2e695d48ae18a7657b0b3908bd52c9d`** |
| EXE 内嵌 payload | 与工作区逐文件比对 **PASS**（24,879/24,879；缺 0 / 多 0；manifest 503 行；stages 逐字节相同） |
| 真实游戏安装 | **SETUP_RC=0**；主包仍 `01c6b16c…`、DLC 包仍 `d475241f…`；3 个 resS 与期望哈希全部 MATCH；503/503 行新值；未触碰 5 个 manifest 目标文件；无残留 journal |
| QC 回读 | **6 张冒险者卡 + 6 个战棋职业页：0 unchanged / 0 blank**；回读图 12 张已入 `Release/` |
| 上游异常（如实报告） | **B 的 candidate `resources.assets.resS` 存在块行镜像缺陷**：按其字节安装后，11 页在目标区域解码≈零售（0–160 px 变化）。本包用 B 交付页 PNG 以修正后的块映射重新编码 B 部分（美术内容不变），见 §4 |
| 仓库状态 | repo payload / stages / Release EXE **未提升、未改动**（聚合哈希与备份一致）；未 commit/push。候选位于 work + release-work12 |
| 可发布判断 | 技术验收 PASS，可作为 characters-12 **候选**；B 上游编码缺陷需 lead 知悉并由 B 负责人修 finalize 脚本；不建议在未复核本报告前直接发行 |

---

## 1. 任务 1：备份（先备份后操作）

备份根：`F:/dsh-tmp/release-c12/backup/`，哈希清单 `backup/backup-manifest.json`。

| 备份项 | 路径 | 大小 | sha256 |
|---|---|---|---|
| repo payload（characters-11） | `backup/repo-payload/`（24,849 文件） | 649,571,332 B | 目录聚合 `7bf8763546341e66b1ac953b1fa3a0d56d773261fdcf1f69048ef655c153154e` |
| repo stages.json | `backup/repo-stages.json` | 1,184 B | `da037c1b3b1bc6866e6a2a1f26490089eb366432f4f5127aef878f025b0a8645` |
| Release EXE（characters-11） | `backup/GuildRepaint-Setup-characters11.exe` | 658,396,284 B | `6d948489f23888cb8463006f86daf02774d6314e81668f4fceab39bcf88a19c2` |
| 游戏主 bundle | `backup/game-bundles/defaultlocalgroup_assets_all_6f0febe18f12f003f31c475d8d33d372.bundle` | 735,629,416 B | `01c6b16c5ad01415f05b37d28d2334d8ac3cd10f9e81af8f3146dc82978a4550` |
| 游戏 DLC bundle | `backup/game-bundles/dlc_package_assets_all_33a5642fad1a8da55b8698073f33f0f9.bundle` | 281,460,698 B | `d475241f7f242daa30df0f6e02ea1ce13fd34a51081d82ba0ea62ffe9d254945` |
| 游戏 resources.assets.resS | `backup/game-data/resources.assets.resS` | 563,917,968 B | `847786ae41a96165f98e64f6a735c52049bffc693185f3d75f57e1663b0e15b8` |
| 游戏 sharedassets1.assets.resS | `backup/game-data/sharedassets1.assets.resS` | 955,271,904 B | `03bff7fac8845b2401a2c0ae86543a791cbd60f02ca2110973cb7a02bc1e67f7` |
| 游戏 sharedassets2.assets.resS | `backup/game-data/sharedassets2.assets.resS` | 451,186,736 B | `488553e4b14802233b99d950216893f2f1354d186d0e05b649e298c9092e74a4` |

- 另建 8 个 manifest 目标文件的硬链接快照 `backup/game-snapshot/`（零拷贝，保存 characters-11 inode）。
- 备份日志：`logs/01-backup.log`（547.6 s）。

## 2. 任务 2：A+B 统一顶层 manifest/patch（工作区）

工作区：`F:/dsh-tmp/release-c12/work/tools/`。payload 用 **硬链接克隆** repo payload（24,849 文件，10.8 s），所有被修改文件先 `unlink` 再写（不会透过硬链接改 repo）；合并后 repo payload 聚合哈希仍为 `7bf87635…`（**未动**）。

### 2.1 输入校验

| 项 | 结果 |
|---|---|
| A stage `paperdoll-parts-04` | 20 行：append 6（ClassesSpriteAtlas 页）+ update-with-legacy 14（face/hair 页）；20/20 clean old_sha、installed c11、stage stream new_sha、A patch 正向重放全部通过 |
| B candidate | `63d3459f693a637a18b2556a76d5adba7a8c0e48d5f4653cc7fe682dc74a02f0`，大小 563,917,968；与 installed c11 resS 全文件逐字节 diff = patch.json 的 **40,230 段 / 203,171 B，完全一致**，且全部落在 11 页内 |
| 区域重叠 | A/B 同 resS 重叠页 2 个：`sactx-2` @175,586,128、`sactx-7` @281,842,256（A_changed 479,733 / 737,931 B；B_changed 2,656 / 891 B；字节重叠 195 / 83 B）。按“先 A 后 B”，B 覆盖重叠字节 |

### 2.2 合并结果

- manifest：488 行基线 → **503 行**；14 个 A 更新行保留原 patch key 并写 legacy；15 个新行（A 6 + B 9 非重叠）使用 `characters-12-<file>-<offset>.z` 唯一 key。
- legacy：14 个 A 更新行各 `legacy-<c11sha16>-<key>.z`（内容 = 旧补丁的 clean→c11 差分），`legacy_versions.json` 对应键映射到 c11 安装态哈希；已有 10 个历史映射原样保留。
- 合并后 resS（expected installed，由 c11 + 29 个 overlay 计算，并与安装后实测一致）：
  - `resources.assets.resS` = `399f6c2ef9ab216a2204b00d80a2ef70ccc263b2e8f890d50a2274b7439b5bd7`（overlay 15）
  - `sharedassets1.assets.resS` = `2adbaac00fa13cf37b1067bb0a584759f3055e80420302ec72445044ebe7115e`（overlay 1）
  - `sharedassets2.assets.resS` = `513e3d7275fb54f79adcca244594f0e3dae7014976810ea2f5e66bc6992c8809`（overlay 13）
- 未触碰 5 个 manifest 目标文件哈希见 `verify/merge_c12.json`。

### 2.3 独立验证（`verify/verify_payload_c12.json`）

- **503/503 行**（含 488 基线行）patch zlib 解码、clean→new、new→clean 反向全部通过；合计校验 730,352,601 B。
- patch **无缺无余**：引用 24,853 = 文件 24,853，missing 0 / unused 0。
- 阶段链：18 主链 + 3 DLC 段，old/new 连续，链尾 `01c6b16c…` / `d475241f…`；21 个 stage JSON 与 repo 逐字节相同。
- c11→c12 升级路径逐行模拟：14 个更新行走 legacy→原版→新补丁，15 个新增行走 old→new，全部得到期望哈希。

## 3. 任务 3：安装器 EXE

- PyInstaller **6.22.3**，同参数（`--onefile` + `--add-data payload` + `--add-data stages.json;.`），构建目录 `F:/dsh-tmp/release-c12/release-work12/`。
- 输出：**660,727,513 B**，sha256 **`b1d14b3e24f4c44fd79fab894e123933b2e695d48ae18a7657b0b3908bd52c9d`**（构建日志 `logs/04b-pyinstaller-corrected.log`，211.9 s，RC=0）。
- 静态核对（PyInstaller CArchiveReader，未执行 EXE）：期望 24,879 成员（24,878 payload + 根 stages.json），实际 24,879；**checked_ok 24,879 / missing 0 / mismatch 0 / extras 0**；内嵌 manifest **503 行**；内嵌 stages.json 与源逐字节一致（`verify/exe_payload_compare_corrected.json`）。
- **仓库/工作区比对说明**：EXE 与工作区逐文件一致；repo payload 按任务保持 characters-11 未提升，故内嵌 payload 与 repo 的差异恰为本次合并的 45 个文件（29 新增：15 新补丁 + 14 legacy；16 内容变更：manifest、legacy_versions、14 个更新补丁），无其它差异。

## 4. 上游 B 交付缺陷与处理（重要）

**现象**：按 B 的 candidate `resources.assets.resS` 原样合并/安装后，11 个职业装甲页在游戏内解码的结果与零售几乎相同：逐页用 B 的 sampled-texel map 统计，changed px 分别为 0 / 160 / 1,574 / 16,981 / 4,965 / 1,955 / 18,240 / 30,454 / 32 / 0 / 0；`sactx-13` 目标区域与零售 **100% 相同**。

**根因**（已用合成 DXT5 图元复现）：`UnityPy.image_to_texture2d` 把最上一行图像写入**最后一个 raw block row**（bottom-up），而 `finalize_redraw.splice_changed_blocks` 直接把“图像行号”当“raw 行号”使用，差一个 `bh-1-by` 镜像；结果被改写的块落在垂直镜像位置，目标区域仍是零售。B 自检的 `roundtrip_mean_abs_diff` 是**全页均值**（13,657/4.19M 像素），仅 0.116，未拦住该缺陷；其 board 的 after 图来自内存 page_state，不是从 candidate 回读。

**处理**：不改变 B 的美术内容（B 的 11 页 PNG 是交付美术本体），用修正后的块映射（`raw_row = bh-1-by`）从 `delivery/pages/*.png` 重新编码这 11 页：
- 单页：镜像 splice 到按页干净 retail 字节；目标 texel 上 average |diff| = **3.54–8.55**（BC3 量化级），changed unique texel 与 B 声明值相差 1–5%（阈值/量化）。
- 2 个 A/B 重叠页：以 A 页为底、B 的目标像素覆盖（“先 A 后 B”），再镜像 splice 进 A 页。
- 证据：`verify/merge_c12.json` 的 `B_corrected` 数组、`logs/02-merge.log`；缺陷版合并物保留在 `F:/dsh-tmp/release-c12/work-defective-c12/` 供比对。
- 因此本 characters-12 的 B 部分 = **B 交付页面的修正编码**，不是 B 的 candidate 字节。若 lead 要求严格使用 B candidate 字节，则 B 部分在游戏内不可见，应退回 B 负责人修复 `finalize_redraw.py` 后重发。

## 5. 任务 4：安装到真实游戏

- 安装前先恢复到 characters-11（因为缺陷版曾安装一次；`scripts/restore_c11.py`，3 个 resS 从备份恢复，耗时 159.9 s，哈希核对通过），再用与 EXE 同源码、同 payload 的 `work/tools/setup.py` 安装：
  `python -u F:/dsh-tmp/release-c12/work/tools/setup.py --game "F:/Program Files/Steam/steamapps/common/Our Adventurer Guild"` → **SETUP_RC=0**，输出“安装完成，已核对 503 项顶层资源、21 段 UnityFS 增量。”
- 安装后（`verify/installed_c12.json`，RESULT PASS）：

| 校验项 | 结果 |
|---|---|
| 主 bundle | `01c6b16c5ad01415f05b37d28d2334d8ac3cd10f9e81af8f3146dc82978a4550`（未变，MATCH） |
| DLC bundle | `d475241f7f242daa30df0f6e02ea1ce13fd34a51081d82ba0ea62ffe9d254945`（未变，MATCH） |
| resources.assets.resS | `399f6c2e…`（= 合并结果，MATCH） |
| sharedassets1.assets.resS | `2adbaac0…`（MATCH） |
| sharedassets2.assets.resS | `513e3d72…`（MATCH） |
| 未触碰 5 文件 | resources.assets / sharedassets0.resS / sharedassets1.assets / sharedassets2.assets / sharedassets3.resS 全部 MATCH |
| portrait | `a4565754…` = payload portrait（MATCH） |
| manifest 行 | **503/503** 安装态哈希 = new（0 bad） |
| journal | 无残留 `.guild-repaint/transaction.json` |

## 6. 任务 4：QC 回读

口径：安装态 vs 干净原版（`F:/dsh-tmp/guild-clean`），用与 `tools/qc_sheet.py` 相同的 UnityPy/atlas 页解码路径；冒险者卡用纸娃娃合成器（body+face+hair 多层）渲染六人，战棋用 B 的 sampled-texel map 逐页回读。原始 JSON：`F:/dsh-tmp/release-c12/qc/qc_c12.json`。

### 6.1 6 张冒险者卡（body/face/hair 合成）

| 人物 | 卡 | body sprite | changed@1300 | changed@64 | unchanged | blank |
|---|---|---|---|---|---|---|
| Saende | P0-01 | Armor_05_Portrait_Male | 0.0597 | 0.0542 | 0 | 0 |
| Kaldor | P0-02 | Armor_03_Portrait_Male | 0.0648 | 0.0559 | 0 | 0 |
| Danika | P0-03 | Armor_04_Portrait_Female | 0.0521 | 0.0393 | 0 | 0 |
| Yovan | P0-04 | Armor_02_Portrait_Male | 0.0632 | 0.0781 | 0 | 0 |
| Talia | P0-05 | PriestFemalePortrait | 0.0595 | 0.0540 | 0 | 0 |
| Yivan | P0-06 | Armor_01_Portrait_Male | 0.0799 | 0.0710 | 0 | 0 |

**6/6 0 unchanged / 0 blank**；回读图 `Release/NPC-{Saende,Kaldor,Danika,Yovan,Talia,Yivan}-Readback-characters12.jpg`，另 `qc/paperdoll-six-panel-characters12.jpg`。

### 6.2 6 个战棋职业页

| unit | pages | unique changed / B 声明 | samples | blank |
|---|---|---|---|---|
| Knight-M | 6 | 40,208 / 40,939 | 293,760 | 0 |
| Knight-F | 5 | 39,238 / 40,464 | 288,291 | 0 |
| Archer-F | 5 | 17,955 / 18,191 | 174,404 | 0 |
| Mage-F | 3 | 27,662 / 28,244 | 355,633 | 0 |
| Priest-M | 3 | 26,465 / 27,120 | 341,476 | 0 |
| Priest-F | 4 | 26,644 / 27,817 | 342,951 | 0 |

**6/6 0 unchanged / 0 blank**（unique 为去重 texel；samples 含超采样重复；unique 与声明差 1–5% 来自 BC3 量化阈值与 2 个 A/B 重叠页）。回读图 `Release/BattleClass-{Knight-M,Knight-F,Archer-F,Mage-F,Priest-M,Priest-F}-characters12.jpg`。

### 6.3 人工目视（抽样）

抽查 `NPC-Saende-Readback-characters12.jpg`：retail/c12 双栏 + 64px 双栏，人物完整、无空白/错位，差异集中在材质明暗（符合 A 的 mask-lock 预期）。抽查 `BattleClass-Knight-M-characters12.jpg`：6 页 retail/c12 裁切对比，腰带、护肩、护腕、武器/旗帜等区域有可见重画，无空页。

## 7. 任务 5：回滚说明（本次未触发）

若需回到 characters-11：

1. `python F:/dsh-tmp/release-c12/scripts/restore_c11.py`（从 `backup/game-data/` 恢复 3 个 resS，复制→临时名→replace，逐文件校验）；
2. 校验：`resources.assets.resS` = `847786ae…`、`sharedassets1.assets.resS` = `03bff7fa…`、`sharedassets2.assets.resS` = `488553e4…`；bundle 未变（`01c6b16c…` / `d475241f…`）；
3. repo 无需回滚：payload 聚合哈希 `7bf87635…`、stages `da037c1b…`、Release EXE `6d948489…` 均与备份一致；
4. 安装器自带 journal/recover，异常中断再次运行会先恢复，不留半安装态。

## 8. 限制与未覆盖（如实记录）

1. **repo 未提升**：按任务只写入 work 与 release-work12；`GuildRepaint/tools/payload`、`tools/stages.json`、`Release/GuildRepaint-Setup.exe` 均保持 characters-11。若 lead 决定发行，需要把这些候选提升到 repo（备份已就绪）。
2. **EXE 未启动**（硬约束不开可见窗口）：用 CArchiveReader 静态逐文件核对；真正安装用同源码、同 payload 的 `setup.py`，EXE 运行态未实测。
3. **未启动游戏**：QC 为资产层像素回读，不等于实机对话/战斗画面；未生成实机截图。
4. **B 部分为修正编码**（见 §4）：美术内容来自 B 交付页 PNG；若严格采用 B candidate 字节，B 在游戏内不可见。建议 B 负责人修 `finalize_redraw.py` 的块行映射并重发 candidate。
5. 战棋 QC 为**页面裁切回读**，不是重新渲染 6 个 unit 的 after 合成图；unique changed 与 B 声明值有 1–5% 差异。
6. A 的改动为 mask-lock 下的色调/材质级变化，64px 双栏与 retail 差异较小（与 A 报告一致），非造型重画。
7. 未跑 `test_distribution.py` / 整链 `verify_bundle.py`（两条 bundle 链本次完全未变，已逐哈希确认；只做了 stage 链连续性与 payload 自检）。
8. 未 git commit/push；repo 工作树新增 12 张 Release 回读图与本报告（未跟踪/未提交）。

## 9. 交付物与证据路径

| 内容 | 路径 |
|---|---|
| 统一 payload（候选） | `F:/dsh-tmp/release-c12/work/tools/payload`（24,878 文件 / 652,020,977 B；manifest 503 行 sha `0cf9a3d1…`；legacy_versions sha `e8f3709f…`） |
| 安装器 EXE（候选） | `F:/dsh-tmp/release-c12/release-work12/release/GuildRepaint-Setup.exe`（660,727,513 B / `b1d14b3e…`） |
| 备份 | `F:/dsh-tmp/release-c12/backup/` |
| 合并证据 | `verify/merge_c12.json`、`verify/verify_payload_c12.json` |
| EXE 证据 | `verify/exe_payload_compare_corrected.json` |
| 安装证据 | `verify/installed_c12.json` |
| QC 证据 | `qc/qc_c12.json`、`qc/*.jpg`；Release 12 张回读图 |
| 日志 | `logs/01-backup.log`、`02-merge.log`、`03-verify-payload.log`、`04b-pyinstaller-corrected.log`、`05c-install-corrected.log`、`06-installed-verify.log`、`07c-qc-final.log` |
| 脚本 | `scripts/merge_c12b.py`、`verify_c12.py`、`postinstall_c12.py`、`qc_c12.py`、`check_exe_payload_c12.py`、`restore_c11.py` 等 |
| 缺陷版对照 | `F:/dsh-tmp/release-c12/work-defective-c12/` |
