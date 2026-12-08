# UI 与物品图标重绘方案（清单、风险分级、流水线与批次）

> 子任务交付：UI / 物品图标盘点与重绘方案。**只测绘、只出任务单，本轮没有生成任何新图**：GPU/ComfyUI 被怪物批次占用（约 23:00 释放），按要求未开可见窗口、未启动游戏、未改真实游戏目录与 tools/payload、tools/stages.json，未 commit。
> 统一性约束以 [美术统一性规范-2026-12-08](美术统一性规范-2026-12-08.md) 为准；本文所有阈值、三件套、合成验收都按该规范执行。

## 0. 结论

1. **UI 资产比台账的 214 更大**：G 家族 14 图集 / **214 精灵 / 16 页**之外，还有 **62 个带真实九宫格 border 的元件**（其中 8 个在 G 图集内）、**290 个独立 UI 精灵名**、以及散落在场景图集里的 **21 个 UI 元件**。去重后 **约 528 个唯一 UI 元件**。
2. **物品图标 460 个唯一名 / 906 个实例**（跨容器重复 250 个），主尺寸 256×256；**技能/被动/状态图标 843 个唯一名**（128×128 族）。三者合计 **约 1,750 个唯一绘制单元**。
3. **九宫格信息是这次最有价值的发现**：直接从干净副本的 Sprite 对象读出 m_Border，得到 62 个可拉伸元件的精确边距（例如 SpeechBubble 136/76/95/58、ItemFrame* 16px、GeneralFrameV4 320/104、ProgressBarV2 64/0）。有了这套边距，替换时**结构可以逐像素保真**，这是 UI 批次低风险的前提。
4. **现状调色板实测**：面板类已落在规范区间（S .224 / V .693 / 暖色 80.7% / 金调 hue 37.4°），但**物品图标偏灰偏暗（S .146 / V .487，512 族 hue 中位 60°）**、**战斗 UI 过艳（S .621）**——这两类是“放进游戏不协调”的主因。
5. **推荐方案 B（AI 原绘 + 程序派生 + 九宫格保留）**：只对“一张设计”生成原绘，品质/状态/选中态用脚本着色派生，避免同族出现 6 种金、3 种绿。
6. **批次**：UI 第一批（12 张卡、80 个精灵引用、约 **4.4 GPU 小时 / 10 人时**）→ 物品第一批（6 张卡、64 枚、约 **4.9 GPU 小时 / 12 人时**）→ 其余 U2/U3/I2/I3。全量约 **45–63 GPU 小时 + 124–150 人时**（人时是瓶颈，不是 GPU）。

## 1. 清单与测绘口径

### 1.1 数据源（全部只读）

| 项 | 路径 |
|---|---|
| 图集扫描清单 | `F:/dsh-tmp/guildwork/atlas-scan.json`（217 实例 / 151 目录） |
| 图集导出 | `F:/dsh-tmp/guildwork/assets/clean/<图集>/atlas.json + sprites/ + pages/ + sheet.jpg` |
| 独立精灵导出 | `F:/dsh-tmp/guildwork/assets/standalone/<容器>/sprites.json + sprites/` |
| 九宫格边距（本次新测） | 干净副本 resources.assets / sharedassets0-3 的 Sprite m_Border，脚本产物 `F:/dsh-tmp/ui-sprite-borders.json`（6326 个 Sprite，62 个 border>0） |
| 本次清单产物 | `F:/dsh-tmp/ui-g-inventory.json`（G 家族逐精灵）、`F:/dsh-tmp/ui-bordered.json`（62 九宫格）、`F:/dsh-tmp/ui-palette-before.json`（调色板实测） |
| 联系表 | [Release/Atlas-Family-UI.jpg](../Release/Atlas-Family-UI.jpg)（原图集）、`F:/dsh-tmp/ui-sheet-9slice.jpg`（62 九宫格）、`F:/dsh-tmp/ui-sheet-u1targets.jpg`（第一批目标） |

### 1.2 G 家族：14 图集 / 214 精灵 / 16 页

