# pipeline/providers — 云端生图接入层

统一 provider 抽象 + 五个适配器 + 路由 + 成本台账 + QA 接入 + runner 的 type=generate。
完整设计见 [Handoff/云端生图接入设计.md](../../Handoff/云端生图接入设计.md)。

## 默认安全策略

* **没有 key、没有显式联网开关时，一个请求都不会发出去**：所有 provider 被替换成 mock
  （本地 PIL 画假图，能过 qa.py 机械阈值），成本按标称价记账但标记 billing=mock。
* mock 记录**不计入预算**（routing.budget.include_mock=false）。
* comfy-local 只在 `paused=false` 且 GPU 空闲时才可能被提交；超时**不会** /interrupt 别人的任务。

## 快速开始

~~~bash
# 1) 无 key 自测（全 mock，不联网、不占 GPU）
python pipeline/providers/selftest.py

# 2) 看某类资产会被路由到哪、要花多少钱（不起任何调用）
python pipeline/providers/generate_task.py --asset-class character --tier standard \
    --prompt "anime knight portrait" --out-dir F:/dsh-tmp/providers/dry --dry-run

# 3) 真跑（需要 key + allow-network）
python pipeline/providers/generate_task.py --task-file my-task.json --allow-network

# 4) 成本汇总（免费额度用 real-free 区分）
python pipeline/providers/cost_ledger.py summary --by provider,model,asset_class --budget 0

# 5) 检测 / 去除 AI生成 水印（去水印需用户授权；默认不在生成流程里自动启用）
python pipeline/providers/watermark.py --image path/to/img.png --json
python pipeline/providers/dewatermark.py --image path/to/img.png --json

# 6) runner 集成示例（默认 mock）
python pipeline/runner.py --batch pipeline/providers/demo-batch.json --dry-run
~~~

## 文件

| 文件 | 作用 |
|---|---|
| base.py | Capability/GenerateRequest/GenerateResult/Provider + 错误/重试/限速/HTTP/价格 |
| mock.py | 无 key 时的安全替身（真 PNG，带 seed / provider 标签） |
| ark.py / siliconflow.py / modelscope.py / pollinations.py / comfy_local.py | 五个适配器 |
| zhipu.py | 智谱 CogView-3-Flash（免费档，带「AI生成」水印；仅草稿/候选） |
| watermark.py | 水印检测（右下角胶囊几何 + 模板 NCC，平坦区数值保护）；--make-template 重建签名 |
| dewatermark.py | 去水印（用户授权；edge-fill 优先、尺寸不变，回读确认才落盘；带 CLI） |
| registry.py | provider 注册 + mock 闸门 + 按 step.model 取实例 |
| routing.py | routing.json 解析：asset_class × tier -> fallback 链 |
| client.py | 链式编排：fallback、重试、预算闸门、记账 |
| cost_ledger.py | append-only 台账 + 汇总 CLI + BudgetGuard |
| generate_task.py | 任务 CLI（runner 与手工共用），内含 qa.py 调用与 manifest |
| selftest.py | 14 项无 key 自测（含 zhipu 免费草稿、水印检测、去水印） |
| pricing.json / providers.json / routing.json | 价格假设 / provider 运行时配置 / 路由与预算 |
| watermark_template.png/.json | 水印签名（从真实带水印产出裁出，仅用于检测） |
| workflows/txt2img_sdxl.json | comfy-local 的 txt2img 模板（占位符替换） |
| demo-batch.json | runner 集成示例（prompt 库 -> generate -> QA -> report） |
| cost_ledger.jsonl | 实际调用台账（append-only） |
