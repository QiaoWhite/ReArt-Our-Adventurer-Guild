# characters-14 候选打包 / 安装 / 验收报告（场景 Hub 内联 Texture2D 写回）

- 执行时间：2026-12-10 08:20–08:40 (+08:00)
- 执行者：release-c14 子代理（场景 Hub 页面打包/安装/验收）
- 输入：F:/dsh-tmp/scene-writeback/candidate/sharedassets2.assets（sha256 c96fb325…，4 张 Hub 内联 Texture2D 页已写回）；报告 F:/dsh-tmp/Handoff/场景Hub内联写回-第一轮.md
- 基线：真实游戏 characters-13 安装态（repo manifest 543 行；repo/Release EXE 6e1892db…；resources.assets.resS bf83bd7f…、sharedassets1.assets.resS 1df8911b…、sharedassets2.assets.resS b59f33bf…、sharedassets2.assets c27e7197…）
- 硬约束遵守：未开窗口/浏览器/游戏；先备份后操作；repo 正式 payload / stages / Release EXE 未改动；未 git commit/push；重 I/O 串行执行。

---

## 0. 结论速览

| 项目 | 结果 |
|---|---|
| 顶层 manifest | 543 → 544 行：2 行原地更新（row 516 合并 page0+page1、row 517 重写 page3）+ 1 行新增（page2） |
| 被写文件 | 仅 sharedassets2.assets：c27e7197… → c96fb325…（= candidate） |
| patch | 24,945 → 24,948 个；引用 24,948，缺 0 / 余 0；退役旧 patch 1 个（其行被合并替换） |
| legacy | legacy_versions 76 → 78 keys / 78 values（c13 安装态 → clean 的 2 条迁移） |
| 行级验证 | 544/544 forward + reverse 全过（788,524,973 B）；c13→c14 升级模拟：541 already-new + 1 direct + 2 legacy，0 冲突 |
| stage 链 | 主链 18 段 tail 01c6b16c…、DLC 3 段 tail d475241f…（未变）；21 个 stage JSON 与 repo 逐字节相同 |
| 安装器 EXE | 667,668,727 B，sha256 d333caadb54b1860581724c9a0b88bfbc6c5b7713046e95f6521731f6cd5c2ea |
| EXE 内嵌核对 | 逐文件 PASS：期望/核对 24,974；missing 0 / mismatch 0 / extras 0；内嵌 manifest 544 行；stages 逐字节一致 |
| 真实游戏安装 | SETUP_RC=0（已核对 544 项顶层资源、21 段 UnityFS 增量）；544/544 行安装态；无 journal/old-* 残留 |
| QC 回读 | 4/4 页 blob 相等、逐像素 max Δ = 0（安装态 vs candidate）；Hub 2048×1152 回读图已出 |
| 回滚 | 未触发；备份 + restore 脚本就绪（见 §6） |
| 仓库状态 | repo payload（aggr ad516baa…）/ stages（da037c1b…）/ Release EXE（6e1892db…）未改动；候选未提升 |
| 可发布判断 | 技术验收 PASS，可作为 characters-14 候选；未做实机 smoke，不建议未复核直接发行 |

---

## 1. 任务 1：备份（先备份后操作）

备份根：F:/dsh-tmp/release-c14/backup/；哈希清单 backup/backup-manifest.json（含源/目标双哈希校验）。

| 备份项 | 大小 | sha256 |
|---|---|---|
| repo payload（characters-13，24,970 文件） | 656,482,011 B | 目录聚合 ad516baa62dd5963a0b73a05ddf91efe3c3ae0f928b9e4021d3b2340dfa75930 |
| repo stages.json | 1,184 B | da037c1b3b1bc6866e6a2a1f26490089eb366432f4f5127aef878f025b0a8645 |
| repo Release EXE（characters-13） | 664,986,477 B | 6e1892db8fe426037333c2453e3e7e822ea4f6b6271bf03f250b5565fc3158cf |
| 真实游戏 sharedassets2.assets | 34,123,864 B | c27e7197b182f1c1f5b3ad67747a511d16e4eddf7b8e53b83def27309684b34b |
| resources.assets.resS | 563,917,968 B | bf83bd7f3905fe177171bd4ecf966be5d25d078bc998564075dd43447b564d01 |
| sharedassets1.assets.resS | 955,271,904 B | 1df8911b1345dca4907516e12d3ee496e22dac597618bd74dfb717e140222be2 |
| sharedassets2.assets.resS | 451,186,736 B | b59f33bf78921f6fa64623bb924263f47c0f89aed28d261f31b48307f4a98503 |

备注：任务写“两个 resS”，为避免歧义按基线三份 resS 全备（1.97 GB，磁盘充足），均做了目标回读哈希校验。
日志：logs/01-backup-workcopy.log（repo payload 复制+双向聚合 394 s）。

## 2. 任务 2：manifest 新行（工作区，repo 未动）

