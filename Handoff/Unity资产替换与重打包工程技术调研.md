# Unity 资产替换与重打包 · 工程技术调研

> 依据：Unity 官方文档（6000.x，2021.3 行为已交叉核对）、Addressables 源码、**本机 UnityPy 1.25.4 源码**、社区 issue。标注：［官方］［源码］［社区］［推测］。本次禁开游戏/GUI，实机项为待验证。

## 0. 结论先行

1. **块级原地补丁 + 保持节点偏移是对的**。UnityPy 1.25.4 的 `save_fs` 会把全部 node 数据拼成单流后重切块、重写节点头，天生无法做最小差分——这正是必须自写块表的原因。［源码］
2. **`m_Crc=0` 是本项目能改本地包的关键**。Addressables 本地路径走 `LoadLocalBundle → AssetBundle.LoadFromFileAsync(path, m_Options.Crc)`，0 则跳过校验；非 0 会报 "CRC Mismatch … Will not load"。［源码］［官方］
3. **新增硬门：目标为 Crunched 纹理时拒绝自动阶段**。UnityPy 能解 `unpack_unity_crunch`，编码端却对 `DXT5Crunched` 只输出裸 BC3 字节。［源码］
4. **最划算的优化：DXT5(12)→BC7(25) 原位换格式**。两者均 8 bpp，同尺寸同 mip 时字节等长，只改序列化格式字段，不动 `m_StreamData` 偏移。［官方］
5. **差分可优化**：XOR+zlib 对整图重绘收益趋零，建议加 replace 模式与 `zstd --patch-from`。［官方］

## 1. UnityFS / AssetBundle 结构与热更

- header 含签名、格式版本、引擎版本、整包大小、块表长度与 flags；**format 7 起 header 按 16 字节对齐**，块表可置尾。［源码］
- 块压缩 flag：0=NONE、1=LZMA、2=LZ4、3=LZ4HC；0x40=目录块表合并、0x80=块表在尾、0x200=块表前对齐。**版本门**：Unity ≥2021.3.2 用新 `ArchiveFlags`，21.3.16f1 属新集（旧解析器误把 0x200 当加密会读错）。［源码］
- 官方：LZ4 为 **128 KB 分块**（可局部解压），LZMA 整段流（全量进内存），未压缩包 16 字节对齐——块级补丁可行、LZMA 不可行。［官方］
- 重压后未变小的块按未压缩写（翻转 0x40 位）；`build_lib` 的退化策略与 UnityPy `chunk_based_compress` 一致，合法且必要。［源码］
- CRC 于构建期对**解压后内容**计算、加载时比对；catalog 的 `Hash` 仅作远程缓存键，本地文件加载不经缓存。［官方］［源码］

## 2. 改 Texture2D / Sprite / SpriteAtlas 的边界

- **工具边界**：AssetRipper 定位是导出并还原为 Unity 工程，无回写路径；UABEA/AssetsTools.NET 可读写，但会重排容器、无"可逆"概念，适合排查而非发行路径。［官方 README］
- **Sprite 网格**：tight-packed 精灵网格非矩形，`Sprite.textureRect` 对 tight-packed **直接抛异常**（官方），运行时无法反推图集矩形；`OverrideGeometry` 仅运行时有效且会把 mesh type 改成 Tight。故"只换像素"只适用于轮廓不变者，新轮廓必须重写 mesh（现有矩形化正确）。［官方］
- **有骨骼拒绝替换**正确：SpriteSkin 用 sprite 内置 mesh+bone weights 变形，Auto Rebind 靠骨骼名/层级匹配，换 mesh/权重必破坏蒙皮。［官方］
- **图集**：rect/旋转/翻转/裁边由 render data map 决定，改像素必须保持映射与相邻占用；官方参数含 Allow Rotation、Tight Packing、**Alpha Dilation**、padding 默认 4 px，贴边重绘最易串色暗边。［官方］

## 3. 纹理格式、压缩与 mip

- 枚举：DXT1=10（4 bpp）、DXT5=12、**BC7=25**（均 8 bpp）。官方称 BC7 质量通常优于 DXT5、需 DX11 级硬件、导入更慢；**不支持平台会加载期解压为 RGBA32**（显存 ×4）。［官方］
- 由等长可知 **DXT5→BC7 可原位替换**，对赛璐璐大色块渐变与半透明描边减 banding 最明显（DXT5 的 5/6/5 色阶是主因）。［官方+推测］
- Crunch 是 DXT/ETC 之上的磁盘压缩（质量 Low–medium、体积可变），**只有 Unity 自家库能压**，UnityPy 只解不压 → 若游戏用 Crunch，回写路线失效。［官方］［源码］
- mip 官方增大约 33% 体积，导入器默认 box filter；现管线 LANCZOS 逐级减半更锐但可能振铃，且应**在预乘 alpha 空间下采样 + alpha 膨胀**，否则透明边逐级发暗。［官方］［推测］
- 颜色/预乘：保持原 `sRGB` 标记；Unity 精灵按 straight alpha 混合，素材预乘会边缘错色。［社区］

