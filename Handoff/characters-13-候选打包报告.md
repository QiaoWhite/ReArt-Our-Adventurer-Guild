# characters-13 候选打包 / 安装 / 验收报告

- 执行时间：2026-12-10 02:00–02:40 (+08:00)
- 执行者：release-c13 子代理（characters-13 打包/安装/验收，UI U1 + 物品 I1）
- 输入 A：UI U1 严格回写（F:/dsh-tmp/ui-integrate/payload/stages/paperdoll-parts-ui01.json，sha256 b7168c43…，33 行 / 39 sprites / 33 pages）
- 输入 B：物品图标 I1（F:/dsh-tmp/items-cloud/stage/stages/items-i1.json，sha256 209bc4fa…，59 行 / 59 patches）
- 基线：真实游戏 = characters-12 安装态（repo payload manifest 503 行 0cf9a3d1…；主链 18 段 tail 01c6b16c…、DLC 3 段 tail d475241f…；resources.assets.resS 399f6c2e…；repo/Release EXE b1d14b3e…）
- 硬约束遵守：未开可见窗口/浏览器/游戏；未用 GPU；未 git commit/push；先备份后操作；重 I/O 串行执行；repo 正式 payload/stages/Release EXE 未改。

---

## 0. 结论速览

| 项目 | 结果 |
|---|---|
| 顶层 manifest | **503 → 543 行**：52 行原地更新（A 10 + B 42），40 行新增（A 23 + B 17），451 行未动 |
| 合并后文件（6 个被写文件） | resources.assets.resS **bf83bd7f…**；sharedassets1.assets.resS **1df8911b…**；sharedassets2.assets.resS **b59f33bf…**；sharedassets0.assets.resS **63d3f777…**；sharedassets3.assets.resS **2f2e937d…**；sharedassets2.assets **c27e7197…** |
| patch | **24,945 个**；引用 24,945，**缺 0 / 余 0** |
| legacy | 新增 **52** 条（legacy_versions 76 keys / 76 values；legacy.json 2 条原样保留） |
| 逐行验证 | **543/543 行 forward + reverse 全过**，合计 777,330,853 B；c12→c13 升级模拟 451 already-new + 40 direct + 52 legacy |
| payload（候选） | F:/dsh-tmp/release-c13/work/tools/payload，**24,970 文件**；manifest sha ef57f857…，legacy_versions sha 87e35740… |
| 安装器 EXE | F:/dsh-tmp/release-c13/release-work13/release/GuildRepaint-Setup.exe，**664,986,477 B**，sha256 **6e1892db8fe426037333c2453e3e7e822ea4f6b6271bf03f250b5565fc3158cf** |
| EXE 内嵌 payload | 逐文件比对 **PASS**（24,971/24,971；缺 0 / 多 0 / mismatch 0；manifest 543 行；stages 逐字节相同） |
| 真实游戏安装 | **SETUP_RC=0**；主包仍 01c6b16c…、DLC 仍 d475241f…；6 个被写文件全部 MATCH；543/543 行新值；未触碰 resources.assets / sharedassets1.assets；无残留 journal |
| QC 回读 | **UI 39/39、物品 59/59：0 unchanged / 0 blank**（vs 零售与 vs c12 均 0）；qc_sheet 交叉校验 9/9 像素差 0 |
| 离线合成 | 1282×752 before/after + 双幅对比板；UI 面板 + 背包 32 格 + 6 品质框 |
| 回滚 | 未触发；备份与 restore_c12.py 就绪 |
| 仓库状态 | repo payload / stages / Release EXE 未提升、未改动；未 commit/push |
| 可发布判断 | 技术验收 PASS，可作为 characters-13 **候选**；不建议未复核本报告、未做实机 smoke 直接发行 |

---

## 1. 任务 1：备份（先备份后操作）

备份根：F:/dsh-tmp/release-c13/backup/，哈希清单 backup/backup-manifest.json（含源/目标双哈希比对）。

