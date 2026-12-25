# Collection of cheats for Tales of games

## spell pause.txt

Disable the spell pause in Phantasia PS1, GBA and FVE, Destiny PS1 and Narikiri Dungeon 3.

## Destiny bosses.txt

Lists the numbers of the encounter groups of every boss fight in the game to be selected in the debug mode menu.

## Eternia bosses.txt

Lists the numbers of the encounter groups and stages of every boss fight in the game to be selected in the debug mode menu, and which music plays.

## Destiny 2 PS2, original release

`SLPS-25172_A86BA5E4.pnach` includes cheats for:

- 18 arte slots. The L2/R2 shortcuts move to right stick up/down and are kept per character instead of per controlled position. 2 more pages of slots are used while holding L2 or R2. L2/R2 + direction doesn't require pressing ×. Press L2 or R2 in the arte menu to switch page. If you rebind the shortcuts in the battle settings, those buttons activate the new pages instead.
- Disable the spell queue.
- Boss rematches.
- Miscellaneous cheats.

`patches/SLPS-25172_A86BA5E4.pnach` is a widescreen patch that doesn't stretch 2D fields or the UI. Put it in `%USERPROFILE%\Documents\PCSX2\patches` (Windows) or `~/.config/PCSX2/patches` (Linux). Set Graphics → FMV Aspect Ratio Override → Standard (4:3) in PCSX2 to not stretch FMVs.

## Rebirth PS2

`SLPS-25450_B4EC196F.pnach` includes cheats for:

- 8 arte slots. L3 in the arte menu swaps to a second page of arte slots. Hold the button left unbound in the battle key settings (L2 by default) in battle to use it: that button + direction uses that arte, + × a random one.
- Walk faster in fields.
- Boss rematches.
- Miscellaneous cheats.

`patches/SLPS-25450_B4EC196F.pnach` is a widescreen patch that doesn't stretch 2D fields or the UI. Put it in `%USERPROFILE%\Documents\PCSX2\patches` (Windows) or `~/.config/PCSX2/patches` (Linux). Set Graphics → FMV Aspect Ratio Override → Standard (4:3) in PCSX2 to not stretch FMVs.

## Legendia

`SLUS-21201_43AB7214.pnach` (US) / `SLPS-25533_1F8640E0.pnach` (Japan) includes cheats for:

- 24 arte slots. Press left/right in the menu to access the new pages which are activated with L2, R2, and L2+R2. Shortcuts are moved to right stick up/down. A direction alone, e.g. L2 + Up, uses its arte.
- Walk 2-5 times as fast in fields and on the world map.
- Boss rematches.
- Miscellaneous cheats.

`patches/SLUS-21201_43AB7214.pnach` (US) / `patches/SLPS-25533_1F8640E0.pnach` (Japan) includes:

- A 60 FPS patch. To prevent slowdowns, set the EE cycle rate to 180% and enable thread pinning. At 300% PCSX2 itself can fall below full speed. The code to make battles 60 FPS is taken from https://github.com/ucuckic/tales_patches, this makes all the rest 60 FPS as well.
- A widescreen patch that doesn't stretch the UI. Put it in `%USERPROFILE%\Documents\PCSX2\patches` (Windows) or `~/.config/PCSX2/patches` (Linux). Set Graphics → FMV Aspect Ratio Override → Standard (4:3) in PCSX2 to not stretch FMVs.

In the HD textures, the default buttons and menu portraits are made narrower to compensate for the stretching of the builtin widescreen patch, but it ships versions at the original width:
- delete `replacements/UI/Buttons/` or move it out of `replacements/`
- extract `_Optional/Buttons_original_HD.zip` anywhere into `replacemnents/`
- backup `replacements/UI/Menu portraits/` if you want, then extract `_Optional/Menu portraits original HD.7z` into `replacements/UI/Menu portraits/` overwriting duplicate files

In Hidden Fortress and Fire Monument, there is a black rectangle at the top left corner in widescreen because of a bug in PCSX2's hardware renderer. You can mitigate it with Game Properties → Graphics → Hardware Fixes → GPU Target CLUT.

## Abyss PS2

`SLUS-21386_14FE77F7.pnach` (US) / `SLPS-25586_F56A9C03.pnach` (Japan + US battles, see below) includes cheats for:

- 8 more arte slots per character. Press left/right in the arte menu to switch page. In battle, hold the button that stops item use (L1 by default) + the arte button, a direction or the right stick to use them. Tapping it still stops item use.
- Walk 2-5 times as fast in fields and on the world map, and rotate the world map's camera as fast.
- Advance dialogue automatically.
- Remove requirements for several mystic artes.
- Boss rematches (only works in fields, not on the world map). These are in progress.
- Miscellaneous cheats.

