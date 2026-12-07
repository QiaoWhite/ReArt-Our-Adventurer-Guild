# 二次元 AI 美术技术调研（GuildRepaint 专项）

> 2026-12-08 · 范围：二次元化 / 一致性 / 透明与去水印 / 超分 / 自动化。标注 **[官方]/[社区]/[推断]**；未实测项不当结论。

## 0. 结论

1. **豆包网页聊天应换成火山方舟 Ark API**（同 Doubao 家族）：`background=transparent` 原生 RGBA、`watermark=false` 无水印、2K、单图 0.13–0.23 元；直接消灭 Misasa 的"豆包AI生成"水印并省掉抠图。[官方]
2. **云端做指令化改图，本地做可复现生成**：Seedream 5.5 擅长把现有图改成二次元且保构图；Illustrious/NoobAI 本地链路才有 seed/negative/ControlNet/LoRA。
3. **一致性靠漏斗**：1 张锚点设定图 → 3 姿态/多参考 → 逐表情单图生图，不逐张独立生成再拼。
4. **透明优先原生 RGBA**；无 alpha 的模型用差异抠图或 rembg 兜底；发丝白边靠 trimap+颜色去污染，换模型解决不了。
5. **合规**：不用"去水印"工具，只用服务方 `watermark=false` 开关；保留 prompt/模型 ID/日期以应对 CN 标识办法与 Steam 披露。

## 1. 模型与服务对比（2026-12）

| 服务（接入） | 二次元 | 透明PNG | 水印 | 一致性 | 成本 | 判定 |
|---|---|---|---|---|---|---|
| **Seedream-5.5**（Ark REST） | 强，改图强；默认偏厚涂 | **原生 RGBA** | 默认有"AI生成"，可关 | 参考图≤10、多轮一致 | 0.05 入/0.13–0.52 出 元 | **首选云端** |
| **Seedream-4.0**（Ark） | 强 | 否 | 同上 | **组图 ≤15 张/请求** | 0.20 元/张 | **表情组批量** |
| **GPT-image-1/1.5** | 中上 | **是**（`background=transparent`） | 无可见，C2PA+SynthID | 图生图 | low $0.011 起 | 备选 |
| **Gemini 3 Pro Image** | 很强、4K | **否** | SynthID | **≤14 参考（人物≤5）** | $0.134/1–2K，$0.24/4K | 高质锚点 |
| **Ideogram 4.0 Transparent** | 中，中文弱 | **是** | API 无水印 | 有限 | 1K $0.03 | 图标/UI |
| **Midjourney v7** | 强 | 否 | 付费无 | `--cref`/`--sref` | 订阅 | **无官方 API** |
| **NovelAI V4.5** | 纯二次元一线 | 否 | 付费无 | 角色参考、seed | 订阅内 API | 仅订阅可用 |
| **本地 Illustrious v2.0/NoobAI** | 极强（Danbooru 标签） | 否 | 无 | seed+LoRA+ControlNet+IP-Adapter | 8GiB 显存 | **高质/可复现** |
| Animagine 4.0 / Anima 2B | 干净 / 新 | 否 | 无 | 同上 | 6.5G/4.2G | 前者停更；**Anima 非商用** |

## 2. 提示词

**豆包**（Seedream API **无 negative 字段**：反例写成"不要…"正向句 + 参考图锁风格）[官方]：
```text
日系动画赛璐璐上色（anime cel-shading）游戏角色立绘，全身，[角色卡：发色/瞳色/发缝/服装/纹章/持物]。
画法：干净深色描边（外轮廓约内线2倍）、两段硬边阴影+极窄柔和过渡、大眼（上睑厚线+2-3层高光+块面睫毛）、
头发成束块面带一条主高光、布料=色块+褶皱线、金属宝石仅简化高光、头身比6.5-7、主光右上45°。
不要：写实厚涂、照片级皮肤/纹理/金属反射、无描边、真人比例、3D渲染、灰调写实配色。
参考图：保持[参考图1]的脸型/发型/服装/姿势，只把渲染改成上述动画风格。
```
**Illustrious/NoobAI**（标签靠前）[社区]：`masterpiece, best quality, absurdres, 1girl, solo, character sheet, multiple views, full body, cel shading, flat color, clean lineart, thick outlines, large eyes, detailed irises`；负面：`lowres, bad anatomy, bad hands, extra digits, worst quality, jpeg artifacts, signature, watermark, blurry, realistic, photorealistic, 3d, render, semi-realistic, thick painting`。
**本项目反例**（对应 §2 指标）：Witch 式柔化（平涂 1.9%）、Misasa 式过饱和（S 0.41）、Fiola 式软线（ink L 37+）。二次元目标：**S 0.25–0.45、平涂率 ≥25%、ink L 24–30、眼线—下巴 4.2–5.0%**。