| 备份项 | 大小 | sha256 |
|---|---|---|
| repo payload（characters-12，24,878 文件） | 652,020,977 B | 目录聚合 92b862bfe51e914e75647f7168efb09c7ec75658de0256b1c53badf97e83e77e |
| repo stages.json | 1,184 B | da037c1b3b1bc6866e6a2a1f26490089eb366432f4f5127aef878f025b0a8645 |
| repo Release EXE（characters-12） | 660,727,513 B | b1d14b3e24f4c44fd79fab894e123933b2e695d48ae18a7657b0b3908bd52c9d |
| 真实游戏 resources.assets.resS | 563,917,968 B | 399f6c2ef9ab216a2204b00d80a2ef70ccc263b2e8f890d50a2274b7439b5bd7 |
| sharedassets0.assets.resS | 21,643,984 B | b1d05fff72ad8b9288508ec21a4d47dcdafd49e6bdacb507a578a18e4e53d1cb |
| sharedassets1.assets.resS | 955,271,904 B | 2adbaac00fa13cf37b1067bb0a584759f3055e80420302ec72445044ebe7115e |
| sharedassets2.assets.resS | 451,186,736 B | 513e3d7275fb54f79adcca244594f0e3dae7014976810ea2f5e66bc6992c8809 |
| sharedassets3.assets.resS | 64,128,768 B | e9c2027df4e8df973ea4769b055e886a1b0902bd5d4549dbee2436104492bede |
| sharedassets2.assets | 34,123,864 B | 9581384d0b640eaf9fa10ad3caa89dea59c2e0557228f3999857df342b3b5de6 |
| sharedassets1.assets | 51,678,252 B | 41904f27a7c457e93b67f613bc888330eb9b7ae9e367ed8aef4b60cc380856fb |
| resources.assets | 69,545,712 B | 7a6ef094aa47db8a5b4a60d863fbbcc785a3d5c32923e29775bcaa5e9dc20dad |
| 主 bundle | 735,629,416 B | 01c6b16c5ad01415f05b37d28d2334d8ac3cd10f9e81af8f3146dc82978a4550 |
| DLC bundle | 281,460,698 B | d475241f7f242daa30df0f6e02ea1ce13fd34a51081d82ba0ea62ffe9d254945 |

日志：logs/01-backup.log（651.9 s，payload 源/目标聚合一致）。

## 2. 任务 2：A+B 统一顶层 manifest（工作区）

工作区：F:/dsh-tmp/release-c13/work/tools/。payload 用完整复制（非硬链接），所有写文件先 unlink 再写；repo 聚合哈希在备份与最终检查中保持 92b862bf…。

### 2.1 输入校验与分类

| 项 | 结果 |
|---|---|
| A stage | 33 行：**10 update + 23 append**；10 条 update 的 stage old = C12 安装态，且 existing C12 patch 严格 = clean→C12 |
| B stage | 59 行：**42 update + 17 append**；B 以 guild-clean 为 base（stage old = 零售 = manifest old），与现有 42 条物品行精确重合；17 条为新增 |
| A/B 区域重叠 | **0**（按 file+offset+size 逐条扫描，无任何交叠），因此统一 delta 无字节级覆盖；A、B 行各自独立 |
| 行级 old 来源 | 全部 543 行 manifest old = 零售 clean 字节（逐行 sha 校验通过） |
| 新增 key | 40 个 append key 在 repo/工作区均不存在重名 |

**B 的关键发现（如实报告）**：items-cloud 报告称“作为顶层补丁集”，但其 42/59 行在 C12 manifest 中已存在（C12 的物品行是更早批次写入的，stage old=零售），因此本包不能把它们当 append；按 **update-with-legacy** 处理：保留 manifest old=零售，patch 换成 B 的 clean→Bnew，旧 C12 patch 另存 legacy 并以 C12 安装态哈希建映射。17 条真正新增行按 append 处理。A 的 10 条同理，但其 stage old=C12，故重新生成 clean→Anew 的 patch，并保留原 C12 patch 为 legacy。

### 2.2 合并结果

- manifest：503 → **543 行**；52 个 update 行保留原 patch key（patch 内容换为 clean→C13），40 个 append 行使用 A/B 原始 key。
- legacy：52 个 update 行生成 legacy-<C12sha16>-<key>.z（内容 = 原 clean→C12 patch），legacy_versions 新增 52 个映射；历史 24 个映射原样保留 → **76 keys / 76 values**。
- patch：24,853 基线 + 40 append + 52 legacy = **24,945 文件**（52 个 update 行原地覆盖，不增文件）。
- 写入 6 个文件：resources.assets.resS、sharedassets0.assets.resS、sharedassets1.assets.resS、sharedassets2.assets.resS、sharedassets3.assets.resS、sharedassets2.assets（A 的 2 条内联纹理行走 .assets 文件+offset）。

