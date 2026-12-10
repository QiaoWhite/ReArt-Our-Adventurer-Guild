# characters-16 独立验收
- 2026-12-10 13:29–13:40 +08；verify-c16 只读验收（未改安装态/仓库、未开窗口/游戏）。
- 对象：repo tools/payload 24,977 文件 / 661,805,944 B，agg e3862510…，manifest 545 行 aff2f066…；Release EXE 670,221,598 B / 8c1752f9…；真实安装态。
## 结论：PASS（技术验收）
1) manifest 545/545 行 forward+reverse、安装态回读 545/545、bad 0；重复/重叠/越界 0；patch 24,952 全引用，missing 0 / unused 0（=545 manifest + 21 个 stage 区段 + 2 个 legacy 兜底；仅按 manifest 直引会误报 24,407）。结构（stage 主链 18 段、DLC 3 段）连续，末段哈希=安装态 bundle。
2) EXE：25,972 members；24,978 期望（24,977 payload + stages）逐文件 checked 24,978，missing/mismatch/extras 0；内嵌 manifest 545 行与 repo 逐字节一致（aff2f066…），stages 一致。
3) 安装态：sharedassets1.assets.resS 46a3dd2c、sharedassets2.assets 69ef2bf9、主 bundle 01c6b16c、DLC d475241f 全中；10/10 文件哈希一致；QuestMap row off 317,763,440 size 5,592,432：old 001d51f4 → new 7c2c3e4e，安装态页命中。
4) 升级模拟：c15 备份流 1df8911b + QuestMap 页补丁 → 拼接 46a3dd2c（=当前安装态）。回滚：06_rollback_c15.py 存在，备份齐（c15 EXE 2cad0443、manifest c40ece69/544 行、stages da037c1b、流 1df8911b），legacy 未变。
5) 差异/风险：repo 已提升 c16（promote_c16.py + auto checkpoint 21d0df35；Release/*.exe gitignored），候选报告"repo 未提升"已过期；未实机渲染/美术签收；DXT5 有损（release 页级 mean 3.55，未复跑解码）；manifest 544→545 与简报 544 不符（新增页行必要）。
- 证据：F:/dsh-tmp/release-c16/verify-independent/{verify_c16_independent.json,run.log,final_summary.json}