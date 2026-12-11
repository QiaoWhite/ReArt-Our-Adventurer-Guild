# 物品 I2/I3 + UI 图标 第一轮（智谱 CogView-3-Flash）— 候选 stage PASS

> 子代理 zhipu-icons。2026-12-11 03:2x–19:1x (+08:00)；先被暂停，18:36 恢复执行 post→stage→gate。
> 未开窗口/游戏、未改真实游戏与 repo payload、未 commit；密钥仅内存读取；去水印按用户已给授权（非盈利模组）。

## 0. 结论

| 项 | 结果 |
|---|---|
| 生成 | **300 / 300**（智谱 cogview-3-flash 免费档，4 并发 ~2.5 s/枚，0 元，429 全被重试吸收；另 6 枚二次补跑成功） |
| 去水印 | **300 / 300** plane-fill 成功，残差 ZNCC 0.0–0.04（阈值 0.25） |
| 后处理 | **300** 枚（透明 final 300 + DXT1 零售底板 final-plate 299；1 枚 DXT5 保留 alpha） |
| 候选 stage | **300 行 / 0 skipped**；[items-i23.json](<F:/dsh-tmp/zhipu-icons/stage/stages/items-i23.json>) + 300 补丁 |
| 逐行门 | 哈希 / delta 长度 / 回读（alpha IoU ≥0.99、RGB RMSE ≤22）/ roundtrip **300/300** |
| 邻居 | 3 个 resS 行区间**无自重叠 / 无与其他贴图冲突 / 未越界**（resources 147、sharedassets1 86、sharedassets2 67） |
| 磁盘级 | 副本应用后**新进程**解码比对 **300/300 PASS**（按 asset+path_id 匹配） |
| stage sha256 | `325fda22fa435607ac1af5cf674d388c32f4ee78b2d52abae504e3dfd0fc2857` |
| rows sha256 | `52ba386c68f879621c41904c32594a462b6f8b021ae48facb94df83796b2c945` |
| 安装 | **未安装**；repo payload 未动 |

## 1. 盘点（[inventory-i23.json](<F:/dsh-tmp/zhipu-icons/inventory-i23.json>)）

- 口径：standalone Texture2D 且 sprite rect 覆盖整张贴图、正方形、边长 ∈ {128,256,512}；I2=item 类、I3=skill-status 类；I1 已做的 59 排除。
- **404 候选**（I2 264 + I3 140）> 300 上限 → 选 300（I2 全 264 + I3 36），**104 个 I3 延后**（I3 共 140，只做 36）。
- I2 家族：armor 66 / sword 30 / misc 21 / ring 21 / spear 21 / staff 18 / potion 17 / bow 15 / shield 14 / glove 10 / ore 8 / bomb 8 / dagger 7 / scroll 4 / boot 2 / amulet 1 / axe 1。
- 尺寸：256×128 / 128×113 / 512×59；格式 DXT1 393 / DXT5 11（入选 300 中 DXT5 仅 1）。

## 2. 关键技术点（可复用）

1. **水印**：智谱右下角「AI生成」胶囊。上游 `providers/watermark.py` 检测不稳（ncc 0.5 但 bbox=None → `dewatermark.clean` 直接跳过，等于没去）。新建 [wm2.py](<F:/dsh-tmp/zhipu-icons/wm2.py>)：真实字形模板 + 固定几何搜索 + **二次多项式平面拟合背景填充（plane-fill）**，回读 ZNCC 复核；edge-fill/ring-fill 会留暗带故降为兜底。4x 角落复查：[corners-clean2-4x.png](<F:/dsh-tmp/zhipu-icons/qa/corners-clean2-4x.png>)。
2. **抠图**：items-cloud 的 `matte.py` 会把盔甲/披风内部低对比区**打穿成透明洞**。改用 `bg_alpha`：背景模型差分 + 只把**连到图像边界**的连通域判为背景，封闭区保持不透明（修复前/后：[pilots-final](<F:/dsh-tmp/zhipu-icons/qa/pilots-final.png>) → [pilots-final2](<F:/dsh-tmp/zhipu-icons/qa/pilots-final2.png>)）。
3. **磁盘门踩坑**：首次 disk verify 报 4 枚失败（PoisonBomb/TalkingSword/SpearAttack/CurseOfWeakness），原因是 `resources.assets` 内**同名 Texture2D 重复**（尺寸不同），子进程按名字匹配拿错对象。改按 `(asset, path_id)` 匹配后 **300/300 PASS**；stage 只改 verification 字段，rows 不变（rows_sha 未变）。