工作区：F:/dsh-tmp/release-c14/work/tools/（payload 完整复制，非硬链接）。写入前核对：543 行 clean old 全部匹配零售（F:/dsh-tmp/guild-clean，输出 9e41da63…）。

### 2.1 几何与行设计（关键）

candidate 与 c13 安装态的差异只落在 4 个 Hub 内联页（各 5,592,432 B）：

| page | path_id | 文件偏移 | c13 是否已写过 |
|---|---|---|---|
| 0 | 89 | 1,166,388 | 否（新） |
| 1 | 137 | 6,768,076 | 是（c13 row 516） |
| 2 | 140 | 12,361,068 | 否（新） |
| 3 | 141 | 17,953,676 | 是（c13 row 517） |

- c13 已有 2 条顶层行（row 516/517）正好覆盖 page1/page3。若新增行与它们区域重叠，安装器 restore 时读到的是被覆盖后的 c14 字节、与 row 的 new（c13）不符 → 会报版本冲突；因此不留重叠。
- 为同时满足“544 行”与“无重叠”：
  - row 516 原地更新为 [1,166,388, 11,194,120 B]（page0+page1 及 9,256 B 间隔），key 改为 sharedassets2-hub01-p0p1-1166388.z；旧 patch paperdoll-parts-ui01-sharedassets2-p137-6768076.z 退役删除（唯一引用已消失，未见于 legacy / stage）。
  - row 517 原地更新（同 key paperdoll-parts-ui01-sharedassets2-p141-17953676.z），patch 内容换成 clean→c14。
  - 新增 1 行（manifest 第 544 行）覆盖 page2：offset 12,361,068 / 5,592,432 B / key sharedassets2-hub01-p2-12361068.z。

| 行 | 类型 | offset | size | patch 字节 | legacy |
|---|---|---|---|---|---|
| row 516 | update | 1,166,388 | 11,194,120 | 1,529,421 | legacy-9d07046bb0a1ce39-…p0p1….z（131,308 B） |
| row 517 | update | 17,953,676 | 5,592,432 | 622,992 | legacy-263f43a5c35c32c0-…p141….z（56,738 B） |
| row 543（新） | append | 12,361,068 | 5,592,432 | 619,897 | 无（c13 区域 = clean，直接命中 old） |

- 行 old 一律取零售 clean 字节（与既有 543 行口径一致）；c13 用户经 legacy 还原到 clean 再打新 patch。
- 不需要新 stage 类型：沿用现有 [name,file,offset,size,old,new,key] 顶层 update 行 + legacy_versions 机制。
- 合并结果：work manifest sha256 2469996d5498f790afd2e941a77325d3cee07941800c8fac9d7e5042413f1263；legacy_versions sha256 400788eee2c7e4d926a4f15208918e06410acaac6ea76a7761eee711ac1b43be；payload 24,973 文件 / 659,180,238 B / patch 24,948。

### 2.2 独立验证（verify/verify_payload_c14.json，RESULT PASS，0 errors）

- 544/544 行 zlib 解码 + clean→new forward + new→clean reverse 全部通过，合计 788,524,973 B。
- c13→c14 升级路径逐行模拟：541 already-new + 1 direct + 2 legacy，全部得到 new，0 冲突。
- patch 引用完整性：manifest keys + 21 段 stage region keys + legacy_versions + legacy.json 2 条 = 24,948，与 patches 文件数一致，missing 0 / unused 0。
- 阶段链：18+3 段 old/new 连续、链尾未变；stage JSON 与 stages.json 与 repo 逐字节相同。
- repo 未改动：repo manifest / legacy_versions / stages / Release EXE 与备份逐字节一致；repo payload 聚合 ad516baa… 与备份相同。
- 日志：logs/03-verify-payload.log（97.2 s）。

## 3. 任务 3：安装器 EXE

- PyInstaller（与 c13 相同参数：--onefile、--add-data payload、--add-data stages.json;.、console），构建目录 F:/dsh-tmp/release-c14/release-work14/。
- 输出 667,668,727 B，sha256 d333caadb54b1860581724c9a0b88bfbc6c5b7713046e95f6521731f6cd5c2ea（logs/04-pyinstaller.log，RC=0）。
- 静态核对（PyInstaller CArchiveReader，未执行 EXE）：期望/checked_ok 24,974（24,973 payload + 根 stages.json）；missing 0 / mismatch 0 / extras 0；内嵌 manifest 544 行；内嵌 stages.json 与源逐字节一致（verify/exe_payload_compare_c14.json）。
- 未提升到 repo/Release（repo Release EXE 仍为 c13 6e1892db…）。

## 4. 任务 4：安装到真实游戏 + 校验

