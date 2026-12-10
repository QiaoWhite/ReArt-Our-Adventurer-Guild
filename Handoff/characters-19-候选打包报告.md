# characters-19 战棋职业 38 rig 候选打包/安装报告

日期：2026-12-11 00:33:17 · 子代理 release-c19 · 输入：battle-classes-38 候选（22 行 update-existing，legacy 0）
基线：characters-18（manifest 580 行；见 backup/backup-manifest.json）

## 1. 结论
PASS。22 行职业装甲页合并进 manifest 并安装到真实游戏；22/22 安装态回读 = 候选；其余文件不变；repo payload/stages/EXE 已提升；未 commit。

## 2. 合并（c18 基线 → c19）
- manifest：580 → 587 行（替换 15 行 c12 旧行 + 新增 7 行；legacy_versions 92 行不变，新增 legacy 0）
- 22/22 基线范围 sha == stage verify 的 characters-12 流 sha；候选 range sha 全部核对
- patch：22 个 .z（zlib 1269547 B），改动 1260713 B；回环 == 候选；与其他文件/发布 0 重叠
- stages.json 不变：33 段，tail=bundle-npc-registry-14.json
- 预期整文件 resS sha256：696b4af5291c787c897fd56646df87b6e8a4129c97d1c5fd9e8d2bd422120b02

## 3. EXE
- 重建：F:\dsh-tmp\release-c19\release-work19\release\GuildRepaint-Setup.exe
- 872034769 B，sha256=7b2e1e6fa58957b9db8052600175beb0ddb19d10eb7aea3ae8c97b8408346ce0
- 内嵌核对 PASS：35461 members 全匹配，embedded manifest 587 行，embedded stages 一致

## 4. 安装与验收
- SETUP_RC=0；manifest 587 行安装态回读全部匹配
- resources.assets.resS 整文件 sha256=696b4af5291c787c897fd56646df87b6e8a4129c97d1c5fd9e8d2bd422120b02（== 预期，563917968 B）
- 主 bundle 保持 c18 tail=76d3e2fd39eb4a4c9dce74b8014cd4542c3914668df0fb70b0c9ad7281127ff5；sharedassets1.assets / sharedassets1.assets.resS / sharedassets2.assets.resS 不变
- 未触及文件 5/5 不变；.guild-repaint 残留仅 lock
- QC 回读：22 页解码 vs 候选 max diff=0（门）；vs 交付 PNG max diff=150（交付 PNG 是编码前投影目标，差异来自 BC3/alpha，非安装差异）；64px 回读板 qc/pages-readback-64px.png；交付板 qa/board-64px.png 1718x186
- repo 提升：manifest 587 行，EXE sha=7b2e1e6fa58957b9db8052600175beb0ddb19d10eb7aea3ae8c97b8408346ce0，stages sha=bf42110e73423b66393239dca5f846edcc988fa93686cc6dd59332ea188615a0

## 5. 回滚
- 游戏备份 backup/game（5 文件 full copy），repo 备份 backup/repo-payload + repo-stages.json + GuildRepaint-Setup-characters18.exe；回滚脚本 scripts/05_rollback.py（未触发）、日志 logs/05-rollback.log

## 6. 限制（如实）
- 仅职业装甲页（ClassesSpriteAtlas 22 页）；头/发/武器/特效保持空白或零售；未实机运行游戏
- 候选基于 characters-12 页；按 22 行 range 只取 class 变化叠加到 c18 安装态，c13–c18 内容不整文件替换
- 机器 QC（sha/解码/内嵌/整文件预期）不等于视觉验收；64px 板目视仅确认整体观感
