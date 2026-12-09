# GuildRepaint 流水线自动化框架（pipeline/**）

> 目标：把「每张图都要 LLM 介入」改成「脚本编排 + 机械 QA + 仅在异常/里程碑让 LLM 介入」。
> 状态：框架、两条迁移链路、CPU 小任务、报告/flag 已在本机跑通；GPU 链路只做 dry-run（GPU 由怪物 v2 占用）。
> 约束遵守：未启动游戏、未开可见窗口、未使用 GPU（本框架自身 0 秒 GPU）、未改真实游戏、未 git commit；产物只在
> `GuildRepaint/pipeline/**` 与 `F:/dsh-tmp/pipeline/**`。

---

## 0. TL;DR（先看这 8 条）

1. `python pipeline/runner.py --dry-run --batch pipeline/batches/monster-v2.json` → 完整计划（8 任务），exit 0。
2. `python pipeline/runner.py --batch pipeline/batches/scene-split-cpu.json` → CPU 真跑：拆分/重组 + QA + report + done flag，exit 0（约 15–25 秒，0 GPU）。
3. 任何机械失败都会写 `exceptions.json`，report 不写 `done.flag`，只写 `blocked.flag`（含失败原因与哈希）。
4. GPU 任务用 `gate_flag` 显式闸门：monster 生成等 `F:/dsh-tmp/pipeline/gates/monster-v2-go.flag`；场景 ControlNet 等 `F:/dsh-tmp/scene-controlnet-go.flag`。
5. 人工里程碑用 `type:"manual"` + `selection_file` + `exports`：只有 LLM/人写入选择文件后，下游 GPU 任务才可继续。
6. Prompt 不再现场写：`pipeline/prompts/` 有 4 套卡片（monster / scene / character_portrait / ui_item），变量替换后由 `prompt_lib.py` 渲染；monster 生成器已通过 `--prompt-file` 直接消费。
7. LLM 只看最小信息集：`exceptions.json` + `contact_sheet*.png` + `ranking.json`（screen）+ `report.md`；不是 52 张原图、不是全部日志。
8. 机械 QA 通过 ≠ 艺术验收；阈值是筛选线，不是审美判断。

---

## 1. 目录结构

`
GuildRepaint/pipeline/
├── runner.py                  # 声明式任务图执行器（串行/重试/断点/闸门/RAM/超时/报告）
├── qa.py                      # 机械验收：配准/NCC/MAD/alpha IoU/edge/64px + contact sheet
├── report.py                  # status/QA/exceptions → report.md + done.flag / blocked.flag
├── prompt_lib.py              # 提示词卡片渲染与 inventory 导出
├── thresholds.json            # 默认阈值 + 各 stage 覆盖（校准来源写在文件里）
├── prompts/
│   ├── catalog.json           # 4 套 prompt set 的索引与用法
│   ├── monster.json           # 13 单位 × 4 姿势卡片（来自 monster-v2 真实 prompt）
│   ├── scene.json             # 整图/地面-only/酒馆昼景（来自 scene-whole 真实 prompt）
│   ├── character.json         # 头像三层（脸/发/服饰，来自 portrait-gen 真实 prompt）
│   └── ui_item.json           # UI 九宫格/物品图标（来自 ui-gen、item-gen 真实 prompt）
└── batches/
    ├── monster-v2.json              # 迁移链路 1：候选生成→注册→投影→回读（GPU gate）
    ├── scene-ground-controlnet.json # 迁移链路 2：ControlNet A/B→人工选优→ground-only→拆分重组（GPU gate）
    ├── scene-split-cpu.json         # CPU 冒烟：拆分→重组→QA→report/flag（可立即跑）
    └── _template.json               # 新批次模板
`

> 注：`pipeline/providers/**` 由并行子代理 cloud-gen-integration 维护；runner 通过 `type=generate` 接入（默认 mock、无网络/无 key），provider 层文档见 `pipeline/providers/README.md`。

运行态（不提交、可随时删）：

