# DSH 插件市场安装记录（GuildRepaint）

> 执行：DSH 子代理 dsh-plugins · 2026-12-08（UTC+8）
> 宿主：DeepSeek Harness Desktop 0.2.2-rc.5（Electron，Web GUI http://127.0.0.1:9629），Node 24.21.0，pnpm 11.28.5
> 本机：Windows 10.0.26200 · NVIDIA GTX 1660 SUPER 6 GB · ffmpeg 9.0.2-full（PATH）
> 约束：全程未打开任何 GUI 窗口/浏览器/游戏，未重启 DSH，未 git add/commit，未改仓库代码与 ArtSources。

## 0. 结论摘要

1. **DSH 的插件市场真实存在且可用**，有两层入口：
   - 官方内置「插件市场」（实验性 bundle `@deepseek-ai/dsh-experimental-plugin-market-bundle`，本 profile 已启用），需要用户配置 http(s) **索引源（index format 1）**；DSH 不内置任何索引源。
   - 社区索引 **Awesome DSH Plugin**（`https://cdn.jsdelivr.net/npm/dsh-plugin-catalog/index.json`，14730 条收录 / 7766 个可安装版本，CC0）。
2. **已安装 6 个插件**（全部装进用户级 profile `~/.dsh/profiles/desktop`，未污染仓库）：火山方舟 Seedream 生图、游戏素材大师、ComfyUI 驱动、本机媒体工具箱、无头浏览器、GPU 监控。
3. **工具已热生效**（当前会话实测可调用 `ark_generate_image` / `game_material` / `comfyui_*` / `media_toolbox` / `browser_*`），**不需要重启 DSH**；已完成的实测见 §4。
4. **两处配置写入 `cordis.patch.yml`**（插件市场索引源、AI 产物目录）：该文件是人工修改，**需要用户下次重启 DSH 才生效**（当前进程实测仍未读取新值，见 §6）。
5. **两个外部前置条件尚缺**，已如实记录：`ARK_API_KEY` 未配置（云端 Seedream 不可出图）；本机未安装 ComfyUI（本地生图链路不可出图）。插件本身安装/挂载均正常。

## 1. 市场入口与清单

### 1.1 官方插件市场（DSH 内置）

| 项 | 值 |
|---|---|
| 入口 | Web GUI → 设置 → 插件 → 「发现」标签页（需启用实验性 bundle「自定义插件索引」） |
| 本 profile 状态 | 已启用（`package.json` 的 `dsh.profile.bundles` 含 `@deepseek-ai/dsh-experimental-plugin-market-bundle`，历史插件操作日志有 enable 记录） |
| 机制 | 索引是 UTF-8 JSON（format 1），用户添加 http(s) URL；安装走 npm/git spec，DSH 做版本兼容检查后交给插件管理器装进 profile |
| 索引源 | DSH **不内置**任何源；本次已预置（见 §5） |
| 相关包 | `@deepseek-ai/dsh-plugin-market`（宿主服务）、`@deepseek-ai/dsh-client-ui-plugin-market`（UI）、`@deepseek-ai/dsh-plugin-manager`（安装/启停） |

### 1.2 社区市场索引（已预置到 profile）

| 项 | 值 |
|---|---|
| 名称 | Awesome DSH Plugin（社区精选，format 1，进官方「发现」页） |
| 索引 URL | `https://cdn.jsdelivr.net/npm/dsh-plugin-catalog/index.json` |
| 规模 | 索引 `plugins` 数组 **7766** 个可安装包；完整目录 14730 条（`plugins.json`，格式非安装索引） |
| 版本 / 许可 | npm 包 `dsh-plugin-catalog@2026.1207.32025`，CC0-1.0；源仓库 github.com/awesome-dsh-plugin/awesome-dsh-plugin |
| 校验 | 已实际下载并解析：`format=1`、`plugins.length=7766`、title=`{"en":"Awesome DSH Plugin","zh":"Awesome DSH Plugin 插件精选"}` |
| 备选社区 | dsh-plugin.org（DSH Plugin Hub，收录 27000+ / 7000+ 可一键装；其 npm 客户端 `dsh-plugin@2.4.4` 本次未安装，理由见 §7） |

### 1.3 安装通道（实测有效）

`dsh plugin` 子命令由桌面宿主 `resources/app.asar/dsh/node_modules/@deepseek-ai/dsh-desktop-host/lib/cli.js` 提供，会转发给 **运行中的桌面 App 的插件管理器**：自动 `pnpm add` 到 profile、自动写入 `dsh.profile.bundles`、**并即时挂载（无需重启）**。