### 2.3 合并后 hashes（expected = 安装后实测）

| 文件 | sha256 |
|---|---|
| resources.assets.resS | bf83bd7f3905fe177171bd4ecf966be5d25d078bc998564075dd43447b564d01 |
| sharedassets0.assets.resS | 63d3f7771a914efa50d9a2a66692487c0392789ce69270d8297eebc9bdd9f0a0 |
| sharedassets1.assets.resS | 1df8911b1345dca4907516e12d3ee496e22dac597618bd74dfb717e140222be2 |
| sharedassets2.assets.resS | b59f33bf78921f6fa64623bb924263f47c0f89aed28d261f31b48307f4a98503 |
| sharedassets3.assets.resS | 2f2e937d319d557e98094a358fe86b04b9636c206edf812630e5e00606582de4 |
| sharedassets2.assets | c27e7197b182f1c1f5b3ad67747a511d16e4eddf7b8e53b83def27309684b34b |

> 任务要求记录的 3 个主 resS = resources.assets.resS / sharedassets1.assets.resS / sharedassets2.assets.resS 三行；其余三行是 A 本批额外写文件（sharedassets0/3 resS + sharedassets2.assets 内联页），一并记录，便于回滚与验收。

### 2.4 独立验证（verify/verify_payload_c13.json）

- **543/543 行** zlib 解码、clean→new forward、new→clean reverse 全部通过；合计校验 777,330,853 B。
- **patch 无缺无余**：manifest keys + 21 段 bundle stage region keys + legacy_versions values + legacy.json 2 条（legacy-<key>.z）= 24,945 与文件 24,945 完全一致，missing 0 / unused 0。
- **c12→c13 升级路径逐行模拟**：451 行 already-new（直接跳过）、40 行 direct old→new、52 行 legacy（C12 哈希→旧 C12 patch→clean→新 patch），全部得到 new；0 冲突。
- 阶段链：主链 18 段、DLC 3 段，old/new 连续，链尾 01c6b16c… / d475241f…；21 个 stage JSON 与 repo 逐字节相同；stages.json 与 repo 相同。
- 期望安装哈希见 §2.3；与安装后实测逐一 MATCH。
- **repo 最终独立聚合校验**：payload 24,878 文件 / 652,020,977 B / 聚合 92b862bf…，与备份源完全一致；stages / manifest / legacy_versions / Release EXE 哈希全部未变（logs/11-final-checks.log）。

## 3. 任务 3：安装器 EXE

- PyInstaller **6.22.3**，同一 spec 参数（--onefile + --add-data payload + --add-data stages.json;.，console=True），构建目录 F:/dsh-tmp/release-c13/release-work13/。
- 输出：**664,986,477 B**，sha256 **6e1892db8fe426037333c2453e3e7e822ea4f6b6271bf03f250b5565fc3158cf**（日志 logs/04-pyinstaller.log，185.3 s，RC=0）。
- 静态核对（PyInstaller CArchiveReader，未执行 EXE）：期望 24,971 成员（24,970 payload + 根 stages.json），实际 checked_ok **24,971**；missing 0 / mismatch 0 / extras 0；内嵌 manifest **543 行**；内嵌 stages.json 与源逐字节一致（verify/exe_payload_compare_c13.json）。
- **EXE 内嵌 payload 与工作区逐文件一致**；repo Release EXE 未提升，仍为 characters-12 b1d14b3e…。

## 4. 任务 4：安装到真实游戏

- 安装前确认无游戏进程；用与 EXE 同源码、同 payload 的 work/tools/setup.py --game "F:/Program Files/Steam/steamapps/common/Our Adventurer Guild"。
- **SETUP_RC=0**，输出“安装完成，已核对 **543** 项顶层资源、**21** 段 UnityFS 增量。”（logs/07-install.log）。
- 安装后（verify/installed_c13.json，RESULT PASS）：

| 校验项 | 结果 |
|---|---|
| 主 bundle | 01c6b16c…（未变，MATCH） |
| DLC bundle | d475241f…（未变，MATCH） |
| 6 个被写文件 | 与 §2.3 全部 MATCH |
| 未触碰 resources.assets / sharedassets1.assets | MATCH |
| portrait | a4565754… = payload（MATCH） |
| manifest 行 | **543/543** 安装态哈希 = new（0 bad） |
| journal / old-* | 无残留 transaction.json，无 installer old-* |