`
F:/dsh-tmp/pipeline/<batch-id>/
├── status.json        # 每个任务的状态/耗时/重试/日志/产物哈希
├── logs/              # 每个任务每次尝试一个 .log
├── plan.json          # 最近一次 dry-run 计划
├── qa/<stage>/        # metrics.json / exceptions.json / contact_sheet*.png / ranking.json
├── report.md
├── done.flag          # JSON，含 report/status/metrics/exceptions/thresholds 的 sha256
└── blocked.flag       # 非 PASS 时的原因（不下发 done.flag）
`

---

## 2. 快速开始

`bash
cd "F:/Program Files/Steam/steamapps/common/Our Adventurer Guild/GuildRepaint"

# 1) 只看计划，不执行任何子进程
python pipeline/runner.py --dry-run --batch pipeline/batches/monster-v2.json

# 2) 真跑 CPU 小任务（拆分→重组→QA→报告/flag）
python pipeline/runner.py --batch pipeline/batches/scene-split-cpu.json --max-hours 1

# 3) 断点续跑（同一 batch sha；输出仍在则复用）
python pipeline/runner.py --batch pipeline/batches/monster-v2.json --resume

# 4) 单独跑 QA
python pipeline/qa.py --stage split_recompose --out F:/dsh-tmp/pipeline/qa/demo \
    --images F:/dsh-tmp/scene-whole/out-r2/recompose_2048.png \
    --ref F:/dsh-tmp/scene-whole/gen/hub-whole-01/candidate-01.png \
    --stage-report F:/dsh-tmp/scene-whole/out-r2/split-report.json

# 5) 云端生图接入 demo（默认全 mock：无网络/无 key/0 费用）
GUILDREPAINT_ALLOW_NETWORK=0 python pipeline/runner.py --batch pipeline/providers/demo-batch.json
`

CLI 选项：

| 选项 | 含义 |
|---|---|
| `--batch` | tasks.json（必填；相对路径按当前 shell 解析，内部转绝对路径） |
| `--dry-run` | 输出完整计划（DAG/命令/闸门/缓存/foreach），写 plan.json，不执行 |
| `--resume` | 复用同 batch sha 的 status.json；只重跑未完成或输出缺失的任务 |
| `--max-hours` | 本次运行墙钟上限；到点后不再启动新任务（exit 6） |
| `--state-dir` | 覆盖运行态目录（默认 `F:/dsh-tmp/pipeline/<batch-id>`） |
| `--no-report` | 跳过 report.py（调试用；正常必须保留） |
| `--quiet` | 少打印 |

退出码：

| 码 | 含义 |
|---|---|
| 0 | PASS（允许 WARN） |
| 1 | 任务失败（非 QA） |
| 2 | QA/验收失败（report 判定 BLOCKED，或 gate 模式 QA 未过） |
| 3 | gate_flag 缺失（GPU/前置未放行） |
| 4 | 等待人工里程碑选择（manual selection 文件缺失/缺 key） |
| 5 | RAM guard 触发（等待后仍高于阈值） |
| 6 | 超过 --max-hours |
| 7 | PARTIAL（带 allow_fail 的任务失败，其余完成） |

---

## 3. tasks.json 字段

任务图是 DAG（runner 检测环与未知 deps，Kahn 拓扑排序）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | str | 唯一任务 id |
| `type` | str | `cmd` / `python` / `shell` / `qa` / `prompt` / `manual` / `noop` / `generate`（providers 层，默认 mock） |
| `script` | str | `python` 任务的脚本路径 |
| `cmd`+`args` | str/list | `cmd`（可执行+参数）、`shell`（整条命令，支持 `>` 重定向） |
| `params` | object | `qa` / `prompt` / `manual` / `noop` 的结构化参数 |
| `deps` | list | 上游任务 id；上游非 ok/cached 时本任务 skipped_upstream |
| `gate_flag` | str/list | 文件闸门；不存在则 blocked_gate，下游全部跳过 |
| `outputs` | list | 成功判定：每个 pattern 至少一个文件（支持 `*` glob）；缺输出算失败 |
| `skip_if_exists` | bool | 输出已在则直接 cached（无需 --resume） |
| `retries` | int | 失败重试次数（默认 0） |
| `timeout_s` | num | 单次尝试超时；到点杀进程树（Windows taskkill /T） |
| `ram_guard` | num/object | 启动前 RAM 闸门：`max_used_frac` / `min_free_gb` / `wait_s` |
| `cwd` / `env` | str/obj | 工作目录 / 额外环境变量 |
| `foreach` | obj | `{glob, limit, allow_empty}`：按文件展开，每 unit 一次命令/重试/日志 |
| `allow_fail` | bool | 失败不阻断（最终 PARTIAL，exit 7） |
| `keep_going_units` | bool | foreach 中某 unit 失败仍继续其余 unit |

