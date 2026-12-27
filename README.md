# GuildRepaint · 我们的冒险者公会

**0.25.1 Beta · 免费 · MIT 开源 · 允许商用**　·　Windows x64　·　Steam 构建 `22403730`　·　[English](README.en.md)

[**下载玩家安装包（约 617 MB）**](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta-mit/GuildRepaint-0.25.1-Beta-MIT-win64.zip)　｜　[版本说明与附件](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/tag/v0.25.1-beta-mit)　｜　[SHA256 校验文件](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta-mit/GuildRepaint-0.25.1-Beta-MIT-win64.sha256)　｜　[反馈问题](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues/new/choose)

[安装与启动](#第一次安装) · [美化图鉴](#美化图鉴) · [标题与换图](#切换标题和换图) · [卸载与反馈](#升级与卸载) · [MIT 许可](LICENSE) · [源码构建](BUILD.md)

GuildRepaint 是 [Our Adventurer Guild](https://store.steampowered.com/app/2026000/Our_Adventurer_Guild/) 的非官方美术模组。它为职业插画、队伍肖像、战斗表情、服装、地图和剧情场景提供重绘，也能让你换上自己的画。含 AI 生成内容。

![0.25.1 Beta 游戏实机标题，原版四人站在金色云层和草坡前](images/title.png)

*0.25.1 Beta 默认标题。金云天空搭配玩家本机游戏中的四名冒险者、草坡、标志和菜单，保留发丝、披风与草地的动画。*

## 第一次安装

需要正版 Steam 游戏、已登录的 Steam 客户端和约 6 GB 可用空间。DLC 需自行拥有。套件内含 BepInEx 5.4.23.6 x64、中英文安装器与美术替换器。

> [!IMPORTANT]
> **先备份存档。** 独立游戏副本仍可能与原版共用本地存档和 Steam 云存档。退出游戏，按 Win + R，粘贴下面的路径，把整个文件夹复制到安全位置。首次体验建议使用新档。

```text
%USERPROFILE%\AppData\LocalLow\TheGreenGuy\Our Adventuring Guild
```

1. 从上方链接下载 `GuildRepaint-0.25.1-Beta-MIT-win64.zip`。GitHub 自动生成的 Source code 和 Code → Download ZIP 包含代码和说明，运行模组请下载玩家安装包。
2. **只解压最外层**。两个内层 ZIP 保持原名，和 `ReArtSetup.exe` 放在同一目录。
3. 关闭游戏和替换器，运行 `ReArtSetup.exe`。点「新建副本」，选择原版 `Our Adventuring Guild.exe`，再选 Steam 库外的保存位置。已有干净独立副本可以点「选择副本」。
4. 点「检查兼容性」，通过后点「安装模组」。保持 Steam 登录，运行新副本里的 **`ReArt-Game\Our Adventuring Guild.exe`**。以后也从这个文件进入，可以为它创建桌面快捷方式。Steam 库的「开始游戏」仍指向原版。

安装器只在独立副本内安装模组。缺少 `steam_appid.txt` 时会在那里写入游戏编号 2026000。安装包内的 `START-HERE.html` 可以离线阅读。

<details>
<summary>如何核对下载的文件？</summary>

在下载目录打开 PowerShell，执行下方命令。将结果与[校验文件](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta-mit/GuildRepaint-0.25.1-Beta-MIT-win64.sha256)第一列的 64 位字符对照，大小写不影响结果。若不一致，请重新下载。

```powershell
Get-FileHash .\GuildRepaint-0.25.1-Beta-MIT-win64.zip -Algorithm SHA256
```

</details>

## 美化图鉴

[职业与肖像](#职业与肖像) · [战棋与表情](#战棋与表情) · [公会与对话](#公会与对话) · [地图与战场](#地图与战场) · [事件与剧情](#事件与剧情) · [界面与自定义](#界面与自定义)

标题图是游戏实机截图。下方按主题并排展示模组素材，方便对照细节。人物和背景在游戏中分层显示，取景会随镜头和分辨率变化。

### 职业与肖像

**27 个职业都有大图和缩略图**，其中 4 个职业需要相应 DLC。下图依次为弓手、龙骑士、法师、骑士、吟游诗人和刺客。

![六幅职业插画，从林间举弓到暗巷持刃](images/classes.jpg)

模组提供 17 套固定外观，塔莉娅另有专属肖像。随机冒险者可以组合 28 张脸、50 个发型部件、14 套胡须和 84 张动作表情。下排中间三张是罗南的不同造型。

![十二幅队伍胸像，包含同一角色的白发、眼罩和棕发造型](images/roster.jpg)

胸像会搭配各职业的男女上装，共 54 套。剧情造型、特殊头饰或玩家自选肖像可能优先显示。

### 战棋与表情

**18 套固定头部都有攻击、受击和吟唱表情。** 施法和蓄力时切换到吟唱，受击时优先显示受击表情。下图从左到右为待机、攻击、受击和吟唱。

![塔莉娅和萨恩德的四种战斗表情对照](images/expressions.png)

战棋另外有 **54 套职业服装，覆盖 289 组姿势**。游戏继续控制骨骼、武器、换装和染色。随机冒险者也有独立的战棋脸型、发型、胡须和表情。

<details>
<summary>看吟游诗人、游侠和骑士的服装分件如何跟随动作</summary>

下图专门展示衣袖、护甲和披风等部件的拼接，省略了游戏单独加载的头部和特效。每一行是同一套服装的五种姿势。

![三行战棋服装拼装预览，展示拉弓、演奏和挥剑时的分件变化](images/outfits.jpg)

</details>

### 公会与对话

白天的公会庭院、夜晚的城墙和会长室采用不同的光照与色调。下图展示背景底图，游戏还会叠加相应建筑。

![公会庭院的日景、夜景和会长室](images/guild.jpg)

酒馆、训练场、铁匠铺等 16 个常规地点的人物和 1 个近卫位置也有对应立绘。下图把人物和地点放在一起，便于查看服饰和室内外配色。

![酒馆店员、训练师和铁匠与各自的场景搭配](images/places.jpg)

**534 个对话图片引用中有 530 个直接绑定到模组素材。** 弗兰新增 10 帧，Kaede 新增 3 帧，Tavi 和 Vinzent 的闭唇表情也做了调整。下图可以对照同一角色的眉眼和嘴形。

![弗兰与 Kaede 的笑容、侧目和低垂的眼神](images/dialogue.jpg)

会说话的剑有 3 帧、龙珠有 1 帧沿用原图。另有 7 条记录没有直接图片引用，未计入上面的 534 个引用。

### 地图与战场

从世界地图上的山脉、房屋和营地，到战场的树木和地块，模组分别替换各层素材。下图右侧把小物件放大，方便看细节。

![世界地图与房屋、树、帐篷、水井、山石和汤锅](images/world.jpg)

![森林、泥地、洞窟和火山的战棋地块](images/battlefield.jpg)

<details>
<summary>场景清单里的 430 / 435 是怎样统计的？</summary>

玩家包内的 `ReArt-Doubao-0.25.1-Beta.zip` 含 `Scene-coverage.tsv` 和 `Dialogue-coverage.tsv`，可按位置查询。

| 场景清单 | 位置数 |
| --- | ---: |
| 接入重绘的场景部件 | 398 |
| 技能树导师立绘 | 19 |
| 竖版卡图 | 10 |
| 事件图 | 3 |
| 沿用原图的墙顶拼接部件和主城阴影 | 4 + 1 |

场景清单之外还有世界地图、地点背景和 10 个地形文件。多处可能共用同一张图，各类数字有交叉，不能相加当作独立新画的总数。

</details>

### 事件与剧情

三张加载画面分别描绘迎战巨兽、提灯探索和酒馆休息。另有 14 张事件及报告图、18 张剧情图、61 张派遣和事件卡图。

![三张加载插画，分别是交战、探索和休息](images/load.jpg)

![公会、森林夜景、篝火、宝箱、水晶、花和矿石等事件卡](images/cards.jpg)

<details>
<summary>展开报告插画和一组连续剧情画面，含轻微剧透</summary>

![训练、每周报告和派遣完成插画](images/report.jpg)

吉尔伯特先伸出手，再与对方握手。两幅连续插画保留了同一视角和人物造型。

![吉尔伯特伸手和握手的连续剧情插画](images/story.jpg)

</details>

### 界面与自定义

保留 33 项界面主题素材，包括边框、标签、气泡和进度条。怪物和 113 个技能及状态位置沿用游戏原图，245 个物品图标及 6 个品质框的替换默认关闭。

![边框、标题标签、对话气泡、进度条和回合框](images/ui.jpg)

安装器和美术替换器都支持中文与英文。替换器可搜索 **2,860 个位置**，其中包含自定义入口、兼容选项和默认关闭的项目。你可以先看模板，再导入自己的 PNG，也可以撤销改动。

![中文独立副本安装器和正在预览塔莉娅吟唱表情的美术替换器](images/tools-zh.jpg)

## 切换标题和换图

- **切回旧版重绘标题**　首次运行后退出游戏，在副本的 `BepInEx\config\reart.guild.portraits.cfg` 中找到 `[Modules]`，设置 `ClassicTitle = false`，保持 `Scenes = true` 和 `TitleParty = true`，再启动。改回 `ClassicTitle = true` 可恢复金云标题。个人覆盖优先。
- **换图**　退出游戏，打开副本里的 `BepInEx\plugins\ReArt\GuildRepaint.exe`。搜索位置并导出模板，保留画布尺寸和透明边界。预览后应用替换，重启游戏生效。多个位置共用的图片会一起改变。

<details>
<summary>查看可选重绘标题的实机截图和常用开关</summary>

![0.25.0 实机截图，本版可切换至同款重绘人物与天空](images/title-painted.png)

*0.25.0 实机截图，本版可切换至同款重绘人物与天空*

只想保留部分美化时，退出游戏，在同一配置文件的 `[Modules]` 下将不需要的项目设为 `false`。例如，`Classes` 控制职业插图，`Bodies` 控制战棋服装，`BattleHeads` 控制固定战棋头部，`TacticalParts` 控制战棋分层外观，`NPC` 控制对话立绘。

</details>

## 升级与卸载

请保留安装时用的安装器和两个 ZIP。升级时先用旧版对应的安装器卸载，或另建干净副本。卸载前关闭游戏和替换器，在原安装器中选择副本，点「卸载模组」。游戏副本、玩家自定义图、历史备份和配置会保留，存档不会回滚。

### 问题反馈

本机验证覆盖了安装、启动、进出公会、返回标题、探索与卸载。其他游戏构建、不同设备、完整战役和其他模组组合未全面验证。检查失败时请确认游戏构建、下载完整性和副本路径，请勿跳过安全检查。

[查看已知问题](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues) · [提交错误或建议](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues/new/choose)。请删掉日志和截图中的账号、用户名及个人路径，不要公开上传存档。

## 源码与 MIT 许可

**本模组免费提供。** QiaoWhite 有权许可的 GuildRepaint 代码、构建脚本、程序、文档和美术贡献采用 [MIT 许可证](LICENSE)。你可以使用、修改、合并、分发、再许可和销售这些内容，包括商业用途。在所有副本或实质性部分中保留版权声明和许可声明。

[MIT 许可原文](LICENSE) · [从源码构建](BUILD.md) · [插件](src/Plugin) · [美术替换器](src/Editor) · [安装器](src/Setup) · [共用代码](src/Shared) · [构建数据](resources)

MIT 许可仅覆盖作者有权授权的部分。原游戏、商标、角色、原始美术和第三方组件的权利与许可保持不变。请参阅玩家包内的 LICENSE.txt、CREDITS.md、Retained-Parts.tsv 和 ThirdParty。

## 美术来源与致谢

原作及原美术归 TheGreenGuy 和相应权利人。本项目未经官方背书。重绘使用豆包生成，代码、测试和说明使用了 AI 工具。**前模组的44套服装中有114个小部件完整保留了原游戏图像**。0.25.1 Beta 继续沿用这 114 个部件，详见下载包的 `Retained-Parts.tsv`。其他原作轮廓、手部、武器和乐器细节也有保留。

完整署名和第三方依赖许可见玩家包内的 `CREDITS.md` 与 `ThirdParty`。转载时请遵守适用的第三方许可和平台的 AI 标注规则。