- 安装前确认无游戏进程；用与 EXE 同源码、同 payload 的 work/tools/setup.py --game “F:/Program Files/Steam/steamapps/common/Our Adventurer Guild”。
- SETUP_RC=0，输出“安装完成，已核对 544 项顶层资源、21 段 UnityFS 增量。”（logs/05-install.log）。

基线 5 个已知文件校验（verify/installed_c14.json，RESULT PASS，0 errors）：

| 文件 | 安装后 sha256 | 结论 |
|---|---|---|
| 候选 EXE（release-work14/release） | d333caad… | 新构建，内嵌已核 |
| repo Release EXE | 6e1892db… | 未提升（符合预期） |
| resources.assets.resS | bf83bd7f… | MATCH（未变） |
| sharedassets1.assets.resS | 1df8911b… | MATCH（未变） |
| sharedassets2.assets.resS | b59f33bf… | MATCH（未变） |
| sharedassets2.assets | c96fb325… | MATCH（= candidate） |

附加校验：sharedassets0.assets.resS 63d3f777…、sharedassets3.assets.resS 2f2e937d… 均 MATCH；resources.assets 7a6ef094…、sharedassets1.assets 41904f27… 未触碰；主 bundle 01c6b16c…、DLC bundle d475241f… 未变；portrait 与 payload 一致；544/544 行安装态哈希 = new（0 bad）；.guild-repaint 仅剩 lock，无 transaction.json / old-* 残留。
日志：logs/06-installed-verify.log。

## 5. 任务 4：QC 回读（Hub 2048）

- 口径：UnityPy 从安装态 sharedassets2.assets 收集 4 页内联 Texture2D，逐页与 candidate 对比：
  - 4/4 页 image_data blob 逐字节相等；解码 mip0 逐像素 max Δ = 0 / mean Δ = 0（verify/hub_readback_c14.json）。
  - 按 bindings-hub.json 从安装态页重组 2048×1152 画布：F:/dsh-tmp/release-c14/qc/Hub-characters14-readback-2048.png（1,512,616 B）；与 scene-writeback 重组参考图 mean Δ 0.0（同源）。仓库副本：Release/Hub-characters14-readback-2048.jpg。
- 视觉抽查（2048 回读图）：地面/建筑/设施层齐全、无空白页/错位/色块撕裂；整体观感偏糊（见 §7 限制）。
- 日志：logs/07-qc-readback.log。

## 6. 任务 5：回滚

- 未触发。回滚材料：
  - 备份 game-sharedassets2.assets（c27e7197…）+ 三份 resS；
  - scripts/06_rollback_c13.py：把备份 sharedassets2.assets 复制回游戏并回读校验 sha；
  - payload 行级 reverse 代数已在 §2.2 验证 544/544（安装器 --restore 的整链行为未在真实游戏实测，属未覆盖项）。
- 说明：c14 仅改 1 个真实游戏文件，回滚即恢复该文件 + 清理 .guild-repaint 残留。

## 7. 限制 / 未验证项（如实记录）

1. 场景美术偏糊：Hub 页为 DXT5 有损写回，目标 rect 均值误差 1.2–4.3、p95 4–15，边界 4×4 块最大 101–183（详见写回报告）。
2. 设施层 1.92x 放大：7 个设施层只有 0.52 缩放版，按 tight 尺寸约 1.92x LANCZOS 放大，Merchant 等误差最大（mean 3.48），原始细节不可恢复。
3. 未实机：未启动游戏/窗口，未验证实机渲染、Hub 场景观感与叙事效果；仅容器字节 + 静态解码 + 安装态回读验证。
4. 升级路径只覆盖零售 clean 与 characters-13 安装态；未经 c12 及更早版本实机升级测试（行级模拟按 manifest 语义成立）。
5. 退役 1 个旧 patch（paperdoll-parts-ui01-sharedassets2-p137-6768076.z）：只影响直接使用旧 c13 payload 的构建，不影响已发布 EXE / 历史安装。
6. repo 未提升、未 commit；是否提升 payload/EXE 由主代理裁决。

## 8. 产物与证据路径

- 工作区（候选 payload + stages + setup.py）：F:/dsh-tmp/release-c14/work/tools/
- 候选 EXE：F:/dsh-tmp/release-c14/release-work14/release/GuildRepaint-Setup.exe
- 备份：F:/dsh-tmp/release-c14/backup/（backup-manifest.json）
- 验证 JSON：verify/{merge_c14,verify_payload_c14,exe_payload_compare_c14,installed_c14,hub_readback_c14,final_stats}.json
- QC 图：F:/dsh-tmp/release-c14/qc/Hub-characters14-readback-2048.png
- 日志：logs/{01-backup-workcopy,02-build,03-verify-payload,04-pyinstaller,05-install,06-installed-verify,07-qc-readback}.log
- 脚本：scripts/{01_backup_workcopy,02_build_c14,03_verify_c14,05_check_exe_payload,06_installed_verify,06_rollback_c13,07_qc_hub_readback,08_final_stats}.py
