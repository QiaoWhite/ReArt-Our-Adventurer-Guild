#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GuildRepaint 云端生图接入层（pipeline/providers）.

模块
  base.py          接口契约（Capability/GenerateRequest/GenerateResult/Provider）+ 错误/重试/限速/HTTP/价格
  routing.py       routing.json 解析：asset_class × tier -> fallback 链
  registry.py      provider 注册 + mock 安全闸门（无 key / 未允许联网 = mock）
  client.py        链式编排：fallback、重试、预算闸门、台账
  cost_ledger.py   append-only 成本台账 + 汇总 CLI + BudgetGuard
  mock.py          本地假图（真 PNG，可过 qa.py 机械阈值）
  ark.py / siliconflow.py / modelscope.py / pollinations.py / comfy_local.py   五个适配器
  generate_task.py 任务 CLI（runner type=generate 与手工调用共用）
  selftest.py      无 key 全 mock 自测

入口脚本都会把自己的父目录（pipeline/）插进 sys.path，因此可以直接
    python pipeline/providers/generate_task.py --help
而不用设置 PYTHONPATH。
"""
__version__ = "1.0.0"
__all__ = ["__version__"]
