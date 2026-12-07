# 二次元（Anime Cel）角色提示词卡 — 30 角色

> 依据：`Handoff/AI美术风格规范.md` **§8 二次元画风强制约束**（用户 2026-12-08：维持二次元画风，禁止写实厚涂/照片级光影/真人比例）。
> 目标管线：**Animagine XL 4.0**（ComfyUI）/ Seedream（ARK）。本文件为可复制的批量出图底稿。
> 状态：`已实装` 六角色（Fiola/Selene/Shen/Yu/Witch/Misasa）以 `ArtSources/NPC/<角色>/Normal-00-doubao.png` 的**新形象**为准，不按原版立绘重画；其余按原版立绘识别。

## 1. 统一画风与背景（关键修正）

**背景：统一纯色键控（chroma key），不用白底。** 白底会在发缝、手臂与腰间的封闭空隙留下白色孔洞，泛洪抠图无法区分『白孔洞』与『白衣服』；键控色可整块去掉。
- 默认 **绿幕 `solid green background`（#00FF00）**；
- 若角色服装/头发含大面积绿色（Cecilia、Eden、Majika、Misasa、Nora），改用 **品红幕 `solid magenta background`（#FF00FF）**，避免键控吃掉服装；
- 不要出现渐变背景、地面阴影、投影、边框、文字、水印；背景只有一种纯色；
- 抠图后做 **despill**（绿色/品红外溢校正），白色/银色头发（Bai/Seran/Zoldak）尤其要检查绿边。

**画风标签（Animagine XL 4.0 语义，每条 prompt 必带）**：
```text
masterpiece, best quality, very aesthetic, absurdres, anime coloring, cel shading, clean lineart, dark outline, hard edge shadow, detailed eyes, layered highlights, hair strands, solid green background, chroma key, simple background, full body, standing, solo, looking at viewer, high detail
```
说明：`solid green background, chroma key` 为默认；换品红时替换为 `solid magenta background, chroma key`。`white background` **不再使用**（§8 原模板中的白底项按本文件更正）。

**负面词（统一）**：
```text
lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, cropped, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, blurry, realistic, photorealistic, 3d, painting, thick brush strokes, photo, depth of field, gradient background, scenery, multiple views, multiple girls, multiple boys, white background
```

## 2. 生成参数建议

| 项目 | 标准档（质量优先） | 加速档（4-8 步，需 LCM/Turbo/Lightning LoRA） |
| --- | --- | --- |
| 基础模型 | Animagine XL 4.0 | 同左 + LCM/Turbo LoRA |
| 单张情绪立绘 | **832×1216**（竖向） | 832×1216 |
| 三姿态设定图 | **1536×1024**（横向 3 格） | 1536×1024 |
| 采样步数 | **28** | **4-8** |
| CFG | **7.0** | **1.5-2.5** |
| 采样器 | **Euler a**（或 DPM++ 2M Karras） | Euler a |
| Clip skip | 2 | 2 |
| 高分辨率修复 | 1.5-2×（≥2030px 内容高度）后再裁边 | 同左 |
| 种子 | 每角色固定 master seed（见角色卡）；表情 seed = master+1…9 | 同左 |
| 背景 | solid green / 品红（见每卡「键控色」） | 同左 |
| 负面上限 | 77 token 内（SDXL 双编码器各自上限） | 同左 |

**内容高度与 tile 约束**：832×1216 渲染后人物内容仅约 1100-1200px，必须高分辨率修复 1.5-2× 或直接按 1024×2048 生成，使 **内容高度 ≥ 各角色 tile 高**（Fiola 1707 / Selene 1658 / Shen 1892 / Witch 2030 / Yu 1864 / Misasa 1734；新角色 Emily 1636 / Merchant 1742 / Barret 1657 / Nora 1594）→ 建议统一做到 **≥2000-2030px**，禁止 fit 上采样。

**一致性策略（§6）**：同角色只改「表情标签」一行；母版图作为参考图（ARK `image:[母版]` / ComfyUI img2img denoise 0.35-0.45）；组内 alpha 高度差 ≤2%；线宽偏差 ≤15%；每角色「标志物」在所有表情中位置/画法固定。

## 3. 标准 9 表情标签（通用基线）

