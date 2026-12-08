# NPC 遮罩修复 · 落地第一轮

2026-12-09 · 子任务【NPC 遮罩修复批量落地 + 阶段候选】· 全部 CPU，零 GPU 提交，零可见窗口，未写真实游戏目录，未 git commit

上游依据：`Handoff/NPC抠图修复-第一轮.md`（根因与样板）、`Handoff/DeepSeek-Harness-接手入口-2026-12-08.md` §2、`Handoff/NPC抠图与局部修复.md`。本轮的活：把第一轮的样板管线做成可交付的工具（`tools/matte_v2.py`），对 `F:/dsh-tmp/npc-art/anime-new` 全部 130 张重跑并审计，对确认可修的角色按「原生分辨率修遮罩 → 再放大 → 真实唇位出帧」重建，最后在独立副本上构建 `characters-10-fix` 阶段候选并验证。**没有 promote、没有安装。**

> 状态提示：文中 §3 的 130 张审计数字来自修复前的一版 `matte_v2`（键色直方图存在碰撞缺陷，已定位并修复，见 §3.5）。修复只影响 10 张图的键色估计，4 个重建角色的母版与帧不受影响（key 未变、fg 百分比逐位一致）。审计重跑因内存告急暂停，恢复命令见 §10 与 `F:/dsh-tmp/npc-rebuild/STATE.md`。

---

## 0. 结论速览

| 项 | 结果 | 证据 |
|---|---|---|
| `tools/matte_v2.py` | 新增，旧函数一行未改（`matte_keyed` / `anime_frames_keyed` / `anime_mouth_frames` 保持原样） | `GuildRepaint/tools/matte_v2.py` |
| 130 张重跑 | 130/130 成功，0 失败，267 s（≈2.05 s/张，含 rembg 1.1–1.3 s） | `F:/dsh-tmp/npc-rebuild/matte-report.json` |
| 审计判定 | **显著改善 72 / 不变 45 / 需人审 13**（旧遮罩 126/130 逐字节复现） | `npc-rebuild/audit/metrics.json` |
| 恢复量 | 内部前景 **+2,033,746 px**（分割概率确认），封闭孔累计 **−3,520,151 px** | 同上 |
| 原像素保留 | 130/130 张 `alpha==255` 像素 RGB 改动 **0** | `metrics.json:new.opaque_rgb_changed` 全为 0 |
| 重建 | Eden 6 组 / Luana 5 组 / Barret 3 组 / Yu 2 组 = **16 组 63 帧**，母版内容高 2030 | `F:/dsh-tmp/anime-frames-fix/frame-plan.json` |
| 口型 | 16 组全部用测量唇位，组内两两差异 **0 px 落在唇框外**，帧唯一 | `frame-validation.json` |
| 阶段候选 | `bundle-characters-10-fix`：**4113a61f… → 01c6b16c…**，1675 regions / 11 张纹理页 / 26 MB patch | `F:/dsh-tmp/char-work-10fix/payload/bundle-characters-10-fix.json` |
| 阶段验证 | `verify_bundle.verify` 正向重建 + 逐对象回读 + 反向还原 **PASS** | §6.1 |
| 未完成 | 实装精灵回读对比（内存不足被杀）、审计重跑、控制组精灵比对 | §7、§10 |

一句话：**遮罩层的问题已经可以批量修，修好的 4 个角色能做成可回滚的阶段候选；但"修好的图在游戏里长什么样"这一条证据还缺（回读对比被内存中断），13 张需要人眼裁决，Tavi/Misasa 仍然要美术返工。**

---

## 1. 环境与基线

```
OS      Windows, 工作目录 F:/Program Files/Steam/steamapps/common/Our Adventurer Guild
Python  3.12.10 · numpy 2.5.5 · scipy 1.18.1 · Pillow 12.3.0（项目 python，未装 rembg）
隔离    F:/dsh-tmp/npc-fix/venv-rembg（rembg 2.0.89 + onnxruntime 1.32.0 CPU + pymatting）
GPU     继续暂停。本轮 0 次 ComfyUI 提交
窗口    无可见窗口、无浏览器、无游戏进程
写盘    全部在 F:/dsh-tmp；真实游戏目录只读（game09/game10fix 都是副本）
```

