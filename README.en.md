# GuildRepaint · Our Adventurer Guild

**0.25.1 Beta · Free · Source available · Noncommercial only** · Windows x64 · Steam build `22403730` · [简体中文](README.md)

[**Download the player kit (617 MB)**](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta/GuildRepaint-0.25.1-Beta-win64.zip) · [Release notes](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/tag/v0.25.1-beta) · [SHA256 checksum](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/releases/download/v0.25.1-beta/GuildRepaint-0.25.1-Beta-win64.sha256) · [Report an issue](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues/new/choose)

GuildRepaint is an unofficial visual mod for [Our Adventurer Guild](https://store.steampowered.com/app/2026000/Our_Adventurer_Guild/). It includes AI-generated artwork. This release puts the four original adventurers under golden clouds and keeps the game's moving hair, capes and grass.

![In-game title screen in Chinese with the original party and a golden sky](images/title.png)

## Install and launch

You need your own clean Steam installation, Steam sign-in and about 6 GB of free space. DLC requires ownership. The kit includes BepInEx 5.4.23.6 x64 and bilingual setup and art editor controls.

> [!IMPORTANT]
> **Back up your saves first.** Your game copy can share local and cloud saves with the original. Close the game, press Win + R and paste the path below. Copy the entire folder somewhere safe. Try a new save first.

```text
%USERPROFILE%\AppData\LocalLow\TheGreenGuy\Our Adventuring Guild
```

1. Download `GuildRepaint-0.25.1-Beta-win64.zip` from the link above. GitHub's automatic Source code archives and **Code → Download ZIP** are for developers. Players need the separate kit linked above.
2. Extract the outer ZIP once. Leave the two inner ZIPs unopened and under their original names next to `ReArtSetup.exe`.
3. Close the game and editor. Run `ReArtSetup.exe`, choose **New copy**, select the original `Our Adventuring Guild.exe` and pick a location outside Steam. For an existing clean independent copy, use **Select copy**.
4. Choose **Check files**, then **Install mod**. Stay signed in to Steam. Start **`ReArt-Game\Our Adventuring Guild.exe`** in your new copy. You can create a desktop shortcut to that executable. The Steam Play button still starts the original installation.

Setup installs the mod in the separate copy. It writes game ID 2026000 to `steam_appid.txt` there if the file is missing. See `START-HERE.html` in the download for the offline guide.

## What's included

| Area | Coverage |
| --- | --- |
| Title and classes | Golden sky and the original party, with large and small art for 27 classes |
| Tactical art | 54 outfits across 289 poses, three expressions for 18 fixed looks, and layered character art |
| Locations and dialogue | 430 of 435 scene-related slots and 530 of 534 direct dialogue image references |
| Art editor | 2,860 entries including optional, compatibility and disabled slots, with preview, import and undo |

Counts refer to slots or references. Some use a shared asset. Story characters, personal portraits and certain accessories can take priority.

![Talia and Saende, left to right in idle, attack, hit and casting poses](images/expressions.png)

## Switch titles or use your own art

- **Previous title** · After first launch, exit the game and open `BepInEx\config\reart.guild.portraits.cfg` in the copy. Under `[Modules]`, set `ClassicTitle = false` and leave `Scenes = true` and `TitleParty = true`. Restart. To return to the golden sky, set `ClassicTitle = true`. Personal overrides take priority.
- **Your own PNGs** · Close the game. Run `BepInEx\plugins\ReArt\GuildRepaint.exe` in the copy. Search by category or filename. Export a template where available, keep dimensions and transparency, preview the replacement and apply. Restart to see it in the game. Changing a shared slot affects every use.

## Upgrade, remove and report problems

Keep the matching installer and both ZIPs. To upgrade, uninstall with the previous installer or create a new copy. To remove the mod, close the game and editor, select the game copy in the original setup and choose **Uninstall mod**. Your copy, custom art, backups and configuration remain. Uninstalling does not roll back saves.

This build was tested locally through installation, launch, guild locations, returning to the title screen, exploration and removal. Other game builds, computers, a complete campaign and combinations with other mods have not been fully tested. If a check fails, verify the game build, archive and copy location. Keep security checks enabled.

[Browse known issues](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues) · [Report a problem or suggest a change](https://github.com/QiaoWhite/ReArt-Our-Adventurer-Guild/issues/new/choose). Remove usernames, account details and personal paths before posting screenshots or log excerpts. Never post saves.

## Source and noncommercial use

**Official releases are free.** You may use, study, modify and redistribute the project's licensable contributions at no charge for noncommercial purposes, including modified versions. Keep the license, attribution, third-party notices and AI disclosures, and identify your changes. Commercial use, resale, paid bundles, paid installation and paywalls are prohibited.

[Full bilingual license](LICENSE) · [Build instructions](BUILD.md) · [Plugin](src/Plugin) · [Editor](src/Editor) · [Installer](src/Setup) · [Shared code](src/Shared) · [Embedded data](resources)

This project uses a custom noncommercial license. The original game, trademarks, original art and third-party components retain their separate rights and licenses.

## Credits

The original game and artwork belong to TheGreenGuy and their respective rightsholders. This fan project is not officially endorsed. Doubao generated the repaints. AI tools contributed to code, tests and documentation.

**The previous mod retained the original game artwork in full for 114 small components across 44 outfits. Version 0.25.1 Beta retains all 114 of them.** See `Retained-Parts.tsv` in the player kit. Other original silhouettes, hands, weapons and instrument details are also preserved.

The kit includes `CREDITS.md` and a `ThirdParty` folder with copyright notices, license texts and required third-party source. Keep all credits and AI disclosures intact.