| 组名 | 中文 | 英文标签（追加在角色/服装 tags 后） |
| --- | --- | --- |
| `Normal` | 平静自然 | `calm expression, looking at viewer, closed mouth` |
| `Smiling` | 温柔微笑 | `gentle smile, closed mouth, looking at viewer` |
| `Happy` | 开心笑 | `happy, open mouth, smile, cheerful` |
| `Sad` | 悲伤难过 | `sad, downturned mouth, looking down, frown` |
| `SadSmile` | 含泪的难过微笑 | `sad smile, teary eyes, smile` |
| `Worried` | 担忧不安 | `worried, furrowed brows, uneasy` |
| `Serious` | 认真严肃 | `serious expression, determined, closed mouth` |
| `Angry` | 生气 | `angry, frown, v-shaped eyebrows, angry eyes` |
| `Custom` | 特殊姿态/表情（按角色） | `special pose, see character custom note` |

各角色 character.json 实际组数可能少于 9 组（如 Merchant 只有 Custom/Normal）；批量时按实际组取标签，多出的 9 组标签留作备用。遮脸角色（Merchant/Rogue/Witch）的表情标签只改头部角度与身体姿态。

## 4. 角色卡（30）

### 1. Alissa
- **状态**：早期版本已做（暂不动）
- **身份**：公会接待员/女主角
- **身份 tags**：`1girl, young woman, auburn hair, long hair, side braid, amber eyes`
- **服装 tags**：`white puff-sleeve blouse, teal short capelet, gold clasp, brown leather corset, brown skirt, brown boots`
- **发型/发色**：赤褐色长发，侧编细辫垂胸前｜**瞳色**：琥珀色
- **服装/配色（中文核对）**：白色泡泡袖衬衫、青蓝色短披肩（金扣）、棕色皮革束腰与肩带、棕色短裙、棕色长靴
- **标志物（跨表情固定）**：胸前小徽章/十字挂坠、腰间皮带扣
- **表情组（3）**：Crying / Normal / Sad
- **Custom 说明**：苦笑/含泪
- **键控色**：`solid green background`｜**推荐 master seed**：`1101`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：温柔可靠的大姐姐气质。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Alissa/sprites/`

### 2. Astrid
- **状态**：未做
- **身份**：独眼女战士/弓箭手
- **身份 tags**：`1girl, tall woman, coral red hair, long hair, high ponytail, red eyes, black eyepatch`
- **服装 tags**：`dark green cloak, white shirt, black bracers, black gloves, brown shorts, green pouch, longbow`
- **发型/发色**：珊瑚红长发扎高马尾｜**瞳色**：红色（右眼戴黑色眼罩）
- **服装/配色（中文核对）**：墨绿色披风、白色衬衫、黑色护臂手套、棕色短裤、绿色皮质腰包、长弓
- **标志物（跨表情固定）**：黑色眼罩、胸前绿色披风扣
- **表情组（4）**：Angry / Normal / Sad / Smiling
- **Custom 说明**：嘲讽冷笑/拉弓姿态
- **键控色**：`solid green background`｜**推荐 master seed**：`1108`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：飒爽；眼罩在所有表情中位置固定。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Astrid/sprites/`

### 3. Bai
- **状态**：未做
- **身份**：武僧/格斗家
- **身份 tags**：`1boy, muscular, tan skin, white hair, short spiky hair, amber eyes`
- **服装 tags**：`yellow sleeveless top, fur trim, white sash, blue baggy pants, white wrist wraps, brown belt`
- **发型/发色**：白色短碎发、额前翘毛｜**瞳色**：琥珀色
- **服装/配色（中文核对）**：明黄色无袖短上衣（毛边）、白色腰带、蓝色宽腿裤、白色护腕与绑带、宽皮腰带
- **标志物（跨表情固定）**：黄色上衣+蓝色宽裤、手腕绷带
- **表情组（4）**：Confident / Happy / Normal / Smiling
- **Custom 说明**：握拳挑衅/抱臂自信笑
- **键控色**：`solid green background`｜**推荐 master seed**：`1115`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：小麦肤色、爽朗自信。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Bai/sprites/`

### 4. Barret
- **状态**：未做（需按§8重画）
- **身份**：铁匠
- **身份 tags**：`1boy, mature male, muscular, red bandana, grey beard, thick eyebrows, dark skin`
- **服装 tags**：`beige short-sleeve shirt, dark grey leather apron, brown wide belt, metal buckle, brown bracers, brown gloves, dark grey pants, brown boots`
- **发型/发色**：红色头巾包住头，灰色络腮胡与浓眉｜**瞳色**：深色
- **服装/配色（中文核对）**：米色短袖上衣、深灰色皮革围裙、棕色宽腰带（金属扣）、棕色皮革护腕与手套、深灰长裤、深棕皮靴
- **标志物（跨表情固定）**：红色头巾（首要识别点）、围裙皮背带与铆钉
- **表情组（3）**：Normal / Sad / Worried
- **Custom 说明**：摸下巴思考/叹气
- **键控色**：`solid green background`｜**推荐 master seed**：`1122`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：魁梧壮硕但保持二次元比例（6.5-7头身），不要写实肌肉纹理。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Barret/sprites/`

