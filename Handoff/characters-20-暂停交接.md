# characters-20（豆包 NPC）打包 · 暂停交接（2026-12-11 21:02）

状态：**PAUSED / HANDOVER**（用户要求停止并交 ChatGPT）。未安装、未改 payload/EXE、未 commit；所有中间产物保留。

## 基线
characters-19 安装态未变：manifest 587 行、stages 33（tail bundle-npc-registry-14.json, new 76d3e2fd39eb）、EXE 7b2e1e6f、resS 696b4af5。上一轮失败自动回滚已逐文件恢复（13 个 data 文件 OK）。

## 数据源
F:/dsh-tmp/doubao-npc-v1：10 角色 / 107 帧（Tavi、Saintess 未包含；Merchant/Witch/WitchAlternate/Yu 的 Custom 帧保留旧版）。其自带 stage old=56bdba2b 属于另一条候选链，不能直接装；本流程改为用其帧在 c19 基线重建 stage。

## 已完成 / 失败点
已完成：备份、10 角色 3 批计划、图集扫描、页定位。
失败：04_build c20-01 KeyError 'Barret\r' —— batches.txt CRLF 被 bash read 保留。修复：读取时 tr -d '\r'。
其后步骤（merge/EXE/安装/启动冒烟/gate/板/mock/报告）未执行。

## 交接步骤
1) 修 run_doubao.sh 的 CRLF；2) bash F:/dsh-tmp/release-c20/run_doubao.sh；3) 校验 verify/{merge,installed,smoke}_c20.json + work/gate-report-c20.json + work/boards/npc-roster-c20.jpg + work/dialogue-mock-c20.jpg；4) 失败用 scripts/10_rollback.py 回滚。
详见 F:/dsh-tmp/release-c20/PAUSED-checkpoint.md。
