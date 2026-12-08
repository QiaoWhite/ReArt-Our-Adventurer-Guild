# characters-11 候选打包 / 安装 / 验收报告（GuildRepaint）

- 执行时间：2026-12-09 01:41–02:35 (+08:00)
- 执行者：release-c11 子代理（characters-11 候选打包/安装/验收）
- 输入 1：NPC 遮罩修复阶段 `characters-10-fix`（`F:/dsh-tmp/npc-rebuild/**`，报告 `Handoff/NPC遮罩修复-落地-第一轮.md`，stage `characters-10-fix`：old `4113a61f…` → new `01c6b16c…`，11 张纹理页 / 1,675 regions / 26 MB patch，另带 1 条顶层 manifest 行更新）
- 输入 2：DLC-03 阶段（`F:/dsh-tmp/char-work-dlcfix/**`，报告 `F:/dsh-tmp/dlc03-report.md`，old `db533fef…` → new `d475241f…`，1,313 regions / 64 assets，patch `49,908,330 B`）
- 硬约束遵守：GPU 暂停中，全部为 CPU/磁盘操作；未开可见窗口/浏览器/游戏；未抢焦点；未 `git push`；未删除现有发行物（旧 EXE 与旧 payload 均已备份，见 §1）；先备份再操作。

---

## 0. 结论速览

| 项目 | 结果 |
|---|---|
| 主链 | **18 段连续**；末段 `bundle-characters-10-fix.json` new = `01c6b16c5ad01415f05b37d28d2334d8ac3cd10f9e81af8f3146dc82978a4550` |
| DLC 链（additional_chains[0]） | **3 段连续**；末段 `bundle-dlc-characters-dlc-03.json` new = `d475241f7f242daa30df0f6e02ea1ce13fd34a51081d82ba0ea62ffe9d254945` |
| payload（候选） | **24,849 文件 / 649,571,332 B**（基线 21,858 / 571,855,259 B；+2,991 文件 / +77,716,073 B） |
| payload_selfcheck | **PASS** — 18+3 段、22,042+2,282 regions、488/488 manifest 行、24,824 patches 缺 0 / 余 0 |
| verify_bundle 双链正反向 | **PASS** — 主链 18 段 735 objects、DLC 链 3 段 107 objects 回读通过，均反向还原到原版整包哈希 |
| 安装器 EXE | `GuildRepaint-Setup.exe`，**658,396,284 B**，sha256 **`6d948489f23888cb8463006f86daf02774d6314e81668f4fceab39bcf88a19c2`** |
| EXE 内嵌 payload | 与工作区/仓库 payload **逐文件比对 PASS**（24,849 + stages.json；缺 0 / 多余 0 / 内容不符 0；manifest 488/488） |
| 真实游戏安装 | **SETUP_RC=0**（64 s）；主包 `01c6b16c…`、DLC 包 `d475241f…`（= 新链末段）；manifest 488/488 行为新值 |
| QC 回读 | Eden / Luana / Saintess / Alissa 共 **8 个容器全部 0 unchanged / 0 blank**（RC=0）；回读图 15 张已入库 |
| 仓库提升 | payload + stages.json 已提升（与工作区 payload 逐文件哈希一致）；Release EXE 已替换（旧 EXE 已备份）；**未 commit / 未 push** |
| 可发布判断 | **技术验收 PASS，可作为 characters-11 候选发行**；上游美术未决项与实机抽检建议见 §9 |

---

## 1. 任务 A：备份（先备份后操作）

备份根：`F:/dsh-tmp/release-c11/backup/`

| 备份项 | 路径 | 大小 | sha256 |
|---|---|---|---|
| 当前 repo payload（characters-10 发行态） | `backup/repo-payload/`（21,858 文件） | 571,855,259 B | 目录聚合 `c4ab9b94f3e1f9f1646db7e3fbb717e191ab404214a97755add4a0ef2dd3d5a2` |
| 当前 repo stages.json | `backup/repo-stages.json` | 1,107 B | `923952845c9c80414f2e140f1233cd927fc0573bcc25123464f0ffeb525c3eeb` |
| 当前 Release EXE（characters-10） | `backup/GuildRepaint-Setup-characters10.exe` | 580,805,043 B | `b7769e47d9948fd43e47a4624005db1eac15c8df38f4385f25eeb7508a507c51` |
| 真实游戏主 bundle（characters-10 安装态） | `backup/game-bundles/defaultlocalgroup_assets_all_6f0febe18f12f003f31c475d8d33d372.bundle` | 735,794,407 B | `4113a61f4b98c953d1d4a602f5af875aa3a0acc2f81d41bf7e5cd82ab1c5ca90` |
| 真实游戏 DLC bundle | `backup/game-bundles/dlc_package_assets_all_33a5642fad1a8da55b8698073f33f0f9.bundle` | 255,674,119 B | `db533fef0298ffe6db3dc68fb1e9c51eefaf2d8d88f574d6f0ab7f491756a5e9` |

