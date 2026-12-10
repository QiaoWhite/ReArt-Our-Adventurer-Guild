# characters-18 候选打包 / 安装 / 验收报告（NPC 立绘全量 28 角色 / 434 帧）

- 执行：2026-12-10 23:53 (+08:00)；release-c18 子代理
- 输入：F:/dsh-tmp/npc-registry-ws/（14 批 stage 与 payload 副本，链 a766fa77→76d3e2fd39eb4a4c…；gate-report-v2 PASS：58/58 行、434 帧 mean|Δ|1.394、四角异常 0）；F:/dsh-tmp/npc-registry/{registry.json,gate-report-v2.json,dialogue-mock-v2.jpg,boards/npc-roster-v2.jpg}
- 基线：真实游戏 characters-17（repo manifest 545 行 aff2f066…；EXE 5c6a2787…；主 bundle a766fa77…；sharedassets1 46a3dd2c…；sharedassets2 69ef2bf9…）
- 硬约束：未开窗口/游戏；先备份；未 git commit

## 0. 结论速览

| 项目 | 结果 |
|---|---|
| 安装器 EXE | 870871032 B，sha256 9f560b920a529bb9… |
| EXE 内嵌核对 | PASS：expected 35439 / checked_ok 35439 / missing 0 / mismatch 0 / extras 0；内嵌 manifest 580 行 |
| 主链 | repo 19 段 + 14 段 = 33 段；末段 76d3e2fd39eb4a4c9dce74b8014cd4542c3914668df0fb70b0c9ad7281127ff5 |
| manifest | 545 → 580 行（+35：新增行 26 sharedassets1.assets + 9 sharedassets1.assets.resS；23 行 update-with-legacy，legacy_versions 79→92 key） |
| 真实游戏安装 | SETUP_RC=0；580/580 行安装态 new 哈希命中、bad 0；33 段链连续；安装态主 bundle 76d3e2fd39eb4a4c… |
| 28 角色回读 | 28/28 角色、434 帧；overall mean\|Δ\| 1.394；四角异常 0、rect 边缘异常 0 |
| repo 提升 | payload 35438 文件 / 863876039 B；stages bf42110e7342…；EXE 9f560b920a52…（未 commit） |
| 回滚 | 未触发（PASS）；c17 备份 + scripts/05_rollback.py 就绪 |

## 1. 备份（F:/dsh-tmp/release-c18/backup/）

- repo payload（c17）：25207 文件 / 667111945 B，manifest aff2f0668ee8…（545 行）、legacy_versions 4ab2d294d85e…
- repo tools/stages.json：c698b5f68bca…（19 段）；Release EXE（c17）：675519839 B，5c6a2787bfed70a3…
- 真实游戏 c17 基线：主 bundle a766fa771cd0…、resources.assets.resS bf83bd7f3905…、sharedassets1.assets.resS 46a3dd2c8a36…、sharedassets2.assets.resS b59f33bf7892…、sharedassets1.assets 41904f27a7c4…
- 运行基线：其余顶层文件（resources.assets、sharedassets1/2.assets、sharedassets0/3.assets.resS、DLC）全量哈希见 backup/backup-manifest.json；c17-state 硬链接快照用于安装态独立回读

## 2. manifest / 链合并（工作区，验证后才提升）

- 14 段 stage：bundle-npc-registry-01..14；每段 old==上一段 new；首段 old = a766fa77…，末段 new = 76d3e2fd39eb4a4c…；14 段共 10,159 个 bundle region。
- 顶层行：新增 35 行（Tsuki 等 sharedassets1.assets 26 行 + sharedassets1.assets.resS 9 页），23 行 old 保持、new 更新并补 legacy_versions（79→92），从 c17 安装态与 clean 零售两条路径均可安装。
- 安装前预演（真实游戏 c17 状态）：580 行中 522 行已 new（skip）/ 35 行直装 / 23 行 legacy 中转，冲突 0。

## 3. 安装 + 安装态校验（verify/installed_c18.json）