## 3. 角色一致性

- **锚点设定图**：先出"正/侧/背 + 3 表情"设定图，作为全部帧唯一身份参考（Seedream 传单图/多图，Gemini 可喂 ≤5 人物参考）。
- **组图**：Seedream 4.0 `sequential_image_generation=auto` 一次 ≤15 张，适合 5 表情×3 姿态，组内天然一致。[官方]
- **本地锁死**：固定 seed + ControlNet OpenPose（姿态）+ Lineart（线稿）+ IP-Adapter（脸/风格）+ 角色 LoRA（20–40 图）。[社区]
- **验收**：沿用现有 style-audit 口径 + 组内 alpha 高度差 ≤2%；先过量化的门再人工挑图。

## 4. 透明 / 去水印 / 抠图

- **原生 RGBA**：Seedream 5.5（图生图输入无需透明通道）、gpt-image-1，唯一干净路线。[官方]
- **无 alpha 模型**：同一 prompt 用纯黑/纯白底各生成一次做差异抠图（2 倍成本，可得软边含发丝），或纯色底 + rembg。[社区]
- **模型**：`isnet-anime`（动漫角色）、`birefnet-hr`（2048 训练，**发丝/毛领最佳**）、`u2net`（Apache 兜底）；**RMBG-2.0 为 CC BY-NC，商用需授权**；rembg 本体 MIT。[社区]
- **后处理**：trimap+pymatting+颜色去污染修白边；先深浅两底检查，再走 BC 回读。网页版"豆包AI生成"是产品行为，Ark API `watermark=false` 是正规开关，不是擦除。

## 5. 超分

- 动漫专用：**APISR**（CVPR2024，线条细节优于 anime_6B，偶有"怪脸"）、**Real-ESRGAN anime_6B**、**4x-AnimeSharp**（现代动画更干净）、HAT/SwinIR。
- 无 SR 原生吃 RGBA：**拆 alpha 单独放大**，或放大后重抠。
- 超分会改线宽/高光/平涂率 → **必须重跑 §2 指标**；4× 易出白边，**2× 更稳**；tile 式 Ultimate SD Upscale（denoise>0.35）会幻觉，禁用。
- 全图放大 + 局部 inpaint 修手/眼，优于切块。

## 6. 自动化

- **可 headless**：Ark/OpenAI/Gemini/Ideogram REST；**ComfyUI** `python main.py --disable-auto-launch` + `/prompt`、`127.0.0.1:8188` [官方]；rembg CLI/HTTP。
- **不可**：Midjourney 无官方 API（第三方包装违反 ToS）；NovelAI 仅订阅内 API；网页自动化普遍违反 ToS，且本机禁开 GUI。
- 上传游戏原图前确认云条款与留存；记录 prompt、model ID（如 `doubao-seedream-5-5-261028`）、日期与候选数。

## 7. 三个候选方案

| 方案 | 工具链 | 成本/耗时 | 一致性 | 适用 |
|---|---|---|---|---|
| **A 快** | Seedream 5.5 单图生图（现有 Normal-00 作参考 + 动漫化指令），每角色 3–4 候选，2K/9:16、RGBA、watermark=false；isnet-anime 复检边缘 | 0.23 元/候选；1–2 h/角色 | 中 | 先验证能否二次元化、出样张 |
| **B 中（主推）** | 锚点设定图（Gemini 4K 或 Seedream 多参考）→ Seedream 4.0 组图出 15 张表情组 → 5.5 单图修表情/转 RGBA → APISR 2× → 验收+挑图 | 50–100 元/6 角色；3–5 天 | 高 | 与现有豆包流程最兼容 |
| **C 高质** | 本地 ComfyUI + Illustrious/NoobAI + LoRA（20–40 图）+ ControlNet OpenPose/LineArt + IP-Adapter + 固定 seed → inpaint 修手眼 → BiRefNet-HR → APISR 2× | GPU 8–12GB；2–3 周 | 最高可复现 | 资产化、要 seed 复现 |

**额外机会**：Seedream 5.5 **图层拆分**（1 底图+≤99 层）可服务《主菜单人物分层》——先自动拆脸/发/披风/武器作参考，再按原 Animator 层序重制；拆出的层需重对齐变换，不能直接替换。[官方]