- repo payload 备份与源逐文件比对：21,858 / 21,858，缺失 0 / 多余 0 / 内容或大小不符 0，聚合哈希一致（`c4ab9b94…`）。
- 另建**安装前硬链接快照** `F:/dsh-tmp/release-c11/game10/Our Adventuring Guild_Data/`（10 个文件：2 个 bundle + 8 个 manifest 目标文件，字符数级零拷贝，保存的是 characters-10 的 inode/内容），用于安装后差异取证与回滚。

---

## 2. 任务 B：候选合入（工作区 `F:/dsh-tmp/release-c11/work/tools/`）

基线：repo `GuildRepaint/tools/payload` + `stages.json` 复制到 `work/tools/`（21,858 文件 / 571,855,259 B，与 repo 一致）。

### 2.1 characters-10-fix 合入（主链第 18 段）

| 项 | 值 |
|---|---|
| 阶段文件 | `bundle-characters-10-fix.json`（sha256 `e9ea5fb74751b6a2c4ef149a88f3864df2c43bfa788898ad8ac5fc6702e459f4`） |
| old | `4113a61f4b98c953d1d4a602f5af875aa3a0acc2f81d41bf7e5cd82ab1c5ca90`（= characters-10 链尾，实测一致） |
| new | `01c6b16c5ad01415f05b37d28d2334d8ac3cd10f9e81af8f3146dc82978a4550` |
| regions / assets | 1,675 / 11（全部为纹理页：Eden 3、Luana 4、Barret 3、Yu 1） |
| patch | 1,675 个 `characters-10-fix-block-*.z`，合计 23,135,452 B（与文件名无冲突） |
| 顶层回写行 | manifest 条目索引 **377**（0 起，即第 378 项；npc-rebuild 报告记为「第 377 行」）：`sactx-0-4096x4096-DXT5\|BC3-Yu_SpriteAtlas-b8c0b3d6` @ `sharedassets1.assets.resS:147,282,080`（22,369,648 B），`sha_new` `c7ae08fa…` → `cebae65a…`；**行数保持 488**（manifest sha256 `ddca8fdbb00a04c9163a40587b1244d5a8fe4de0b6aaea17d38324c16d28950b`） |
| Yu 顶层 patch | `patches/sharedassets1.assets-147282080.z` 由 3,656,742 B 更新为 4,056,515 B（sha256 `1d555e896e4d9171decd4ceaac7e9b975f160b6dcb192142fe589c39706530a8`） |

**额外必要项（升级路径）**：`legacy_versions.json` 增加 1 条 Yu 顶层行的历史版本映射——

```json
"sharedassets1.assets-147282080.z": {
  "c7ae08fa6894e30e23b5692770a9d3634d29e60fd31a50f53bdf2d73529cb153": "legacy-c7ae08fa6894e30e-sharedassets1.assets-147282080.z"
}
```

并新增 `patches/legacy-c7ae08fa6894e30e-sharedassets1.assets-147282080.z`（3,656,742 B；与本候选之前的旧 Yu 前向补丁逐字节相同——XOR 差分对称，属预期）。

原因（有实测依据，见 §5.3）：真实游戏当前 Yu 顶层页处于 characters-10 的 `c7ae08fa…`，而新 manifest 行的 `new` 是 `cebae65a…`、`old` 仍是干净原版 `eaaa7b04…`。安装器只认「当前值 == new 跳过 / 当前值 == old 直接打 patch / 当前值命中 legacy_versions 先回到 old」三条路径；若不补这条 legacy 映射，**在 characters-10 安装态上安装 characters-11 会直接报「游戏版本或其他模组发生冲突」而中止**。`legacy_versions.json` 最终 10 个键（sha256 `ae069c98a26946e6660f143c3d38a75fd58faee6619d6ea695c2f4aea7bda00b`），只补了升级真正需要的这一个历史态，未把上游工作区里被 slim 裁掉的 50 个历史 legacy 补丁重新引入（避免 +~80 MB 无谓体积）。

