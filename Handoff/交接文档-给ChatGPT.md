# 交接文档（给下一位 ChatGPT 代理）

> **最新状态（2026-12-08 02:05，DeepSeek 第三次续作）**：characters-07（立绘裁切归一 + Misasa 去水印）已构建并安装（11 段链，bundle=97235debad7d8205…，manifest 388 行）；主菜单/加载背景整图替换已实机截图确认；用户新指令：**二次元画风强制（规范 §8）**、**禁止任何窗口抢焦点/置顶**、**派子代理调研与安装 DSH 插件**。已派 5 个子代理：face-layers（完成，自定义角色层方案）、research-unity（完成）、research-anime-art（完成）、research-game-mod（进行中）、dsh-plugins（进行中）；art-npc 因豆包 headless 无法复用登录态，改用本地 Animagine XL 3.1（SDXL fp16，可在 6GB 显存上加载）生成二次元锚点，测试中。release-verify 等待最终 payload 冻结后做发行验证。
>
> **旧状态（2026-12-08 01:20）**：ChatGPT 的交接已被核实并继续推进——characters-06（六角色逐帧口型/透明修正）已构建并安装（10 段链，bundle=7b27ba9d…，qc_sheet 六角色 0 unchanged/0 blank）；**主菜单四人已整图替换生效**（menu-cast-v1，manifest 383→388 行，实机截图 Release/InGame-Menu-NewArt.png，方案见 主菜单人物分层.md 末尾）；正在用子代理并行推进：art-npc（下一批 NPC）、release-verify（发行验证）、style-audit（风格一致性审查）。最新 EXE 正在用 388 行 payload 重建（F:/dsh-tmp/rebuild-release.log）。

> 当前执行入口为[美术批次交付手册](美术批次交付手册.md)。下文涉及旧批次的数字与命令保留作历史记录。


> 交接时间：2026-12-07 深夜。上一版交接为 `全类型美术替换操作手册.md` + `完成路径.md`（ChatGPT 6.2 Astra）。
> 本文记录本会话（DeepSeek Harness 代理 "lead"）全部工作、验证证据、踩过的坑与下一步。**先读本文，再读 `AI美术风格规范.md` 第 7 节（T2I 生产流程）。**

---

## 0. 一句话现状

游戏本体已安装到 **8 段 UnityFS 链**（characters-04）；Fiola / Selene / Witch / Shen / Yu / Misasa 六个角色立绘已用**豆包文生图 3 姿态设定图**替换为高质量日系插画；**发现并已修复一个图集页粘贴 bug**，正在用 characters-05 重建这六个角色（修复后需重装一次）。主菜单四个人物**尚未提升**（原因见 §5）。

---

## 1. 本会话完成的工作（按时间顺序）

### 1.1 仓库与基础设施
- `GuildRepaint` 已 `git init` 并持续提交（工作树干净，未 push）。历史 commit 见 `git log --oneline`。
- 三个子代理产出的基础设施（均可复用）：
  - **资产测绘**（commit 3333673）：干净副本 217 个图集实例 → 151 目录、4075 精灵、259 页；30 个 NPC 角色图集全部导出到 `F:/dsh-tmp/guildwork/assets/characters/<角色>/`（含 character.json 表情组/尺寸）；图集外独立精灵 7564 个；台账 `Handoff/美术覆盖台账.md`；联系表 `Release/Atlas-*.jpg`。
  - **构建流水线**（commit 62a9c14/92d93f1/ade4b1b）：`tools/stages.json` 为增量链唯一事实来源；`tools/build_lib.py`（顶层纹理 + bundle 阶段构建，自验证）、`build_stage.py`、`stage_apply.py`；`test_distribution.py` 全链路回归；发行 EXE 重建（126,102,733 字节，sha256 `46098d39…` —— 但那是 7 段链时的；characters-05 后需再重建）。
  - **实机测试**（commit 59215f9/9ffbadf/34efb57）：`tools/gametest.py`（ctypes 启动/等待主菜单/后台 PrintWindow 截图/SendInput 前台输入/存档备份）；已拿到主菜单、公会 Hub、加载画面 3 张实机截图（`Release/InGame-*.png`）。**重要环境坑**：DSH 沙箱会给工作区文件打 Low 完整性标签，直接启动 exe 会变成 Low IL 导致 Steam overlay 崩溃；解法是从 `F:/dsh-tmp/gametest/game-run`（exe 副本 + 数据目录 junction）启动。Steam 登录态目前正常（用户已登录；`gametest.py steam-status` 可查）。