路径/变量占位符：`{root}`、`{workspace}`、`{pipeline_dir}`、`{batch_dir}`、`{state_dir}`、`{python}`、
`{item}`/`{stem}`/`{name}`/`{parent}`/`{parent_name}`/`{index}`（foreach 内）。
manual 的 `params.exports` 把 selection 文件字段导出为后续任务变量（例：`{"whole": "whole"}`）。

batch 顶层还支持：`defaults`（cwd/timeout/retries/ram_guard）、`max_hours`、`report`（title/require_pass/limits）。

---

## 4. 机械 QA（qa.py）

### 4.1 指标定义

| 指标 | 定义 | 用途 |
|---|---|---|
| `registration_px` | 配准所需最大整数位移；sprite 用 alpha mask IoU 粗到细搜索，不透明场景用边缘相位相关 | 布局是否漂移 |
| `registration_peak` | 配准置信度：sprite = 最优 alpha IoU；场景 = 相位相关峰值 | 配准是否可信（scene 为 warn_only） |
| `ncc_edge` | Sobel 边缘图 NCC（对齐后） | 结构/构图保留 |
| `ncc_gray` | 灰度 NCC（对齐后） | 明暗关系保留（辅助） |
| `mad` | 可见区 RGB 平均绝对差（0–255）；sprite 只统计双方 alpha>3% 的像素 | 色调/内容漂移 |
| `alpha_iou` | 交付对齐下 alpha>0.5 的 IoU（仅 sprite） | 剪影保留 |
| `edge_energy_ratio` | 候选/参考的 Sobel 均值比 | 过糊/过锐/素描化 |
| `readable64_ncc` / `readable64_lstd` | 缩到 64px 后的 NCC / 亮度标准差 | 小尺寸可读性代理（sprite 类） |
| `size_mismatch` | 候选与参考尺寸不一致（0/1） | 防静默缩放 |

QA 还接受 `--stage-report`（可多次/通配）：把 stage 自己的 JSON 报告展平成点路径做阈值检查，
支持 `match_file` 区分 layout-*.json / qc-*.json / readback.json / split-report.json 等异构报告。

### 4.2 阈值（thresholds.json，已按真实样本校准）

默认阈值（文件内 `metrics`）之外，各 stage 覆盖：

| stage | 关键阈值 | 校准样本/依据 |
|---|---|---|
| `monster_candidate` | reg≤3px；alpha IoU≥0.85；ncc_edge≥0.25；MAD≤45；ee×∈[0.6,2.2]；r64≥0.60；stage: iou_after≥0.80 | Zombie 4 姿势真实候选（2026-12-10 00:24）：IoU 0.916–0.938，ncc 0.290–0.383，MAD 28.3–34.6，ee×1.28–1.74，r64 0.842–0.888 |
| `monster_readback` | reg≤4px；alpha IoU≥0.80；ncc_edge≥0.25；MAD≤55；readback summary/worst_mad_intended≤2.0；每页 changed_frac≥0.002 | **provisional**：单单位 + 历史 readback 契约；正式批次需全量复核 |
| `scene_whole` | reg≤4px；ncc_edge≥0.55；MAD≤6；ee×∈[0.6,1.5]；layout edge_ncc≥0.55、设施≥0.45；qc S∈[0.25,0.35]、V∈[0.40,0.55]、warm≥0.60、cool≤0.20 | 场景方案验收条款 + 已知失败 SDXL 样本（实测 ncc 0.163、MAD 27.8、ee×1.96、reg 37px，必须 FAIL） |
| `scene_ground_only` | edge reduction≥0.30；struct_vs_ring Δ≤0.02；seam≤0.20 | scene-whole 旧批 ground demo（reduction 49.2%、Δ0.007、seam 0.119） |
| `split_recompose` | reg=0；reg peak≥0.50；ncc_edge≥0.97；MAD≤0.50；ee×∈[0.95,1.05]；report: mad_visible≤0.50、edge_band≤4.0、frac_gt8≤0.01、每层 alpha_preserved=true | 本轮 CPU 实跑：reg 0、peak 0.975、ncc 0.9986、MAD 0.0367、ee×1.0001；split-report 259 个展平键 |
| `portrait_processed` | 参考 monster_candidate 的 sprite 阈值（provisional） | 尚未接入真实 portrait 批次，先登记不启用 |