| 图集 | 精灵 | 页 | 尺寸范围 | 九宫格 | 台账状态 |
|---|---|---|---|---|---|
| GeneralUI_SpriteAtlas | 6 | 1 | 484×76 ~ 1117×1411 | 6 | 调色待复审 |
| DialogueSystemUI_SpriteAtlas | 4 | 1 | 210×92 ~ 1959×475 | 0 | 原始 |
| ChurchUI_SpriteAtlas | 11 | 2 | 218×218 ~ 482×326 | 0 | 原始 |
| CharacterSheetOverviewSpriteAtlas | 23 | 1 | 267×124 ~ 2048×2048 | 0 | 原始 |
| BattleSceneUI | 45 | 2 | 112×75 ~ 2048×1024 | 2 | 原始 |
| StatsTableUI_SpriteAtlas | 6 | 1 | 544×279 ~ 1422×930 | 0 | 原始 |
| SkillTree_SpriteAtlas | 19 | 1 | 380×502 ~ 1739×1163 | 0 | 原始 |
| AchievementsIconSpriteAtlas | 22 | 1 | 256×256 ~ 512×512 | 0 | 原始 |
| AttributesIcon_SpriteAtlas | 7 | 1 | 83×71 ~ 153×102 | 0 | 原始 |
| BattleStatIcon_SpriteAtlas | 9 | 1 | 87×82 ~ 127×111 | 0 | 原始 |
| ResistancesIcon_SpriteAtlas | 10 | 1 | 77×78 ~ 127×126 | 0 | 原始 |
| FilterButtonItemAtlas | 21 | 1 | 64×64 ~ 64×64 | 0 | 调色待复审 |
| FilterButtonWeaponType_SpriteAtlas | 27 | 1 | 64×64 ~ 64×64 | 0 | 调色待复审 |
| UIButtonHintsAtlas | 4 | 1 | 138×215 ~ 222×224 | 0 | 调色待复审 |

按功能拆分（本次重算）：筛选按钮 48、图标 36、按钮 31、标签页 16、面板/底图 22、地图标记高亮 18、框/槽 12、条 6、杂项 16、场景 UI 3。

- **九宫格 8 个**：GeneralUI 全家 6 个（GeneralFancyFrameUI、GeneralFrameV2、GeneralFrameV2 Ornaments、GeneralFrameV2 - Small、ProgressBarV2、ProgressBarV2Mask）+ BattleSceneUI 的 TimelineV3、ActionButtonsHotkeyBar。
- **固定图 206 个**：图标（成就 22、属性 7、战斗数值 9、抗性 10、按键提示 4）、筛选按钮 48（3 态）、标签页 16、教堂按钮 9、战斗动作按钮与标记、面板底图（DialogueBox 1959×475、OverviewWindowV2 2048×1154、TableBackground 2048×2048、19 张技能树背景）。
- 注意 GeneralUI_SpriteAtlas 单页 4096×2048，**已整页程序调色并同步进主包**；BattleSceneUI、UIButtonHintsAtlas 在 resources.assets + 主包 + DLC **三份副本**，替换必须三处同步。

### 1.3 九宫格（可拉伸）vs 固定图：62 个真实 border

m_Border 是 Unity 里 9-slice 的真实边距；border>0 才可能被 Image.type=Sliced 使用。下表按面积排序（完整 JSON 见 `F:/dsh-tmp/ui-bordered.json`）。**拉伸时必须保证 border 内像素宽度不变、中心区无装饰**。