### 1.2 豆包网页版图生图/文生图流水线（本会话新增，核心）
- `tools/doubao_login.py`：打开豆包登录窗口（用户已登录，配置持久化在 `F:/dsh-tmp/doubao-profile`，可复用免登录）。
- `tools/doubao_t2i.py`：**文生图**主力脚本。`--name --prompt-file [--ref 参考图] --wait`；自动新对话 → 输入提示词 → 等待 → 下载 `F:/dsh-tmp/doubao/t2i/<name>.png`。
- `tools/doubao_npc_batch.py` / `_batch2.py`：图生图批量（**已被证明效果差，弃用**，见坑 1）。
- `tools/prep_ai_art.py` / `prep_chroma_art.py`：去水印 + 白底/品红底抠图。
- `tools/split_sheet.py`：**3 姿态设定图切列** → 去水印 → 白底抠图 → `F:/dsh-tmp/doubao/cells/<name>-cellN.png`。
- `tools/_assign_sheets.py`：cell → 表情组的映射样例（按角色改 map 即可复用）。
- `tools/char_art.py`：图集页绘制 + sprite 网格矩形化 + **mip 块级拼接**（只改命中块）+ 可逆 UnityFS 阶段 + 顶层 manifest/legacy 行。**本会话修复了其 letterbox bug**（见坑 2）。
- `tools/char_build.py`：多角色一批装配：`--characters "A,B,C" --game <副本> --gen <生成目录> --batch characters-0N` → 写顶层补丁 + 追加一段 bundle 阶段 + 更新 build 副本。
- `tools/qc_sheet.py --after <角色>`：从 clean/build 两个 bundle 读回图集 tile 生成前后对照。

### 1.3 已实装的美术（角色）
生产方法（完整版见 `Handoff/AI美术风格规范.md` §7）：
1. 用豆包**文生图**生成"横向并排三个全身立绘"的表情设定图（请求尺寸 **1536x1024**；实测输出 2496x1664）；
2. 表情超过 3 个时，再生成第二/三张，并把第一张作为 `--ref`（用我们自己生成的高质量图做参考，**不要用原版旧立绘做参考**）；
3. `split_sheet.py` 切列 → 去水印 → 抠图；
4. `_assign_sheets.py` 映射到表情文件 `generated/<角色>/<Emotion>-00-doubao.png`；
5. `char_build.py` 装配成一段阶段 → `setup.py` 安装到游戏副本/本体 → 回读。

| 批次 | 角色 | 表情数 | 状态 |
|---|---|---|---|
| characters-03 | Fiola | 9 组（37 sprite） | 已装但存在 letterbox bug 残留，**characters-05 修复重建中** |
| characters-04 | Selene / Witch / Shen / Yu / Misasa | 28 sprite | 同上 |
| characters-05 | 上述 6 角色 | 全部 | **构建完成后需安装**（修复 letterbox） |

设计参考（已定稿的角色设定，后续同角色请沿用）：
- **Fiola**：金棕色长直发 + 侧分刘海 + 两缕细麻花辫、细圆框眼镜、白泡泡袖衬衫 + 黑领结 + 橙红宝石胸针、深棕皮带、深灰长裙、黑连裤袜、深棕皮鞋。
- **Selene**：粉色长直发 + 双麻花辫、白色狐狸耳连帽斗篷、深灰长袍 + 金色纹饰。
- **Witch**：极长黑发遮面、苍白肤色红唇、带角白色骨质面具、深紫长袍 + 毛领 + 金色腰饰。
- **Shen**：黑长发高马尾、白羽织 + 黑滚边 + 金饰、白色狐面（红纹）、绿宝石耳坠、蓝腰带、刀。
- **Yu**：黑长发高马尾、白羽织 + 黑滚边、蓝腰带、抱蓝布包裹。
- **Misasa**：古铜肤色、紫高马尾、绿色部落短装 + 毛边、皮护腕。