### 5. Cecilia
- **状态**：未做
- **身份**：贵族少女/见习魔法师
- **身份 tags**：`1girl, child, blonde hair, long hair, twin tails, blue eyes, blue hair bows`
- **服装 tags**：`green hooded capelet, gold clasp, blue dress, white collar, brown shoes`
- **发型/发色**：金色长发双马尾、蓝色蝴蝶结发饰｜**瞳色**：蓝色
- **服装/配色（中文核对）**：绿色连帽短斗篷（金色链扣）、蓝色连衣裙/衬裙、白色衬领、棕色小皮鞋
- **标志物（跨表情固定）**：蓝色发结+绿色斗篷金扣
- **表情组（7）**：Angry / Confident / Crying / Happy / Normal / Sad / Surprised
- **Custom 说明**：鼓起脸颊生气/害羞
- **键控色**：`solid magenta background`｜**推荐 master seed**：`1129`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：少女感、斗篷体积小；双马尾在所有表情中一致。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Cecilia/sprites/`

### 6. Dary
- **状态**：未做
- **身份**：青年骑士
- **身份 tags**：`1boy, young man, blue hair, short hair, blue eyes`
- **服装 tags**：`blue and gold light armor, chestplate, shoulder armor, dark blue scarf, leather gloves, bracers, brown belt`
- **发型/发色**：蓝色短发｜**瞳色**：蓝色
- **服装/配色（中文核对）**：蓝金配色轻甲（胸甲与肩甲）、深蓝色围巾、皮革手套与护臂、棕色皮带、蓝灰长裤
- **标志物（跨表情固定）**：蓝金胸甲+深蓝围巾
- **表情组（2）**：Normal / Smiling
- **Custom 说明**：单膝跪地/举剑礼
- **键控色**：`solid green background`｜**推荐 master seed**：`1136`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：青年男性、站姿挺拔。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Dary/sprites/`

### 7. Eden
- **状态**：未做
- **身份**：精灵神官
- **身份 tags**：`1boy, elf, pointed ears, green hair, long braid, green eyes`
- **服装 tags**：`white robe, gold trim, teal under-robe, gold sash, white long gloves`
- **发型/发色**：亮绿色超长单侧粗辫｜**瞳色**：绿色
- **服装/配色（中文核对）**：白色长袍配金色滚边、青色内衬长袍、金色腰带与挂饰、白色长手套
- **标志物（跨表情固定）**：绿色长辫、白袍金边
- **表情组（6）**：Eyeroll / Happy / Normal / Sad / Smiling / Worried
- **Custom 说明**：无奈翻白眼/低头祈祷
- **键控色**：`solid magenta background`｜**推荐 master seed**：`1143`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：尖耳、中性温柔。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Eden/sprites/`

### 8. Elan
- **状态**：未做
- **身份**：青年冒险者
- **身份 tags**：`1boy, young man, ash blonde hair, short hair, brown eyes`
- **服装 tags**：`beige cloth shirt, brown leather shoulder guard, bracers, cream sash, dark grey trousers, fingerless gloves`
- **发型/发色**：灰金色短发、略翘｜**瞳色**：棕色
- **服装/配色（中文核对）**：米色布衣、棕色皮革护肩与护腕、奶油色布腰带、深灰长裤、无指手套
- **标志物（跨表情固定）**：皮革护肩与布腰带层次
- **表情组（4）**：Normal / Sad / Smiling / Worried
- **Custom 说明**：抓后脑勺傻笑/低头
- **键控色**：`solid green background`｜**推荐 master seed**：`1150`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：普通青年、邻家感。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Elan/sprites/`