`patches/SLUS-21386_14FE77F7.pnach` (US) / `patches/SLPS-25586_F56A9C03.pnach` (Japan + US battles) includes:

- A 60 FPS patch for fields, cutscenes, the world map and the start menu. Battles, menus and skits are already 60 FPS. To prevent slowdowns, set the EE cycle rate to 180%.
- A widescreen patch that doesn't stretch the UI. Put it in `%USERPROFILE%\Documents\PCSX2\patches` (Windows) or `~/.config/PCSX2/patches` (Linux). Set Graphics → FMV Aspect Ratio Override → Standard (4:3) in PCSX2 to not stretch FMVs.

Rename `SLUS-21386_14FE77F7.pnach` to `SLUS-21386_045D77E9.pnach` for the undub version.

`abyss_hybrid.py` makes an ISO of the Japanese version with the battles of the US one, which added mystic artes, with Japanese text and voices. It needs the ISOs of the Japanese version and the US undub, Python and a C compiler:

    ./abyss_hybrid.py JP.iso UNDUB.iso OUT.iso

The undub is needed because it adds 6 battle voice clips and 26 per-enemy voice files from the 3DS version that were not in the Japanese PS2 version.

## Destiny: Director's Cut

`SLPS-25842_8409FD51.pnach` inclues cheat for:
- 32 arte slots. It substitutes 4 shortcuts on the right stick for L2/R2, and adds 3 more pages of slots used while holding L2, R2 or both. A direction alone, e.g. L2 + Up, uses its arte. If you rebind L2 and R2 in the settings, those buttons will be used instead. Left/right in the arte menu change the page. The widescreen patch below is required to display the menu correctly.
- Miscellaneous cheats.

`patches/SLPS-25842_8409FD51.pnach` is a widescreen patch that doesn't stretch most 2D fields or the UI. A stretch factor is hardcoded for every battle stage that would show artifacts at the edges (mainly in the sky), so they are only stretched when necessary and as much as necessary. Put it in `%USERPROFILE%\Documents\PCSX2\patches` (Windows) or `~/.config/PCSX2/patches` (Linux). You can alternatively place this one with the other cheats since there is no builtin widescreen patch that would override it. Set Graphics → FMV Aspect Ratio Override → Standard (4:3) in PCSX2 to not stretch FMVs.

## Phantasia Full Voice Edition

`ULJS00079.ini` includes cheats for:

- 32 arte slots using PPSSPP's extended controls. Navigate the menu pages with left and right, and use the new slots with right stick, L2, R2, or L2+R2. Slots on L2/R2/L2+R2 + direction don't require pressing ⨯.
- Uncrop the world map restoring the PS1 zoom level
- Manually start encounters

See https://github.com/lifebottle/Tales-of-Phantasia-Full-Voice-Edition/releases for more cheats.

## Tempest

Requires https://github.com/Sora3100/melonDS-mp

`Tales of the Tempest.mch` includes cheats for:

- 60 FPS. Requires overclocking.
- 8 arte slots. Navigate the menu pages with left and right, and use the new slots with L+B and L+direction.

## Innocence

Requires https://github.com/Sora3100/melonDS-mp

`Tales of Innocence.mch` includes cheats for:

- 60 FPS. Requires overclocking.
- 24 arte slots using melonDS-mp's extended controls. Navigate the menu pages with left and right, and use the new slots with right stick, L2+B, L2+right stick, R2+B, R2+right stick. Slots on L2/R2 + direction don't require pressing B.

## Hearts

Requires https://github.com/Sora3100/melonDS-mp

`Tales of Hearts.mch` includes cheats for:

- 60 FPS. Requires overclocking.
- 28 arte slots using melonDS-mp's extended controls. Navigate the menu pages with left and right, and use the new slots with L2+B, R2+B, L2+R2+B, L2+right stick, R2+right stick and L2+R2+right stick. (Right stick alone is used for touch shortcuts in the co-op patch.)
- Learn all artes.
- Auto-advance dialogue.

## Tales of VS.

`ULJS00209.ini` includes cheats for:

- 60 FPS
- 24 arte slots using PPSSPP's extended controls. Navigate the menu pages with left and right, and use the new slots with right stick, L2, and R2. Slots on L2/R2 + direction don't require pressing ⨯.
- Chain artes in any order

## Keroro RPG

Requires https://github.com/Sora3100/melonDS-mp

`Keroro RPG.mch` includes cheats for:

- 24 arte slots using melonDS-mp's extended controls. Navigate the menu pages with left and right, and use the new slots with L2+A/B and R2+A/B. This also unlocks the second arte page from the start of the game.
- Auto-advance dialogue.