### 2.2 dlc-03 合入（DLC 链第 3 段）

| 项 | 值 |
|---|---|
| 阶段文件 | `bundle-dlc-characters-dlc-03.json`（sha256 `8cf552b424e102a1d8a535ce5c2d01fe81cd0df0d2c4e46aedb3db0bbd5166b4`） |
| old | `db533fef0298ffe6db3dc68fb1e9c51eefaf2d8d88f574d6f0ab7f491756a5e9`（= dlc-02.new，实测一致） |
| new | `d475241f7f242daa30df0f6e02ea1ce13fd34a51081d82ba0ea62ffe9d254945` |
| regions / assets | 1,313 / 64（46 Sprite + 18 Texture2D page） |
| patch | 1,313 个 `dlc-characters-dlc-03-block-*.z`，合计 49,908,330 B（与现有文件名无冲突） |

### 2.3 stages.json

- 主链 `stages`：17 → **18**（追加 `bundle-characters-10-fix.json`）
- `additional_chains[0]`：2 → **3**（追加 `bundle-dlc-characters-dlc-03.json`）
- 其余条目未动；CRLF/缩进风格保持；sha256 `da037c1b3b1bc6866e6a2a1f26490089eb366432f4f5127aef878f025b0a8645`

### 2.4 合并后 payload

| 指标 | 基线 | 候选 | 变化 |
|---|---|---|---|
| 文件数 | 21,858 | **24,849** | +2,991（stage JSON 2 + patch 2,989） |
| 字节 | 571,855,259 | **649,571,332** | +77,716,073（+74.1 MiB） |
| patch 文件 | 21,835 | 24,824 | +2,989（1,675+1,313+1 legacy；另 Yu patch 原地更新 1 个） |

原地更新仅 3 个文件：`manifest.json`、`legacy_versions.json`、`patches/sharedassets1.assets-147282080.z`（均为候选设计内变更）；其余原有文件逐字节不变。

---

## 3. 任务 C：链校验

### 3.1 主链（18 段，全部 old == 上一段 new）

| # | stage | old (head) | new (head) | 回读对象 |
|---|---|---|---|---|
| 1 | bundle.json | d0c08dd80855 | af628227158b | 89 |
| 2 | bundle-combat.json | af628227158b | f9aa2cf72f06 | 12 |
| 3 | bundle-wolf.json | f9aa2cf72f06 | 7bd7a7fc927b | 5 |
| 4 | bundle-wolf-rig.json | 7bd7a7fc927b | 34648ccb41f3 | 1 |
| 5 | bundle-characters-01.json | 34648ccb41f3 | e785df33db5a | 40 |
| 6 | bundle-characters-02.json | e785df33db5a | 7e709c0d3097 | 3 |
| 7 | bundle-characters-03.json | 7e709c0d3097 | ac303f08c5af | 3 |
| 8 | bundle-characters-04.json | ac303f08c5af | d1a6b251256a | 34 |
| 9 | bundle-characters-05.json | d1a6b251256a | 2b67bd516827 | 9 |
| 10 | bundle-characters-06.json | 2b67bd516827 | 7b27ba9d4912 | 9 |
| 11 | bundle-characters-07.json | 7b27ba9d4912 | 97235debad7d | 9 |
| 12 | bundle-characters-08.json | 97235debad7d | 204c44a0856a | 9 |
| 13 | bundle-characters-09.json | 204c44a0856a | 023b8fc25d6b | 9 |
| 14 | bundle-characters-10a.json | 023b8fc25d6b | 94bb9861123b | 117 |
| 15 | bundle-characters-10b.json | 94bb9861123b | 3072d771a58a | 152 |
| 16 | bundle-characters-10c.json | 3072d771a58a | 79b73e22d763 | 156 |
| 17 | bundle-characters-10d.json | 79b73e22d763 | 4113a61f4b98 | 67 |
| 18 | **bundle-characters-10-fix.json** | 4113a61f4b98 | **01c6b16c5ad0** | 11 |

