# GuildRepaint · Our Adventurer Guild

**0.25.1 Beta · Free · MIT licensed · Commercial use permitted** · Windows x64 · Steam build `22403730` · [简体中文](README.md)

[**Download the player kit (617 MB)**](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta-mit/GuildRepaint-0.25.1-Beta-MIT-win64.zip) · [Release notes](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/tag/v0.25.1-beta-mit) · [SHA256 checksum](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta-mit/GuildRepaint-0.25.1-Beta-MIT-win64.sha256) · [Report an issue](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues/new/choose)

[Install and play](#install-and-launch) · [Art gallery](#art-gallery) · [Customize](#switch-titles-or-use-your-own-art) · [Uninstall and support](#upgrade-and-removal) · [License](LICENSE) · [Build](BUILD.md)

GuildRepaint is an unofficial visual mod for [Our Adventurer Guild](https://store.steampowered.com/app/2026000/Our_Adventurer_Guild/). Follow your adventurers from recruitment portraits to combat expressions, tactical outfits and conversations back at the guild. The mod includes AI-generated artwork.

![In-game title screen in Chinese with the original party and a golden sky](images/title.png)

*The default 0.25.1 Beta title pairs a golden sky with the party, grass, logo and menu from your local game. Hair, capes and grass still move.*

## Install and launch

You need your own clean Steam installation, Steam sign-in and about 6 GB of free space. DLC requires ownership. The kit includes BepInEx 5.4.23.6 x64 and bilingual setup and art editor controls.

> [!IMPORTANT]
> **Back up your saves first.** Your game copy can share local and cloud saves with the original. Close the game, press Win + R and paste the path below. Copy the entire folder somewhere safe. Try a new save first.

```text
%USERPROFILE%\AppData\LocalLow\TheGreenGuy\Our Adventuring Guild
```

1. Download `GuildRepaint-0.25.1-Beta-MIT-win64.zip` from the link above. GitHub's automatic Source code archives and **Code → Download ZIP** are for developers. Players need the separate kit linked above.
2. Extract the outer ZIP once. Leave the two inner ZIPs unopened and under their original names next to `ReArtSetup.exe`.
3. Close the game and editor. Run `ReArtSetup.exe`, choose **New copy**, select the original `Our Adventuring Guild.exe` and pick a location outside Steam. For an existing clean independent copy, use **Select copy**.
4. Choose **Check files**, then **Install mod**. Stay signed in to Steam. Start **`ReArt-Game\Our Adventuring Guild.exe`** in your new copy. You can create a desktop shortcut to that executable. The Steam Play button still starts the original installation.

Setup installs the mod in the separate copy. It writes game ID 2026000 to `steam_appid.txt` there if the file is missing. See `START-HERE.html` in the download for the offline guide.

<details>
<summary>How can I verify the download?</summary>

Run this command in PowerShell in your download folder. Compare all 64 characters with the first column of the [checksum file](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta-mit/GuildRepaint-0.25.1-Beta-MIT-win64.sha256). Letter case does not matter. If the values differ, download the archive again.

```powershell
Get-FileHash .\GuildRepaint-0.25.1-Beta-MIT-win64.zip -Algorithm SHA256
```

</details>

## Art gallery

[Classes](#classes-and-portraits) · [Combat](#tactical-outfits-and-expressions) · [Guild](#guild-and-dialogue) · [Maps](#world-and-battlefields) · [Events](#events-and-story) · [Editor](#interface-and-editor)

The title above is an in-game screenshot. The panels below group assets from the mod for comparison. The game draws characters and backgrounds in separate layers, so framing can vary with the camera and resolution.

### Classes and portraits

**All 27 classes have a large illustration and a thumbnail.** Four require the corresponding DLC. From left to right, the selection below shows an archer, dragon knight, mage, knight, bard and assassin.

![Six class illustrations, from an archer in the woods to an assassin in an alley](images/classes.jpg)

The roster includes 17 fixed looks plus a dedicated portrait for Talia. Random adventurers draw from 28 faces, 50 hair pieces, 14 beard sets and 84 expression layers. Look for three variants of Ronan near the middle of the second row.

![Twelve roster portraits including white-haired, blindfolded and brown-haired versions of Ronan](images/roster.jpg)

Each class has two upper-body outfits for portraits, for 54 in total. Story appearances, special headgear and personal portraits can take priority.

### Tactical outfits and expressions

**All 18 fixed battle looks have attack, hit and casting expressions.** Adventurers use the casting face while chanting or charging. A hit takes priority. The columns below show idle, attack, hit and chanting from left to right.

![Talia and Saende in four battle states](images/expressions-en.png)

The tactical models use **54 outfits across 289 poses**. The game still controls the skeletons, weapons, equipment changes and dyes. Random adventurers have separate tactical faces, hair, beards and expressions.

<details>
<summary>See how bard, ranger and knight outfits move across five poses</summary>

This panel isolates sleeves, armor and capes. The heads and effects drawn separately by the game are intentionally hidden. Each row shows the same outfit in five poses.

![Three rows of costume parts in bow, lute and sword poses](images/outfits.jpg)

</details>

### Guild and dialogue

The guild courtyard changes with the light. These day, night and office backdrops appear underneath other layers in the game.

![Day and night courtyard backdrops and the guild office](images/guild.jpg)

The mod also covers characters at 16 regular locations and one guard slot. Here the bartender, trainer and blacksmith are paired with their respective backdrops.

![Bartender, trainer and blacksmith at work](images/places.jpg)

**530 of 534 dialogue image references point directly to mod artwork.** Fran has 10 additional frames and Kaede has three. Tavi and Vinzent have revised closed-mouth expressions. Compare the eyes, eyebrows and mouth shapes across each row.

![A closer look at Fran and Kaede reacting to dialogue](images/dialogue.jpg)

Three talking-sword frames and one orb frame keep the original art. Seven other records without direct image references are outside the count of 534.

### World and battlefields

The world map, buildings, camps, trees and tactical tiles are separate assets. The objects on the right are enlarged for detail.

![World map, cottage, tree, tent, well, rocks and cooking pot](images/world.jpg)

![Forest, dirt, cave and magma battle tiles](images/battlefield.jpg)

<details>
<summary>How do the 430 of 435 scene-related slots break down?</summary>

See `Scene-coverage.tsv` and `Dialogue-coverage.tsv` inside the kit's `ReArt-Doubao-0.25.1-Beta.zip` for individual entries.

| Scene inventory | Slots |
| --- | ---: |
| Repainted scenery pieces | 398 |
| Skill tree mentor portraits | 19 |
| Vertical cards | 10 |
| Event illustrations | 3 |
| Original rooftop connectors and city shadow | 4 + 1 |

The world map, location backgrounds and 10 terrain files sit outside this inventory. Several slots may use the same art. Counts overlap across categories.

</details>

### Events and story

The three loading screens show a fight with a beast, a lantern-lit expedition and a well-earned rest. The mod also includes 14 event and report illustrations, 18 story images and 61 assignment and event cards.

![Three loading screens showing combat, exploration and a tavern](images/load.jpg)

![Cards depicting the guild, a forest at night, a campfire, a chest, a crystal, a flower and ore](images/cards.jpg)

<details>
<summary>View report illustrations and a two-frame story sequence with minor spoilers</summary>

![Training, weekly report and completed assignment illustrations](images/report.jpg)

Gilbert reaches out and shakes hands. The two illustrations keep the same camera angle and costume.

![Gilbert extending his hand, followed by the handshake](images/story.jpg)

</details>

### Interface and editor

The existing theme covers 33 interface elements, including frames, labels, speech bubbles and progress bars. Monsters and 113 skill and status slots use the original game art. Replacements for 245 item icons and six quality frames are off by default.

![Examples of interface frames, a label, speech bubble and progress bar](images/ui.jpg)

Setup and the art editor both support English and Chinese. Search **2,860 editor entries**, including custom, compatibility and disabled slots. Preview a template, bring in a PNG and undo changes as needed.

![English setup and editor previewing Talia's casting face](images/tools-en.jpg)

## Switch titles or use your own art

- **Previous title** · After first launch, exit the game and open `BepInEx\config\reart.guild.portraits.cfg` in the copy. Under `[Modules]`, set `ClassicTitle = false` and leave `Scenes = true` and `TitleParty = true`. Restart. To return to the golden sky, set `ClassicTitle = true`. Personal overrides take priority.
- **Your own PNGs** · Close the game. Run `BepInEx\plugins\ReArt\GuildRepaint.exe` in the copy. Search by category or filename. Export a template where available, keep dimensions and transparency, preview the replacement and apply. Restart to see it in the game. Changing a shared slot affects every use.

<details>
<summary>See the optional painted title and individual module switches</summary>

![In-game screenshot from 0.25.0 showing the optional painted party and sky](images/title-painted.png)

*In-game screenshot from 0.25.0 showing the optional painted party and sky*

To turn off a specific part of the mod, exit the game and set its entry under `[Modules]` to `false`. Use `Classes` for class art, `Bodies` for battle outfits, `BattleHeads` for fixed battle heads, `TacticalParts` for layered battle looks and `NPC` for dialogue portraits.

</details>

## Upgrade and removal

Keep the matching installer and both ZIPs. To upgrade, uninstall with the previous installer or create a new copy. To remove the mod, close the game and editor, select the game copy in the original setup and choose **Uninstall mod**. Your copy, custom art, backups and configuration remain. Uninstalling does not roll back saves.

### Support

This build was tested locally through installation, launch, guild locations, returning to the title screen, exploration and removal. Other game builds, computers, a complete campaign and combinations with other mods have not been fully tested. If a check fails, verify the game build, archive and copy location. Keep security checks enabled.

[Browse known issues](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues) · [Report a problem or suggest a change](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues/new/choose). Remove usernames, account details and personal paths before posting screenshots or log excerpts. Never post saves.

## Source and MIT license

**The mod is free to download.** The [MIT License](LICENSE) covers the GuildRepaint code, build scripts, programs, documentation and artwork that QiaoWhite has the right to license. You may use, modify, merge, publish, distribute, sublicense and sell these contributions, including for commercial purposes. Include the copyright and permission notices in all copies or substantial portions.

[MIT license text](LICENSE) · [Build instructions](BUILD.md) · [Plugin](src/Plugin) · [Editor](src/Editor) · [Installer](src/Setup) · [Shared code](src/Shared) · [Embedded data](resources)

The license grants no additional rights to the game, trademarks, characters, original artwork or third-party components. See LICENSE.txt, CREDITS.md, Retained-Parts.tsv and ThirdParty in the player kit.

## Credits

The original game and artwork belong to TheGreenGuy and their respective rightsholders. This fan project is not officially endorsed. Doubao generated the repaints. AI tools contributed to code, tests and documentation.

**The previous mod retained the original game artwork in full for 114 small components across 44 outfits. Version 0.25.1 Beta retains all 114 of them.** See `Retained-Parts.tsv` in the player kit. Other original silhouettes, hands, weapons and instrument details are also preserved.

The kit includes `CREDITS.md` and a `ThirdParty` folder with copyright notices, license texts and required third-party source. Follow third-party license terms and any applicable AI disclosure rules.