| 元件 | 尺寸 | border [L,B,R,T] | 类型 | 容器 |
|---|---|---|---|---|
| TimelineV3 | 2048×2048 | [177, 0, 174, 0] | 条/进度 | resources |
| AltGeneralFrameV4 | 1645×1610 | [24, 23, 18, 23] | 框/面板 | sharedassets2 |
| MapBackground | 2048×914 | [46, 36, 52, 47] | 底层/遮罩 | sharedassets3 |
| MemberFrame | 850×2000 | [171, 83, 177, 77] | 框/面板 | sharedassets2 |
| MemberAddFrame | 850×2000 | [166, 83, 167, 80] | 框/面板 | sharedassets2 |
| GeneralFrameV2 - Small | 1117×1411 | [11, 8, 6, 9] | 框/面板 | sharedassets0 |
| GeneralFrameV2 Ornaments | 1117×1411 | [226, 245, 217, 255] | 框/面板 | sharedassets0 |
| GeneralInnerFrameV2 | 1132×1143 | [27, 28, 22, 25] | 框/面板 | sharedassets1 |
| SaveWindowUI | 1024×1024 | [0, 44, 0, 66] | 窗口 | sharedassets1 |
| FrameV5Frames | 960×875 | [244, 145, 178, 79] | 框/面板 | sharedassets3 |
| FrameV5Inside | 960×875 | [244, 145, 178, 79] | 框/面板 | sharedassets3 |
| GeneralFrameV2 | 811×1024 | [24, 33, 18, 23] | 框/面板 | sharedassets0 |
| UIObjectivesPart5 | 660×1172 | [0, 186, 0, 110] | HUD 条 | sharedassets2 |
| FrameLabelV2 | 1262×338 | [150, 0, 150, 0] | 框/面板 | sharedassets1 |
| GeneralFancyFrameUI | 1024×384 | [181, 115, 181, 115] | 框/面板 | sharedassets0 |
| ItemFrameLegendary | 557×648 | [16, 16, 16, 16] | 框/面板 | sharedassets1 |
| ItemFrameDivine | 557×648 | [16, 16, 15, 15] | 框/面板 | sharedassets1 |
| ItemFrameRare | 557×648 | [16, 15, 15, 16] | 框/面板 | sharedassets1 |
| ItemFrameUncommon | 557×648 | [14, 15, 14, 15] | 框/面板 | sharedassets1 |
| ItemFrameEpic | 557×648 | [15, 16, 16, 15] | 框/面板 | sharedassets1 |
| ItemFrameCommon | 557×648 | [16, 16, 17, 16] | 框/面板 | sharedassets1 |
| ReportsBar | 190×1794 | [97, 272, 93, 274] | 条/进度 | sharedassets2 |
| MapLocationLabel | 1390×245 | [27, 28, 31, 27] | 铭牌/标签 | sharedassets2 |
| GeneralFrameV4 | 1024×327 | [320, 104, 320, 104] | 框/面板 | sharedassets1 |
| GeneralGuildBar | 1889×171 | [936, 0, 953, 0] | 条/进度 | sharedassets2 |
| ActionButtonsHotkeyBar | 1562×174 | [231, 0, 228, 0] | 按钮 | resources |
| GenericLineFrameHighlighted | 512×512 | [112, 103, 99, 94] | 框/面板 | sharedassets1 |
| GenericLineFrame | 512×512 | [19, 19, 19, 19] | 框/面板 | sharedassets1 |
| QuestmapSelectionMarker | 512×512 | [173, 180, 174, 180] | 标记/选中 | sharedassets1 |
| MemberFrameV2 | 512×512 | [32, 32, 161, 33] | 框/面板 | sharedassets2 |
| GeneralHighlightInnerV4 | 934×273 | [320, 104, 320, 104] | 其他 | sharedassets1 |
| GeneralFrameInnerV4 | 934×273 | [320, 104, 320, 104] | 框/面板 | sharedassets1 |
| UIObjectivesPart4 | 781×309 | [176, 0, 0, 0] | HUD 条 | sharedassets2 |
| MainMenuButton | 1200×200 | [267, 0, 307, 0] | 按钮 | sharedassets1 |
| SpeechBubble | 560×323 | [136, 76, 95, 58] | 气泡 | sharedassets2 |
| SimpleIconFrame | 418×418 | [30, 29, 30, 30] | 框/面板 | sharedassets1 |
| PartyMemberFrame | 359×482 | [10, 10, 8, 10] | 框/面板 | sharedassets2 |
| SimpleIconFrameV2 | 390×390 | [31, 30, 30, 30] | 框/面板 | sharedassets1 |
| AdventurerUIBar | 1802×77 | [902, 0, 900, 0] | 条/进度 | sharedassets2 |
| GeneralInnerFrameLabelV2 | 719×188 | [72, 37, 71, 59] | 框/面板 | sharedassets2 |
| FrameLabelV3 | 997×132 | [105, 8, 105, 8] | 框/面板 | sharedassets1 |
| DayLabel | 512×256 | [154, 100, 154, 92] | 铭牌/标签 | sharedassets2 |
| GeneralButtonV4InnerSelected | 472×222 | [174, 25, 174, 25] | 按钮 | sharedassets3 |
| GeneralButtonV4Inner | 472×222 | [174, 25, 174, 25] | 按钮 | sharedassets3 |
| GeneralButtonV4Frame | 472×222 | [174, 25, 174, 25] | 框/面板 | sharedassets3 |
| SkillFrame | 300×297 | [150, 151, 150, 146] | 框/面板 | sharedassets3 |
| UIObjectivesPart3 | 915×76 | [435, 0, 437, 0] | HUD 条 | sharedassets2 |
| GenericFrameV2 | 256×256 | [24, 25, 25, 24] | 框/面板 | sharedassets1 |
| MarketStallShelf | 512×128 | [6, 0, 6, 0] | 桌面/陈设 | sharedassets2 |
| TurnFrame | 255×254 | [20, 19, 20, 19] | 框/面板 | sharedassets1 |
| ProgressBarV2Mask | 507×99 | [51, 37, 53, 36] | 条/进度 | sharedassets0 |
| ProgressBarV2 | 507×99 | [64, 0, 64, 0] | 条/进度 | sharedassets0 |
| MapLocationButton | 212×213 | [5, 7, 5, 5] | 按钮 | sharedassets1 |
| AdventurerUIBarPart2 | 468×91 | [37, 0, 36, 35] | 条/进度 | sharedassets2 |
| UINumber | 256×112 | [35, 35, 35, 34] | 底层/遮罩 | sharedassets2 |
| IconFrame | 138×130 | [13, 12, 16, 13] | 框/面板 | sharedassets2 |
| SquareButton | 201×84 | [10, 13, 11, 10] | 按钮 | sharedassets1 |
| UIMask | 32×32 | [10, 10, 10, 10] | 底层/遮罩 | resources |
| UISprite | 32×32 | [10, 10, 10, 10] | 底层/遮罩 | sharedassets1 |
| Background | 32×32 | [10, 10, 10, 10] | 底层/遮罩 | sharedassets1 |
| InputFieldBackground | 32×32 | [10, 10, 10, 10] | 底层/遮罩 | sharedassets1 |
| UIElement8px | 8×8 | [0, 2, 0, 0] | 底层/遮罩 | resources |