## 8. 风险与不确定性

1. **Ark API 未见 `seed` 参数**（已核对字段表）→ 云端不可复现，只能多候选挑；要复现必须走 C。
2. **版本漂移**：日期化 model ID 会变，换版本须重跑验收。
3. **原生 RGBA 边缘质量未验证**：官方仅声明支持，发丝/半透明须用本项目深浅底 + BC 回读实测。
4. **画风冲突**：§8 已定为"二次元优先"，Shen/Yu 半写实锚点作废 → 六角色重画，**口型坐标与 sprite 网格须重新标定**。
5. **合规三条**：CN 标识办法 2025-09-01 施行（显式+隐式标识）；Steam 2024 起要求 AI 披露、2026-01 收紧为"玩家可体验内容"；Workshop mod 口径不确定，建议页面明示 AI 参与。
6. **许可**：Anima 非商用；RMBG 非商用；Illustrious/NoobAI 继承 Fair AI Public License 1.0-SD，**生成图商用条款需确认**（HF 原页抓取失败，仅据快照）；APISR/Real-ESRGAN（BSD-3）/rembg（MIT）较干净。
7. **云端风格可控性**：Seedream 默认偏厚涂/通用插画，把它拉到 §8 的线稿/平涂口径可能需 2–3 轮参考图与词表迭代。[推断]

## 9. 链接清单

**官方**
- Seedream 5.5（RGBA/多参考/2K）：https://docs.volcengine.com/docs/ark/seedream-5-5
- 图片生成 API（`background`/`watermark`/`sequential_image_generation`）：https://docs.volcengine.com/docs/ark/image-generation-api
- Ark 模型价格：https://docs.volcengine.com/docs/ark/model-pricing
- Seedream 提示词指南：https://docs.volcengine.com/docs/ark/seedream-4-0-5-0-prompt-guide
- Azure OpenAI 图像生成（透明底，gpt-image-1）：https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/dall-e
- OpenAI 溯源（C2PA+SynthID）：https://help.openai.com/en/articles/8912793-provenance-signals-in-content-processed-by-openai-tools
- ComfyUI Server/REST：https://docs.comfy.org/development/comfyui-server/comms_overview
- Ideogram 透明端点：https://developer.ideogram.ai/api-reference/images/generate/ideogram-3-transparent ；价格：https://ideogram.ai/pricing/?pricing_tab=api
- CN《人工智能生成合成内容标识办法》：https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm
- NovelAI V4.5：https://blog.novelai.net/novelai-diffusion-v4-5-curated-is-here-9e5ba1f628f3

**社区/评测**
- Nano Banana Pro 能力与 SynthID：https://simonwillison.net/2025/Nov/20/nano-banana-pro/
- 二次元 checkpoint 对比（2026-11 更新）：https://insiderllm.com/guides/best-anime-stylized-checkpoints-local-image-generation/
- Illustrious 提示词结构：https://github.com/sceneworks/sceneworks/blob/main/apps/web/public/prompt-guides/illustrious.md
- 抠图选型（BiRefNet/RMBG/isnet-anime）：https://github.com/MohamedAbdallah-14/prompt-to-asset/blob/main/docs/research/13-transparent-backgrounds/13d-matting-models-birefnet-rmbg-u2net.md
- rembg 生态（发丝/白边/后处理）：https://github.com/MohamedAbdallah-14/prompt-to-asset/blob/main/docs/research/16-background-removal-vectorization/16a-rembg-ecosystem.md
- 透明 alpha 变通（差异抠图）：https://github.com/MohamedAbdallah-14/prompt-to-asset/blob/main/docs/research/13-transparent-backgrounds/13b-difference-matting-and-chroma-keying.md
- 超分选型（APISR/anime_6B/AnimeSharp）：https://github.com/MohamedAbdallah-14/prompt-to-asset/blob/main/docs/research/17-upscaling-refinement/17a-esrgan-swinir-hat-family.md
- Midjourney 无官方 API：https://ideogram.ai/blog/does-midjourney-have-an-api/
- Steam/itch/Nexus AI 披露现状：https://tokenstrom.com/posts/ai-flood-hits-game-stores-what-steam-itch-io-and-nexus-mods-now-requir/
- Qwen-Image-Edit-2509 多图一致性：https://qwen.ai/blog?id=7a90090115ee193ce6a7f619522771dd9696dd93
- Anima 模型卡（非商用）：https://huggingface.co/circlestone-labs/Anima