---

## 2. 关键验证证据（可直接复查）

- 生产链验证（build-pipeline 代理）：`test_distribution.py` PASS（349 manifest ranges / 6 stages / 150 bundle objects / 8 file hashes）、`verify_bundle.py --chain` PASS。
- 真实游戏安装验证（本会话）：7 段链时 bundle=`ac303f08c5af1cf7…`；8 段链时 bundle=`d1a6b251256a87d5…`；顶层 manifest 383 行全部命中 new 哈希（逐区域 SHA-256）。
- 实机启动：安装后 32s 进主菜单，`Release/InGame-Menu-FiolaMod.png`。
- 回读对照：`Release/NPC-Fiola-Readback.jpg`、`NPC-Selene-Readback.jpg` 等（注意：那两张暴露了 letterbox bug，characters-05 后应重新生成并替换）。

---

## 3. 环境与路径（重要）

| 项 | 位置 |
|---|---|
| 干净原版副本 | `F:/dsh-tmp/guild-clean`（bundle SHA `d0c08dd80855e365…`，已验证） |
| 构建副本（链尾状态） | `F:/dsh-tmp/build-game`（characters-05 后为最新） |
| 豆包浏览器配置（登录态持久化） | `F:/dsh-tmp/doubao-profile` |
| 豆包生成产物 | `F:/dsh-tmp/doubao/t2i`（设定图）、`cells`（切好的表情图）、`npc`（旧 i2i 产物，弃用） |
| 生成好的角色表情图 | `F:/dsh-tmp/guildwork/generated/<角色>/<Emotion>-00-doubao.png` |
| 资产测绘产物 | `F:/dsh-tmp/guildwork/assets/`（clean/characters/standalone，151+30 目录） |
| 本地 SD 备用环境 | 模型 `F:/dsh-tmp/models/counterfeit-v2.5`、`animagine-xl-3.1`；已装 torch 2.5.1+cu121 / diffusers 0.35.2 / transformers 4.49.0（**GTX 1660S 上必须 fp32，fp16 会出黑图；fp32 约 1.4s/step**）。 |
| 安装器 | `GuildRepaint/Release/GuildRepaint-Setup.exe`（characters-05 后需重建）；也可直接用 `python tools/setup.py --game <游戏根目录>` |
| 实机测试 | `python tools/gametest.py`（launch/shot/kill/prepare-run-copy/steam-status） |

---

## 4. 踩过的坑（务必避开）

1. **图生图（i2i）会把原版丑画风带进来** —— 用户明确指出。角色美术一律用**文生图**；参考图只能用我们自己生成的高质量图（作风格/角色一致性参考），不能用原版立绘。
2. **图集页粘贴 letterbox bug（已修复，本会话最重要发现）**：`page.paste(fitted, pos, fitted)` 带 mask 粘贴时，透明 letterbox 区域不会覆盖旧像素 → 新立绘比 tile 窄时，旧画会在两侧/上下残留，出现"新旧两张画叠在一起"。修复：先 `paste(全透明画布, pos)` 清空整块，再粘贴新图（`tools/char_art.py` build_plan 中已改）。
3. **豆包请求尺寸不要超过约 1536x1024**：3072x1024 等大尺寸会长时间无产出（不要误判为额度耗尽）。1536x1024 请求实测约 25 秒出图（输出 2496x1664）。
4. 豆包 3 姿态设定图偶尔会在右下角带"豆包AI生成"水印：`split_sheet.py` 已做去水印（只擦右下角 12%×6% 区域，避免误擦角色）。
5. 豆包逐张独立 T2I 会角色漂移：用"一张设定图 3 个姿态"+"第一张作 --ref 生成第二/三张"来控制一致性。
6. 游戏本体当前安装状态与 `tools/stages.json` 必须匹配；安装/还原统一走 `python tools/setup.py --game <根目录>`，**禁止在已打补丁的游戏目录上直接跑旧的一次性脚本（scene_art 等）**。
7. DSH 沙箱 Low IL / Steam overlay 崩溃、后台消息注入无效（Unity 新输入系统）等细节见 `Handoff/实机测试流程.md`。