## Phantasia Cross Edition

`ULJS00293-TOPX.ini` includes cheats for:

- 32 arte slots using PPSSPP's extended controls. Navigate the menu pages with left and right, and use the new slots with right stick, L2, R2, or L2+R2. Slots on L2/R2/L2+R2 + direction don't require pressing ⨯.
- Uncrop the world map restoring the PS1 zoom level
- Re-fight every boss
- The 60 FPS battles cheat modified to not crash in the NDX start menu, for playing in Japanese
- Fix Suzu's normal attacks without the translation patch

See https://github.com/lifebottle/Tales-of-Phantasia-X/releases for more cheats.

## Narikiri Dungeon X

`ULJS00293-NDX.ini` includes cheats for:

- 60 FPS
- 28 arte slots using PPSSPP's extended controls. Change page with left and right in the menu. Page 2 uses L2, page 3 uses right stick and L2 + right stick. This also unlocks the page with slots for the normal attack button since the start of the game.
- co-op using https://github.com/Armonte/ppsspp-tales-mp - this is deprecated and incompatible with 28 arte slots.

See https://ritzcode.web.fc2.com/cwcpsp/topndx.txt for more cheats.

## Tales of the Heroes: Twin Brave

`NPJH50501.ini` includes cheats for:

- 60 FPS
- 3 more arte slots on L2+○/×/▲, using PPSSPP's extended controls. Press left/right in the arte menu to switch page.
- Auto-advancing dialogue

## Innocence R

In `Innocence R/`:

`PCSG00009_60fps.txt` is a 60 FPS patch.

`PCSG00009_120fps.txt` is a 120 FPS patch. In Vita3K, set Settings → Advanced → VBlank Frequency to 120 Hz.

`PCSG00009_artes.txt` implements 32 arte slots on L2, R2 and L2+R2. Slots on L2/R2/L2+R2 + direction don't require pressing ⨯. Navigate the arte menu with left and right to access the new pages.

Put them in `%AppData%\Vita3K\patch` (Windows) or `~/.local/share/Vita3K/patch` (Linux).

## Hearts R

In `Hearts R/`:

`PCSE00429_60fps.txt` (US) / `PCSB00550_60fps.txt` (EU) / `PCSG00125_60fps.txt` (Japan) is a 60 FPS patch.

`PCSE00429_120fps.txt` (US) / `PCSB00550_120fps.txt` (EU) / `PCSG00125_120fps.txt` (Japan) is a 120 FPS patch. In Vita3K, set Settings → Advanced → VBlank Frequency to 120 Hz.

`PCSE00429_artes.txt` (US) / `PCSB00550_artes.txt` (EU) / `PCSG00125_artes.txt` (Japan) implements 36 arte slots on L2 and R2. Navigate the arte menu with left and right to access the new pages. This also unlocks the page with slots for the normal attack button since the start of the game.

Put them in `%AppData%\Vita3K\patch` (Windows) or `~/.local/share/Vita3K/patch` (Linux).

## Xillia

Patches for Tales of Xillia remastered:

- `Xillia/XilliaPatches.dll` is a BepInEx plugin with these fixes, which can each be turned on or off in `BepInEx/config/XilliaPatches.cfg` (created when the game starts with the plugin):
  - To avoid the bug in the Remastered that delays consecutive skits with the same trigger for minutes, make skits that require time spent in a location appear as soon as their other conditions are met.
  - Fix the speed at 30 and 120 FPS of certain projectile artes, such as Alvin's Chase Bullet. (https://www.youtube.com/watch?v=ztST83z0tM4).
  - Make bosses tech out after a configurable number of seconds of hitstun instead of after a few hits.
  - Hide the mouse cursor in menus, so it doesn't appear in the middle of the screen and steal the selection when scrolling when playing with a keyboard.

  If you don't already have it from [TalesofXilliaFix](https://codeberg.org/Lyall/TalesofXilliaFix), install [BepInEx 6 for IL2CPP](https://builds.bepinex.dev/projects/bepinex_be), and copy the DLL to `BepInEx/plugins`.
- `Xillia/wine-fps/version.dll` fixes frame rate drops/slowdown at 120 FPS when running in Wine caused by Unity calling CreateSemaphoreExW and its destructor ~100 times per frame, which requires a wineserver round trip. It recycles the anonymous semaphores from a pool instead. This should also work for other Unity games.

## See also:

https://github.com/Sora3100/Tales_of_Cheat_Tables and https://github.com/Sora3100/Tales_of_Patches - all cheats are compatible with the multiplayer patches here

## AI disclosure

Game modifications are developed by using Claude.