batch 覆盖：在 QA 任务 params 里给 `thresholds_override`（JSON 文件或内联对象），合并顺序
`defaults → 内置 stages[stage] → override → override.stages[stage]`；最终阈值全文写入 metrics.json 供审计。

阈值是**筛选线**：不是艺术评分。已知边界：
- 怪物是 img2img 重画，ncc_edge 天然只有 0.25–0.4（不是 0.8）；MAD 28–35 是预期，不是 bug。
- 整图 A/B 的 palette 阈值来自旧场景合同，风格重画后可能需按新 stage 重标定。
- `readable64` 对场景无意义，scene_whole 已 skip；只用于 sprite/图标/头像。

### 4.3 contact sheet / exceptions / ranking

- `contact_sheet.png`：每行 1 个 pair（candidate / reference / `|diff|×6`）+ 指标 + FAIL 标记；每页最多 14 对，更多自动分页 `contact_sheet_02.png` …。
- `exceptions.json`：**任何 fail 都写**；结构为 `failures[]`（kind/metric/pair/file/value/threshold/detail）+ `warnings[]`。
- `ranking.json`：仅 screen 模式写；advisory 机械分（0.45 edge NCC + 0.20 edge× + 0.20 r64 + 0.15 alpha IoU）。
  **ranking 不是艺术判断**，只用于把 6 张 A/B 缩成 1–2 张让 LLM 看。
- QA 退出码：0 通过/仅警告（screen 恒 0）；2 有失败（gate 模式）；1 运行错误。

---

## 5. 两条迁移链路（均为 dry-run，GPU gate 关闭）

### 5.1 monster-v2.json（8 任务）

`
render-prompts (prompt)  ──> gen (python, gate) ──> register (python) ──> orientation-audit (python)
                                                             └──> candidate-qa (qa, gate)
                                                                       └──> project (python, --apply)
                                                                               └──> readback (python)
                                                                                       └──> readback-qa (qa, gate)
`

- prompt 卡片 → `F:/dsh-tmp/pipeline/monster-v2/prompts/monster-v2-inventory.json`（13 单位 × 4 姿势）
  → `gen_monster_v2.py --prompt-file ...` 直接消费（**已接线**）。
- GPU 闸门：`F:/dsh-tmp/pipeline/gates/monster-v2-go.flag`（本次未存在 → gen blocked_gate，下游 6 个 skipped）。
- CPU 注册/投影/回读沿用 `F:/dsh-tmp/monster-v2/scripts/` 原脚本，本 batch 只编排、不复制。
- 投影产物：`stage/monster-v2-stage.json` + `stage/applied.bundle`；回读写 `qa/readback.json` 与 `qa/after/<unit>/*.png`。
- 真实执行证据（本次）：render-prompts ok（0.1s，生成 13×4 inventory）；gen blocked_gate；pipeline exit 3；写出 blocked.flag，无 done.flag。
- 本次只证明：计划完整、闸门生效、prompt 接线、失败不会误写 done flag。**没有生成/投影任何新图。**

### 5.2 scene-ground-controlnet.json（11 任务）

