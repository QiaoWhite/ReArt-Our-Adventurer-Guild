# 从源码构建 / Build from source

[简体中文首页](README.md) · [English overview](README.en.md) · [MIT 许可 / License](LICENSE)

## 中文

仓库包含随 0.25.1 Beta 交付的三个程序的 C# 源码、编译输入和重打包脚本。图片、动画绑定文件及对应的美术数据随[玩家包](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta-mit/GuildRepaint-0.25.1-Beta-MIT-win64.zip)提供。它们可以从玩家包中直接读取，不需要运行安装器。游戏程序集需来自你自己的正版安装。

| 路径 | 内容 |
| --- | --- |
| `src/Plugin` | ReArt.dll，运行时的肖像、战棋、服装、对话、场景和标题替换 |
| `src/Editor` | GuildRepaint.exe，PNG 预览与玩家覆盖的保存、还原 |
| `src/Setup` | ReArtSetup.exe，创建独立副本、安装、校验和卸载 |
| `src/Shared` | 插件与替换器共用的帧差分、图像映射和位置发现 |
| `resources` | 构建时嵌入的 12 张插件数据表、替换器位置表和 2 张安装器清单 |
| `build.py` | 离线编译和打包。不会启动游戏、上传文件或写入你的游戏安装目录 |

### 完整构建

使用 Windows x64、Python 3.11 或以上和 .NET Framework 4.x 自带的 64 位 C# 编译器。脚本只依赖 Python 标准库。路径避免使用逗号。建议先预留 4 GB 以上的额外空间。构建使用原版 Steam 游戏构建 22403730。

1. 保存本仓库源码。在 Releases 下载本版玩家 ZIP，只解压最外层。确认目录下有两个未解压的内包和 `ThirdParty` 文件夹。
2. 在本仓库根目录运行下面的命令。示例中的第一个路径是含游戏 EXE 的目录，第二个是解压后含安装器的目录，请替换成实际路径。暂时不需要运行游戏。
3. 指定的输出文件夹必须尚不存在。脚本校验游戏程序集和两个内包，引用套件中的 BepInEx 和 HarmonyX，在输出目录重编插件和替换器，替换内包中的这两个程序并重新生成安装器清单，最后编译安装器。

```powershell
py -3.11 build.py --game "D:\Games\Our Adventurer Guild" --kit "D:\Downloads\GuildRepaint" --out "D:\Builds\ReArt-local"
```

产物为 `GuildRepaint-0.25.1-local-build.zip`、对应的 SHA256 文件、`kit` 目录和单独的程序文件。构建不会调用玩家包内的任何程序。即使源码相同，编译器生成的标识与 ZIP 元数据可能不同，重编包使用自己的校验值。不要将重编程序混入旧安装包。

### 其他模式

- `py -3.11 build.py --tools-only` 单独编译编辑器和适配官方玩家包的安装器，不需要游戏。此模式不会打包美术。编辑器实际运行时仍需同版插件目录。
- `py -3.11 build.py --game "D:\Games\ReArt-Game"` 引用副本里已安装的对应 BepInEx 组件，编译三个程序，生成的安装器仅接受官方原始内包。自编版本整包请用带 `--kit` 的完整构建命令。
- 以上命令默认写入新目录 `dist`。需要再次构建时指定其他 `--out` 目录。

### 修改与分发

`resources` 中的表按原始字节嵌入，请保留制表符和换行。美术文件可从玩家 ZIP 中的 `ReArt-Doubao-0.25.1-Beta.zip` 下的 `BepInEx/plugins/ReArt/` 读取。普通玩家导入 PNG 建议直接使用编辑器。BC3 和 RFD1 为游戏运行时使用的纹理和差分，相关实现见 `SpritePack.cs`、`FrameDelta.cs` 与 `PackPreview.cs`。重新制作美术时相应映射和校验值也需要更新。

依 [MIT 许可证](LICENSE) 可以修改、分发和商用作者有权许可的内容。在副本或实质性部分中保留版权和许可声明。建议为自行编译的版本注明改动。请勿打包游戏本体、游戏程序集、个人文件或存档。游戏素材和第三方组件另有权利和许可。

---

## English

This repository contains the complete C# source for the three shipped programs and their embedded resource inputs. The release kit holds the runtime artwork, rigs and data. The game itself and its assemblies must come from your own installation. No AI account, game launch or network access is needed to build after obtaining the inputs.

### Build the full kit

Use Windows x64, Python 3.11+ and the .NET Framework 4.x x64 C# compiler. Only standard Python modules are needed. Use paths without commas and allow at least 4 GB of extra space.

1. Get the repository and the [0.25.1 Beta player kit](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta-mit/GuildRepaint-0.25.1-Beta-MIT-win64.zip). Extract the outer ZIP once, leaving both inner archives intact. Keep the guides and ThirdParty folder.
2. In the source root, replace the example paths below. The game directory contains the game EXE from Steam build 22403730. The kit directory contains ReArtSetup.exe. Choose a new output directory outside both inputs.

```powershell
py -3.11 build.py --game "D:\Games\Our Adventurer Guild" --kit "D:\Downloads\GuildRepaint" --out "D:\Builds\ReArt-local"
```

The script compiles the plugin, editor and installer. It copies the approved artwork and data from the verified input kit, replaces the two inner binaries with the local builds, regenerates the installer's release table and produces a matching local kit and checksum. No program from the download is run. The output is not expected to be byte-identical to the published archive because compiler IDs and ZIP metadata can change.

### Other modes

- `py -3.11 build.py --tools-only` builds the editor and installer without a game installation. The installer expects the original inner ZIPs. The editor needs its matching mod directory at run time.
- `py -3.11 build.py --game "D:\Games\ReArt-Game"` builds the three programs using the matching loader already in that copy. Use the full `--kit` mode to package rebuilt binaries together.
- Both examples default to a new `dist` directory. Use a different `--out` on subsequent builds.

The public C# sources are organized into Plugin, Editor, Setup and Shared. The 15 files in `resources` are embedded as bytes. Preserve their tab separators and line endings. The runtime artwork lives under `BepInEx/plugins/ReArt/` in the release's inner mod ZIP. For personal overrides, start with the PNG editor. The BC3 and RFD1 handling is in `SpritePack.cs`, `FrameDelta.cs` and `PackPreview.cs`. Changed art may also require revised mappings and checksums.

You may modify and redistribute the author’s licensable contributions under the [MIT License](LICENSE), including for commercial use. Include the copyright and permission notices in copies or substantial portions. Please label your changes. Keep game assemblies, saves and private files out of your releases. The original game assets and third-party components remain under separate terms.