基线：`F:/dsh-tmp/game09` 的主 bundle 哈希 `4113a61f4b98c953d1d4a602f5af875aa3a0acc2f81d41bf7e5cd82ab1c5ca90`，即 characters-10（10a–10d 已应用）的链尾；`F:/dsh-tmp/char-work-10/payload` 的链与 manifest（488 行）作为 payload 基线，按硬链接 + JSON 实拷贝复制到 `F:/dsh-tmp/char-work-10fix`（722 MB，21,885 个 patch 硬链接）。

---

## 2. `tools/matte_v2.py`：算法与证据

### 2.1 与旧管线的三处硬差异

| 旧管线（`matte_keyed`） | `matte_v2` |
|---|---|
| `near_white = min>226 & spread<26` 直接进背景候选，且 `distance < 0.75·tol` **无条件删** | **没有**任何全图颜色删除。白色像素按「轮廓内部 + 高亮低饱和」登记为 `white_core`，一律 `alpha=255` 且 RGB 原样；色键证据对它们**禁止投否决票** |
| despill 用 4 px 膨胀带，把袍内像素也改写（Eden 旧件 9,997 px） | 去染只作用在 `0<alpha<255` **且**落在轮廓 `band`（默认 6 px）内的像素，并按两色混合模型反解出的 F 写回；`alpha==255` 的像素逐字节不动（脚本自证） |
| 保留矩形白框（Luana）并把整页当人物 | 白框按「白色 + 笔画宽度 ≤ 6 px + 连续长度 ≥ 30% 画幅 + 轴对齐」检测，再按人物膨胀 3 px 截断，作为额外背景强证据；**不删白甲白靴** |

### 2.2 处理流程

1. **键色估计**：边框环 4 px → 每通道 16 桶的三维众数 → 众数邻域中位色；同时给出 `mad`（边框环离散度）与众数占比。
   **可信门**：占比 ≥ 0.18 且 `mad` ≤ 60 才允许色键在轮廓内投否决票；否则只保留"轮廓外即背景"这条几何判定，混合带直接用分割概率过渡（避免像 Emily/Sad 那样被错误的键色否决掉 10 万像素）。
2. **轮廓**：`rembg isnet-anime`（隔离 venv，会话复用）概率 ≥128；不填洞（封闭发缝必须能透）。
3. **混合带**：轮廓内 6 px ∪ 轮廓外 6 px；只在这里解 `C = a·F + (1−a)·B`，`B`=键色，`F`=最近永久前景色，残差 >55 退回分割结论。
4. **去染**：`F = (C − (1−a)B)/a`，仅 `0<a<255` 且带内；`alpha==255` 不变。
5. **审计**：封闭孔、`alpha==255` RGB 改动、可见区近键色像素、软边像素、白衣保留/丢弃数，全部写进每张图的 stats。

### 2.3 四个样板的实测（本轮复跑，非引用第一轮）

| 样板 | 键色 / mad | 新前景占比 | 白色像素保留 | 白框 | 封闭孔 | `alpha==255` RGB 改动 |
|---|---|---|---|---|---|---|
| Eden/Worried | (101,243,181) / 3.0 | **43.199%**（旧 35.04%） | 201,283 保留，丢弃 **0** | 无 | 3（最大 241 px） | **0** |
| Luana/Angry | (44,140,134) / 3.0 | **19.50%**（旧 25.97%） | 41,068 保留（其余 14,895 是框线，在轮廓外） | 检出 13,808 px，清 13,783（人物保护区内留 25） | 5（最大 1,981 px，发缝） | **0** |
| Barret/Normal | (139,215,136) / 3.0 | **27.679%** | 10,312 保留，丢弃 0 | 无 | 0 | **0** |
| Yu/Normal | (101,209,180) / 2.0 | **24.031%** | 56,865 保留，丢弃 0 | 无 | 6（最大 323 px，脸完整） | **0** |

Luana 的白框检测与第一轮独立实现（`frame_removal.py`）**在 13,808 px 上完全一致**，可视为交叉验证。

### 2.4 rembg 实测（可选证据，非硬依赖）