`
render-whole-prompt ─┐
render-ground-prompt ┤
controlnet-gen (gate) ──> layout-screen (foreach) ─┐
                     └──> palette-screen (foreach) ─┴──> candidate-screen (qa, screen + ranking)
                                                              └──> select (manual, 写 selection)
                                                                      └──> ground-gen (gate)
                                                                              └──> ground-qc
                                                                                      └──> split
                                                                                              └──> split-qa (qa, gate)
`

- A/B 矩阵来自 `scene-whole/spec_controlnet.json`（cn-A..cn-F）；layout 用 `layout_check.py`，palette 用 `qc.py`（shell 重定向落 JSON）。
- `candidate-screen` 是 **screen**：失败只记 exceptions + ranking，不阻断；真正拦截在 split-qa。
- `select` 是 LLM/人里程碑：必须写 `F:/dsh-tmp/pipeline/selection/scene-ground-controlnet.json`，
  至少含 `{"whole": ".../candidate-01.png"}`；并通过 `exports` 把 `{whole}` 传给下游。
- ground-only 走 `hub-ground-only-02`（独立 img2img from 干净 HubBase1），**不走失败整图 inpaint**。
- 本次 dry-run：exit 0；counts = blocked_gate 2、blocked_manual 1、run 2、skipped_upstream 6；未执行任何子进程。
- **prompt 接线（2026-12-10 01:25 完成）**：`gen_controlnet.py --prompt-file {state_dir}/prompts/scene-whole.json`
  直接消费 `render-whole-prompt` 的 `prompt_lib --emit` 输出（schema `guildrepaint.prompts.render/1`），
  找不到时回退 `spec_controlnet.json` 内联 prompt（manifest 标记 fallback）。
  dry-run 证据：生成器 6 任务 PASS（cn-A..F，nodes 21/21/21/21/19/21，hint 路径全存在）；batch dry-run exit 0，11 任务。
  prompt 一致性：negative 完全相同；positive 库为超集（多 `clean lineart`、`warm afternoon sunlight from upper left`）。

### 5.3 scene-split-cpu.json（CPU 冒烟，已真实执行）

`
split-recompose (python) ──> qa-split (qa, gate) ──> report.py ──> report.md + done.flag
`

- 输入：`gen/hub-whole-01/candidate-01.png`（已知失败 SDXL 整图）+ `scene-gen/_old/hub-ground-01-candidate-01.png`。
- split_pipeline.py：20 层反解 + ground-only 替换 + 重组/差异图；首次 14.8s，续跑直接 cached。
- QA：1 对（重组 vs 整图），reg 0、peak 0.974948、ncc_edge 0.998639、MAD 0.036730、ee×1.000113；
  split-report 检查 alpha_preserved=true、mad_visible 0.0367、edge_band 3.64、frac_gt8 0.0016 全部通过 → PASS。
- 产物：`F:/dsh-tmp/pipeline/scene-split-cpu/report.md`、`done.flag`（含 report/status/metrics/exceptions/contact sheet/thresholds 哈希）。
- **这是机制验收，不是美术验收**：输入整图本身是失败样本。

---

## 6. 提示词库

4 套 set，均为真实生产 prompt 的规范化副本（来源写在每个 JSON 的 `source`）：

| set | cards | 变量 | 用途 |
|---|---|---|---|
| `monster` | `monster.unit` | unit, pose | 13 单位 × 4 姿势；可由 `--format inventory` 导出 monster-v2 生成器格式 |
| `scene` | `scene.hub_whole_controlnet` / `scene.hub_ground_only` / `scene.tavern_day` | time_of_day | 整图/地面/酒馆 |
| `character_portrait` | `portrait.face` / `portrait.hair` / `portrait.outfit_body` | skin, hair, hair_color, outfit_subject | 头像三层 |
| `ui_item` | `ui.plate` / `item.icon` | subject, framing, chroma_key | UI 九宫格/物品图标 |

`bash
python pipeline/prompt_lib.py --check              # 校验所有卡片（当前 10 个示例全过）
python pipeline/prompt_lib.py --list               # 索引
python pipeline/prompt_lib.py --render --set monster --card monster.unit --var unit=Zombie --var pose=idle
python pipeline/prompt_lib.py --emit --set monster --card monster.unit \
    --matrix unit=Wolf,Zombie --matrix pose=idle,attack --out F:/dsh-tmp/pipeline/prompts/demo.json
python pipeline/prompt_lib.py --emit --set monster --format inventory --out F:/dsh-tmp/pipeline/prompts/inv.json
`