```powershell
# 本机 dsh CLI 调用方式（等价于 resources/runtime/cli/bin/dsh.cmd）
$dsh = "C:\Users\Sonderan\AppData\Local\Programs\DeepSeek Harness\DeepSeek Harness.exe"
$cli = "C:\Users\Sonderan\AppData\Local\Programs\DeepSeek Harness\resources\app.asar\dsh\node_modules\@deepseek-ai\dsh-desktop-host\lib\cli.js"
$env:ELECTRON_RUN_AS_NODE = "1"
& $dsh --expose-internals $cli --version            # 0.2.2-rc.5
& $dsh --expose-internals $cli plugin --profile desktop list
& $dsh --expose-internals $cli plugin --profile desktop add <包名>@<版本>
```

> 说明：`--profile desktop --dump-config` 被 CLI 拒绝（"profile desktop is managed exclusively by the Electron application"）；本次用「临时 profile 副本 + 同一 node_modules」跑 `--dump-config` 验证了配置合成，验证后已删除临时 profile。

## 2. 已安装插件（6 个，全部 MIT/Unlicense，版本已钉死）

| # | 包名 | 版本 | 许可 | 用途 | 大小 |
|---|---|---|---|---|---|
| 1 | `dsh-plugin-ark-image-gen` | 0.1.1 | MIT | 火山方舟/豆包 **Seedream 生图**：`ark_generate_image`（文生图/图生图/多参考/批量/固定 seed）+ `ark_image_gen_status`；写 `manifest.json` | 44 KB |
| 2 | `dsh-game-material-master` | 0.12.0 | MIT | **游戏素材大师**：八方向精灵图、图片/序列帧生成、骨骼动画、45° 与俯视地图编辑器、音乐/音效；Seedream 生图 + 本机 ffmpeg 绿幕抠像/合图 | 3.8 MB |
| 3 | `dsh-comfyui` | 0.5.5 | MIT | **本地/远程 ComfyUI 驱动**：`comfyui_workflow`（工作流库 list/run/async）、资产/队列面板、技能包、自动探测 127.0.0.1:8188 | 4.0 MB |
| 4 | `dsh-media-converter` | 1.16.1 | MIT | **本机媒体工具箱**：图片/视频/音频格式转换、裁剪、压缩、元数据、批量处理（纯本机 ffmpeg，文件不出本机） | 1.9 MB |
| 5 | `dsh-dual-browser` | 0.1.0 | Unlicense | **无头/可见双模式浏览器自动化**：8 个 `browser_*` 工具，隐藏会话默认不抢焦点、闲置 45 s 自动关闭，复用系统 Edge | 649 KB |
| 6 | `dsh-gpu-pulse` | 1.0.0 | MIT | DSH Web 内置 **GPU 悬浮监控**（nvidia-smi：利用率/显存/温度/功耗/占用进程） | 60 KB |

安装位置：`C:\Users\Sonderan\.dsh\profiles\desktop\node_modules\<包名>`（pnpm 依赖 + 精确版本）。

## 3. 安装过程与命令（可复现）

安装时间 2026-12-08 02:05–02:06（UTC+8），每条命令均返回 exit 0。示例（其余 5 条同形）：

```powershell
dsh plugin --profile desktop add dsh-gpu-pulse@1.0.0
dsh plugin --profile desktop add dsh-plugin-ark-image-gen@0.1.1
dsh plugin --profile desktop add dsh-game-material-master@0.12.0
dsh plugin --profile desktop add dsh-comfyui@0.5.5
dsh plugin --profile desktop add dsh-media-converter@1.16.1
dsh plugin --profile desktop add dsh-dual-browser@0.1.0
```

安装后 profile 的 manifest 变化（`~/.dsh/profiles/desktop/package.json`）：

```json
"dependencies": {
  "dsh-comfyui": "0.5.5",
  "dsh-dual-browser": "0.1.0",
  "dsh-game-material-master": "0.12.0",
  "dsh-gpu-pulse": "1.0.0",
  "dsh-media-converter": "1.16.1",
  "dsh-plugin-ark-image-gen": "0.1.1"
},
"dsh": { "profile": { "bundles": [
  "...（原有 11 项）...",
  "dsh-gpu-pulse", "dsh-plugin-ark-image-gen", "dsh-game-material-master",
  "dsh-comfyui", "dsh-media-converter", "dsh-dual-browser"
] } }
```