说明：MemberFrame/MemberAddFrame 的 border 高达 171/83，GeneralFrameV4 系列左右各 320——这类元件的**可拉伸中段很小**，装饰只能进端头，否则窗口拉宽就花。

**几何口径（重要）**：表中尺寸是 Sprite 的 m_Rect（完整矩形），但导出 PNG 与回写用的是 textureRect（打包区），两者在 **14/62** 个元件上不等：MainMenuButton 1200×200→1123×200、GeneralButtonV4Inner 472×222→359×188、SpeechBubble 560×323→558×322、DayLabel 512×256→332×111、ProgressBarV2Mask 507×99→484×76、SkillFrame 300×297→276×276 等。**9-slice border 以 m_Rect 计**，替换时必须保持原 textureRectOffset（例如 MainMenuButton 左 39.08px），否则精灵会位移、border 错位。任务单里每张 UI 卡都带 geometry 字段记录这三组数值。

### 1.4 独立 UI 元件（非图集）

- 独立精灵共 7,564 实例 / 3,225 唯一名；其中命名属 UI 语义的 **290 个唯一名**（按钮/框/条/标签/遮罩/箭头/开关/提示等）。
- 场景图集里另有 UI 元件：Hubscene_SpriteAtlas_Initial 17 个（HUD 条、地点按钮、支线图标）、QuestMapScene_SpriteAtlas 3 个（队伍框、事件窗）、DungeonAtlas 2 个（怪物察觉气泡）。
- 已剔除角色面具误分类（NinjaMask/FoxMask/SkullMask/ScoundrelMask 等约 12 个）。
- **UI 唯一元件合计约 528 个**（=214 + 290 + 21，去重后）。

### 1.5 物品图标

| 项 | 值 |
|---|---|
| 唯一名 / 实例 | **460 / 906**（250 个名跨 2 个以上容器重复） |
| 尺寸 | 256×256：171 名（多数）、128×128：80、512×512：62、其他少量 |
| 家族（按名字） | 剑 145、匕首 130、戒指 120、药剂 68、枪 41、矿石 40、盾 39、炸弹 25、法杖 19、护符 17、弓 14… |
| 游戏内显示 | 背包格 **约 62px**、装备槽 **约 110px**（1282×752 截图实测） |
| 现状风格 | 半写实/软阴影（水彩质感），与赛璐璐角色不同族；实测 S .146 / V .487 明显偏低 |

### 1.6 技能 / 被动 / 状态图标