规则：批次只引用卡片 id + 变量；新资产先在对应 set 加卡片（带 `examples`）再 `--check`；
LLM 只在没有匹配卡片时新增卡片，不在批次里逐张写 prompt。

---

## 7. LLM 介入策略与经济性估算

### 7.1 什么时候还让 LLM 介入

1. **manual 里程碑**：A/B 选优、最终人眼验收——因为机械分不是艺术判断。
2. **exceptions 非空**：QA 失败/警告、阈值临界、stage 报告缺键、配准低置信。
3. **新资产类别**：第一次建 prompt 卡片/阈值。
4. 其余（生成、注册、投影、回读、拆分、重组、报告、flag）全部脚本。

### 7.2 最小信息集（每次介入只看这些）

| 信息 | 路径 | 为什么足够 |
|---|---|---|
| 结论 | `<state>/report.md` 的 §0/§4 | 一屏给出 verdict、失败项、阻断原因 |
| 失败明细 | `<state>/qa/<stage>/exceptions.json` | 只含 fail/warn，不含通过项 |
| 视觉 | `contact_sheet*.png`（≤14 对/页） | candidate/reference/diff + 指标直接叠在图上 |
| 排序 | `<state>/qa/<stage>/ranking.json`（screen） | 把 6 张 A/B 缩成 1–2 张再看 |
| 状态 | `<state>/status.json` 的 summary | 任务成败/耗时/闸门，不看全量日志 |

**不要**把全部原图、全部任务日志、全部 stage 报告塞给 LLM；这些都在磁盘上，失败时才按 exceptions 里的路径查。

### 7.3 估算（基于本机真实资产规模与批次数；非精确 token 计费）

| 环节 | 迁移前（人工/LLM 每批） | 迁移后 | 估算降幅 |
|---|---|---|---|
| prompt 编写 | monster 52 条逐条确认/改写 | 1 张卡 + 13 个 unit 变量，一次 `--check` | **-95%+** |
| 候选评审 | 52 张候选逐张看（通常 2–3 轮） | 1 张 contact sheet 分页（52 对 → 4 页）+ exceptions | 逐图 **-92%**；轮次 **-60~70%** |
| 投影/回读 | 日志 + 每单位合成图人工查（约 2 轮） | 两个 QA gate；只有 exceptions 才看 | **-75%** |
| 场景 A/B | 6 张 + layout/palette 报告逐项看（约 4–5 轮） | 1 张 contact sheet + ranking；选优 1 次 | **-60~70%** |
| 拆分/重组 | 重组图/差异图逐张比对（2–3 轮） | 全机械；PASS 直接 done flag | **-100%** |
| 报告/flag | 手工汇总 + 写 handoff（1 轮） | report.md 自动生成 | **-100%** |
| **整批合计** | monster ≈6–8 轮、scene A/B ≈5–6 轮、split ≈2–3 轮 | monster ≈1–2 轮、scene ≈2 轮、split 0 轮 | **约 -60% ~ -80% 轮次；-90%+ 图像输入** |

保守口径：即使阈值需要每批微调一次，LLM 介入仍从「每张图」降到「每批 1–2 次」。
真正的成本节省来自 **视觉 token**：52 张 1024² 图 ≈ 52 份视觉输入；分页 contact sheet 4 张，
且失败时只补看 exceptions 指向的少数原图。

---

## 8. 如何加一个新批次

1. 复制 `pipeline/batches/_template.json`，改 `id/title/defaults`。
2. 把现有手工步骤拆成任务：**一个可独立失败/重试的步骤 = 一个任务**；给每个任务写 `outputs`（成功判据）。
3. 会碰 GPU/共享资源的任务加 `gate_flag`；会覆盖共享产物的任务加 `skip_if_exists:true`。
4. 需要 LLM 决策的地方只放一个 `manual` 任务：`selection_file` + `required_keys` + `exports`。
5. 每个产图阶段后加一个 `qa` 任务：`stage` + `images` + `ref`（+ `stage-report`）；
   A/B/筛选阶段用 `fail_mode:"screen"`，最终验收用 `fail_mode:"gate"`。