| 项 | 值 |
|---|---|
| 模型 / 环境 | rembg 2.0.89 · isnet-anime · onnxruntime CPU 1.32.0 · 隔离 venv |
| 会话建立 | 0.5–5.4 s（进程内复用；本轮 130 张共用 1 个会话） |
| 单张 832×1216 | **1.07–1.30 s** |
| 130 张批处理 | 267 s（≈2.05 s/张，含 PNG 落盘与统计） |
| 质量 | Eden 两脚之间的背景块被它误判为人物（`contour_veto_px`=11,394 由色键拓扑纠正）；浅色发辫与白袍没有系统性漏判 |
| 缓存 | `--prob-dir` 把概率图落成 PNG，重跑时省掉推理（实测 4 张 8→2 s） |

概率图缓存在 `F:/dsh-tmp/npc-rebuild/prob/`，可复算、可直接喂给第三方脚本。

---

## 3. 130 张审计（`F:/dsh-tmp/npc-art/anime-new`）

### 3.1 审计方法

- **旧遮罩**：不是读 `anime-new-matted` 就当基准，而是把 `matte_keyed` 的 mask/despill 逐行复刻到**原坐标系**（旧函数只返回裁切图），再与已存 PNG 逐字节核对。**130 张里 126 张逐字节相同**；4 张 Elan（Normal/Sad/Smiling/Worried）对不上——说明这 4 张的 raw 与 matted 不是同一版（后续重抠过或 raw 被覆盖过），它们的审计结论只作参考，下面 §3.6 单列。
- **新遮罩**：`matte_v2` 输出（原坐标系、未裁切）。
- **归因**：丢掉的像素若「离边界 ≥3 px」且 `rembg 概率 ≥200` 才算**真丢失**；概率 <100 的算旧遮罩背景残留（那是改善）。边带 1–3 px 的增减只是硬边/软边差异，一律不计。
- 判定优先级：需人审 > 显著改善 > 不变。

### 3.2 总量

| 指标 | 值 |
|---|---|
| 张数 | 130（24 角色 × 3–11 姿势） |
| 显著改善 / 不变 / 需人审 | **72 / 45 / 13** |
| 内部前景恢复（分割确认） | **+2,033,746 px** |
| 封闭孔总减少 | **−3,520,151 px** |
| `alpha==255` 像素 RGB 改动 | **0 张有改动**（130/130 为 0） |
| 白衣像素（近白低饱和）净变化 | Seran +35–57k/张、Saintess +45–50k/张、Eden +80k、Majika +3.7k… |

### 3.3 显著改善 Top（按内部前景恢复排序）

| 角色/姿势 | 旧前景 → 新前景 | 内部前景恢复 | 白衣 | 说明 |
|---|---|---|---|---|
| Seran/Sad | 24.13 → 48.37% | 250,377 px | 15,487 → 72,804 | 旧件把整片浅色披风当背景删掉 |
| Seran/Smiling | 26.46 → 48.65% | 229,612 px | 34,353 → 71,504 | 封闭孔同时减少 141,458 px |
| Seran/Normal | 26.16 → 48.23% | 228,631 px | 29,761 → 73,480 | — |
| Seran/Surprised | 22.01 → 44.00% | 214,775 px | 6,237 → 91,237 | — |
| Saintess/DrunkenHappy | 85.19 → 94.71% | 141,810 px | 34,266 → 70,687 | 旧件前景 85% 本身异常（背景未清） |
| Saintess/Normal | 73.97 → 69.22% | 65,329 px | 13,799 → 59,671 | 旧件把整块彩窗背景当人物（见 §9 证据） |
| Saintess/Confident | 75.25 → 57.39% | 63,917 px | 14,730 → 62,793 | 同上 |
| Eden/Sad | 39.10 → 41.27% | 30,049 px | 110,150 → 127,728 | 第一轮只做了 Worried，本轮补齐 Eden 全 6 组 |

### 3.4 需人审 13 张