- A 的 2 条 sharedassets2.assets 内联纹理行已通过安装器端到端实测（UI 报告此前未验证的缺口已补）。

## 5. 任务 4：QC 回读

口径：安装态 vs 干净零售（F:/dsh-tmp/guild-clean），另存 c12 before 缓存做“本批实际改动”对照；UI 用 tools/qc_sheet.py 同源 UnityPy 页面解码路径（UiIndex 页面解码 + sprite rect 裁切），物品用 B stage 的 texture 元数据 + 原 stream 解码。

### 5.1 UI 39 sprites

- **39/39：0 unchanged / 0 blank**（vs 零售）；**39/39 也与 c12 before 不同**（vs c12 0 unchanged）。
- 覆盖全部关键件：对话气泡 SpeechBubble、按钮 GeneralButtonV4 Frame/Inner/Selected、品质框 ItemFrame ×6、窗口 GeneralFrameV4/Inner/Highlight、成员栏 MemberFrame/PartyMemberFrame/MemberAddFrame、进度条 ProgressBarV2/Mask、HUD 条 GeneralGuildBar/AdventurerUIBar、目标条 UIObjectivesPart3/5、标签/图标/Filter 等。
- 证据：Release/UI-characters13-key-parts.jpg（14 个关键件 retail/c13 对照，含每件 Δpx）、Release/UI-characters13-all39.jpg（39 个全量）、qc/qc_c13.json。
- qc_sheet.py 交叉校验：6 个真实 Atlas sprite + 3 个 Hubscene 内联 sprite 用 AtlasSource 独立渲染，与主回读 **9/9 像素差 0**（verify/qc_sheet_crosscheck.json、verify/qc_sheet_inline_crosscheck.json）。

### 5.2 物品 59 枚

- **59/59：0 unchanged / 0 blank**（vs 零售）；**59/59 也与 c12 before 不同**。
- 代表 12 枚：Healthpotion / ManaPotion / BlessedAmulett / MageRing / AttackRing / ElementalRing / ThunderfangAmulet / Firebomb / FantasyOreTierRare / Bandages / Elixir / Talisman。
- 证据：Release/Item-characters13-readback.jpg（12 枚 64px 对照 + Δpx）、Release/Item-characters13-all59.jpg（59 枚全量）。
- 5 枚 REJECTED（AccuracyRing/CritRing/ManaRing/SmokeBomb/UnknownOre）不在 B stage，未进入 c13，保持原状态（不虚构质量）。

### 5.3 1282×752 离线合成

- F:/dsh-tmp/release-c13/qc/before/composite-1282x752.png（c12 before，从安装前真实游戏解码）
- F:/dsh-tmp/release-c13/qc/after/composite-1282x752.png（c13 after，从安装后真实游戏解码）
- 发布对照：Release/UI-characters13-composite-1282x752.jpg、Release/UI-characters13-composite-before-after.jpg（1282×1572，上 c12 下 c13）。
- 合成包含：成员栏、HUD/目标条、主窗口、32 格背包物品、6 品质框、对话气泡、按钮三态、进度条/mask、标签与 Filter；before/after 使用同一布局与同一读取路径，差异仅来自安装态。

## 6. 任务 6：回滚（本次未触发）

若需回到 characters-12：

1. 运行 python F:/dsh-tmp/release-c13/scripts/restore_c12.py（从 backup/game-data 恢复 8 个文件，逐文件哈希校验；必要时移除 c13 新增的 portrait）；
2. 校验 resources.assets.resS=399f6c2e…、sharedassets0=b1d05fff…、sharedassets1=2adbaac0…、sharedassets2=513e3d72…、sharedassets3=e9c2027d…、sharedassets2.assets=9581384d…、resources.assets=7a6ef094…、sharedassets1.assets=41904f27…；
3. repo 无需回滚：payload 聚合 92b862bf…、stages da037c1b…、Release EXE b1d14b3e… 均与备份一致。

安装器自带 journal/recover；本次安装全程成功，无半安装态。

## 7. 限制与未覆盖（如实记录）