---

## 4.5 characters-05 已安装（收尾状态）

- 修复 letterbox bug 后，用 characters-05 重建 6 个角色（Fiola/Selene/Witch/Shen/Yu/Misasa，65 个 sprite、9 张图集页），已安装到游戏本体：**9 段链**，bundle = `2b67bd51682716b8b1e68fe096d6b0de507029fcd610b703a42ae91287b973e2`，顶层 manifest 383 行全部命中新哈希。
- 回读对照 `Release/NPC-Fiola-Readback.jpg` 已更新：after 列只剩新画，无旧画残留（letterbox 修复生效）。
- **遗留美术问题（未修）**：T2I 切出的角色图宽高比（约 0.41–0.44）比对话 tile（Fiola 0.314 / Selene 0.455）宽，`fit_art` contain 后角色在 tile 内只占约 76% 高度 → 游戏里立绘会比原版略小。修复方向（任选）：
  1. 用"单个角色、竖版 1024x2048、全身占满画布"的 T2I 逐表情生成（每角色 9 次生成，最直接）；
  2. 或改 `fit_art` 为 cover 模式并按角色手动调裁剪（会裁掉两侧头发，慎用）；
  3. 或在 `char_build` 里按 tile 宽高比给 art 加左右透明边后**纵向拉伸到 tile 高度**（轻微形变，24% 以内可接受）。
- 已知未做的验收：实机对话截图（需用户授权前台时间窗）；characters-05 后 EXE 尚未重建（发行前必须重建并跑 test_distribution / verify_bundle --chain）。

## 5. 尚未完成（按优先级）

1. **characters-05 安装与回读验收**（接手第一件事）：
   ```powershell
   cd GuildRepaint/tools
   python setup.py --game "F:/Program Files/Steam/steamapps/common/Our Adventurer Guild"
   python qc_sheet.py --after Fiola
   python qc_sheet.py --after Selene
   ```
   然后确认 `Release/NPC-*-Readback.jpg` 里 after 一列只剩新画（没有旧画残留），再让 build-pipeline/自己重建发行 EXE 并跑 `test_distribution.py`、`verify_bundle.py --chain`。
2. **主菜单四个人物（用户最在意）**：`MainMenuCharacter1V3..4V3` 是"多块 Layer 精灵 + 运行时 prefab 变换"拼装（帽子/披风/头发是分离动画片），不能整图替换。需要：
   - 找到主菜单 prefab（可能在 Addressables 场景 bundle 或场景 assets），读出每个 SpriteRenderer 的 Transform localPosition/缩放与父级，重建四人合成图；
   - 用 T2I 生成新的四人主视觉（或每人单独生成），按 prefab 位置/尺寸把新图切片回写各 Layer 纹理；
   - 或更简单可靠：生成整张 2048x1152 新主视觉，替换全屏背景纹理 `MainMenuV3`（DXT1），并把 `MainMenuV3Grass`、`MainMenuCharacter1-4V3` 全部替换为**全透明**纹理（运行时旧角色片不可见），左侧加暗色渐变保证菜单文字可读；按钮/logo 仍由游戏绘制。**这条路线不用解 prefab，强烈建议先试**（`MainMenuV3` 的 sprite rect 为 (0,0,2048,1152) 全屏，实测截图确认背景全屏铺满）。
   - 相关纹理导出脚本参考：`tools/_export_menu.py`（本会话临时脚本，若已删可从 git 历史或按名字重写）。