| 角色/姿势 | 触发原因 | 判断 |
|---|---|---|
| Emily/Sad | 内部前景被删 104,736 px | **键色估计缺陷**（见 §3.5），修复后应用正确键色，属待重跑项 |
| Merchant/Normal | 内部前景被删 388 px；旧前景 70.23% | 旧件根本没抠掉灯笼背景，新件正确；388 px 是边角，重跑后复核 |
| Saintess/DrunkenSmiling | 内部前景被删 538 px | 538 px 量级，需人眼 |
| Eden/Worried、Nora/Happy、Nora/Worried | 底部近白像素 +13k / +3.2k / +3.6k | 是**白袍下摆**还是地面光晕，需人眼（第一轮登记过同项） |
| Alissa/Normal、Alissa/Crying、Falken/Normal、Falken/Eyeroll、Hopi/Happy、Nora/Sad、Tsuki/Sad | 新最大封闭孔比旧大（6290>897、17909>17321、20724>20273、31600>31188…） | 多数是腿间/披风内应透的窗；Alissa/Normal 897→6290 需要看一眼 |

### 3.5 本轮抓到的工具缺陷（已修）：键色众数直方图碰撞

第一版 `estimate_key` 用 `q0*64+q1*8+q2` 编码 16 桶/通道的三维众数，**编码空间只有 8 桶**，不同颜色会撞到同一个 key，导致众数里混进异色像素，中位色被拉偏。实测 10 张图键色偏离 >12（Emily/Sad 从绿色 (38,181,121) 被估成暗蓝 (47,78,124)，直接触发 105,382 px 的轮廓内否决；Saintess 9 张、Merchant/Normal 各偏一档）。

修复两件事：
1. 编码改成 `(q0·nbin + q1)·nbin + q2`，`nbin=256/bin_size`，真正 16³；
2. 增加**键色可信门**：`share ≥ 0.18 且 mad ≤ 60` 才允许否决；否则只用几何（轮廓外即背景）+ 分割概率过渡。

影响面：`key_impact.json` 记录 130 张的新旧键色对比——**10 张键色改变，11 张现在关闭否决**（Saintess 10 张 + Tsuki/Smiling，它们的背景是彩窗/光环，本来就不该用色键）。Eden/Luana/Barret/Yu 四人的键色未变（mad 2–3），因此**已重建的 16 组母版与 63 帧不受此修复影响**（fg 百分比逐位一致：43.199/19.50/27.679/24.031）。

### 3.6 Elan 的 4 张复现失败（登记，不藏）

`Elan/Normal|Sad|Smiling|Worried` 的已存 matted 无法用当前 raw + `--key-tolerance 80` 复现（逐字节不等）。可能是这批后来单独 rematte 过，或 raw 被新版覆盖。它们的"旧 vs 新"审计数字只作趋势参考；若要把 Elan 纳入下一批交付，需先确认 raw 与 matted 的版本对应关系。

---

## 4. 重建：原生分辨率修遮罩 → 再放大 → 真实唇位出帧

### 4.1 顺序（这是本轮的方法论交付）

旧链：`1× matte（带缺陷）→ 2K 放大（缺陷放大 2.5–4×）→ 帧`。
新链：`1× matte_v2（干净）→ 内容高 2030（Lanczos + unsharp，仅一次）→ 唇位测量 → 出帧`。

母版：`F:/dsh-tmp/anime-fix-art/<角色>/<姿势>.png`（16 张，2030 高，宽 763–1245）。
帧：`F:/dsh-tmp/anime-frames-fix/<角色>/<Sprite>.png`（63 张）+ `frame-plan.json` + `frame-validation.json`。

### 4.2 覆盖

| 角色 | 组 | 帧 | 图集 | 容器 |
|---|---|---|---|---|
| Eden | Eyeroll / Happy / Normal / Sad / Smiling / Worried | 24 | Eden_SpriteAtlas | main-bundle |
| Luana | Angry / Happy / Normal / Sad / Smiling | 19 | Luana_SpriteAtlas | main-bundle |
| Barret | Normal / Sad / Worried | 14 | Barret_SpriteAtlas | main-bundle（对照组，管线不动干净图） |
| Yu | Custom / Normal | 6 | Yu_SpriteAtlas | main-bundle **和** top:sharedassets1.assets（两容器同名图集） |

### 4.3 唇位测量（`tools/mouth_anchor.py`）

