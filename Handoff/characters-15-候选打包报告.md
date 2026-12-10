# characters-15 候选打包 / 安装 / 验收报告（场景 Hub · SDXL 精修版）

- 执行时间：2026-12-10 12:03–12:14 (+08:00)；执行者：release-c15 子代理
- 输入：F:/dsh-tmp/scene-writeback/candidate/sharedassets2.assets（sha256 69ef2bf9…，34,123,864 B；4 页内联写回、SDXL 精修；verify：worst_mean_abs 3.16、outside 0、object_count 11716 一致）
- 基线：真实游戏 characters-14 安装态（repo manifest 544 行；repo/Release EXE d333caad…；sharedassets2.assets c96fb325…）
- 硬约束遵守：未开窗口/游戏；先备份后操作；repo 正式 payload / stages / Release EXE 未改动；未 git commit/push；不开窗口。

## 0. 结论速览

| 项目 | 结果 |
|---|---|
| 顶层 manifest | 544 → 544 行：3 行原地更新（row 516 p0+p1 / row 517 p3 / row 543 p2），无新增行 |
| 被写文件 | 仅 sharedassets2.assets：c96fb325… → 69ef2bf9…（= candidate） |
| 行级验证 | 544/544 forward + reverse（788,524,973 B）；c14→c15 升级模拟 541 already-new + 0 direct + 3 legacy，0 冲突 |
| patch / legacy | patches 24,948 → 24,951；引用 24,951，缺 0 / 余 0；legacy_keys 78 → 79 / values 78 → 81（补 c14 安装态→clean 3 条） |
| 安装器 EXE | 670,217,667 B，sha256 2cad0443…（PyInstaller RC=0） |
| EXE 内嵌核对 | PASS：期望/核对 24,977（24,976 payload + stages）；missing 0 / mismatch 0 / extras 0；内嵌 manifest 544 行、stages 逐字节一致 |
| 真实游戏安装 | SETUP_RC=0（已核对 544 项顶层资源、21 段 UnityFS 增量）；544/544 行安装态；无 journal/old-* 残留 |
| 基线文件 | 5 个 resS（resources/sharedassets0/1/2/3）与 c14 备份逐字节相同；resources.assets、sharedassets1.assets、主 bundle、DLC bundle 未变 |
| QC 回读 | 安装态 4/4 页 blob 相等、mip0 逐像素 max Δ=0；Hub 2048 回读图 vs c14：mean Δ 8.99/255、max 178、95.2% 像素有差（DXT5 重编码） |
| 回滚 | 未触发；c14 备份 + rollback 脚本就绪 |
| 仓库状态 | repo payload（manifest 2469996d…，仍 544 行 c14）/ stages（da037c1b…）/ Release EXE（d333caad…）未改动、未提升 |
| 可发布判断 | 技术验收 PASS，可作为 characters-15 候选；未实机，不建议未复核直接发行 |

## 1. 备份（F:/dsh-tmp/release-c15/backup/，清单 backup-manifest.json）

| 项目 | 大小 | sha256 |
|---|---|---|
| repo payload（c14，24,973 文件） | 659,180,238 B | 目录复制（robocopy rc=1），文件数/字节数与源一致；manifest 2469996d… / legacy 400788ee… |
| repo stages.json | 1,184 B | da037c1b3b1bc686… |
| repo Release EXE（c14） | 667,668,727 B | d333caadb54b1860… |
| 真实游戏 sharedassets2.assets | 34,123,864 B | c96fb3258c9b5624… |

另记 baseline 哈希：resources.assets.resS bf83bd7f…、sharedassets0.assets.resS 63d3f777…、sharedassets1.assets.resS 1df8911b…、sharedassets2.assets.resS b59f33bf…、sharedassets3.assets.resS 2f2e937d…；resources.assets 7a6ef094…、sharedassets1.assets 41904f27…。

## 2. manifest 更新（工作区 F:/dsh-tmp/release-c15/work/tools/，repo 未动）

- 写入前核对：544 行 sharedassets2.assets 行的 clean old 全部匹配零售 clean（9e41da63…）；其余 541 行 c14 安装态 = manifest new；candidate 与 c14 差异全落在 4 个内联页（outside 0 B）。
- candidate 4 页均较 c14 变化，故按既有行几何原地更新（不新增、不重叠）：

| 行 | offset | size | old (clean) | new (c15) | 补的 legacy |
|---|---|---|---|---|---|
| row 516（p0+p1） | 1,166,388 | 11,194,120 | df8ca11a… | 84b52d10… | c14 2db2416f… → clean |
| row 517（p3） | 17,953,676 | 5,592,432 | 04abb9ec… | 264e1135… | c14 a499c58a… → clean |
| row 543（p2） | 12,361,068 | 5,592,432 | 6bf16541… | 38a93a6f… | c14 8a204ecb… → clean |