### 9. Emily
- **状态**：未做（需按§8重画）
- **身份**：少女炼金术士
- **身份 tags**：`1girl, teenager, blue hair, short hair, twin braids, blue eyes, round red glasses, white beret`
- **服装 tags**：`white high-collar blouse, black buttons, yellow short capelet, gold trim, navy dress, red hem, brown wide belt, potion vials, brown leather satchel, light purple pantyhose, wooden staff`
- **发型/发色**：蓝色短发配两束细长辫子、鬓角蓝色小珠饰｜**瞳色**：蓝色
- **服装/配色（中文核对）**：白色贝雷帽、红色细圆框眼镜、白色立领长袖衬衫（黑扣）、明黄色短披肩（金边与金色绳结）、藏青色连衣裙（暗红裙边）、棕色宽腰带挂黄/蓝/绿三支药水瓶、黑色护腕、棕色皮质单肩包（绿色草药与白布）、浅灰紫裤袜、木制法杖
- **标志物（跨表情固定）**：红框眼镜+黄色披肩+药水瓶腰带
- **表情组（7）**：Custom / Happy / Normal / Sad / Smiling / Surprised / Worried
- **Custom 说明**：双手举布包遮脸、只露眼睛
- **键控色**：`solid green background`｜**推荐 master seed**：`1157`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：Custom 为双手把布包举到脸前遮住半张脸（害羞/神秘）。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Emily/sprites/`

### 10. Falken
- **状态**：未做（组数最多，优先度低）
- **身份**：落魄中年冒险者/情报屋
- **身份 tags**：`1boy, mature male, light brown hair, short hair, brown eyes, stubble`
- **服装 tags**：`grey-blue long coat, beige scarf, metal shoulder pauldron, brown gloves, brown boots, wooden cane`
- **发型/发色**：浅棕/橘棕短发｜**瞳色**：棕色
- **服装/配色（中文核对）**：灰蓝色长风衣、米色围巾、左肩金属护肩、棕色手套、棕色长裤与靴、木手杖
- **标志物（跨表情固定）**：左肩金属护肩、长手杖
- **表情组（11）**：ComedicAngry / DrunkEyeroll / DrunkHappy / DrunkSmiling / Eyeroll / Happy / Normal / Sad / Smiling / Surprised / Worried
- **Custom 说明**：举杯大笑/醉眼
- **键控色**：`solid green background`｜**推荐 master seed**：`1164`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：11 组表情；先做主线，醉酒组用同 seed + drunk/blush 标签派生。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Falken/sprites/`

### 11. Fiola
- **状态**：已实装，需按§8重画
- **身份**：图书管理员/学者
- **身份 tags**：`1girl, blonde hair, long hair, side braids, amber eyes, round glasses`
- **服装 tags**：`white puff-sleeve blouse, black bowtie, red gem brooch, brown leather underbust corset, dark grey long skirt, black pantyhose, brown loafers`
- **发型/发色**：金棕色长发、侧分刘海、两缕细麻花辫垂胸前｜**瞳色**：琥珀金
- **服装/配色（中文核对）**：细圆框眼镜、白色泡泡袖衬衫、黑色领结与橙红宝石胸针、棕色皮革束腰（金属扣）、深灰色长裙、黑色连裤袜、深棕乐福鞋、双手交叠身前
- **标志物（跨表情固定）**：圆框眼镜+黑领结+红宝石胸针（跨表情固定）
- **表情组（10）**：Angry / Custom01 / Happy / Normal / Sad / SadSmile / Serious / Smiling / StandardSprite / Worried
- **Custom 说明**：低头扶眼镜/抱书
- **键控色**：`solid green background`｜**推荐 master seed**：`1171`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：最终形象以 ArtSources/NPC/Fiola/Normal-00-doubao.png 为准；Custom01→Custom、StandardSprite→Normal。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Fiola/sprites/`

### 12. Gilbert
- **状态**：未做
- **身份**：贵族青年骑士
- **身份 tags**：`1boy, young man, blonde hair, short hair, blue eyes`
- **服装 tags**：`white and gold knight formal wear, gold cape lining, black gloves, fur cuffs, sword, gold belt`
- **发型/发色**：金色短发、刘海侧分｜**瞳色**：蓝色
- **服装/配色（中文核对）**：白色金边骑士礼服、金色披风内衬、黑色手套配毛绒袖口、佩剑、金色腰带
- **标志物（跨表情固定）**：金边白礼服+毛绒手套
- **表情组（7）**：DrunkHappy / DrunkSmiling / Happy / Normal / SadSmile / Smiling / Surprised
- **Custom 说明**：举剑行礼/脸红
- **键控色**：`solid green background`｜**推荐 master seed**：`1178`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：贵公子；醉酒组用 blush 标签。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Gilbert/sprites/`