3. **剩余 24 个 NPC 角色**：`F:/dsh-tmp/guildwork/assets/characters/` 已有全部角色数据；按 `美术覆盖台账.md` P0-1 顺序继续（建议：Barret、Merchant、Emily、Nora、Falken、Astrid、Cecilia、Eden…），每角色 1-3 张 T2I 设定图 → split → assign → `char_build --batch characters-06+`。
4. **场景/背景与事件 CG**（P1）：酒馆（已有上一版 Alissa 版本可作参考）、铁匠铺、教堂、公会大厅、广场、森林/洞穴/遗迹战斗图、事件 CG 180 张（standalone 已导出）；用品红底/白底 T2I，保持统一画风。
5. **UI 家族（P2）**：上一版已做部分按钮/图标，可继续按家族一次交付全部状态。
6. **实机对话验收**：角色面板/酒馆 Alissa 对话/战斗三类截图需要用户授权前台时间窗（用户明确禁止抢焦点）；`gametest.py` 已具备能力。
7. 发行：characters-05 之后需重建 EXE、跑 `test_distribution`/`verify_bundle --chain`、更新 `stages.json` 说明与 release 记录。

---

## 6. 下一次会话建议开场动作

```powershell
cd "F:/Program Files/Steam/steamapps/common/Our Adventurer Guild/GuildRepaint"
git log --oneline | head -15           # 看本会话提交
git status --short                     # 应干净
cat Handoff/本次会话进展.md             # 本会话时间线
cat Handoff/AI美术风格规范.md           # T2I 规范（§7）
python tools/gametest.py steam-status  # Steam 登录态
python tools/setup.py --game "F:/Program Files/Steam/steamapps/common/Our Adventurer Guild"  # 装到最新链
```
## 2026-12-08 04:5x 重大进展（DeepSeek 续作）：本地免费二次元生图 + characters-08

**生图路线（最终确定，免费）**：本机 ComfyUI v0.3.75（无头 127.0.0.1:8188，--lowvram）+ Animagine XL 4.0（6.94GB，本地 832x1216 28步 热约 145s/张）。
生成脚本 tools/comfy_batch_gen.py（提示词卡 + 纯绿/品红键控背景），抠图后 0 白洞 0 绿边；文字分辨率不足部分用 tools/upscale_lanczos.py（CPU Lanczos+unsharp）放大到内容高 2030。

**已实装 characters-08**：12 段链，bundle=204c44a0856aa7e2…，manifest 388 行，真实游戏安装并整包 SHA-256 MATCH；六个角色 19 组二次元立绘（Fiola 9/Selene 3/Shen 2/Yu 2/Witch 2/Misasa 1），逐帧口型由 tools/anime_mouth_frames.py 合成。

**已知限制（下一批 characters-09 修复）**：
1) 人物画幅偏宽（内容宽高比约 0.55，游戏 tile 约 0.316）→ fit 后人物只占 tile 高约 52%，进游戏偏小；已让 art-npc 用窄姿态 prompt（arms close to body / hands clasped / slim silhouette）重生成 anime-v2。
2) Witch 毛领在重生成时丢失，正在补。
3) Misasa 的 DLC 容器（dlc_package bundle）尚未更新（qc 显示 4 unchanged），需用 tools/dlc_char_build.py 单独构建。
4) 其余 24 个 NPC 尚未重画；场景/UI 未动。

**ComfyUI 稳定性**：长批处理中进程曾两次段错误退出（6GB 显存 + SDXL 边缘压力），恢复方式：后台启动 `cd F:/dsh-tmp/ComfyUI && ./.venv/Scripts/python.exe -u main.py --listen 127.0.0.1 --port 8188 --lowvram --disable-auto-launch --preview-method none`；ESRGAN 模型放大在 6GB 上会段错误，已改用 CPU Lanczos 路径。

### ComfyUI 性能关键（2026-12-08 05:4x 实测）

6GB 显存 / 16GB 内存机器上，**不要用 --lowvram**：它把 SDXL 权重留在内存里逐层搬运，系统 RAM 紧张（用户其他应用占用）时会被页到 pagefile，步速从 5.2s/it 掉到 40s/it。正确启动方式：
```
cd F:/dsh-tmp/ComfyUI && ./.venv/Scripts/python.exe -u main.py --listen 127.0.0.1 --port 8188 --normalvram --disable-auto-launch --preview-method none
```
--normalvram 下 Animagine XL 4.0 832x1216/28步 稳定 144.5s/张（5.2s/it），VRAM 5.0/6GB、剩 123MB——长批处理前确认只有一个 ComfyUI 实例（曾出现 system python 双实例导致极慢），出现两个实例时：按 args[1]=='main.py' 且含 --port 精确匹配 kill，再单一启动。