旧 `anime_mouth_frames.py` 把嘴画在**画布固定比例** `(0.50 w, 0.135 h)`（`face_box()` 是死代码），Tavi 实测真实口型差分中心在 `(0.50 w, 0.178 h)` —— 嘴被画在头饰上。

新测量链（母版坐标，存 `art/anchors.json`）：
1. 肤色连通块只在**画幅上部 32%** 找（第一版取了 45%，Barret 的手被当成脸，face_box 落在 y505–711 的胸腹）；
2. 按面积 + 长宽比 + 靠中轴打分选块；用最宽行的连续 run（间隔 <15% 脸宽的分段合并）把并进来的手/肩裁掉；
3. **下颌**用逐行宽度剖面切脖（宽度跌破 0.55×峰值的行为下巴），避免把脖子算进脸高；
4. 眼线 = 下巴以上、脸框 18–62% 高度带里暗像素重心；
5. 唇心 = 眼线 + 0.55×(下巴−眼线)，唇宽 = 眼线处脸宽 × 0.18；
6. **真实唇像素精修**：在下半脸找暗色/偏红像素带，若其中心落在比例估计 ±0.30×跨度内就采用（4 组采用：Eden/Happy、Eden/Smiling、Barret/Sad、Barret/Worried），否则保留比例值并登记。

结果：**16/16 有锚点，15 high / 1 low**（Barret/Normal 头高只占画幅 4.7%，自动判 low，交人工看一眼；`anchors-zoom.jpg` 里它的十字仍落在胡须下的唇位）。没有一张走到 `failed` 回退分支，但回退分支与"待人工确认偏移"字段已经实装（`pending_human`、`notes`），供后续角色使用。

### 4.4 帧生成（`tools/anime_mouth_frames_v2.py`）

- 复用旧 `draw_mouth` 的嘴形绘制（不改旧文件），只把坐标换成锚点；
- **不做 `clean_bottom_shadow`**：那是与 `matte_keyed:near_white` 同类的"贴底边的白色就删"规则，会误删白靴（第一轮 §12.8 登记的下一轮必改项，本轮在 v2 里绕开）；地面白影由遮罩阶段处理；
- 每组只用一张母版，整组共用同一 Alpha 与变换；
- **差分验收**：组内两两差异必须 100% 落在唇框（外扩 2 px）内 —— 16/16 组 **0 px 越界**，且每组帧互不相同（`unique=true`）。

---

## 5. 阶段候选 `characters-10-fix`

| 项 | 值 |
|---|---|
| 阶段文件 | `F:/dsh-tmp/char-work-10fix/payload/bundle-characters-10-fix.json`（338,354 B） |
| 输入基包 | `4113a61f4b98c953d1d4a602f5af875aa3a0acc2f81d41bf7e5cd82ab1c5ca90`（characters-10 链尾，game09 实测一致） |
| 新包哈希 | `01c6b16c5ad01415f05b37d28d2334d8ac3cd10f9e81af8f3146dc82978a4550` |
| 变化对象 | **11** 个，全部是纹理页：Eden 3 页、Luana 4 页、Barret 3 页、Yu 1 页；**没有改任何 Sprite/Mesh 对象**（这批精灵的网格早前批次已重建为矩形） |
| regions | 1675（old 22,482,415 B → new 22,317,424 B，包体略缩） |
| patch | 1675 个 `.z`，合计 **26 MB** |
| 顶层资产 | `Yu_SpriteAtlas` 在 `sharedassets1.assets` 里还有一份：**manifest 第 377 行**（`sharedassets1.assets.resS` @147,282,080）的 `sha_new` 被更新（`c7ae08fa→cebae65a`），行数仍 488。即 **这个候选不是纯 bundle 阶段，还带 1 条顶层回写行** |
| 构建器 | `tools/char_build.py`（未改），workspace = `char-work-10fix`，game = `game10fix` |
| 状态 | **未 promote、未登记进 `tools/stages.json`、未安装**。`char-work-10fix/stages.json` 里已追加该阶段，仅本地副本 |

---

## 6. 验证结果

### 6.1 阶段正/反向（`verify_bundle.verify`，origin=game09 基包）

```
old 4113a61f4b98c953 == base bundle 4113a61f4b98c953   match True
new 01c6b16c5ad01415 == built bundle 01c6b16c5ad01415  match True
VERIFY forward+readback+reverse: PASS 01c6b16c5ad01415
```