## 4. 可逆补丁 / 差分

- 现方案（zlib(XOR)、legacy 单级升级、regions/stages 链、old/new SHA、反向重建、原子替换）已符合"可逆、可校验、不留半状态"，保留为基线。［源码自验］
- 可加：①**replace 模式**（XOR 压缩不比新数据小时直接 deflate 新数据），整图重绘预计省 30–50%；②`zstd --patch-from`（以旧数据为参考字典，官方 man 支持）或 xdelta3/HDiffPatch（VCDIFF）对未压缩字节差分；③补丁文件自身加长度+sha256（现在只校验源/目标）。

## 5. 2D 动画 / SpriteSkin / 分层精灵

- SpriteSkin 变形完全由 sprite 内置 mesh+weights 与骨骼 Transform 决定（2D Animation 10+ 有 CPU/GPU 两路），换像素安全、换网格不可行——与现策略一致。［官方］
- 分层动画由 AnimationClip 驱动 `SpriteRenderer.sprite`、Transform 与显隐；换同名精灵纹理安全，**换 sprite 对象**会改 PPtr，必须保持 pathID/名称。［源码经验］
- 备选（需注入）：`Sprite.Create`+`OverrideGeometry` 可绕开离线矩形化，但要处理 tight-packed 的 textureRect 异常。［官方］

## 6. 失败模式与对策

| 现象 | 根因 | 对策 |
|---|---|---|
| `CRC Mismatch… Will not load` | catalog `m_Crc` 非 0 | 安装器断言 `m_Crc==0`，否则改 catalog |
| `another AssetBundle with the same files…` | 旧包未 Unload 即二次加载 | 安装时强制关游戏；运行时方案需 Unload |
| `wrong version or build target` | Windows 文件句柄短暂不可用（源码注释） | 不与游戏并发写，重试间隔 |
| 加载失败/读不了头 | 块表对齐或 flags 写错（新 ArchiveFlags+16 字节对齐） | 保留零修改 round-trip 哈希一致用例 |
| 花屏/串图 | mip 数或纹理长度不符 | 断言每级 4×4 对齐、总长=原长 |
| 暗边/串色 | alpha 未膨胀、mip 在直通 alpha 下采样 | alpha dilation + 预乘下采样 |

## 7. 可操作清单

**P0（低风险，先做）**
1. 构建期导出**纹理格式清单**写入 CSV；命中 Crunched 即拒绝自动阶段。
2. 安装器加 catalog 硬断言：`m_Crc==0`、`m_UseUWRForLocalBundles==false`，不满足即拒绝。
3. `build_lib` 补 mip 长度断言（每级 4×4 对齐、1/4 递减、总和=原长）。
4. 补丁文件加 sha256/长度校验，保持"重建→校验→原子替换"。

**P1（下一批）**
5. 选 2–3 张非关键 DXT5 做 **BC7 原位实验**（同长重建、只改格式字段），实机 A/B 后推广；老 GPU 会回退 RGBA32，显存 ×4。
6. 试点 replace 模式 + `zstd --patch-from`，保留 zlib(XOR) 兼容存量。
7. mip 生成改预乘 alpha 下采样 + alpha dilation，与图集 padding 对齐。

**P2（观察）**
8. UABEA/AssetsTools.NET 只作对照排查，不进发行链。
9. 游戏更新：base 哈希变即整链作废，重索引建新链，旧版保持"未知状态拒绝"。
10. 记录运行时注入（OverrideGeometry）为骨骼/新轮廓备选，暂不实施。

## 8. 风险与不确定性

- **未验证**：本作纹理实际格式（主包 719 MB 未全解析）。若为 Crunched，BC7 与 UnityPy 回写均受限，须先测。［推测］桌面 2D 多为 DXT5/BC7。
- **未验证**：块表前 16 字节 digest 是否被校验（UnityPy 写零）；保守做法是保留原 16 字节。
- BC7 收益为定性判断，硬边像素画可能无明显收益，A/B 实机是唯一证据。
- 引用含 6000.x 文档，2021.3 行为已用 2021.3 文档与 1.25.4 源码核对；Addressables 为 1.x catalog 布局，升级 2.x/4.x 需重写解析。
- UnityPy 1.25.4 与 master 的块压缩实现已有差异，构建环境须锁版本并加版本断言。

## 链接清单