1. **repo 未提升**：按任务只写 work + release-work13；GuildRepaint/tools/payload、tools/stages.json、Release/GuildRepaint-Setup.exe 仍为 characters-12。若 lead 决定发行，需要提升（备份已就绪）。
2. **EXE 未启动**（硬约束不开窗）：用 CArchiveReader 静态逐文件核对；真实安装用同源码、同 payload 的 setup.py，EXE 运行态未实测。
3. **未启动游戏**：QC 为资产层像素回读 + 离线合成，不是实机对话/背包/战斗画面；未生成实机截图，字体排版、Canvas 缩放、mask 动态填充方向仍需实机 smoke。
4. **B 的 base 与分类**：B 以零售为 base 构建，42/59 行与 C12 现有物品行重合，本包按 update-with-legacy 处理（B 覆盖 C12 的旧物品图）；17 行为 append。若 lead 要求 B 严格独立 append，需要 B 侧以 C12 为 base 重建。
5. **A 的已知美术问题**：GeneralFrameInnerV4 / GeneralHighlightInnerV4 边框花纹被过度压平（合成分可见）；MainMenuButton 偏平；UIObjectivesPart4 因九宫格拉伸中心越界被 A 判 REJECTED，保持原图；UIObjectivesPart5 侧边装饰若纵向拉伸可能拖影；UIObjectivesPart3 的 BC3 alpha IoU 0.9874 < 0.99（A 已归因量化）。
6. **QC 不等于美术验收**：0 unchanged/0 blank 只证明“换了、可见、不空”，不代表每张都符合美术总监标准；B 的 5 枚 REJECTED 与若干底框残留（FantasyOreTierRare/Bandages）仍需美术确认。
7. **legacy 覆盖范围**：52 条 legacy 只覆盖 C12→C13；若有比 C12 更老的安装态，需要其对应哈希才能升级（现有历史映射保留）。
8. **未跑** test_distribution.py / 整链 verify_bundle.py：两条 bundle 链本次完全未变（逐哈希确认），只做了 stage 链连续性与 payload 自检。
9. 未 git commit/push；repo 工作树新增 6 张 Release 回读图与本报告（未跟踪/未提交）。

## 8. 交付物与证据路径

| 内容 | 路径 |
|---|---|
| 统一 payload（候选） | F:/dsh-tmp/release-c13/work/tools/payload（24,970 文件 / 656,482,011 B；manifest 543 行 sha ef57f857…；legacy_versions sha 87e35740…） |
| 安装器 EXE（候选） | F:/dsh-tmp/release-c13/release-work13/release/GuildRepaint-Setup.exe（664,986,477 B / 6e1892db…） |
| 备份 | F:/dsh-tmp/release-c13/backup/（payload / stages / repo EXE / 8 个游戏文件 / 2 bundle） |
| 合并证据 | verify/merge_c13.json |
| 合并独立验证 | verify/verify_payload_c13.json |
| EXE 证据 | verify/exe_payload_compare_c13.json |
| 安装证据 | verify/installed_c13.json |
| 机读汇总 | verify/summary_c13.json |
| QC 证据 | qc/qc_c13.json；verify/qc_sheet_crosscheck.json；verify/qc_sheet_inline_crosscheck.json |
| 发布回读图 | GuildRepaint/Release/UI-characters13-key-parts.jpg、UI-characters13-all39.jpg、UI-characters13-composite-1282x752.jpg、UI-characters13-composite-before-after.jpg、Item-characters13-readback.jpg、Item-characters13-all59.jpg |
| 日志 | logs/01-backup.log、02-merge.log、03-verify-payload.log、04-pyinstaller.log、04b-exe-check.log、05-decode-{before,after,clean}.log、06-installed-verify.log、07-install.log、09-qc.log、09b/09c、10-composite.log、11-final-checks.log |
| 脚本 | scripts/backup_c13.py、merge_c13.py、verify_c13.py、check_exe_payload_c13.py、restore_c12.py、postinstall_c13.py、decode_c13.py、qc_compare_c13.py、qc_sheet_*_crosscheck.py、combine_composite_c13.py |

## 9. 能否进 characters-13 / 发布判断

**技术验收 PASS，可作为 characters-13 候选。** 合并、EXE、安装、行级校验、patch 引用、QC 回读、离线合成均有可复核证据；repo 正式 payload 未被改动。

**不建议现在直接发行**，前置条件：
1. lead 复核本报告，决定是否把 work payload / EXE 提升到 repo；
2. 实机 smoke（对话气泡、按钮三态、品质框、成员栏、HUD 拉伸、进度条 mask、背包物品）；
3. 美术确认 §7.5/§7.6 的过度压平与 5 枚 REJECTED 处理；
4. 若用户群体存在 c12 之前的旧安装态，补对应 legacy 或要求先升到 c12。