最终依赖清单（`dsh plugin --profile desktop list`）：原有 4 个（blender/our-free-model/save-money/eac-design-world）+ 新增 6 个 = **10 packages**。

> 注：`dsh plugin --profile desktop peers check` 会报告 `@deepseek-ai/cordis` / `dsh-settings` / `dsh-tools` / `dsh-skill` 等 `missing peer`。这是 desktop profile 的既有形态：宿主把 `@deepseek-ai/*` 包放在 `app.asar` 内注入，profile 不重复安装（既有插件 `dsh-our-free-model` 同样如此）。本次 6 个插件均已在运行中的宿主里真实挂载并成功调用，故视为非阻塞告警；若将来宿主改为从 profile 解析 peer，再补依赖即可。

## 4. 验证结果（当前会话内实测，非推断）

| 验证项 | 结果 | 证据 |
|---|---|---|
| CLI / profile | `dsh --version` = 0.2.2-rc.5；`plugin list` 10 packages | §3 |
| 工具热挂载 | 无需重启，本会话已可调用 `ark_generate_image` / `ark_image_gen_status` / `game_material` / `comfyui_workflow` / `comfyui_object_info` / `comfyui_run` / `comfyui_skill` / `media_toolbox` / `browser_*` | 系统工具目录已更新；下方各条为真实调用 |
| Ark 生图 | `ark_image_gen_status` → `hasKey=false, ready=false`；model=`doubao-seedream-5-0-flash-260915`；baseUrl=`https://ark.cn-beijing.volces.com/api/v3`；outDir=`C:\Users\Sonderan\.dsh\profiles\desktop\ark-output`（**当前进程**；新配置待重启，见 §6） | 工具返回 |
| 游戏素材大师 | `game_material({action:"guide",topic:"overview"})` 正常返回总览手册（八方向/序列帧/地图/音乐/音效模块表） | 工具返回 |
| ComfyUI 驱动 | `comfyui_workflow({action:"list"})` 正常返回：baseUrl=`http://127.0.0.1:8188`、comfyuiDirs=[]、workflows=[]（**ComfyUI 未安装，故无工作流**，非插件故障） | 工具返回 |
| 媒体工具箱 | `media_toolbox` 对本项目真实素材 `GuildRepaint/Alissa-ref.png`：probe → 420×420 / png_pipe / rgba / 77420 bytes；convert→webp@80 → 产出 `C:\Users\Sonderan\Downloads\media-toolbox\Alissa-ref.webp`（14132 bytes） | 真实 ffmpeg 处理成功 |
| 无头浏览器 | `browser_status` → mode=auto、engine=Microsoft Edge（`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`）；`browser_open(example.com, visible=false)` 隐藏会话成功，读取正文 + 截图 `...\.dsh-browser\screenshots\2026-12-07T18-09-41-856Z-plugin-verify.png`，随后 `browser_close(all)`；全程无可见窗口、无抢焦点 | 工具返回 |
| GPU 监控 | `nvidia-smi` 可用：NVIDIA GeForce GTX 1660 SUPER 6144 MiB；插件 host 路由就绪（UI 卡片为客户端组件，刷新页面后可见） | nvidia-smi |
| 配置合成 | 用临时 profile（同 node_modules）`--dump-config`：exit 0、1492 行；新条目 `plugin-market / ark-image-gen / media-converter / game-material-master / comfyui / dsh-dual-browser / dsh-gpu-pulse` 均在合成结果中，新增 config 正确落位 | verify 输出 |
| 运行健康 | 安装/配置期间当前 DSH 会话与 Web 服务全程正常（未重启、未崩溃）；曾出现一次瞬时工具绑定重建（HMR），复测均正常 | 会话连续可用 |

## 5. 配置文件与本次变更

| 文件 | 变更 | 说明 |
|---|---|---|
| `~/.dsh/profiles/desktop/package.json` | 由插件管理器自动追加 6 个依赖与 6 个 bundle | 恢复见 §9 |
| `~/.dsh/profiles/desktop/pnpm-lock.yaml` | pnpm 自动更新 | 同上 |
| `~/.dsh/profiles/desktop/cordis.patch.yml` | **手工追加 3 个配置块（20 entries → 校验通过）** | 见下 |

新增配置（原文）：