- **843 个唯一名**集中在 128×128 方形（视觉抽查确认为技能/被动图标，如 AbsoluteZero、Backstab）。
- 这批是全项目**数量最大、风格最杂**的一族（同一页里既有旧光效卡，也有纯剪影图形，还有带 “II” 等级角标的旧件）。
- 另有 137 个带 skill/attack 等词根的图标散在 256/512，归入物品或技能需引用级追踪（见 `7）。

### 1.7 显示尺寸实测（1282×752 实机截图）

| 元件 | 原生 | 实测显示 | 缩放 | 证据 |
|---|---|---|---|---|
| DialogueBox | 1959×475 | 约 730–780 × 180–215 | ≈0.39× | [InGame-characters10-Dialogue](../Release/InGame-characters10-Dialogue.png) |
| 背包物品图标 | 256 | 约 62×62 | ≈0.24× | [InGame-Equipment](../Release/InGame-Equipment.jpg) |
| 装备槽物品图标 | 256 | 约 110×110 | ≈0.43× | 同上 |
| 筛选按钮图形 | 64 | **约 22×22** | ≈0.34× | 同上（物料分类行） |
| 通用按钮 | 472×222 | 约 200×52 | ≈0.42× | 同上（“关闭”） |

**结论**：UI 设计一律按“原生尺寸 × 0.4”验收细节；22×22 的筛选图形只保留剪影+单色高光；对话气泡的纸纹必须在 0.39× 下仍成立（细碎纹理直接糊）。

### 1.8 现状调色板实测 vs 规范目标

| 资产类 | 样本 | S | V | 暖色% | 冷色% | hue 中位 | 规范目标 | 判定 |
|---|---|---|---|---|---|---|---|---|
| UI 面板/窗框（6 图集 69 精灵） | 2245 万 px | 0.224 | 0.693 | 80.7% | 0.0% | 37.4° | S≤.25 / V .55-.75 / 金 35-50° | 达标（但为程序调色，非原绘） |
| UI 图标族（100 精灵） | 206 万 px | 0.405 | 0.628 | 59.3% | 25.0% | 47.8° | S .35-.55 / V .55-.70 | 达标（质感乱） |
| 战斗 UI（BattleSceneUI 45） | 105 万 px | 0.621 | 0.765 | 90.1% | 5.5% | 34.0° | S .35-.55 | **超标（过艳）** |
| 技能图标 128 族（220 抽样） | 356 万 px | 0.450 | 0.584 | 59.0% | 19.6% | 48.4° | S .35-.55 / V .55-.70 | 达标（但内部差异大） |
| 物品图标 256 族（220 抽样） | 1424 万 px | 0.146 | 0.487 | 52.0% | 6.1% | 49.4° | S .35-.55 / V .55-.70 | **不达标（灰/暗）** |
| 物品图标 512 族（161 抽样） | 3865 万 px | 0.171 | 0.487 | 54.0% | 8.0% | 60.0° | S .35-.55 | **不达标（偏绿蓝/暗）** |

另：6 档品质框现状 S .86–1.00（霓虹描边），PartyMemberFrame S .96、MemberFrame S .77，均高于规范的金边上限 .55；DayLabel V 仅 .33、UIObjectivesPart4 S .90/V .23 明显不合群。

## 2. 风险分级

定义：**R0 低** = 固定图、尺寸小、状态少、失败只影响单格；**R1 中** = 九宫格/文字承载/多状态，失败会造成布局或可读性问题；**R2 高** = 大底图/布局锚定/多副本同步，失败会破版或需重新打包。

| 级别 | 资产 | 规模 | 为什么 |
|---|---|---|---|
| **R0** | 物品图标 | 460 | 固定图，只按 rect 回写；无拉伸、无状态；失败可单独重画 |
| **R0** | 技能/被动图标 | 843 | 同上，且尺寸统一 128；风险在“整页风格混杂”而非布局 |
| **R0** | 属性/战斗数值/抗性图标 | 26 | 小固定图，纯装饰性，不影响点击区 |
| **R0** | 筛选按钮图形（16×3 态） | 48 | 图形可换，态由 tint 派生；只要剪影在 22px 成立 |
| **R0** | 按键提示 | 4 | 键面空白，文字在本地化层 |
| **R1** | 九宫格元件 | 62 | 必须保 border 像素；中心不能有纹理，否则拉伸花 |
| **R1** | 品质框 6 档 | 6 | 颜色语义（白绿蓝紫金红）不能丢；现状过艳需压 |
| **R1** | 标签页/教堂按钮/动作按钮（多态） | 约 60 | 4 态（normal/highlight/selected/disabled）必须只差亮度/描边，不能各画一套 |
| **R1** | 铭牌/标签（含文字） | 4 族 | 文字由本地化渲染，底色亮度与对比必须够 |
| **R2** | 对话气泡 + DialogueBox | 2 | 对话是最常看画面；气泡尾巴/文本安全区、box 的 0.39× 缩放糊化 |
| **R2** | 技能树背景 19 张 | 19 | 每职业一张大图，节点布局/连线锚在上面；换图必须对位 |
| **R2** | 战斗 UI（45） | 45 | 含 ActionRadialMenu 点击区、路径箭头、格子高亮；改轮廓可能偏移判定 |
| **R2** | 多副本图集（BattleSceneUI/UIButtonHintsAtlas/GeneralUI） | 3 组 | 主包 + DLC + 顶层各一份，必须同步写 |

**低风险优先的判据**：出现频率高 × 结构不变（只换皮）× 单件可回滚。物品图标与技能图标虽然量大，但**风险最低**，除非要改图集页。

## 3. 方案对比

| 维度 | A 全 AI 重绘 | **B AI 原绘 + 程序派生（推荐）** | C 程序化重绘（描边/调色/滤镜） |
|---|---|---|---|
| 做法 | 每一件都生成原画 | 每族只生成 1 张“设计母版”，状态/品质/尺寸用脚本着色派生 | 不生成，用现有图像做赛璐璐化+描线重映射 |
| 统一性 | 差（同族漂移，6 种金） | **好**（同族同母版，参数一致） | 最好（同一算子），但形体不变 |
| 结构风险 | 中（九宫格中心易出纹理） | **低** | 最低（像素同尺寸） |
| 成本 | 高（460+843 件） | **中**（数量≈族数+特例） | 最低 |
| 视觉提升 | 最大 | **大** | 小（只是变干净） |
| 适用 | 少量旗舰件 | 全部常规件 | 图标当草稿/兜底 |

推荐 **B**，并用 A 只做“锚点件”（如对话气泡、通用按钮、1 个品质框、4 枚物品锚点）；C 作为**一致性回退**：新稿若与锚点不合，先用 C 把旧图统一到新调色板再决定是否重绘。

## 4. 推荐流水线与三件套

### 4.1 生成（本地 Animagine XL 4.0 / 或 ARK Seedream）

统一风格 tag（英文，见任务单 style 段）：`anime RPG interface art, hand-painted cel shading, flat base colors with one hard second-tone shadow, clean dark warm-brown outline, warm ivory parchment, muted antique gold trim, warm top-left key light, cool violet-tinted shadow, isolated on solid chroma background, no text`。

负面词统一排除：写实/3D/厚涂/荧光/文字/水印/投影/多物体。九宫格件追加 nine-slice friendly layout 段。

### 4.2 后处理（脚本，逐件执行）

1. **键控**：绿幕 #00FF00 为默认；绿色系物件（翡翠/草药）改品红 #FF00FF，避免键控吃掉主体；键控后 despill。
2. **几何对齐**：以 Sprite.textureRect + textureRectOffset 为回写口径（m_Rect 只定义 9-slice border）；保持原裁边量与偏移；border 像素宽度与原件差 ≤2px；图集件四周留 ≥6px 透明防 DXT5 邻接渗色。
3. **描线统一**：alpha 边缘提描线 → 映射 #2A1F1A–#3A2A1E 渐变；图标线宽 = 短边 1.6–2.0%，面板 1.5–2.5px。
4. **调色钳制**：UI 底 S≤0.25 / V 0.55–0.75；图标 S 0.35–0.55 / V 0.55–0.70；金色 hue 35–50°；禁止荧光。
5. **九宫格完整性**：中心区 std<8/255、4× 拉伸无带状、border 不变、无跨切割线细节。
6. **缩略可读性**：16/24/32/48px 逐级缩看并存图。

### 4.3 三件套（每批必交，缺一不进发布）

| 件 | 做法 | 判定 |
|---|---|---|
| 风格锚点对比板 | 新件与 [主菜单四人](../Release/InGame-characters10-MainMenu.png) + characters-10 立绘同缩放并排 | 色调/线条/阴影同族；不出现“一块新一块旧” |
| 合成样张 1282×752 | 贴回 [对话](../Release/InGame-characters10-Dialogue.png) / [装备](../Release/InGame-Equipment.jpg) / [队伍](../Release/InGame-characters10-Party.png) 底图 | 层级清楚、UI 不压角色、色温一致、缩放下不糊 |
| 调色板指标 | 脚本统计 S/V/hue 分布并与 `1.8 目标比对 | 落在区间；超区间必须写明原因 |