### 3.2 DLC 链（3 段，全部 old == 上一段 new）

| # | stage | old (head) | new (head) | 回读对象 |
|---|---|---|---|---|
| 1 | bundle-dlc-characters-dlc-01.json | 5e2aa62cfae9 | 017f5a081e17 | 5 |
| 2 | bundle-dlc-characters-dlc-02.json | 017f5a081e17 | db533fef0298 | 38 |
| 3 | **bundle-dlc-characters-dlc-03.json** | db533fef0298 | **d475241f7f24** | 64 |

- 两条链目标文件不同（主 = defaultlocalgroup…d372，DLC = dlc_package…f0f9）；`bundle_install.load_chains()` 通过。

### 3.3 payload_selfcheck（`F:/dsh-tmp/release-c11/scripts/selfcheck_c11.py`，多链版）

```
payload selfcheck: PASS
  chain0: stages 18 regions 22042 assets 735 old d0c08dd80855 -> new 01c6b16c5ad0
  chain1: stages 3 regions 2282 assets 107 old 5e2aa62cfae9 -> new d475241f7f24
  manifest rows verified 488 / 488
  patches 24824 needed 24824 missing 0 unused 0
```

（JSON：`F:/dsh-tmp/release-c11/verify/payload_selfcheck.json` —— patch「无缺无余」严格成立。）

### 3.4 verify_bundle --chain（真实工具 CLI，干净基线 `F:/dsh-tmp/guild-clean`，scratch 用 C: NVMe）

```
forward bundle-characters-10-fix.json 4113a61f4b98 -> 01c6b16c5ad0  (11 个对象回读通过)
reverse bundle-characters-10-fix.json -> 4113a61f4b98
...
forward bundle-dlc-characters-dlc-03.json db533fef0298 -> d475241f7f24  (64 个对象回读通过)
reverse bundle-dlc-characters-dlc-03.json -> db533fef0298
PASS: 18 stages, 735 objects read back, original whole-file hash restored
PASS: 3 stages, 107 objects read back, original whole-file hash restored
```

- 完整日志：`F:/dsh-tmp/release-c11/logs/verify_chain.log`（02:00:47–02:06:28）
- **最终末段哈希：主链 `01c6b16c5ad01415f05b37d28d2334d8ac3cd10f9e81af8f3146dc82978a4550`；DLC 链 `d475241f7f242daa30df0f6e02ea1ce13fd34a51081d82ba0ea62ffe9d254945`。**

---

## 4. 任务 D：安装器 EXE

构建目录：`F:/dsh-tmp/release-c11/release-work11/`（payload 复制自 work，stages.json 与 work 逐字节相同）

```powershell
python -m PyInstaller --noconfirm --onefile --name GuildRepaint-Setup ^
  --distpath F:/dsh-tmp/release-c11/release-work11/release ^
  --workpath F:/dsh-tmp/release-c11/release-work11/build ^
  --specpath F:/dsh-tmp/release-c11/release-work11/spec ^
  --add-data "F:/dsh-tmp/release-c11/release-work11/payload;payload" ^
  --add-data "F:/dsh-tmp/release-c11/release-work11/stages.json;." ^
  "…/GuildRepaint/tools/setup.py"
```

| 项目 | 值 |
|---|---|
| PyInstaller | 6.22.3（与既有发行同版本/同参数） |
| 输出 | `release-work11/release/GuildRepaint-Setup.exe` |
| size | **658,396,284 B**（627.9 MiB） |
| sha256 | **`6d948489f23888cb8463006f86daf02774d6314e81668f4fceab39bcf88a19c2`** |
| 构建耗时 / RC | 约 351 s / 0 |
| 归档成员 | 25,844 |

**内嵌 payload 核对**（PyInstaller CArchiveReader 静态核对，未启动 EXE）：

- 与 `release-work11`：期望 24,850 条（24,849 payload + 根 `stages.json`），实际 24,850；**缺 0 / 多余 0 / size 或 sha256 不符 0**；内嵌 manifest 488 行 = 工作区 488 行。
- 与**提升后仓库 payload**（junction 直读 `GuildRepaint/tools/payload`）再核一次：同样 **缺 0 / 多余 0 / 不符 0**，manifest [488, 488]。
- 结果 JSON：`verify/exe_payload_compare.json`、`verify/exe_vs_repo_payload.json`。
- 新 EXE 已复制为 `GuildRepaint/Release/GuildRepaint-Setup.exe`（sha256 与构建产物一致；旧 EXE 在 `backup/GuildRepaint-Setup-characters10.exe`）。