## 3. 合成与可读性

| 证据 | 文件 |
|---|---|
| 300 枚 256px 联系表（棋盘底） | [contact-256.png](<F:/dsh-tmp/zhipu-icons/sheets/contact-256.png>) |
| 前 60 枚 64px + 3x 放大（游戏档） | [readable-64-zoom3x.png](<F:/dsh-tmp/zhipu-icons/sheets/readable-64-zoom3x.png>) |
| 与 I1 并排（风格连续性） | [i1-vs-i23.png](<F:/dsh-tmp/zhipu-icons/sheets/i1-vs-i23.png>) |
| 全量指标 | [qc-i23.json](<F:/dsh-tmp/zhipu-icons/logs/qc-i23.json>) |

指标：alpha 覆盖率均值 **0.281**；64px 主体/底板对比度中位 **28.7**；**119 枚 < 22**（深色盔甲/披风压在深灰底板上），另有 33 枚触发阈值。属美术判断项，非机器门失败。

## 4. 进 v1 的前置（重要，不可跳过）

[rebase-report.json](<F:/dsh-tmp/zhipu-icons/stage/rebase-report.json>)：**33 / 300 行**的 stream 区间已存在于 `tools/payload/manifest.json`（此前批次已改过，如 ReboundRing / RingOfMinorAttack / AmuletOfLightningResistance…）。
本 stage 的行是按**零售 clean 副本**算的 old/base，因此：
- **267 行**可直接 clean-append；
- **33 行**必须按 **update-with-legacy** 应用：`patch = xor(installed_bytes, our_new)`、`base_sha = installed_new`（清单在 rebase-report.json 的 `needs_rebase`）。**在已打补丁的客户端上直接当 append 应用会写出花图**。
- 合并行已导出：[merge-append-i23.json](<F:/dsh-tmp/zhipu-icons/stage/merge-append-i23.json>)（300 条，含 base_sha_ok/final_sha_ok 字段）。

## 5. 限制（如实）

1. 104 个 I3 未做（300 上限）；**UI 简单图标/边框未做**——U1 之外全在 SpriteAtlas 页内，需页级合成（U2 路径），本轮直写纹理行不适用（[ui-missing.json](<F:/dsh-tmp/zhipu-icons/ui-missing.json>)：Achievements 22 / BattleStat 9 / FilterWeaponType 27 / ChurchUI 11 / BattleSceneUI 45 / SkillTree 19）。
2. 119 枚 64px 对比度偏低；未做美术总监验收，未实机验证渲染（禁开游戏）。
3. 仅智谱免费档（硅基流动 402 不可用）；风格为"日系平涂"，与 I1 云批次接近但不完全同族。
4. 磁盘级验证是**副本**应用 + 新进程解码，不等于安装器端到端；33 行 rebase 未执行。

## 6. 复现

```bash
cd F:/dsh-tmp/zhipu-icons
python gen.py --limit 300 --workers 4   # 跳过已存在 raw
python post.py --all                    # wm2 去水印 + bg_alpha 抠图 + 底板
python stage_build2.py                  # 行构建 + 逐行/邻居门 + 磁盘验证
python fixdisk.py                       # 按 (asset,path_id) 复验磁盘层
python qc.py && python sheets.py        # 指标 + 联系表
python finalize.py                      # rebase 清单 + flag
```
产物：raw 300 · final 300 · final-plate 299 · stage/patches 300 · [stage-summary.json](<F:/dsh-tmp/zhipu-icons/stage/stage-summary.json>) · flag `F:/dsh-tmp/zhipu-icons-done.flag`（PASS）