6. `--dry-run` 看计划（命令是否完整、闸门/缓存/foreach 是否符合预期）→ 小样本 CPU 真跑 → 再放 GPU。
7. 报告里写清 `report.limits`：哪些没验证、阈值是否 provisional、是否只是一次工具运行。

完整模板见 `pipeline/batches/_template.json`。

---

## 9. 复现证据（本次实际产物）

| 证据 | 命令/文件 | 实测结果 |
|---|---|---|
| monster dry-run | `python pipeline/runner.py --dry-run --batch pipeline/batches/monster-v2.json` | exit 0；8 任务；counts run=1/blocked_gate=1/skipped_upstream=6 |
| scene dry-run | `... scene-ground-controlnet.json` | exit 0；11 任务；counts blocked_gate=2/blocked_manual=1/run=2/skipped_upstream=6 |
| GPU 闸门真实行为 | `... monster-v2.json --resume` | exit 3；gen blocked_gate；下游 6 skipped；写 blocked.flag，无 done.flag |
| CPU 小任务 | `... scene-split-cpu.json` | exit 0；PASS；QA：reg 0 / peak 0.974948 / ncc_edge 0.998639 / MAD 0.036730 / ee×1.000113 |
| 已知失败样本 | 对 hub-whole-01 vs scene_ref_2048 跑 `scene_whole` gate | exit 2；17 failures / 1 warning；reg 37px、ncc 0.1629、MAD 27.765、ee×1.9629、layout 0.2555、设施 0.0449–0.20；无 done.flag |
| 怪物候选 QA（校准） | Zombie 4 姿势 cand vs src | PASS；alpha IoU 0.916–0.938、ncc 0.290–0.383、MAD 28.3–34.6、r64 0.842–0.888 |
| prompt 库 → 生成器接线 | `gen_monster_v2.py --dry-run --limit 1 --prompt-file F:/dsh-tmp/pipeline/monster-v2/prompts/monster-v2-inventory.json` | jobs=52、nodes=9、0 提交；与 monster-v2 原 prompts-v2.json 对比 style/background/negative/units/pose_tags 全部 SAME |
| framework selftest | foreach + manual exports + shell | exit 0；3 个 foreach unit；`picked=cn-C` 成功导出到下游 shell |
| RAM guard | `ram_guard {max_used_frac:0.01, wait_s:2}` | exit 5，blocked_ram |
| deadline | `--max-hours 0.0002` | exit 6，skipped_deadline |
| 证据日志 | `F:/dsh-tmp/pipeline/evidence/*.log` | dryrun-monster / dryrun-scene / cpu-smoke / monster-gate / qa-fail / framework-selftest |
| CPU 运行态 | `F:/dsh-tmp/pipeline/scene-split-cpu/` | report.md + done.flag + qa/split-recompose/{metrics,exceptions,contact_sheet} |
| 关键哈希 | done.flag 内 | report.md、status.json、metrics.json、exceptions.json、contact_sheet.png、thresholds.json 全部 sha256 |
| 可复现性 | 用 `--state-dir` 换目录重跑同一 CPU batch | split 输出 6 个文件逐字节 SAME（recompose_2048 sha `583606099446`…、split-report sha `bebdff00e268`…）；QA 指标完全相同；report.md 仅时间戳不同 |
| 云端生成接入（mock） | `GUILDREPAINT_ALLOW_NETWORK=0 python pipeline/runner.py --batch pipeline/providers/demo-batch.json` | exit 0；3 任务全部 ok；2 个 screen QA PASS；real CNY 0.0000；report §2.1 自动列出 route/counts/cost，并含 WATERMARK / DEWATERMARKED / FINAL_READY 三列（水印>0 时行尾 ⚠；去水印 provenance 见脚注）；无 done flag 误写 |
| 云端生成失败路径 | scratch batch 故意声明缺失 outputs | exit 1；失败任务 §2.1 仍显示 manifest/route/counts/cost（attach 在失败分支也执行）；report 写 blocked.flag；日志 `F:/dsh-tmp/pipeline/evidence/providers-fail.log` |

