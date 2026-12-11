# 怪物全量重绘（138 非玩家单位）— 暂停存档

> 状态：**用户要求暂停**（2026-12-11 03:40）。本轮未开始新的 GPU 生成、未写 payload、未安装、未改真实游戏目录。
> 断点文件：`F:/dsh-tmp/monster-v2/inventory/PROGRESS.json`；暂停标记：`F:/dsh-tmp/monster-full-paused.flag`。

## 1. 已完成（本轮真实产出）

| 项 | 结果 | 文件 |
|---|---|---|
| 138 单位全量盘点 | **138/138**（127 standard / 2 单页 / 9 结构性缺口），447 个可分配姿势页（278 整页重绘 + 169 逐部件投影），主包可绘制 113 单位/452 概念 | `inventory/inventory-full.json` |
| retail init 导出 | **59/113** 主包单位（DLC 16 单位缺干净 DLC 基线，未导出） | `inventory/export-full.json` + `src/<Unit>/*.png` |
| 提示词 | 22/59（随导出增量；色板取自 retail init，避免臆造生物外形） | `inventory/prompts-full.json` |
| 概念图 | 55 张（13 单位，上一批既有；**本轮新增 0**） | `gen/<Unit>/*-raw.png` |
| stage / applied.bundle | 未改动（仍是 13 单位版，sha256 22dc3736…） | `stage/` |

## 2. 本轮新增脚本

- `scripts/inventory_full.py`：CSV + main/dlc 索引 → 每单位 4 姿势页、行/部件/骨骼、redraw vs project 判定。
- `scripts/export_full.py`：按单位导出 1024² 品红底 init（增量写 JSON，可断点续跑）。
- `scripts/prompts_full.py`：从 retail init 取主色板 + 类别/细分英文描述生成 prompt。
- `scripts/build_order.py` / `write_progress.py`：生成优先级顺序与断点存档。
- 补丁 `gen_monster_v2.py`：`--wait-idle/--max-wait`（GPU 被其他批次占用时排队而非退出）、`unit_pose_tags`（兽类/人形两套姿势词）。

## 3. 未完成 / 限制（如实）

1. **概念图 0/452 新增**：GPU 全程 `queue_running=1`（其他批次占用，显存 4.5 GB 可用但 RAM 仅 ~0.8 GB），单张实测 175 s；即便串行也需要约 22 GPU·小时。
2. **DLC 16 单位**（LightningWolf / WizardKing / GolemBoss 等）无干净 DLC 基线包，需单独阶段链，未纳入。
3. **9 个结构性缺口**：7 个单页多帧（LavaTurtle、ReaperEnemyBoss、EdenNora、MinorEarthElemental、SealedGoddess、LightningElemental、IceElemental）+ 2 个身体取职业图集（DemonicWitchFemale/Male），不能独立重绘。
4. 未做：注册/朝向/投影/回读/逐单位 gate/对比板/64px，均需先有概念图。

## 4. 续跑顺序

`export_full.py`（补齐 113）→ `prompts_full.py` → `gen_monster_v2.py --prompt-file inventory/prompts-full.json --units <gen-order> --wait-idle --resume` → register → orientation → qa gate → project（redraw/project 分流）→ stage + applied → readback + verify → 对比板 + 64px → 报告。

## 5. 第二轮（2026-12-11 18:36–18:57）再暂停

- ComfyUI 18:36 已恢复（GPU GTX 1660S，队列空）；18:38 起与其他 agent 的批量（gen.py/batch7/paperdoll）共享，SDXL 单张 ~175 s，且一次 checkpoint 重载因提交内存不足失败（os error 1455）。
- 本轮完成：**retail init 导出补齐到 113/113 主包单位**、prompts 113 单位、gen 顺序 112 单位；打包/投影**未执行**。
- 本轮新增概念图 **0 张**（我的 2 个已入队 job 在停止时按 prompt_id 取消）；gen 总量仍为 55 张 / 13 单位。
- 新增脚本：`register_full.py`、`pipeline_full.py`（project/readback/gate 全量版）、`cancel_my_jobs.py`；`gen_monster_v2.py` 增加内存门、队列门（--max-queue）、4 次重试。
- 停止原因：团队任务板 task-8 取消 / 用户要求立即停止；未写 payload、未安装、未投影。