## 5. 批次计划

排序原则：**高影响 × 低风险** → 先做“每天都看见、结构不动、失败可回滚”的件；大底图/布局锚定件后置。

### 5.1 UI 第一批（U1，本次已出任务单）

| 卡 | 目标 | 原生 | 九宫格 | 风险 | GPU 分 | 总分钟 |
|---|---|---|---|---|---|---|
| U1-01 | SpeechBubble | [558, 322] | [136, 76, 95, 58] | 中 | 7.5 | 45 |
| U1-02 | GeneralButtonV4Frame / GeneralButtonV4Inner  | [472, 222] | [174, 25, 174, 25] | 低 | 7.5 | 35 |
| U1-03 | ItemFrameCommon/Uncommon/Rare/Epic/Legendary | [557, 648] | [16, 16, 17, 16] | 低 | 7.5 | 30 |
| U1-04 | GeneralFrameV4 / GeneralFrameInnerV4 / Gener | [1024, 327] | [320, 104, 320, 104] | 中 | 22.5 | 50 |
| U1-05 | ProgressBarV2 / ProgressBarV2Mask | [507, 99] | [64, 0, 64, 0] | 低 | 8.4 | 25 |
| U1-06 | GeneralInnerFrameLabelV2 / FrameLabelV2 / Fr | [997, 132] | 4 套 | 中（文字对比） | 30 | 60 |
| U1-07 | IconFrame / SimpleIconFrame / SimpleIconFram | [256, 256] | 6 套 | 低 | 25.2 | 55 |
| U1-08 | PartyMemberFrame / MemberFrame / MemberAddFr | [359, 482] | 3 套 | 中 | 22.5 | 55 |
| U1-09 | GeneralGuildBar / AdventurerUIBar / UIObject | [1889, 171] | 6 套 | 中 | 36 | 70 |
| U1-10 | 属性/战斗数值/抗性图标 26 枚 | [113, 85] | - | 低 | 64 | 90 |
| U1-11 | 物资/武器类型筛选按钮（16 图标 ×3 态） | [64, 64] | - | 低 | 30 | 60 |
| U1-12 | 按键/鼠标提示（4 件） | [222, 224] | - | 低 | 5 | 20 |