---

## 5. 任务 E：安装到真实游戏

### 5.1 安装

命令（与 EXE 同源码、同 payload 的源码安装器；EXE 本体未启动，见 §9）：

```bash
python -u F:/dsh-tmp/release-c11/work/tools/setup.py --game "F:/Program Files/Steam/steamapps/common/Our Adventurer Guild"
```

输出：`安装完成，已核对 488 项顶层资源、21 段 UnityFS 增量。` → **SETUP_RC=0**，耗时 **64 s**（18 主链 + 3 DLC = 21 段）。

### 5.2 安装结果

| bundle | 安装前 | 安装后 | 期望（新链末段） | 结果 |
|---|---|---|---|---|
| defaultlocalgroup…d372 | 735,794,407 B / `4113a61f…` | **735,629,416 B / `01c6b16c5ad01415f05b37d28d2334d8ac3cd10f9e81af8f3146dc82978a4550`** | `01c6b16c…` | **MATCH** |
| dlc_package…f0f9 | 255,674,119 B / `db533fef…` | **281,460,698 B / `d475241f7f242daa30df0f6e02ea1ce13fd34a51081d82ba0ea62ffe9d254945`** | `d475241f…` | **MATCH** |

- `verify_installed_c11.py`：**RESULT: PASS** —— 两条链 installed sha == 末段 new；**manifest 488/488 行为 new 值**（JSON：`verify/installed_c11.json`）。
- 顶层文件差异：**只有 `sharedassets1.assets.resS` 变化**（`67fee8df…` → `03bff7fa…`，即 Yu 第 377 行原地回写）；其余 7 个 manifest 目标文件（resources.assets / resources.assets.resS / sharedassets0.assets.resS / sharedassets1.assets / sharedassets2.assets / sharedassets2.assets.resS / sharedassets3.assets.resS）哈希与安装前完全一致。主包体积略减 164,991 B（阶段 22,482,415 → 22,317,424 B 的直接结果），DLC 包 +25,786,579 B。

### 5.3 升级路径 preflight（安装前，只读）

对真实游戏数据做 Yu 顶层行三段验证（`scripts/preflight_yu.py`，`logs/preflight_yu.log`）：

```
row 377: ... sharedassets1.assets.resS 147282080 22369648
  real game sha c7ae08fa6894e30e...   (characters-10 安装态)
  legacy mapping: legacy-c7ae08fa6894e30e-sharedassets1.assets-147282080.z
  legacy delta -> clean sha OK
  manifest delta -> new sha OK
PREFLIGHT PASS ['legacy']
```

即升级路径（characters-10 → characters-11）在安装前已被证实可走通，避免"装到一半冲突中止"。

---

## 6. 任务 E：QC 回读

口径：`python GuildRepaint/tools/qc_sheet.py --after <角色> --before-game <基线> --after-game <真实游戏> --meta-root GuildRepaint/ArtSources/NPC-Groups --output …`

### 6.1 发行要求口径（before = 干净原版 `F:/dsh-tmp/guild-clean`，`--require-changed`）

| 角色 | 容器 | 帧数 | unchanged | blank | 动画复核标记 | RC |
|---|---|---|---|---|---|---|
| Eden | main-bundle | 24 | **0** | **0** | 3 | 0 |
| Luana | main-bundle | 19 | **0** | **0** | 1 | 0 |
| Saintess | main-bundle | 34 | **0** | **0** | 4 | 0 |
| Saintess | top:resources.assets | 34 | **0** | **0** | 4 | 0 |
| Saintess | dlc-bundle | 34 | **0** | **0** | 4 | 0 |
| Alissa | main-bundle | 12 | **0** | **0** | 2 | 0 |
| Alissa | top:resources.assets | 12 | **0** | **0** | 2 | 0 |
| Alissa | dlc-bundle | 12 | **0** | **0** | 2 | 0 |

**8/8 容器 0 unchanged / 0 blank，全部 RC=0。**（"动画复核标记"是 qc_sheet 的启发式冻结帧提示，不是失败项；unchanged/blank 才是验收判据。）

