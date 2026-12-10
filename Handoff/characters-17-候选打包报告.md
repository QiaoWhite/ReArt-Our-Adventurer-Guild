# characters-17 候选打包报告（怪物 v2 · 重基）

- 结论：**PASS**；主链 19 段，末段 bundle-monsters-17.json。
- 重基：旧链尾 4113a61f（怪物 applied 22d10340）→ 当前 01c6b16c5ad0；新 stage old=01c6b16c5ad0 new=a766fa771cd0，applied 736,707,243 B。
- 方法：对象级（非旧绝对偏移）把旧 applied 中 64 个对象（46 纹理 + 18 Sprite mesh）新字节写入当前 01c6b16c 同 PathID 对象，重排 UnityFS 块表；与 characters-11 阶段 11 个对象零重叠。
- 重基验证：229 regions（228 数据 + 1 头）逐字节差异 100% 落在 64 对象区间内（旧链与新链映射外部字节均 0/0）；64 对象新字节与旧 applied 逐字节一致；反向还原回 01c6b16c5ad0；46 页解码 MAD=0.0。
- 工作区：F:/dsh-tmp/release-c17/work/tools（payload/19 段/patches）；repo payload 未改。
- 打包：Release/GuildRepaint-Setup.exe 675,519,839 B sha=5c6a2787bfed70a381695d81f95625a5237bf895d142212d7273cdf2bbe0a3fd；内嵌核对 PASS（25208 成员，manifest 545 行）。
- 安装：游戏主 bundle 已为 a766fa771cd0；DLC d475241f、sharedassets1/2 等顶层文件哈希与基线一致；545 manifest 行、肖像、chain 连续、.guild-repaint 无残留均 PASS。
- QC 回读（真实游戏文件）：64 对象逐字节一致；8 页解码 MAD=0；skinned mesh 资产 0；AnimationClip 对象 735（结构未动）。
- 限制：**美术为上一版（monster v2，非最新）**；**未实机/未开游戏**，仅静态+安装级+解码级验证；动画结构保留证据为“差异字节仅落在纹理/mesh 对象内、AnimationClip 未触及”的机械证明，非运行期验证。
- 回滚：F:/dsh-tmp/release-c17/backup/（game-main.bundle=01c6b16c、repo-payload、repo-stages.json、c16 EXE）。
- 复现：scripts/01→02→02c→03→04→05；证据 verify/{rebase,installed_c17,exe_payload_c17}.json、logs/。