合计 **80 个精灵引用 / 12 张卡 / 约 4.4 GPU 小时 / 约 9.9 人时**。

### 5.2 物品图标第一批（I1，本次已出任务单）

| 卡 | 目标 | 件数 | 风险 | GPU 分 | 总分钟 |
|---|---|---|---|---|---|
| I1-00 | 风格锚点卡（4 枚样例，2x2） | 4 | 低 | 5.0 | 30 |
| I1-01 | 药剂/灵药图标（24） | 24 | 低 | 106.6 | 264 |
| I1-02 | 戒指图标（16） | 16 | 低 | 67.2 | 176 |
| I1-03 | 护符/项链图标（8） | 8 | 低 | 45.2 | 88 |
| I1-04 | 材料/矿石/宝石/草药图标（10） | 10 | 低 | 47.8 | 110 |
| I1-05 | 消耗品/炸弹/绷带图标（6） | 6 | 低 | 20.5 | 66 |

合计 **64 枚 / 6 张卡 / 约 4.9 GPU 小时 / 约 12.2 人时**。风格锚点卡 I1-00 先出，后续以它为参考图；锚点卡里的 4 枚是示例（不计入 64）。

### 5.3 后续批次（只给范围，未出卡）

| 批次 | 范围 | 单元 | GPU 估时 | 人时 | 备注 |
|---|---|---|---|---|---|
| U2 | G 图集固定图：教堂 11、标签页 16、统计表 6、成就 22、战斗 UI 45、概览 23、技能树 19、对话 3 | ~135 | 9–11 h | 22–28 h | DialogueBox 按 0.39× 显示验收；技能树先做 1 职业样板 |
| U3 | 其余独立 UI 散件（banner/mask/table/slider/cursor/arrow 等） | ~180 | 10–12 h | 25–30 h | 部分需先做 PPtr 引用追踪确认用途 |
| I2 | 武器/护甲/大件图标（512 族） | ~120 | 12–14 h | 20–25 h | 先出“剑/弓/法杖家族表”，同类派生 |
| I3 | 技能/被动图标 843（100/批） | 843 | 5–17 h | 35–45 h | 建议 4×4 拼版生成；先定“技能图标语法”（图形/边框/等级角标） |

## 6. GPU 时间估算

基线（[本地生图升级记录](本地生图升级记录.md) 实测，6GB 显存 --lowvram，Animagine XL 4.0，28 步）：832×1216 ≈ **145 s/张**；按像素折算 512² ≈ 37 s、768² ≈ 84 s、1024² ≈ 150 s。

| 批次 | 生成张数（含候选） | GPU 小时 | 人时（后处理+挑版+QC） |
|---|---|---|---|
| U1 | 约 110 张（3–4 候选） | **4.4** | 10 |
| I1 | 约 196 张 | **4.9** | 12 |
| U2 | 约 330 张 | 9–11 | 22–28 |
| U3 | 约 430 张 | 10–12 | 25–30 |
| I2 | 约 360 张 | 12–14 | 20–25 |
| I3 | 850–1700 张（单张）或 106 版（拼版） | 5–17 | 35–45 |
| **合计** | 约 2,300–3,100 张 | **45–63 h**（I3 用拼版法取低值可到约 45 h） | **124–150 h** |

排期：GPU 被怪物批次占用至约 23:00；释放后建议 **U1 → I1** 连跑（约 10 GPU 小时），U2/U3 与怪物批次错峰。人时远大于 GPU，**瓶颈在挑版与合成 QC**，建议每个批次固定 1 名“风格守门人”。

