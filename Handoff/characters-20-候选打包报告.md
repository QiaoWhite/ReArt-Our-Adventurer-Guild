# characters-20（豆包 NPC）候选打包报告 · PAUSED

2026-12-11 21:02 · 子代理 release-c20 · **PAUSED / HANDOVER**（用户要求停止交接给 ChatGPT）

本文件由自动 fail 处理器早先写入的 FAIL 报告改写；当前真实状态见：
- F:/dsh-tmp/release-c20/PAUSED-checkpoint.md
- GuildRepaint/Handoff/characters-20-暂停交接.md

基线 characters-19 安装态未变（587 行 / 33 stages / EXE 7b2e1e6f / bundle 76d3e2fd / resS 696b4af5）。
未安装、未重建 EXE、未改 repo payload；回滚已验证通过。
豆包源：F:/dsh-tmp/doubao-npc-v1（10 角色 / 107 帧；Tavi、Saintess 未含）。
阻塞：04_build 因 batches.txt CRLF 报 KeyError 'Barret\r'；修复后重跑 run_doubao.sh 即可继续。