### 13. Hopi
- **状态**：未做（半身/矮小角色）
- **身份**：矮人商人/飞行商人
- **身份 tags**：`1boy, short stature, aviator cap, goggles, brown leather cap`
- **服装 tags**：`red coat, fur trim, goggles, gloves, dark trousers`
- **发型/发色**：棕色皮质飞行帽配护目镜｜**瞳色**：护目镜阴影
- **服装/配色（中文核对）**：红色大衣配毛领、深色护目镜、手套、深色长裤
- **标志物（跨表情固定）**：飞行帽+护目镜+红大衣
- **表情组（3）**：Happy / Normal / Sad
- **Custom 说明**：竖起大拇指
- **键控色**：`solid green background`｜**推荐 master seed**：`1185`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：体型矮壮；保持同一构图比例（半身像感）。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Hopi/sprites/`

### 14. Luana
- **状态**：未做
- **身份**：紫发女剑士
- **身份 tags**：`1girl, purple hair, long hair, purple eyes`
- **服装 tags**：`purple and silver high-collar armor, spiked shoulder armor, green skirt, white long gloves, long katana`
- **发型/发色**：紫色长直发｜**瞳色**：紫色
- **服装/配色（中文核对）**：紫银配色高领军甲、带尖角肩甲、绿色长裙、白色长手套、双手抱长刀
- **标志物（跨表情固定）**：高领紫银甲+背后长刀
- **表情组（5）**：Angry / Happy / Normal / Sad / Smiling
- **Custom 说明**：扛刀回眸
- **键控色**：`solid green background`｜**推荐 master seed**：`1192`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：冷艳女剑士。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Luana/sprites/`

### 15. Majika
- **状态**：未做
- **身份**：学者/魔女
- **身份 tags**：`1girl, mature woman, blonde hair, long hair, green eyes`
- **服装 tags**：`green robe, dark green collar, white under-layer, green cloak, brown belt, red book`
- **发型/发色**：金色长直发｜**瞳色**：绿色
- **服装/配色（中文核对）**：绿色长袍（深绿翻领）、白色内衬、绿色斗篷、棕色腰带、手持红皮书
- **标志物（跨表情固定）**：绿袍+红皮书
- **表情组（6）**：Angry / Custom / Eyeroll / Normal / Smiling / Surprised
- **Custom 说明**：翻书/扶额无奈
- **键控色**：`solid magenta background`｜**推荐 master seed**：`1199`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：年长学者气质，表情克制。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Majika/sprites/`

### 16. Merchant
- **状态**：未做（需按§8重画）
- **身份**：神秘旅行商人
- **身份 tags**：`1boy, masked, kitsune mask, white fox mask, red markings, hooded cloak, purple robe, grey scarf`
- **服装 tags**：`purple hooded long robe, fox mask, thick grey knit scarf, brick red wide sleeves, gold trim, wooden carrying pole, metal lantern, jars, brown leather bag, potion bottles`
- **发型/发色**：兜帽遮发（无需发色）｜**瞳色**：白色狐狸面具细长眼孔
- **服装/配色（中文核对）**：紫色连帽长袍（兜帽布贴与干草药装饰、兽耳状凸起）、白色狐狸面具（红色纹样）、灰色厚针织围巾、砖红色宽袖与金色滚边、蓝/赭黄内衬、棕色皮手套、木杆挑担（金属灯笼/货罐/布卷）、棕色皮包与药水瓶
- **标志物（跨表情固定）**：狐狸面具+紫色兜帽+挑担灯笼
- **表情组（2）**：Custom / Normal
- **Custom 说明**：抬手打招呼掌心向前
- **键控色**：`solid green background`｜**推荐 master seed**：`1206`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：面具遮脸→表情差分靠姿态/头部角度；Custom 为抬起右手打招呼（掌心向前）。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Merchant/sprites/`