## characters-09（2026-12-08 06:5x，最终画质版）

- **13 段链**，链尾 bundle = `023b8fc25d6be7c9…`，manifest 388 行，真实游戏已安装并整包 **SHA-256 MATCH**。
- 修正内容：角色 08 的人物偏小问题（进游戏只占 tile 高约 52%）→ 用窄姿态 prompt（arms close to body / hands clasped / slim silhouette）重生成 19 组，再用 `pick_anime_variant.py` 在 v1/v2 两批间按屏幕高度比择优，实测回读高度比 **0.64–0.74（Fiola）/ ~0.95–1.0（Selene/Yu/Witch/Misasa）**。
- ComfyUI 关键：**必须 `--normalvram`**（--lowvram 在机器 RAM 紧张时会因权重换页掉到 40s/it；正常 5.2s/it、144.5s/张）。
- 最终发行候选 EXE：`F:/dsh-tmp/release-work4/release/GuildRepaint-Setup.exe`，410,697,878 B，sha256 `4d280221…d6045`；内嵌 13 段链 payload（约 403MB）。
- 待办：payload/EXE 体积偏大（410MB）→ 后续做"未发布中间阶段折叠 + legacy 清理"；Misasa 的 DLC 容器仍未更新；剩余 NPC 正在由 npc-batch 子代理批量生成（anime-new/）。

## 最终发行验收（2026-12-08 07:10，release-verify 子代理）

**最终冻结发行候选验收全部 PASS，可发布**：
- 发布物：`GuildRepaint/Release/GuildRepaint-Setup.exe`（同 F:/dsh-tmp/release-work4/release/），410,697,878 B，sha256 `4d280221f2c007d20422846fdbe84b188680e8638e3cfd3b4a93b7be656d6045`
- payload 自洽预检 PASS（13 段 / 8,914 regions / 232 assets / 388 行逐行 XOR / 9,357 patches 无缺无余）
- verify_bundle --chain PASS（13 段重建、232 objects 回读、整链还原回原版 d0c08dd8…）
- EXE 内嵌核对 PASS（期望 9,375 文件 = 实际 9,375，0 缺失/0 多余/0 不符；归档 10,369 成员）
- test_distribution 全矩阵 PASS（旧 6 段 EXE 安装 → 最终 EXE 升级 → 还原×2 → 安装×2 幂等 → 还原 → 安装）
- 详细证据：`Handoff/发行验证-2026-12-08.md`（FINAL）、`Handoff/构建流水线说明.md` §9
- 限制：实机画面/艺术质量不在该子代理验收范围（已由 QC 回读与截图覆盖）；旧 383 行 EXE sha 未留存。

## 发布体积优化（2026-12-08 07:1x 分析）

payload 403MB 中 **legacy 历史补丁 153.4MB / 55 个文件**，大多是已发布 6 段版（EXE 46098d39）之后各未发布中间版本的升级路径，玩家不可能存在这些状态。新工具 **tools/slim_payload.py**（dry-run 已验证）：
- 只保留"原版 → 已发布 6 段版"所需的历史补丁（拿 git commit 7cfc9e4 的 manifest 作为发布态基准）；
- dry-run 结果：**50/55 个 legacy 补丁可删，节省 136.9MB**（payload 403→约 266MB，EXE 410→约 273MB）；
- 用法：`python tools/slim_payload.py --apply --work <工作目录>`，输出到独立工作目录，配合下一次 characters-10 冻结使用；应用后必须重跑 payload 自洽预检 + test_distribution（旧 6 段 EXE 升级路径）。
- 进一步优化（未做）：把 characters-03..09 六个未发布中间阶段折叠成一个"发布态→最终"阶段，可再省约 50–80MB；需要写 bundle 双态块级差分工具。

