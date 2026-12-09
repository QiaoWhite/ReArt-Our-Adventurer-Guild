# pipeline/agents — A 纪律模式

- `BATCH-AGENT.md`：批次执行代理的固定 prompt 模板（复制并填占位符）。
- 每批 1 个新 session agent，只在启动与验收两个检查点让 LLM 介入；
- 其余由 runner/qa/report 脚本完成；
- 详细纪律见 `Handoff/LLM-A纪律模式-2026-12-10.md`。