### 6.2 追加证据：对 characters-10 → characters-11 的逐帧像素差异（before = 安装前硬链接快照 `F:/dsh-tmp/release-c11/game10`）

这是上游报告 §6.3 缺失的"像素级证据"的补充（口径不同：qc_sheet 渲染回读，非原 readback_compare.py）：

| 角色 | 容器 | 帧数 | unchanged | 说明 |
|---|---|---|---|---|
| Eden | main-bundle | 24 | **0** | 10-fix 后全部更新 |
| Luana | main-bundle | 19 | **0** | 全部更新 |
| Barret | main-bundle | 14 | **0** | 全部更新 |
| Yu | main-bundle | 6 | **0** | 全部更新 |
| Yu | top:sharedassets1.assets | 6 | **0** | **顶层 manifest 回写行的像素级证据** |
| Saintess | main-bundle | 34 | 34 | 本候选**未改**主包 Saintess（符合预期） |
| Saintess | top:resources.assets | 34 | 34 | 未改（符合预期） |
| Saintess | dlc-bundle | 34 | **0** | dlc-03 全部更新 |
| Alissa | main-bundle | 12 | 12 | 未改（符合预期） |
| Alissa | top:resources.assets | 12 | 12 | 未改（符合预期） |
| Alissa | dlc-bundle | 12 | **0** | dlc-03 全部更新 |

**合计：主包 63 帧（Eden 24 + Luana 19 + Barret 14 + Yu 6）、DLC 包 46 帧（Saintess 34 + Alissa 12）全部改变；Saintess/Alissa 的主包与顶层副本保持逐字节未变。** 与本候选设计的变更范围完全吻合。

### 6.3 回读图入库

复制到 `GuildRepaint/Release/`（15 张，`--characters11` 后缀）：

- 要求口径 8 张：`NPC-{Eden,Luana,Saintess,Alissa}-Readback[-resources|-dlc-bundle]-characters11.jpg`
- 追加差异证据 7 张：`NPC-{Eden,Luana,Barret,Yu(×2),Saintess(dlc),Alissa(dlc)}-Readback…-DeltaFrom10-characters11.jpg`
- 原始 jpg + 逐帧 JSON：`F:/dsh-tmp/release-c11/qc/clean/`、`F:/dsh-tmp/release-c11/qc/delta10/`；日志 `logs/qc-clean.log`、`logs/qc-delta10.log`

### 6.4 人工目视（抽样，非全量美术验收）

已目视 2 张：Eden 24 帧对照（Retail 像素风 vs Readback 新二次元立绘，无空白、无错位、表情分组正确）；Saintess DLC 34 帧差异表（旧/新逐帧替换成功、无空白）。其余角色以机器判据为准。

---

## 7. 仓库提升与发行物

| 项 | 结果 |
|---|---|
| `GuildRepaint/tools/payload` | 21,858 → **24,849 文件 / 649,571,332 B**；聚合 sha256 **`dac9cc94c72597b09b1ba326a2b6bc1ad030fa0e35eabd4bd99cb0166b4946ee`**，与 work 工作区**逐文件哈希一致**（缺失/差异 0） |
| `GuildRepaint/tools/stages.json` | 已提升；sha256 `da037c1b3b1bc6866e6a2a1f26490089eb366432f4f5127aef878f025b0a8645`，与 work 逐字节相同 |
| `GuildRepaint/Release/GuildRepaint-Setup.exe` | 已替换为新 EXE（658,396,284 B / `6d948489…`）；旧 EXE 在 `backup/` |
| 提升后复核 | 对提升后的 repo payload 再跑一次 selfcheck：**PASS**（18+3 段、488/488、patch 24,824 缺 0 余 0；JSON `verify/repo_payload_selfcheck.json`） |
| git | 4 个修改（manifest.json、legacy_versions.json、Yu patch、stages.json）+ 3,006 个未跟踪（2,991 payload 新文件 + 15 回读图）；**未 commit、未 push**（按任务只约束不 push；提交方式由 lead 决定） |

---

## 8. 任务 F：回滚说明（本次未触发）

全部验收 PASS，**真实游戏保持 characters-11 安装态，未回滚**。若后续需要回滚到 characters-10：

