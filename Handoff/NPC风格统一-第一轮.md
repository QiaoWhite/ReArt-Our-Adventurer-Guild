# NPC 风格统一 第一轮（Barret 重画 / Tavi 成年重做 / Fiola Serious 重抠）

状态：部分交付 · PENDING（本地 GPU 排期未到） 2026-12-10 20:4x
范围（lead 更新后）：Misasa 不重做（保留现版）；Barret 全重画（Fiola 风格锚、保留壮硕+红头巾）；Tavi 按原版成年女性（蓝紫发/红橙长裙/抱臂/1:6.5，非 chibi）；Fiola Serious 重抠 + 其余帧边缘巡检；出四人并排 + dialogue mock，等用户确认再打包（本轮未打包、未改 payload、未 commit、未安装、无云端 API）。

## 已完成（真实文件）
1. Fiola Serious 重抠：改用干净母版 npc-art/anime-final/Fiola/Serious-00-doubao.png（本身 alpha 干净、无矩形框）重走 mouth_anchor -> anime_mouth_frames_v2 -> LANCZOS+unsharp 1920：
   npc-style/fiola-frames/Fiola_Serious01-04.png（925x1920，4 帧，差分 0 越界）；对照图 npc-style/fiola-serious-fix.jpg。
   限制：锚点 confidence=low（脸框 [52,22,397,332] 偏宽、下巴 127 触发回退），唇心可能左右偏；需人工看 anchors-fiola.jpg 再定稿。
2. 边框/阴影巡检（477 帧）：npc-style/border-scan.json。透明区饱和残留 = 0 px（去溢色有效）；但“边缘不透明”不能当缺陷判据——注册帧按 alpha bbox 裁切，边缘不透明是构造必然（2401 条边线/259 帧触发）。真正需要复查的是旧 Serious 帧（白矩形+底部阴影，源自旧白底抠图），本轮已用干净母版重建候选。
3. Barret/Tavi 重画管线已挂队列（detached，npc-style/chain3.sh -> chain3.log）：animagine-xl-4.0 832x1216 -> latent 1248x1824（hires 0.42/14 步，26 步 cfg 6.5 clip skip -2，tile VAE 448/48）；每角色两条：t2i（tall adult, 7 heads tall, small head, long legs, detailed cel shading, multiple shading layers, crisp thin lineart）与 Fiola 锚 img2img（Fiola 帧合成色键画布，denoise 0.58）。Tavi prompt 已改 blue purple hair / red orange long dress / arms crossed；Barret 保留 burly + red bandana + green apron（magenta 键）。变体（Barret Sad/Worried、Tavi 9 组）走 i2i denoise 0.5 从母版派生，锁比例/线宽；之后自动 matte_keyed -> despill -> 口型帧 -> 1920 -> frame-plan 对账 -> dialogue-mock-v2/style-compare。

## 未完成 / 阻塞
- 0 张新的 Barret/Tavi 母版：class-batch2-done.flag 至 20:31 仍缺失，ComfyUI 队列被 sibling 长任务占满（20:02=36 -> 20:21=32 -> 20:31=30，约 4.5 min/job），我的 4 个母版 job 排在队尾。paperdoll-refine-done.flag 已于 20:2x 出现。
- 四人并排 + dialogue mock 未生成（缺新 Barret/Tavi 帧）。
- 本地 SDXL 与 Fiola（豆包出图）画质差距仍未实测；若 i2i 表情幅度不足，denoise 提到 0.55-0.6。

## 复跑
bash /f/dsh-tmp/npc-style/chain3.sh（约 15 job，12-20 min 独占 GPU）；Fiola 重抠：python fix_fiola.py。
输出：npc-style/{raw,art,frames,fiola-frames,frame-plan.json,qc.json,dialogue-mock-v2.jpg,style-compare.jpg}