**Unity 官方文档**
- AssetBundle 压缩格式（LZ4 128 KB 分块 / LZMA / 未压缩 16 字节对齐）：https://docs.unity.com/en-us/engine/6000.6/manual/assets-and-media/assets-managing-runtime/assetbundles-section/creating/compression-format
- AssetBundle 下载完整性与 CRC：https://docs.unity3d.com/2021.3/Documentation/Manual/AssetBundles-Integrity.html
- AssetBundle.LoadFromFile(path, crc)（CRC 对解压内容；LZMA 全量解压）：https://docs.unity.com/en-us/engine/6000.6/script-reference/unityengine/assetbundle/loadfromfile
- AssetBundleLoadResult.NotMatchingCrc：https://docs.unity.com/en-us/engine/6000.6/script-reference/unityengine/assetbundleloadresult/notmatchingcrc
- GPU 纹理格式对照表：https://docs.unity.com/en-us/engine/6000.6/manual/materials-and-shaders/textures/textures-getting-started/texture-compression-formats/texture-formats-reference
- TextureFormat.BC7：https://docs.unity.com/en-us/engine/6000.6/script-reference/unityengine/textureformat/bc7
- TextureFormat.DXT5：https://docs.unity.com/en-us/engine/6000.6/script-reference/unityengine/textureformat/dxt5
- Sprite Atlas 参考（Rotation/Tight/Alpha Dilation/Padding）：https://docs.unity.com/en-us/engine/6000.6/manual/unity2d/sprite/atlas/sprite-atlas-reference
- Sprite.textureRect（tight-packed 抛异常）：https://docs.unity.com/en-us/engine/6000.6/script-reference/unityengine/sprite/texturerect
- Sprite.OverrideGeometry：https://docs.unity.com/en-us/engine/6000.6/script-reference/unityengine/sprite/overridegeometry
- SpriteAtlas 运行时绑定：https://docs.unity.com/en-us/engine/6000.6/manual/unity2d/sprite/atlas/load-sprite-atlas-spriteatlasmanageratlasrequested
- Sprite Skin（2D Animation 7.0）：https://docs.unity3d.com/Packages/com.unity.2d.animation@7.0/manual/SpriteSkin.html
- Mipmaps 介绍（+33% 体积）：https://docs.unity.com/en-us/engine/6000.6/manual/materials-and-shaders/textures/textures-getting-started/texture-mipmaps-introduction
- Mipmap Streaming：https://docs.unity3d.com/2021.3/Documentation/Manual/TextureStreaming.html
- Addressables 分组设置（命名/CRC/缓存探测）：https://docs.unity3d.com/Packages/com.unity.addressables@2.7/manual/ContentPackingAndLoadingSchema.html
- Addressables 内容目录（catalog/hash）：https://docs.unity3d.com/Packages/com.unity.addressables@2.7/manual/build-content-catalogs.html
- Addressables UseAssetBundleCrc：https://docs.unity3d.com/Packages/com.unity.addressables@1.20/api/UnityEditor.AddressableAssets.Settings.GroupSchemas.BundledAssetGroupSchema.UseAssetBundleCrc.html

**源码（可复核）**
- Addressables AssetBundleProvider（LoadLocalBundle 传 m_Options.Crc、Windows 句柄注释）：https://github.com/needle-mirror/com.unity.addressables/blob/master/Runtime/ResourceManager/ResourceProviders/AssetBundleProvider.cs
- UnityPy BundleFile.save_fs（拼接重切块、重写节点头）：https://github.com/K0lb3/UnityPy/blob/master/UnityPy/files/BundleFile.py
- UnityPy CompressionHelper（128 KB 分块、不可压缩退化）：https://github.com/K0lb3/UnityPy/blob/master/UnityPy/helpers/CompressionHelper.py
- UnityPy Texture2DConverter（BC7/ASTC 编码；Crunched 只解不压）：https://github.com/K0lb3/UnityPy/blob/master/UnityPy/export/Texture2DConverter.py
- UnityPy BundleFile 枚举（0x40/0x80/0x200 与版本门）：https://github.com/K0lb3/UnityPy/blob/master/UnityPy/enums/BundleFile.py
- UnityFS 布局说明（docs.rs unity-formats）：https://docs.rs/unity-formats/latest/src/unity_formats/bundle.rs.html
- AssetsTools.NET（读写 assets/bundles）：https://github.com/nesrak1/AssetsTools.NET
- AssetRipper（仅导出，不写回）：https://github.com/AssetRipper/AssetRipper
- UABEA：https://github.com/nesrak1/UABEA

**社区 / 工具**
- Issue Tracker：bundle 内文件非对齐起点破坏补丁（UnityPy 引用）：https://issuetracker.unity.com/issues/files-within-assetbundles-do-not-start-on-aligned-boundaries-breaking-patching-on-nintendo-switch
- Unity KB：同类 AssetBundle 重复加载报错：https://support.unity.com/hc/en-us/articles/115000178003
- Discussions：CRC Mismatch 实例：https://discussions.unity.com/t/crc-mismatch/751904
- Issue Tracker：sprite 透明边缘与预乘 alpha：https://issuetracker.unity3d.com/issues/background-sprite-can-be-visible-when-it-shouldnt-due-to-alpha
- zstd man page `--patch-from`：https://github.com/facebook/zstd/blob/dev/programs/zstd.1.md
- HDiffPatch：https://github.com/sisong/HDiffPatch
- VCDIFF RFC 3284：https://www.rfc-editor.org/rfc/rfc3284