## 7. 风险与待决

1. **bundle 内副本的 border 未逐一核对**：主包/DLC 里的 Sprite 因 700 MB 单包 MemoryError 未能扫描（顶层 5 个容器已全量扫完，6,326 个 Sprite）。G 家族 8 个九宫格与 62 个元件均在顶层容器有副本，风险可控；但**主包/DLC 独有精灵的 border 仍是未知**，替换前需单独解包核对。
2. **分类是名称启发式**：物品 460 / 技能 843 的数字基于名字 token + 尺寸 + 抽样目视，**不等于游戏数据里的物品表**；正式生产前应解析物品/技能资产引用（PPtr）确认。
3. **文字不在图里**：所有按钮/铭牌/对话框的文字由本地化系统渲染，新稿**禁止画死任何字母**，否则换语言必错位；验收必须用中文实测。
4. **图集重打包是工程活**：新精灵必须与原 rect 同尺寸、四边留 6px 透明、不能压到邻接精灵占用；GeneralUI_SpriteAtlas 单页 4096×2048 需整页重排。本方案只到“出图+校验”，写回图集与 stage 由 lead 的构建链负责。
5. **状态派生必须脚本化**：筛选/教堂/标签页/品质框的 3–4 态一律由母版 tint 派生（只改亮度/描边温度），否则同族会花。
6. **品质色改动需 lead 拍板**：现品质框是霓虹纯色（S .86–1.00），建议改“金质框 + 品质色内描边”（S≤.60）。这会改变玩家对稀有度的第一眼观感，需确认。
7. **技能树 19 张背景是布局锚**：节点/连线在预制体里，换图必须对位；建议先做 1 个职业样板（如 Alissa 462×816）验证。
8. **三副本同步**：BattleSceneUI / UIButtonHintsAtlas / GeneralUI 在 resources.assets + 主包 + DLC 各一份，必须同批同值写入，否则 DLC 玩家看到旧图。
9. **m_Rect / textureRect 几何口径**：14/62 个九宫格件两者不等（见 1.3 节）。生成时按 m_Rect 构图、回写时按 textureRect 裁切并保留 offset；若把新图直接当成 m_Rect 大小塞进去，主菜单按钮会整体右移约 39px。
10. **本轮没有出图**，所以三件套（锚点板/合成样张/调色板）**尚未产生**；任务单里已经把三件套写进每批的 qc_three_piece，执行后必须补。

## 8. 产物与复现

| 产物 | 路径 |
|---|---|
| 本文 | [UI 与物品重绘方案](UI与物品重绘方案.md) |
| 前两批任务单（提示词卡） | `F:/dsh-tmp/ui-tasks.json`（12 张 UI 卡 + 6 张物品卡，含英文 tag、负面词、九宫格边距、后处理与验收） |
| G 家族逐精灵清单 | `F:/dsh-tmp/ui-g-inventory.json` |
| 62 个九宫格边距 | `F:/dsh-tmp/ui-bordered.json` |
| Sprite border 全量扫描 | `F:/dsh-tmp/ui-sprite-borders.json` |
| 调色板实测 | `F:/dsh-tmp/ui-palette-before.json` |
| 联系表 | `F:/dsh-tmp/ui-sheet-9slice.jpg`、`ui-sheet-u1targets.jpg`、`ui-sheet-skill128.jpg`、`ui-sheet-item256.jpg`、`ui-sheet-item512.jpg` |

复现（只读）：

~~~powershell
python F:/dsh-tmp/ui-scan.py            # 重扫顶层容器 Sprite m_Border
python F:/dsh-tmp/ui-g.py               # 重建 G 家族清单（含 border）
python F:/dsh-tmp/ui-palette.py         # 重算现状调色板
python F:/dsh-tmp/ui-mktasks-part1.py   # 重建 U1 卡
python F:/dsh-tmp/ui-mktasks-part2.py   # 重建 I1 物品锚点（尺寸/主色/键控色）
python F:/dsh-tmp/ui-mktasks-part3.py   # 合并成 ui-tasks.json
~~~

## 9. 本轮明确没有做的事

- 没有生成任何新 UI/图标（GPU 被占 + 任务要求先不出图）；没有调用 ComfyUI/ARK。
- 没有打开游戏窗口、没有浏览器录制、没有抢焦点。
- 没有改真实游戏目录、GuildRepaint/tools/payload、tools/stages.json；没有 git add/commit。
- 没有把 ui-tasks.json 的提示词当作已验证过的“出图效果”；它是待执行底稿。