- SETUP_RC=0；主 bundle 76d3e2fd39eb4a4c；链连续、安装态==末段 new。
- 580/580 行安装态 new 哈希命中；8 个 manifest 涉及文件整文件哈希与 c17 快照+页替换预期一致（4 个顶层文件实际变化）；未参与文件 c17 基线哈希 5/5 一致；.guild-repaint 仅剩 lock。
- 安装后整文件：resources.assets.resS fe0866d8d77b…；sharedassets0.assets.resS 63d3f7771a91…；sharedassets1.assets.resS dd0805655641…；sharedassets2.assets.resS 0b31823b01db…；sharedassets3.assets.resS 2f2e937d319d…；resources.assets 7a6ef094aa47…；sharedassets1.assets 687047164528…；sharedassets2.assets 69ef2bf934df…
- 首次安装提交阶段遇 WinError 32（sharedassets1.assets 被外部进程占用），安装器自动 recover 回 c17（5 文件哈希复核一致）；重试 SETUP_RC=0 并完成全部校验。

## 4. 28 角色安装态一览（从真实安装态 UnityPy 解码回读）

| 角色 | 帧 | mean\|Δ\| | max | 四角异常 | rect 边缘 |
|---|---|---|---|---|---|
| Alissa | 12 | 1.386 | 1.508 | 0 | 0 |
| Astrid | 14 | 1.307 | 1.35 | 0 | 0 |
| Bai | 16 | 1.04 | 1.095 | 0 | 0 |
| Barret | 14 | 1.087 | 1.099 | 0 | 0 |
| Cecilia | 25 | 1.107 | 1.218 | 0 | 0 |
| Dary | 8 | 1.346 | 1.482 | 0 | 0 |
| Eden | 24 | 2.173 | 2.303 | 0 | 0 |
| Elan | 16 | 1.043 | 1.066 | 0 | 0 |
| Emily | 30 | 2.215 | 2.524 | 0 | 0 |
| Falken | 41 | 1.298 | 1.571 | 0 | 0 |
| Fiola | 37 | 1.626 | 1.938 | 0 | 0 |
| Gilbert | 21 | 1.339 | 1.527 | 0 | 0 |
| Hopi | 3 | 1.002 | 1.461 | 0 | 0 |
| Luana | 19 | 1.165 | 1.226 | 0 | 0 |
| Majika | 22 | 1.478 | 1.571 | 0 | 0 |
| Merchant | 2 | 1.783 | 1.924 | 0 | 0 |
| Misasa | 4 | 1.51 | 1.511 | 0 | 0 |
| Nora | 28 | 1.691 | 2.242 | 0 | 0 |
| Rogue | 3 | 0.902 | 1.064 | 0 | 0 |
| Selene | 7 | 2.463 | 2.469 | 0 | 0 |
| Seran | 11 | 1.481 | 1.568 | 0 | 0 |
| Shen | 3 | 0.944 | 0.947 | 0 | 0 |
| Tsuki | 15 | 1.396 | 1.77 | 0 | 0 |
| Vinzent | 20 | 1.202 | 1.386 | 0 | 0 |
| Witch | 2 | 1.588 | 1.654 | 0 | 0 |
| WitchAlternate | 19 | 0.925 | 1.288 | 0 | 0 |
| Yu | 6 | 1.097 | 1.106 | 0 | 0 |
| Zoldak | 12 | 1.448 | 1.476 | 0 | 0 |

- overall mean\|Δ\| 1.394；帧数 434；四角异常 0、rect 边缘 0（源/安装态对比，见 verify/gate-installed.json）。
- dialogue mock：verify/dialogue-mock-v2.jpg（安装态回读生成）；28 角色板：verify/boards/npc-roster-v2.jpg；输入 mock 副本 verify/dialogue-mock-provided.jpg。

## 5. 限制 / 未验证项

1. Tavi / Saintess / Yu 未入册，保留旧版。
2. 未实机：未启动游戏/窗口，无实机渲染与美术签收。
3. DXT5 有损（回读 mean\|Δ\| 见 §4）。
4. 未 git commit；repo payload/stages/EXE 已提升到候选状态，是否发行由主代理裁决。

## 6. 回滚

- 产物：verify/installed_c18.json、verify/gate-installed.json、verify/exe_payload_c18.json、verify/repo_promote_c18.json；logs/ 全程日志。
- 回滚：scripts/05_rollback.py 用 backup/game/* 覆盖 5 个被改文件并校验 c17 哈希；备份 manifest 见 backup/backup-manifest.json。