---

## 10. 失败 / 限制（不隐瞒）

1. **GPU 链路未真跑**：monster-v2 与 scene A/B 只验证 dry-run + 闸门；GPU 时间全部为 0。真正的生成/投影/回读/ControlNet 结果必须等 lead 释放 GPU 并写 gate flag 后重跑。
2. **scene prompt 接线未完成**：`gen_controlnet.py` 仍读 `spec_controlnet.json`；prompt 库是规范副本，下一步加 `--prompt-file`。
3. **monster_readback / portrait_processed 阈值是 provisional**：前者来自单单位与历史契约，后者尚未接入真实批次。
4. **数值单位**：MAD 为 0–255 灰阶；split-report 内 mad_visible / edge_band 也是 0–255；不要与旧文档的 `/255` 写法混算（旧文档 0.0367 即本框架 0.0367 灰阶）。
5. **contact sheet 每页 14 对**：52 对会分 4 页；LLM 可只被喂失败页 + exceptions。
6. **不写真实游戏、不装包、不 commit**：所有产物在 pipeline 与 F:/dsh-tmp/pipeline；UnityFS stage/applied.bundle 只在 monster 工作区，未安装。
7. **机械 QA 不能替代艺术验收**：已知 ncc/MAD 阈值会把「风格化重画」判成低分；最终仍需人眼/LLM 看 contact sheet。
8. 本框架未启动游戏与可见窗口；未触碰 GPU；对 `Our Adventuring Guild_Data` 与 repo payload 只读。
9. 云端 provider 真调用需要 API key + 显式 `allow_network` 且受预算闸门/台账约束；本次只验证 `force mock`（real CNY 0.0000），真实计费与配额未测。

---

## 11. 下一步迁移清单（按优先级）

### P0（等 GPU 释放后立即做）
1. 写 `F:/dsh-tmp/pipeline/gates/monster-v2-go.flag` → 重跑 monster-v2；用全 13 单位 × 4 姿势的候选分布复核 `monster_candidate` 阈值，失败项按 exceptions 决定重 gen 还是改阈值（改阈值必须记录理由）。
2. 写 `F:/dsh-tmp/scene-controlnet-go.flag` → 跑 scene A/B 6 张；核对 `registration_peak` 在真 ControlNet 候选上的分布（当前 0.08 只是 warn_only 下限）。
3. 人工/LLM 在 `select` 里程碑写 selection；把 ground-only + split/recompose 跑到 split-qa PASS。
4. 把 `gen_controlnet.py` / `gen_whole.py` 接入 `prompt_lib.py --emit`（统一 prompt 源）。

### P1
5. portrait 批次迁移：用 portrait-gen 现有 candidate/final 资产校准 `portrait_processed` 阈值，写 `batches/portrait.json`。
6. UI U1 / 物品 I1 批次：prompt 卡片已有；qa.py 还需九宫格几何校验（textureRect/border、平铺拉伸区）→ 新增 `qa_geometry` 任务类型或适配脚本。
7. NPC 遮罩/口型帧批次：alpha 边带、嘴部锚点、帧间一致性指标；用已有 matte/mouth 脚本包装。
8. readback/报告去重：决定用 pipeline report 还是 `finalize_v2.py` 作为唯一 handoff 源，避免双写。

### P2
9. 场景图集写回（page/rect/BC3）与安装门：需在 QA 后增加 bundle gate + 回读 + 安装/回滚，当前故意不做。
10. 冒险者纸娃娃层、战棋单位蒙皮/换装：资产面大，先做层清单/对齐 QA 再迁移。
11. GPU 队列服务：把手工 gate flag 升级为队列状态（ComfyUI /queue + 单写者租约），pipeline 直接查询。
12. 阈值分布工具：批量跑历史批次生成 ncc/MAD/IoU 分布，辅助定阈值（机器只建议，不自动放宽）。
