# characters-16 候选打包 / 安装 / 验收报告（任务地图地砖 · MapFreeTile 64²）

- 执行：2026-12-10 12:49–13:10 (+08:00)；release-c16 子代理
- 输入：F:/dsh-tmp/questmap-tiles/out2/stages/questmap-free-tile-v2.json（sha256 db1c84df0a574ac8…；row sharedassets1.assets.resS page79 @317763440 size 5592432；patch 29,415 B sha256 87b84449098bfd1a…）；Handoff/任务地图地砖-第二轮.md
- 基线：真实游戏 characters-15（repo manifest 544 行；EXE 2cad0443…；sharedassets1.assets.resS 1df8911b…）
- 硬约束：未开窗口/游戏；先备份；repo payload / stages / Release EXE 未改动；未 git commit

## 0. 结论速览

| 项目 | 结果 |
|---|---|
| 顶层 manifest | 544 → 545 行（新增 1 个页行；见 §3：repo manifest 原本没有该页行，544→544 不可行） |
| 被写文件 | 仅 sharedassets1.assets.resS：1df8911b… → 46a3dd2c… |
| 行级验证 | 545/545 forward + reverse；clean == c15 安装态 == old，直装路径，无需 legacy |
| patch | 24,951 → 24,952（含 bundle blocks），引用 24,952，missing 0 / unused 0 |
| 安装器 EXE | 670,221,598 B，sha256 8c1752f9f4a723a1…（PyInstaller RC=0） |
| EXE 内嵌核对 | PASS：24,978/24,978（24,977 payload + stages），missing 0 / mismatch 0 / extras 0；内嵌 manifest 545 行、stages 逐字节一致 |
| 真实游戏安装 | SETUP_RC=0（545 项顶层资源、21 段 UnityFS 增量）；545/545 行安装态；无 journal/old-* 残留 |
| 其余文件 | 5 个 resS 中其余 4 个、resources.assets、sharedassets1.assets、主 bundle 01c6b16c…、DLC d475241f…、sharedassets2.assets 69ef2bf9… 全部逐字节不变 |
| QC 页回读 | 安装态页 sha256 7c2c3e4e…；rect(1096,868,64,64) vs 源 tile mean abs delta 3.5531、max 24；crop mean [192.96, 156.14, 107.03] vs src [190.19, 156.33, 108.58] |
| 回滚 | 未触发；c15 备份 + scripts/06_rollback_c15.py 就绪 |
| 仓库状态 | payload manifest c40ece696de7d537…（544 行 c15）/ stages da037c1b3b1bc686… / EXE 2cad0443… 均未动、未提升 |
| 可发布判断 | 技术验收 PASS，可作为 characters-16 候选；未实机，不建议未复核直接发行 |

## 1. 全文件哈希口径（重要）

stage verification.files 的 old/new 是 clean 零售副本口径：d95c53a3… → 9e5941bf…；真实 c15 安装态整文件是 1df8911b…（历史 manifest 行已应用）。页级 old 001d51f4… 在 clean 与 c15 安装态一致，故行级 XOR 可直接安装。安装后整文件预期 = 46a3dd2c…（= 1df8911b + 页补丁，已用流式拼接预验，与安装后实测一致）。

## 2. 备份（F:/dsh-tmp/release-c16/backup/）

- repo payload（c15，24,976 文件 / 661,776,222 B）：manifest c40ece69…、legacy 4ab2d294…
- repo tools/stages.json：1,184 B，da037c1b…
- repo Release EXE（c15）：670,217,667 B，2cad0443…
- 真实游戏 sharedassets1.assets.resS：955,271,904 B，1df8911b…
- 运行基线：5 个 resS、resources.assets、sharedassets1.assets、sharedassets2.assets、主 bundle、DLC 全量哈希（backup-manifest.json）

## 3. manifest 合并（工作区，repo 未动）

- 核对：repo manifest 544 行中无该页行（同名/同区域/同偏移均无，且与 84 个 sharedassets1.assets.resS 行无重叠）→ 必须新增，544→545。简报的 544→544 前提不成立。
- row：name sactx-1-2048x2048-DXT5|BC3-QuestMapScene_SpriteAtlas-aa44759c，offset 317763440，size 5592432，old 001d51f49acdc58c… → new 7c2c3e4ec0526d07…，key questmap-free-tile-v2-sharedassets1.assets-p79-317763440.z。
- 升级路径：c15 安装态页哈希 == old（clean）→ 直装；legacy keys 79 / values 81 保持不变。
- 结果：manifest sha256 aff2f0668ee8f05b…；patches 24,952，全部被引用；bundle stage 链与 stages.json 未动。

## 4. 安装 + 安装态校验（verify/installed_c16.json）

SETUP_RC=0；545/545 行 new 哈希命中、0 bad；expected_installed 全部一致；未参与文件与 c15 基线逐字节相同；.guild-repaint 仅剩 lock。

## 5. QC 回读（verify/qc_readback_c16.json）

UnityPy 记录 path_id 79（DXT5，2048²，12 mip）→ 读取安装态页 → 解码 → 按 rect 裁剪。mean abs delta 3.5531（stage 期望 3.55，差 0.0031），max 24（期望 24）；crop mean 与 stage readback 完全一致；页 sha 与 stage page_raw_sha_new 一致。图像：qc/QuestMap-MapFreeTile-installed-x4.png、qc/QuestMap-MapFreeTile-installed-vs-src.png。

## 6. 限制 / 未验证项

1. 仅 1 个 tile（MapFreeTile）；其余 3 sprite 未写。
2. 未实机：未启动游戏/窗口，无实机渲染与美术签收。
3. DXT5 有损（页回读 mean abs delta 3.55 vs 源）；深 mip 有 935 B 页级外溢（1×1 等，页面编辑不可避免）。
4. repo payload/Release EXE 未提升、未 commit；是否提升由主代理裁决。
5. manifest 545 行与简报 544 行不一致（必要的新增行，见 §3）。

## 7. 产物

merge_c16.json / installed_c16.json / qc_readback_c16.json / exe_payload_compare_c16.json；EXE release-work16/release/GuildRepaint-Setup.exe；logs/ 全程日志。
