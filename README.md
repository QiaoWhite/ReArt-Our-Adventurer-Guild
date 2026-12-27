# GuildRepaint · 我们的冒险者公会

**0.25.1 Beta · 免费 · 源码公开 · 仅限非商业用途**　·　Windows x64　·　Steam 构建 `22403730`　·　[English](README.en.md)

[**下载玩家安装包（约 617 MB）**](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta/GuildRepaint-0.25.1-Beta-win64.zip)　｜　[版本说明与附件](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/tag/v0.25.1-beta)　｜　[SHA256 校验文件](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta/GuildRepaint-0.25.1-Beta-win64.sha256)　｜　[反馈问题](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues/new/choose)

这是为 [Our Adventurer Guild](https://store.steampowered.com/app/2026000/Our_Adventurer_Guild/) 制作的非官方美术模组，含 AI 生成内容。默认标题使用金云天空和游戏原有的四名冒险者，保留头发、披风与草坡的动画。

![0.25.1 Beta 游戏实机标题，原版四人站在金色云层和草坡前](images/title.png)

## 第一次安装

需要正版 Steam 游戏、已登录的 Steam 客户端和约 6 GB 可用空间。DLC 需自行拥有。套件内含 BepInEx 5.4.23.6 x64、中英文安装器与美术替换器。

> [!IMPORTANT]
> **先备份存档。** 独立游戏副本仍可能与原版共用本地存档和 Steam 云存档。退出游戏，按 Win + R，粘贴下面的路径，把整个文件夹复制到安全位置。首次体验建议使用新档。

```text
%USERPROFILE%\AppData\LocalLow\TheGreenGuy\Our Adventuring Guild
```

1. 从上方链接下载 `GuildRepaint-0.25.1-Beta-win64.zip`。GitHub 自动生成的 Source code 和 Code → Download ZIP 包含代码和说明，运行模组请下载玩家安装包。
2. **只解压最外层**。两个内层 ZIP 保持原名，和 `ReArtSetup.exe` 放在同一目录。
3. 关闭游戏和替换器，运行 `ReArtSetup.exe`。点「新建副本」，选择原版 `Our Adventuring Guild.exe`，再选 Steam 库外的保存位置。已有干净独立副本可以点「选择副本」。
4. 点「检查兼容性」，通过后点「安装模组」。保持 Steam 登录，运行新副本里的 **`ReArt-Game\Our Adventuring Guild.exe`**。以后也从这个文件进入，可以为它创建桌面快捷方式。Steam 库的「开始游戏」仍指向原版。

安装器只在独立副本内安装模组。缺少 `steam_appid.txt` 时会在那里写入游戏编号 2026000。安装包内的 `START-HERE.html` 可以离线阅读。

## 这版有哪些变化

| 部分 | 实际范围 |
| --- | --- |
| 标题与职业 | 经典金云标题，27 个职业的插画和缩略图 |
| 战棋 | 54 套职业服装，289 组姿势，18 套固定头部的攻击、受击和吟唱表情，另有分层外观 |
| 场景与对话 | 430 / 435 个场景相关位置接入重绘，530 / 534 个对话图片引用有独立绑定 |
| 美术替换器 | 2,860 个入口，含自定义、兼容和默认关闭的项目，支持预览、导入和撤销 |

统计按位置或引用计算，部分共用一张图。特殊剧情造型、个人肖像和部分装备可能优先使用原图。

![塔莉娅和萨恩德的待机、攻击、受击与吟唱表情对照](images/expressions.png)

## 切换标题和换图

- **切回旧版重绘标题**　首次运行后退出游戏，在副本的 `BepInEx\config\reart.guild.portraits.cfg` 中找到 `[Modules]`，将 `ClassicTitle = false`，保持 `Scenes = true` 和 `TitleParty = true`，再启动。改回 `ClassicTitle = true` 可恢复金云标题。个人覆盖优先。
- **换图**　退出游戏，打开副本里的 `BepInEx\plugins\ReArt\GuildRepaint.exe`。搜索位置并导出模板，保留画布尺寸和透明边界。预览后应用替换，重启游戏生效。多个位置共用的图片会一起改变。

## 升级、卸载与反馈

请保留安装时用的安装器和两个 ZIP。升级时先用旧版对应的安装器卸载，或另建干净副本。卸载前关闭游戏和替换器，在原安装器中选择副本，点「卸载模组」。游戏副本、玩家自定义图、历史备份和配置会保留，存档不会回滚。

本机验证覆盖了安装、启动、进出公会、返回标题、探索与卸载。其他游戏构建、不同设备、完整战役和其他模组组合未全面验证。检查失败时请确认游戏构建、下载完整性和副本路径，保留安全检查。

[查看已知问题](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues) · [提交错误或建议](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues/new/choose)。请删掉日志和截图中的账号、用户名及个人路径，不要公开上传存档。

## 源码与非商业许可

**官方版本永久免费。** 你可以为非商业目的使用、研究、修改和免费再分发本项目有权授权的内容，包括修改版。请保留署名、许可、第三方声明和 AI 标识，说明改动。禁止商用、付费转售、付费整合、收费代装和设置付费下载门槛。

[完整中英文许可](LICENSE) · [从源码构建](BUILD.md) · [插件](src/Plugin) · [美术替换器](src/Editor) · [安装器](src/Setup) · [共用代码](src/Shared) · [构建数据](resources)

本项目采用自定义非商业许可。原游戏、商标、原始美术及第三方组件遵循各自的权利和许可。

## 美术来源与致谢

原作及原美术归 TheGreenGuy 和相应权利人。本项目未经官方背书。重绘使用豆包生成，代码、测试和说明使用了 AI 工具。**前模组的44套服装中有114个小部件完整保留了原游戏图像**。0.25.1 Beta 继续沿用这 114 个部件，详见下载包的 `Retained-Parts.tsv`。其他原作轮廓、手部、武器和乐器细节也有保留。

完整署名和第三方依赖许可见玩家包内的 `CREDITS.md` 与 `ThirdParty`。请保留署名和 AI 声明。