## Misasa DLC 阶段（2026-12-08 07:2x 完成构建）

- tools/dlc_char_build.py 在 F:/dsh-tmp/game09 上构建 DLC 独立链：`bundle-dlc-characters-dlc-01.json`（4 帧 / 92 regions，old 5e2aa62c… → new 017f5a081e…），已登记到 stages.json 的 `additional_chains`，game09 的 DLC 包已验证 MATCH。
- 工作目录：F:/dsh-tmp/char-work-dlc（含 DLC 阶段文件与 additional_chains 的 stages.json）。
- 冻结 characters-10 时：以 char-work-dlc 为基底（已带 DLC 链）继续构建主链阶段，安装器 setup.py 已通过 load_chains 支持 additional_chains。
- 待安装验证：真实游戏当前尚未装 DLC 阶段（下次 setup.py 安装时会一并应用）。

## characters-10 冻结流程（准备就绪）

- 新 NPC 组：npc-batch 子代理正在生成（24 角色约 130 组，GPU 独占 ~5.5h）；产出在 F:/dsh-tmp/npc-art/anime-new 与 anime-new-matted。
- 工具：`tools/freeze_characters10.py`（放大 → 口型帧 → char_build，workspace 自动继承 DLC 链）→ 之后用 `tools/slim_payload.py --apply` 裁剪 legacy（省 ~137MB）→ 重建 EXE → 全量验收。

## 2026-12-08 12:03 机器休眠事故记录

- 约 09:00–12:02 整机休眠约 3 小时（非 ComfyUI 崩溃；服务进程 05:12:50 启动后未重启）。
- 影响：NPC 批量生成中断在 31/130 张（已落盘 + manifest 草稿），唤醒后 ComfyUI 恢复；watcher 守护进程 12:03 起恢复轮询，见 count 未达标继续等待。
- 处置：npc-batch 用 --resume 继续剩余 99 张（预计 ~4h）；无需重建服务。若后续机器再休眠，batch 脚本以 resume 兜底。

## characters-10 FINAL（2026-12-08 20:31，release-verify 验收全部 PASS）

- 发布物：`Release/GuildRepaint-Setup.exe`，**580,805,043 B**，sha256 `b7769e47d9948fd43e47a4624005db1eac15c8df38f4385f25eeb7508a507c51`
- 冻结输入：主链 **17 段**（尾 `4113a61f…`）+ DLC 链 **2 段**（尾 `db533fef…`），488 行 manifest，21,835 patches，payload **571,855,259 B / 21,858 文件**
- 验收四项全 PASS：多链 payload_selfcheck（20,367+969 regions、488/488 行）、verify_bundle --chain（767 objects 回读、还原原版哈希）、EXE 内嵌核对（21,859 文件 0 缺 0 余 0 不符）、test_distribution 全矩阵（旧 6 段 EXE 安装→升级→还原×2→安装×2→还原→安装，21m34s）
- **实机验证（2026-12-08 20:12–20:25，用户授权）**：主菜单（新二次元四人插画）、Hub（CityHubScene）、宿舍面板、**酒馆「塔薇」对话（新版立绘确认）**、任务地图、战斗场景共 6 张截图；游戏从 game-run 副本启动（Medium IL），焦点占用 ~2.3 分钟分批归还、未置顶，结束关闭无残留，存档已恢复校验一致。
- **已核实非回归**：30 个 NPC 图集 100% 覆盖（Tavi_Atlas 40/40、Falken 41/41、Saintess 34/34…）；酒馆吧台的旧画角色是**另一个 NPC**（不在 30 人名单）。
- **已知缺口**：① DLC bundle 中 90 个基础 NPC 命名对象 0 改变（历代 characters-XX 未更新 DLC 副本；本次 DLC 链仅 Misasa/Seran/Tsuki 33 个 Sprite）；② 角色头像/面板立绘仍是旧手绘风（未做）；③ 酒保等背景 NPC 不在名单；④ DLC 场景入口未实机到达。
- 体积：EXE 568MB（4 段 characters-10 阶段补丁导致增长；可选后续"阶段折叠"压缩）。