1. `python F:/dsh-tmp/release-c11/scripts/rollback_c11.py --dry-run` 先看差异（10 个文件：2 bundle + 8 顶层）；
2. `python F:/dsh-tmp/release-c11/scripts/rollback_c11.py` 执行：主/DLC bundle 从 `backup/game-bundles/` 恢复，8 个顶层文件从 `game10/` 硬链接快照恢复（复制→临时名→replace，失败不留半文件）；
3. 回滚后应恢复：主 `4113a61f4b98c953…`、DLC `db533fef0298ffe6…`、`sharedassets1.assets.resS` = `67fee8df…`；
4. 仓库回滚：`backup/repo-payload` → `tools/payload`、`backup/repo-stages.json` → `tools/stages.json`、`backup/GuildRepaint-Setup-characters10.exe` → `Release/GuildRepaint-Setup.exe`。

（安装器自带 journal/recover：若安装中断，下次运行会先按 `.guild-repaint/transaction.json` 恢复，不会留半安装状态。）

---

## 9. 限制与未覆盖（如实记录）

1. **EXE 未启动**（硬约束不开可见窗口）：改用 PyInstaller CArchive TOC + 逐文件 sha256 静态核对；真正安装用与 EXE 同源码、同 payload 的 `setup.py` 执行。EXE 运行态未实测。
2. **未启动游戏做实机验收**（不抢焦点）：QC 为资产层像素回读，不等于游戏内对话/战斗中的实际呈现。
3. 上游 `NPC遮罩修复-落地-第一轮.md` 的未完成项仍未完成：`readback_compare.py`（原 63 帧逐字节对照脚本）未跑——本轮用 qc_sheet 补了 Eden/Luana/Barret/Yu 63 帧的像素级证据，但口径不同；`matte_v2` + `audit` 全量重跑未做；Elan 4 张 raw/matted 版本未追溯；13 张"需人眼"未裁决；Tavi / Misasa 造型问题不属于本候选（未修）。
4. dlc-03 报告中 Alissa 的 6 个 DLC page 与主链字节不同（内容同源、BC3 边界/低 mip 残差、肉眼不可辨），属上游已知项，本候选未改变该事实。
5. `test_distribution.py` 未跑（不在本次任务清单内）；未覆盖安装器的运行时行为。
6. 未 commit：仓库工作树有 3,006 个新文件待 lead 决定提交策略；本次未动 git 历史、未 push。
7. 未开 GPU / ComfyUI / 浏览器；未抢焦点；未删除任何现有发行物。

---

## 10. 交付物清单

| 路径 | 说明 |
|---|---|
| `GuildRepaint/tools/payload/` + `stages.json` | 18 主链 + 3 DLC 段，24,849 文件 / 649.6 MB，已提升 |
| `GuildRepaint/Release/GuildRepaint-Setup.exe` | 新安装器 658,396,284 B / sha256 `6d948489…` |
| `GuildRepaint/Release/NPC-*-characters11.jpg` | QC 回读证据 15 张（8 张要求口径 + 7 张差异证据） |
| `GuildRepaint/Handoff/characters-11-候选打包报告.md` | 本报告 |
| `/f/dsh-tmp/release-c11-done.flag` | 完成标记（含关键哈希） |
| `F:/dsh-tmp/release-c11/backup/` | 备份：repo payload/stages、旧 EXE、两个旧 bundle |
| `F:/dsh-tmp/release-c11/work/` | 合并/校验工作区（payload+stages+setup.py+bundle_install.py） |
| `F:/dsh-tmp/release-c11/release-work11/` | EXE 构建工作区（payload/build/spec/release） |
| `F:/dsh-tmp/release-c11/game10/` | 安装前 characters-10 硬链接快照（差异取证/回滚用） |
| `F:/dsh-tmp/release-c11/qc/{clean,delta10}/` | QC 原始 jpg + 逐帧 JSON |
| `F:/dsh-tmp/release-c11/logs/` | 全部命令日志（merge/selfcheck/verify/install/pyinstaller/exe-check/qc） |
| `F:/dsh-tmp/release-c11/scripts/` | 校验脚本：merge_c11.py、selfcheck_c11.py、preflight_yu.py、verify_installed_c11.py、rollback_c11.py、check_exe_payload_c11.py、dirhash.py |