### 17. Misasa
- **状态**：已实装，需按§8重画
- **身份**：部落女战士
- **身份 tags**：`1girl, dark skin, tan skin, purple hair, high ponytail, amber eyes`
- **服装 tags**：`green tribal crop top, fur trim, leather bracers, wraps, brown belt, pouch, dark shorts`
- **发型/发色**：紫色高马尾｜**瞳色**：琥珀/金色
- **服装/配色（中文核对）**：绿色部落风短上衣（毛边）、皮革护腕与绑带、棕色腰包与皮带、深色短裤
- **标志物（跨表情固定）**：古铜肤色+紫色高马尾+绿色毛边短装
- **表情组（1）**：Normal
- **Custom 说明**：抱臂/叉腰
- **键控色**：`solid magenta background`｜**推荐 master seed**：`1213`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：只有 Normal 组；以 ArtSources/NPC/Misasa/Normal-00-doubao.png 为准。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Misasa/sprites/`

### 18. Nora
- **状态**：未做
- **身份**：牧师/治愈师
- **身份 tags**：`1girl, green hair, long hair, twin braids, green eyes`
- **服装 tags**：`white hooded robe, gold trim, arrow pattern, grey scarf, gold headband, teal inner dress, grey sash`
- **发型/发色**：绿色长发，两束细辫垂在围巾两侧｜**瞳色**：绿色
- **服装/配色（中文核对）**：白色连帽长袍（金色滚边与箭头纹样）、灰色围巾、金色额带、青蓝色内衬长裙、灰色宽腰封
- **标志物（跨表情固定）**：白袍金边+绿发+灰围巾
- **表情组（7）**：Happy / Normal / Sad / SadSmile / Smiling / Surprised / Worried
- **Custom 说明**：双手合十祈祷
- **键控色**：`solid magenta background`｜**推荐 master seed**：`1220`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：宗教感、温和；兜帽在所有表情中一致。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Nora/sprites/`

### 19. Rogue
- **状态**：未做
- **身份**：盗贼/刺客
- **身份 tags**：`1boy, rogue, hooded cloak, scarf covering mouth, hidden face`
- **服装 tags**：`grey hooded cloak, grey scarf covering mouth, leather chest guard, bracers, dark pants, belt`
- **发型/发色**：兜帽遮住（仅露少量）｜**瞳色**：兜帽阴影/面罩
- **服装/配色（中文核对）**：灰色连帽斗篷、灰色围巾遮住下半张脸、皮革护胸与护臂、深色裤子、皮带
- **标志物（跨表情固定）**：灰兜帽+围巾遮面
- **表情组（3）**：Custom / Normal / Surprised
- **Custom 说明**：隐入阴影/侧身警戒
- **键控色**：`solid green background`｜**推荐 master seed**：`1227`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：遮脸角色→表情差分靠头部角度/身体姿态。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Rogue/sprites/`

### 20. Saintess
- **状态**：未做
- **身份**：圣殿圣女
- **身份 tags**：`1girl, blonde hair, long wavy hair, blue eyes, crown, circlet`
- **服装 tags**：`white and gold holy robe, blue gold front panel, golden sun staff, wide sleeves`
- **发型/发色**：金色长卷发、头顶蓝金冠冕｜**瞳色**：蓝色
- **服装/配色（中文核对）**：白色金边圣袍（蓝金前襟）、金色太阳纹权杖、宽大袖子
- **标志物（跨表情固定）**：太阳纹权杖+蓝金冠冕+金色卷发
- **表情组（10）**：Confident / Crying / DrunkenHappy / DrunkenSad / DrunkenSmiling / Eyeroll / Happy / Normal / Sad / Smiling
- **Custom 说明**：举杖祝福
- **键控色**：`solid green background`｜**推荐 master seed**：`1234`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：10 组含醉酒；权杖与冠冕跨表情固定。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Saintess/sprites/`

### 21. Selene
- **状态**：已实装，需按§8重画
- **身份**：狐耳少女（神秘）
- **身份 tags**：`1girl, pink hair, long hair, twin braids, red eyes, white fox ears, hood`
- **服装 tags**：`white fox-ear hooded cape, dark grey long coat, gold embroidery, wide sleeves, arms crossed`
- **发型/发色**：粉色长直发、双麻花辫｜**瞳色**：红色
- **服装/配色（中文核对）**：白色狐狸耳连帽斗篷、深灰色长外套（金色纹饰）、宽袖、双臂交叠
- **标志物（跨表情固定）**：白色狐耳兜帽+粉发双辫+金纹深灰袍
- **表情组（3）**：Angry / Normal / Smiling
- **Custom 说明**：闭眼浅笑
- **键控色**：`solid green background`｜**推荐 master seed**：`1241`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：以 ArtSources/NPC/Selene/Normal-00-doubao.png 为准。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Selene/sprites/`

### 22. Seran
- **状态**：未做
- **身份**：老练佣兵/雪原战士
- **身份 tags**：`1boy, mature male, silver white hair, beard, blue eyes`
- **服装 tags**：`one-shoulder white fur mantle, blue purple top, metal bracers, brown belt, battle axe`
- **发型/发色**：银白色短发与胡须｜**瞳色**：蓝色
- **服装/配色（中文核对）**：单肩白色毛皮披风、蓝紫色上衣、金属护臂、棕色皮带、长柄战斧
- **标志物（跨表情固定）**：单肩白毛皮+战斧
- **表情组（4）**：Normal / Sad / Smiling / Surprised
- **Custom 说明**：拄斧而立
- **键控色**：`solid green background`｜**推荐 master seed**：`1248`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：稳重老佣兵。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Seran/sprites/`