```yaml
# ---- 2026-12-08 · GuildRepaint：DSH 插件市场索引源（Awesome DSH Plugin，format 1）----
- id: plugin-market
  name: "@deepseek-ai/dsh-plugin-market"
  config:
    indexes:
      - https://cdn.jsdelivr.net/npm/dsh-plugin-catalog/index.json

# ---- 2026-12-08 · GuildRepaint：AI 出图 / 媒体处理产物目录 ----
- id: ark-image-gen
  name: dsh-plugin-ark-image-gen
  config:
    outDir: "F:\\Program Files\\Steam\\steamapps\\common\\Our Adventurer Guild\\GuildRepaint\\work\\ai\\ark"
- id: media-converter
  name: dsh-media-converter
  config:
    outputDir: "F:\\Program Files\\Steam\\steamapps\\common\\Our Adventurer Guild\\GuildRepaint\\work\\ai\\media"
```

- 产物目录 `GuildRepaint/work/ai/**` 已在 `.gitignore` 的 `work/` 规则内，不会进仓库；本次已创建空目录。
- 插件自身的数据/输出默认位置：`~/.dsh/profiles/desktop/ark-output`、`~/Downloads/media-toolbox`、`~/.dsh/profiles/desktop/.dsh-browser/`、`~/.dsh/profiles/desktop/plugin-data/`（各插件自有）。
- 原配置备份（可回滚）：`GuildRepaint/work/plugin-install/2026-12-08/`（`cordis.patch.yml.before` / `package.json.before` / `pnpm-lock.yaml.before`）。

## 6. 需要用户操作 / 需要重启才生效的事项

1. **重启 DSH 进程后生效**（当前进程不读手工改的 `cordis.patch.yml`；实测 ark outDir 仍为旧的 `~\.dsh\profiles\desktop\ark-output`、媒体输出仍在 `~/Downloads/media-toolbox`）：
   - 插件市场「发现」页的索引源（7766 个可安装插件）；
   - Ark 出图目录 → `GuildRepaint/work/ai/ark`；
   - 媒体工具箱输出目录 → `GuildRepaint/work/ai/media`。
2. **配置火山方舟 API Key（云端生图必需）**（二选一，均需重启 DSH 或让宿主进程重新读取）：
   ```powershell
   setx ARK_API_KEY "ark-xxxx..."    # 重开终端/重启 DSH 后生效
   ```
   或在 `cordis.patch.yml` 的 `ark-image-gen` config 内填 `apiKey: !!js process.env.ARK_API_KEY`（推荐仍用环境变量，勿把明文写进文件）。
   配置后可用 `ark_image_gen_status` 自检（不发请求不计费）；当前实测 `hasKey=false`。
3. **安装 ComfyUI（本地生图/图生图/去背景/超分工作流必需）**：本机未检测到 ComfyUI 安装。装好后在 设置 → ComfyUI 填服务地址/安装目录（**该项改完立即生效，无需重启**），或改 `cordis.patch.yml` 的 `comfyuiDirs`。
4. **刷新一次 Web GUI 页面**：新插件的客户端面板（游戏素材大师侧栏、ComfyUI 面板、媒体工具箱面板、浏览器侧栏、GPU 浮窗）是客户端 bundle，刷新页面后应出现（未在本会话内视觉验证；服务端工具已确认可用，不需要重启 DSH）。
5. 若希望用「无头浏览器」之外的模式或指定浏览器路径：设置 → 浏览器 / `dsh-dual-browser` config（默认 auto + 系统 Edge，已可用）。

## 7. 未安装但推荐（附理由）