- 关键：manifest 行 old 仍为 clean；c14 用户经 legacy 还原 clean 再打新 patch（安装器语义），c13 旧 legacy 条目保留。
- 合并结果：payload 24,976 文件 / 661,776,222 B；manifest sha256 c40ece69…；legacy_versions sha256 4ab2d294…；patches 24,951。
- 独立验证 verify/verify_payload_c15.json：RESULT PASS，0 errors；24,951 patch 全部被引用、missing 0 / unused 0；主链 18 段 tail 01c6b16c…、DLC 3 段 tail d475241f… 未变；stage JSON/stages.json 与 repo 逐字节相同；repo 未改动。

## 3. 安装器 EXE

- PyInstaller --onefile --console，--add-data payload / stages.json（同 c14 参数）；输出 release-work15/release/GuildRepaint-Setup.exe：670,217,667 B，sha256 2cad0443ea3f8815…（logs/04-pyinstaller.log RC=0）。
- 静态内嵌核对（CArchiveReader，未执行）：24,977/24,977 逐字节匹配；内嵌 manifest 544 行；内嵌 stages.json 一致（verify/exe_payload_compare_c15.json）。
- 未提升 repo/Release（repo Release 仍 d333caad…）。

## 4. 安装真实游戏 + 校验

- 安装前确认无游戏进程；用新 EXE --game 安装：RC=0，输出“安装完成，已核对 544 项顶层资源、21 段 UnityFS 增量。”（logs/05-install.log）。
- verify/installed_c15.json：PASS，0 errors；sharedassets2.assets=69ef2bf9…；544/544 行安装态哈希=new（0 bad）；5 个 resS 基线文件不变；resources.assets / sharedassets1.assets / 主 bundle 01c6b16c… / DLC d475241f… 未变；portrait 一致；.guild-repaint 仅剩 lock。

## 5. QC 回读（Hub 2048）

- 安装态 4/4 页 image_data 与 candidate 逐字节相等，解码 mip0 逐像素 max Δ=0（verify/hub_readback_c15.json）。
- 按 bindings-hub.json 重组 2048×1152：F:/dsh-tmp/release-c15/qc/Hub-characters15-readback-2048.png（1,389,200 B）；与 candidate 重组参考 mean Δ=0.0。
- 与 c14 回读图对比：mean_abs_rgba 8.99、max_abs 178、95.16% 像素有差 —— 主要来自两版页面的 DXT5 块级重编码与 SDXL 精修，非错位/空页。

## 6. 回滚

- 未触发。材料：backup/game-sharedassets2.assets（c96fb325…）+ scripts/06_rollback_c14.py（复制回读校验），仅需恢复该 1 个文件并清理 .guild-repaint 残留；行级 reverse 已在 §2 验证 544/544（安装器 --restore 整链未实机实测）。

## 7. 限制 / 未验证项

1. 场景为 SDXL 精修版，但仍 DXT5 有损写回；2048 回读与 c14 的像素差主要来自重编码，观感需实机确认。
2. 设施层沿用 1.92x 放大（仅 0.52 缩放版），原始细节不可恢复。
3. 未实机：未启动游戏/窗口，仅容器字节 + 静态解码 + 安装态回读验证。
4. 升级路径只覆盖零售 clean 与 characters-14 安装态；c13 及更早经 legacy 链（旧条目保留）未实机测试。
5. repo 正式 payload/Release EXE 未提升、未 commit；是否提升由主代理裁决。

## 8. 产物与证据路径

- 候选 payload/stages/setup.py：F:/dsh-tmp/release-c15/work/tools/
- 候选 EXE：F:/dsh-tmp/release-c15/release-work15/release/GuildRepaint-Setup.exe
- 备份：F:/dsh-tmp/release-c15/backup/
- 验证 JSON：F:/dsh-tmp/release-c15/verify/{merge_c15,verify_payload_c15,exe_payload_compare_c15,installed_c15,hub_readback_c15,final_stats_c15}.json
- QC 图：F:/dsh-tmp/release-c15/qc/Hub-characters15-readback-2048.png
- 日志：F:/dsh-tmp/release-c15/logs/{01-backup-workcopy,02-build,03-verify-payload,04-pyinstaller,05-install,06-installed-verify,07-qc-readback}.log
- 脚本：F:/dsh-tmp/release-c15/scripts/