### 23. Shen
- **状态**：已实装，需按§8重画
- **身份**：东方剑客
- **身份 tags**：`1boy, long black hair, high ponytail, fox mask on side of head, green gem earring`
- **服装 tags**：`white haori, black trim, gold crest, dark blue sash, black hakama, katana`
- **发型/发色**：黑色长发高马尾｜**瞳色**：深色
- **服装/配色（中文核对）**：白色羽织（黑色滚边、金色家纹）、斜戴白色狐面（红色纹样）、绿色宝石耳坠、深蓝腰带、黑色袴、佩刀
- **标志物（跨表情固定）**：侧戴狐面+白羽织黑滚边+太刀
- **表情组（2）**：Normal / Smiling
- **Custom 说明**：握刀侧身/回眸
- **键控色**：`solid green background`｜**推荐 master seed**：`1255`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：以 ArtSources/NPC/Shen/Normal-00-doubao.png 为准。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Shen/sprites/`

### 24. Tavi
- **状态**：未做（组数多）
- **身份**：红衣弓手/游侠
- **身份 tags**：`1boy, purple hair, short spiky hair, purple eyes`
- **服装 tags**：`brick red short robe, high collar, gold buttons, yellow lining, brown belt, boots`
- **发型/发色**：紫色短刺发｜**瞳色**：紫色
- **服装/配色（中文核对）**：砖红色短袍（金色纽扣与高领）、黄色内衬、棕色皮带与靴、深色绑腿
- **标志物（跨表情固定）**：红袍+紫发+金扣
- **表情组（10）**：Confident / DrunkenEyeroll / DrunkenHappy / DrunkenSmiling / Eyeroll / Happy / Normal / Sad / Smiling / Surprised
- **Custom 说明**：拉弓/叉腰
- **键控色**：`solid green background`｜**推荐 master seed**：`1262`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：10 组含醉酒；先做主线再派生。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Tavi/sprites/`

### 25. Tsuki
- **状态**：未做
- **身份**：蓝发忍者少女
- **身份 tags**：`1girl, dark blue hair, high ponytail, red hairband, blue eyes, ninja`
- **服装 tags**：`dark blue ninja outfit, crossed collar, red sash, red lining, grey baggy pants, arm wraps, scarf`
- **发型/发色**：深蓝色头发扎高马尾、红色发带｜**瞳色**：蓝色
- **服装/配色（中文核对）**：深蓝色忍者装（交领短上衣）、红色腰带与红色内衬、灰色宽裤、手臂绑带与护腕、围巾
- **标志物（跨表情固定）**：红发带+深蓝忍装+灰裤
- **表情组（6）**：Custom01 / Custom02 / Happy / Normal / Sad / Smiling
- **Custom 说明**：结印/蹲姿
- **键控色**：`solid green background`｜**推荐 master seed**：`1269`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：Custom01/02 为两种特殊姿态（参考原画）。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Tsuki/sprites/`

### 26. Vinzent
- **状态**：未做
- **身份**：海贼/冒险者船长
- **身份 tags**：`1boy, red hair, long hair, red eyes, tricorn hat`
- **服装 tags**：`blue and white captain coat, gold trim, tricorn hat, white cravat, brown belt, gloves, sword`
- **发型/发色**：红色长发｜**瞳色**：红色
- **服装/配色（中文核对）**：蓝白配色船长外套（金边）、三角帽、白色领巾、棕色皮带与手套、长剑
- **标志物（跨表情固定）**：三角帽+蓝白金边外套
- **表情组（5）**：Confident / Custom1 / Eyeroll / Happy / Smiling
- **Custom 说明**：举剑大笑
- **键控色**：`solid green background`｜**推荐 master seed**：`1276`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：张扬自信。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Vinzent/sprites/`