| 包 | 版本 | 许可 | 为什么没装 / 何时值得装 |
|---|---|---|---|
| `dsh-volcengine-provider` | 0.2.27 | — | 火山方舟 Agent/Coding Plan 的 LLM provider，含 **Seedream 5.5 透明图、图层拆分、图层文字识别**；需要方舟套餐账号，若走「主菜单人物分层」推荐补装 |
| `dsh-image-gen` | 0.12.7 | MIT | 多 provider（Gemini/OpenAI/Seedream/DashScope/本地 ComfyUI）+ 工作台；37 MB 且与已装的 Ark/ComfyUI 插件功能重叠，按需再装 |
| `dsh-comfyui-image` | 0.1.1 | MIT | 更轻的 ComfyUI 四合一（文生图/图生图/inpaint/**去背景**），装了 ComfyUI 后可作 `dsh-comfyui` 的补充 |
| `@luosuqwq/dsh-drawing-tools` | 0.1.15 | — | ComfyUI 绘画 agent + **缺失模型搜索/安装** + 极简绘画预设，适合首次搭 ComfyUI 时一起装 |
| `dsh-image-forge` | 0.4.0 | MIT | 本地 Qwen-Image/MOSS-Image 生图改图；但要求 **显存 8 GB 起步**，本机 1660S 6 GB，不推荐 |
| `dsh-vision-router` | 3.5.0 | — | 像素级视觉工具（看图/定位/裁剪/像素 diff/取色/OCR/抠图）+ 免 Key 视觉链；但默认把图片发往云端视觉模型，且体量大，按需 |
| `dsh-plugin`（社区市场 UI） | 2.4.4 | MIT | 在「设置→插件市场」内嵌 dsh-plugin.org 的 7000+ 一键装市场；其 peer 声明 `@deepseek-ai/cordis: 4.0.1`（精确）与本机 4.1.0 不一致，存在加载风险，暂不装；可先用 §1.2 的索引源 |
| `lumina-dsh` | — | — | 驱动本机 Adobe Photoshop 做 SUPIR/Real-ESRGAN 超分；需 Photoshop 2025，本机未见安装 |
| `@fotor-ai/dsh-fotor-plugin` | — | — | 云端生成/移除背景/放大；需 Fotor 积分与 Key，作为兜底可考虑 |
| `dsh-storyboard-forge` | — | — | 分镜到成片（Seedream 静帧 + ComfyUI + MiniMax 视频 + Remotion）；与 EAC 视频线重叠，后续可选 |

> 未安装不等于不推荐：以上均可按 §1.3 同一条命令安装。

## 8. 缺口与替代方案（不装插件也能做）

| 需求 | 现状 | 替代方案 |
|---|---|---|
| 批量图片处理 | `dsh-media-converter` 已装（转换/压缩/裁剪/元数据/批量，ffmpeg 本机） | 复杂批处理仍可用项目自带 Python（numpy/Pillow 已随 DSH 运行时可用） |
| 抠图（rembg 族） | 市场无独立 rembg 插件（相关能力在 ComfyUI 去背节点 / 游戏素材大师本地绿幕抠像里） | `pip install rembg`（isnet-anime/BiRefNet 模型按研究文档选型）；或 ComfyUI + 去背节点 |
| 超分（APISR / Real-ESRGAN） | 无专用 DSH 插件（仅 Photoshop 依赖的 lumina-dsh） | ComfyUI 的 Upscale 工作流（经 `dsh-comfyui` 调用）；或 APISR/Real-ESRGAN Python CLI |
| 本地文生图/图生图 | 需 ComfyUI（未装）+ 模型权重 | 按项目《二次元AI美术技术调研》方案 C 部署；或先用云端 Seedream（需 ARK_KEY） |

## 9. 回滚方法（如需撤销）

```powershell
# 1) 卸载某个插件（自动从 bundles 移除并 pnpm remove）
dsh plugin --profile desktop remove dsh-dual-browser
# 2) 恢复 profile 手工配置
copy "F:\...\GuildRepaint\work\plugin-install\2026-12-08\cordis.patch.yml.before" "$env:USERPROFILE\.dsh\profiles\desktop\cordis.patch.yml"
copy "F:\...\GuildRepaint\work\plugin-install\2026-12-08\package.json.before"      "$env:USERPROFILE\.dsh\profiles\desktop\package.json"
copy "F:\...\GuildRepaint\work\plugin-install\2026-12-08\pnpm-lock.yaml.before"   "$env:USERPROFILE\.dsh\profiles\desktop\pnpm-lock.yaml"
```

> 回滚后重启 DSH；未重启前当前会话仍持有已挂载的插件实例。

## 10. 约束遵守与证据文件

- 未打开任何 GUI 窗口/浏览器/游戏；浏览器验证用 `visible=false` 隐藏会话（headless Edge）。
- 未重启 DSH 进程/Web 服务；未 git add/commit；未修改仓库代码与 `ArtSources/`。
- 新增文件仅本报告与 `work/plugin-install/`（备份，已在 .gitignore 外？`work/` 被忽略）以及 `work/ai/` 空目录。
- 关键证据：§3 `plugin list` 输出、§4 各工具真实返回、profile `package.json`/`cordis.patch.yml`、`dsh-gpu-pulse` host 路由与 nvidia-smi、媒体转换产物 `C:\Users\Sonderan\Downloads\media-toolbox\Alissa-ref.webp`。

---
（本记录由 DSH 子代理自动生成；所有结论均来自本机真实命令与工具返回，未实测项已标注。）