## 范围 v4（20:48 更新）
- Cecilia 不重做（用户保留现有萝莉形象），成年版任务取消；参数已从 gen/post/build_variants 移除。
- 新增 Merchant 重做：蒙面旅商（白狐面+红纹、紫袍、灰围巾、背包、药瓶、提灯），绿幕键；negative 增补 floating red objects / red particles / red clutter / extra props 以清除现版红色漂浮幻觉杂物。2 个 sprite（Mecan_Normal01 / Mecan_Custom01）→ 2 个母版 job（Normal + Custom 姿态）。
- 管线 chain5.sh 已挂队（Barret/Tavi/Merchant 共 6 母版 + 变体 + 后期 + mock）；仍 0 新帧，class-batch2-done.flag 20:48 仍缺失。
- Yu 不在本子代理范围，未触碰。

## 范围 v5（20:49 更新）
- 新增 Yu 重做：成年男性剑客（黑长发+金冠束发、白黑长袍、蓝色流苏、冷峻眉眼、抱臂/执剑），绿幕键，Fiola 锚 日系赛璐璐。
  Yu 的 sprite 契约只有 2 组（Normal 3 帧 / Custom 3 帧，共 6 帧），不是 6 组表情——按契约出 2 个母版 job（Normal 抱臂 + Custom 执剑）+ 1 个 Fiola 锚 i2i 候选；口型帧数随 sprite 数（3），无 01-04。
- 排序：chain5（Barret/Tavi/Merchant）完成后 chain6（Yu）由日志闸门 'ALL5 DONE' 自动接力，再统一 post + mock。
- 说明：期间误杀过一次 chain5 并重启，ComfyUI 队列里残留重复 prompt（约 10 个 job，约 10 分钟 GPU 空转），不影响产物正确性。

## 范围 v6 / chain7（22:00 起，spec-v2）
- 按 Handoff/NPC重绘规格-v2.md 重绘 12 角色：Astrid(微调) Bai Barret Dary Eden Merchant Saintess Seran Tavi Witch WitchAlternate Yu。
- 提示词逐项写死：性别/体型/发色发型/服装/手持或背挂道具/姿势/表情/画风（Fiola 锚：日系赛璐璐、细深暖褐描线、1:6.5）；道具单列，例：Astrid 长弓背身+腰后箭袋、Saintess 金色十字权杖、Seran 银矛（矛头雪花纹）、Merchant 狐面+背包+药瓶+提灯。
- 负向按规格：Bai male/beard、Dary mecha/little boy/female、Eden girl/female chest、Merchant floating red objects/red particles/red clutter、Seran stick between legs、Yu faceless/blank face。
- Dary 更正为**成年男性**（蓝色及肩发、锐利男性五官、蓝色围巾、金色胸甲+皮革包边护肩、蓝色长袖、黑手套、金扣腰带、蓝色开衩战裙），已在其出图前改好。
- 结构：batch7.py 三阶段 masters(12) -> post/boards -> variants(44，i2i denoise 0.5 锁比例) -> post/boards；预算 = 契约 56 组、帧数按 sprite 清单各 1–4 帧。
- 清理：删掉此前被中止链残留的 24+4 个队列任务（它们排在 chain7 前面空耗 GPU），并起 janitor 每 60s 清一次。
- 输出目录 raw7/art7/frames7 + board7-<role>.jpg（原版 vs 本轮 vs Fiola 锚）；旧图不删、不打包。
- 至 22:11 仍无新母版产出（队列前有 4 个 sibling class-batch2 任务，约 4 min/个），完成后再出契约帧与并排图。

## PVC / chain7 停止记录（19:44 用户决策）
- 用户提供完整豆包（Doubao）NPC 资产，NPC 改用豆包版本；本地 chain7 剩余生成终止。
- 已终止：chain7c.sh、batch7.py、finalize7 watcher、supervisor7、janitor；未删除任何既有产物；未打包；未写 PASS。
- 保留现状：raw7/（13 角色 41 组）、art7/（13 角色 21 组）、frames7/（77 帧）、fiola-v4/（37 帧）、board7-*.jpg。
- chain7-done.flag 以 STOPPED / NOT PASS 写出，含逐角色帧数与契约缺口、REJECTED（Fiola 早期坏重画）、stage 路径、限制。
- 终止时 ComfyUI 再次不可达（ConnectionRefused 10061），无新任务提交。
- 早前结论仍有效：Fiola 用零售母版 denoise 0.55 重建的 v4（双手身前交叠、QC 通过）保留在 fiola-v4/，仅作对照。