### 27. Witch
- **状态**：已实装，需按§8重画
- **身份**：神秘女巫
- **身份 tags**：`1girl, very long black hair, hair over face, red lips, horned white skull mask`
- **服装 tags**：`dark purple robe, black fur collar, gold waist ornament, pendant`
- **发型/发色**：极长黑发遮住大半张脸｜**瞳色**：红唇、露出眼睛
- **服装/配色（中文核对）**：带角白色骨质面具（遮上半脸）、深紫色长袍、黑色毛领、金色腰饰与挂坠
- **标志物（跨表情固定）**：白色骨面具+黑紫毛领长袍
- **表情组（2）**：Custom / Normal
- **Custom 说明**：单手抚面具
- **键控色**：`solid green background`｜**推荐 master seed**：`1283`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：以 ArtSources/NPC/Witch/Normal-00-doubao.png 为准；Custom 为面具位置/姿态变化。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Witch/sprites/`

### 28. WitchAlternate
- **状态**：未做
- **身份**：黑发魔女（另一形态）
- **身份 tags**：`1girl, long black hair, red eyes, black fur collar, fur hat`
- **服装 tags**：`black fur collar, dark purple crop top, fur trim, purple long skirt, black gloves, red neck ornament`
- **发型/发色**：黑色长直发、厚重发量｜**瞳色**：红色
- **服装/配色（中文核对）**：黑色毛绒大领/毛绒帽、深紫色短上衣（毛边）、紫色长裙、黑色手套、红色领饰
- **标志物（跨表情固定）**：黑色大毛领+深紫外衣+红领饰
- **表情组（7）**：Angry / Crying / Custom / Custom2 / Normal / Sad / Serious
- **Custom 说明**：掀帽/抱臂冷笑
- **键控色**：`solid green background`｜**推荐 master seed**：`1290`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：与 Witch 区分：不戴骨面具、露脸。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/WitchAlternate/sprites/`

### 29. Yu
- **状态**：已实装，需按§8重画
- **身份**：东方青年（携带包裹）
- **身份 tags**：`1boy, long black hair, green gem earring`
- **服装 tags**：`white kimono, blue gradient hem, black haori, blue sash, blue cloth bundle`
- **发型/发色**：黑色长发｜**瞳色**：深色
- **服装/配色（中文核对）**：白色和服（下摆蓝色渐变）、黑色羽织、蓝色腰带、绿色宝石耳坠、抱蓝色布包
- **标志物（跨表情固定）**：蓝白渐变和服+蓝色布包
- **表情组（2）**：Custom / Normal
- **Custom 说明**：抱包裹侧身
- **键控色**：`solid green background`｜**推荐 master seed**：`1297`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：以 ArtSources/NPC/Yu/Normal-00-doubao.png 为准；Custom 为特殊姿态。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Yu/sprites/`

### 30. Zoldak
- **状态**：未做
- **身份**：老骑士/圣骑士
- **身份 tags**：`1boy, mature male, white hair, white beard, armor`
- **服装 tags**：`white and gold heavy armor, red cape, red lining, gold shoulder armor, sword`
- **发型/发色**：白色短发与白胡须｜**瞳色**：深色
- **服装/配色（中文核对）**：金白重甲（红色披风与内衬）、金色肩甲与头盔配件、长剑
- **标志物（跨表情固定）**：金白重甲+红披风+白胡子
- **表情组（4）**：Angry / EyeRoll / Normal / Sad
- **Custom 说明**：拄剑而立/抱臂
- **键控色**：`solid green background`｜**推荐 master seed**：`1304`｜**分辨率**：832×1216（单张）/ 1536×1024（三姿态）
- **备注**：威严老骑士。
- **原版参考**：`F:/dsh-tmp/guildwork/assets/characters/Zoldak/sprites/`

## 5. 生产顺序

1. **锚点**：先出 Fiola 二次元 3 姿态锚点（键控绿幕），与现有 Fiola 版对比，确认 §8 指标后锁定风格块。
2. **六角色重画**：Fiola → Selene/Shen/Yu/Witch/Misasa（母版 → 表情派生）。
3. **新角色批次**：Barret → Merchant → Emily → Nora → Falken → 其余；Barret/Merchant/Emily 最优先。
4. **后处理**：键控抠图 + despill → 内容高度校验（≥tile 高）→ sha256 → npc_matte_seeds.json → FACES 标定 → npc_speech_frames.py 出帧。

---

生成/更新：art-npc 子代理，2026-12-08；配合 `tools/npc_speech_frames.py`（FACES）与 `ArtSources/npc_matte_seeds.json` 使用。