即：从基包正向重建 → 逐对象 sha256 回读 11 个对象全部通过 → 反向还原回 `4113a61f…`。这条覆盖了"阶段可逆、字节可核"。

### 6.2 变化范围

- 11 张纹理页全部属于 4 个目标图集，**没有其它图集/对象被写**（对象名列表见 `verify_fix_stage.py` 输出）。
- 顶层只有 1 行（Yu），且是同一 offset 的原地更新，没有新增行、没有动别的角色。

### 6.3 实装回读对比（**未完成**）

`readback_compare.py` 需要从 game09 / game10fix 各解码 4 张 4096² DXT5 页（峰值 1.5–2.5 GB），**因内存告急被 SIGTERM（exit 15）**，没有产出 `readback.json`。所以"这 63 个精灵变了、其它没变"目前只有**对象级**证据（§6.1/6.2），**还没有像素级证据**。恢复后第一条就跑它（命令见 §10）。

---

## 7. 失败与待人工

| # | 项 | 状态 | 处理 |
|---|---|---|---|
| 1 | 实装精灵回读对比 | 未完成（内存） | 恢复后跑 `readback_compare.py` |
| 2 | 130 张审计重跑 | 未完成（工具已修） | 恢复后重跑 matte_v2 + audit + relabel |
| 3 | 4 角色母版字节一致性 | 逻辑推断 + fg% 一致，未逐字节 | 恢复后 40 秒可验 |
| 4 | Emily/Sad 104,736 px 误删 | 已定位为键色缺陷并修复 | 重跑后应转为显著改善 |
| 5 | Elan 4 张 raw/matted 不同版 | 登记 | 需版本追溯 |
| 6 | 13 张需人眼（底部白影/封闭孔变大/538 px 级） | 已出四联对比图 | 人工裁决，不阻断其它角色 |
| 7 | Barret/Normal 锚点 low | 已肉眼确认落在唇位 | 人工一眼即可 |
| 8 | 开口表情的母版（Eden/Happy、Luana/Happy） | 合成嘴画在已张开的嘴内 | 严格做法需为该组单独出闭嘴母版（要 GPU/美术），本轮先保证位置正确 |
| 9 | Tavi / Misasa | 造型漂移，非遮罩 | 见 §8 |
| 10 | 未做**游戏内实机**验证 | 本机不抢焦点 | 需要非抢焦点截图或后续实机 |

---

## 8. 需美术返工的项（本轮不动）

| 角色 | 问题 | 需要什么 |
|---|---|---|
| **Tavi** | Normal 与 Happy 是**两套设计**（星形头饰+长袍 vs 花朵头饰+短裙）；组内 02/04 帧与首帧差 87k–101k px（两套底图） | 重生成一套母版（GPU），或整组改画；另需为每姿势定唇位（本轮工具已能测，但母版先要统一） |
| **Misasa** | 发色/发式/服装/比例全变（同画布下头宽小 45%，腰臀比 0.485）；透明区残留洋红 RGB 6,402 px | 重做立绘（GPU/美术）；透明区 RGB 清洗可随重做一起 |
| **Yu** | 本轮只修了遮罩层（脸已完整），造型是否沿用需美术确认 | 美术决策 |
| Seran / Saintess | 旧遮罩把披风/彩窗背景整片当人物，本轮已修；但两角色的浅色大面积仍需人眼确认不是背景残留 | 人眼 |

---

## 9. 证据图索引

| 文件 | 内容 |
|---|---|
| `npc-rebuild/audit/sheet-all.jpg` | 130 张新遮罩缩略图索引（+ / ? 标记改善与待审） |
| `npc-rebuild/audit/sheet-improved-01..06.jpg` | 72 张显著改善的四联：原图 / 旧遮罩深底 / 新遮罩深底 / 差异（绿=恢复 红=新删） |
| `npc-rebuild/audit/sheet-review-01..02.jpg` | 13 张需人审四联 |
| `npc-rebuild/audit/inspect-cases.jpg` | Saintess（旧件把彩窗当人物）/ Alissa / Emily / Merchant（旧件根本没抠掉背景）四联 |
| `npc-rebuild/audit/anchors.jpg`、`anchors-zoom.jpg` | 16 个母版的唇位十字、脸框、眼线、下巴 |
| `npc-rebuild/audit/frames-qc.jpg` | 16 组 × 全部帧的头部放大（看组内一致性） |
| `npc-rebuild/audit/mouth-zoom.jpg` | 8 组各 2 帧 1:1 唇部特写（确认嘴画在唇上而不是下巴/头饰） |
| `npc-rebuild/audit/metrics.json` / `metrics.csv` / `repro.json` / `key-impact.json` | 数字与复现证据 |

---

## 10. 复现命令

```bash
cd "F:/Program Files/Steam/steamapps/common/Our Adventurer Guild"
VP="F:/dsh-tmp/npc-fix/venv-rembg/Scripts/python.exe"   # 隔离 venv（rembg）

# 0) 键色影响面（轻量, 10 秒）
python F:/dsh-tmp/npc-rebuild/scripts/key_impact.py

# 1) 全量重跑 matte_v2（约 4.5 分钟, 0 失败）
$VP GuildRepaint/tools/matte_v2.py --input F:/dsh-tmp/npc-art/anime-new \
    --output F:/dsh-tmp/npc-rebuild/matte --report F:/dsh-tmp/npc-rebuild/matte-report.json \
    --prob-dir F:/dsh-tmp/npc-rebuild/prob

# 2) 审计（约 5 分钟）+ 重打标签/重铺 sheet
$VP F:/dsh-tmp/npc-rebuild/scripts/audit.py
$VP F:/dsh-tmp/npc-rebuild/scripts/relabel.py

# 3) 重建：1× 母版 → 2030 → 帧
python GuildRepaint/tools/upscale_lanczos.py --input F:/dsh-tmp/npc-rebuild/matte-fix \
    --output F:/dsh-tmp/anime-fix-art --target-height 2030
python GuildRepaint/tools/mouth_anchor.py --art F:/dsh-tmp/anime-fix-art \
    --output F:/dsh-tmp/anime-fix-art/anchors.json --characters Eden,Luana,Barret,Yu
python GuildRepaint/tools/anime_mouth_frames_v2.py --art-dir F:/dsh-tmp/anime-fix-art \
    --output F:/dsh-tmp/anime-frames-fix --anchors F:/dsh-tmp/anime-fix-art/anchors.json \
    --characters Eden,Luana,Barret,Yu

# 4) 阶段候选（workspace 与 game 都是副本）
python F:/dsh-tmp/npc-rebuild/scripts/prep_workspace.py
python GuildRepaint/tools/char_build.py --workspace F:/dsh-tmp/char-work-10fix \
    --game F:/dsh-tmp/game10fix --frame-plan F:/dsh-tmp/anime-frames-fix/frame-plan.json \
    --batch characters-10-fix --characters Eden,Luana,Barret,Yu

# 5) 验证
python F:/dsh-tmp/npc-rebuild/scripts/verify_fix_stage.py     # 正/反/回读 + 范围
python F:/dsh-tmp/npc-rebuild/scripts/readback_compare.py     # 像素级回读对比（内存 1.5-2.5GB）
```

---

## 11. 下一步（按收益）

1. **跑完回读对比**，拿到"63 个精灵变了、4 个对照图集 0 变化"的像素级证据（恢复后第一件事）。
2. **审计重跑 + 键色修复验证**（Emily/Merchant 应从需人审转为显著改善）。
3. 人眼裁决 13 张，尤其是 Saintess 白袍下摆 / Alissa/Normal 封闭孔 / Emily 修复后状态。
4. **把这套管线扩到其余 20 个角色**（130 张重抠已完成，只差按角色做母版→帧→阶段），建议独立小阶段，便于回滚。
5. **GPU 恢复后**：Tavi 母版重生成（统一头饰/服装）、Misasa 立绘重做、塔莉娅纸娃娃母版 —— 这三项都要 GPU 或美术，不是遮罩能解决的。
6. 若要把 `characters-10-fix` 变成正式候选：需要额外处理 **Yu 的顶层 manifest 行**（本候选带 1 条），并在 `tools/stages.json` 登记；本轮按要求没有做。
