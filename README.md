# ModKey Manager

[Nexus Mods page](https://www.nexusmods.com/site/mods/2688?published=1)

### *Visual hotkey conflict manager for Mod Organizer 2 — keyboard, mouse & gamepad*

<p align="center">
  <img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181511-185875862.png" alt="ModKey Manager screenshot">
</p>
<p align="center"><em><sub>*(Main preview — the full Keyboard view with a few keys in use)*</sub></em></p>

## **■ WHAT DOES IT DO?**

ModKey Manager is a **Mod Organizer 2 plugin** that answers one simple but painful question: *"Which of my mods are using which keys... and which of them are fighting over the same one?"*

When your modlist grows past a hundred mods, hotkeys start piling up: MCM menus, SKSE frameworks, scripts and INI files all register keys, mouse buttons and controller buttons — and most of the time you only find out about a conflict *in game*, when two mods react to the same keypress.

This plugin scans the configuration files of every mod that is **active in your current MO2 profile** (plus the Overwrite folder), extracts all the bindings it can find, and paints them over three neon-style visual maps: a **full keyboard**, a **mouse** and a **gamepad**. At a glance you can see what is in use, what is being double-booked and what is a real conflict — and you can **rebind it right there**, without launching the game.

## **■ KEY FEATURES**

<ul>

<li>**Three visual device views** — keyboard, mouse and gamepad, all rendered as clickable maps with a neon-on-dark theme.</li>

<li>**Complete keyboard layout catalog — 21 physical layouts**: US (ANSI), International ISO, Spanish (Latin America) with its dedicated Ñ key, Spanish (Spain), Portuguese (Portugal and Brazil/ABNT2), German and Swiss (QWERTZ), French (AZERTY), Italian, Dutch, Polish, Swedish/Finnish, Danish, Norwegian, Russian (ЙЦУКЕН), Ukrainian, Japanese (JIS) and Korean. Auto-detected from your Windows keyboard layout, with manual override in Settings — and a key bound by a mod that doesn't exist in the selected layout appears as a clickable chip below the keyboard instead of vanishing.</li>

<li>**Mouse view** — full mouse silhouette with left/right/middle click, wheel up and wheel down, side buttons B3/B4 and extra buttons 5/6/7.</li>

<li>**Gamepad view** — real controller silhouettes for both styles, with a saved **Xbox / PlayStation** symbol switch (A/B/X/Y ↔ cross/circle/square/triangle, LB/RB ↔ L1/R1, LT/RT ↔ L2/R2, View/Menu ↔ Share/Options). Triggers and bumpers are drawn above the controller where they physically sit: big rectangles (LT/L2 and RT/R2) on top, smaller ones (LB/L1 and RB/R1) just below.</li>

<li>**Click any key or button** to open a floating window showing every mod that uses it, with the exact file and line where the binding is defined.</li>

<li>**Built-in rebinding editor** — capture a keypress, a mouse button (including the wheel) or even a button on your real controller, or pick the key from a categorized list. The editor is also a **live reference panel**: miniature keyboard, mouse and gamepad maps painted with the real state colors (free, in use, shared, conflict), where **clicking any key assigns it directly**. It warns you if the new key is already used by another mod.</li>

<li>**Direct file editing** — the plugin writes the new value straight into the mod's own config file. You do not need to open the game (details below).</li>

<li>**Conflicts tab** — a global table for keyboard + mouse + gamepad, sorted by number of assignments, with a search box and ignore/unignore buttons.</li>

<li>**Ignore system** — mark a key as "ignored by me" and it stops counting toward conflict stats (shown in purple).</li>

<li>**Fully customizable appearance** — every state color, the neon border, the key background and text color, and the glow intensity can be changed from the Settings panel. The red threshold is adjustable too.</li>

<li>**English and Spanish interface**, following MO2's language automatically (or forced in Settings).</li>

<li>**Safe by design** — read-only until you explicitly save a change, automatic .bak backup before every edit, original comments and line endings preserved, writes blocked while a scan is running.</li>

</ul>

## **■ WHAT THE COLORS MEAN**

Every key, mouse button and gamepad button is colored by **how many mods have assigned it**:

<p align="center"><em>
### ■ **GREEN — In use (1 assignment)**
■ **YELLOW — Warning (2 assignments)**
■ **RED — Conflict (3 or more assignments)**
■ **PURPLE — Ignored by you**
■ **CYAN BORDER — Unused key**
</em></p>

<ul>

<li>**Green** means exactly one mod owns that key. Healthy.</li>

<li>**Yellow** means two mods share it. It may still work (many mods only listen while their menu is open), but it deserves a look.</li>

<li>**Red** means the key reached the conflict threshold — **3 by default**, configurable in Settings (raise it if you like sharing keys across "menu-only" mods).</li>

<li>**Purple** is your personal veto: keys you marked as ignored. They no longer count as conflicts in the statistics, which is perfect for keys that are intentionally shared (e.g. "R" used by several toggle mods).</li>

<li>Keys with the plain **cyan neon border** have no assignments from any scanned mod.</li>

</ul>

All of these colors (plus background, text and neon border) can be customized in the Settings panel, so you can match your favorite MO2 theme.

## **■ WHERE DOES IT DETECT THE KEYS FROM?**

The scanner walks your **active mods and the Overwrite folder** looking for bindings in these sources:

<ul>

<li>**MCM configuration files (config.json)** — SkyUI MCM, MCM Helper and Fallout 4 MCM menus. Every keymap and hotkey control declared by the mod is read, including its display name, so the list shows friendly action names.</li>

<li>**mcm_settings files (Overwrite)** — the files MCM writes when you change a key in game. ModKey Manager indexes the mod's control IDs first so these files are interpreted correctly, not just dumped as raw numbers.</li>

<li>**INI and general text configs** — .ini, .cfg, .txt, .toml, .xml, .yaml and .yml files. A name-based heuristic engine detects binding variables by splitting camelCase and snake_case names and scoring them against strong/weak keyword lists, with a block list to avoid false positives.</li>

<li>**Papyrus scripts (.psc)** — both RegisterForKey / RegisterForControl style registrations and hardcoded property values baked into the script (for example an integer property initialized to a button code). These entries appear with a lock icon and are read-only.</li>

<li>**Virtual-key normalization** — variables whose names indicate a Windows VK code (iVKCode and similar) are converted to the DX code that MCM/SkyUI actually uses, so nothing is "lost in translation".</li>

</ul>

All detected values are interpreted as **DX codes** (DirectInput), which is the numbering used by MCM/SkyUI and friends: keyboard 1–255, mouse buttons 256–265, gamepad buttons 266–281.

By default the scanner focuses on folders that typically hold configs (mcm, skse/f4se, config, settings, interface, menus, scripts, hotkey, keybind, keymap and similar). If a mod keeps its bindings somewhere unusual, enable **Deep scan** in Settings to search every folder. There is also a toggle to include or exclude .psc scripts. Files larger than 2 MB are skipped to keep the scan fast.

## **■ CAN I EDIT A KEY DIRECTLY, OR ONLY FROM THE GAME?**

Both — and here is exactly how it works:

<ul>

<li>**Yes, you can edit directly from the plugin, game closed.** For anything stored in a text config (MCM config.json, mcm_settings, .ini, .cfg, .txt, .toml, .xml, .yaml), ModKey Manager writes the new DX code into the file itself — the very same file and value that MCM would write if you changed the key in game. Save your change, launch the game whenever you want, and the mod picks up the new key when it loads its config (at startup, or when you open its MCM menu for mods that re-read it live).</li>

<li>**Hardcoded script values cannot be edited this way.** If a binding is baked into a compiled Papyrus script, the plugin shows it with a lock icon and marks it read-only — changing the source would require recompiling the script. For those, change the key from the mod's own MCM in game (if it exposes one), or recompile the script yourself.</li>

<li>**Prefer your own text editor?** Every binding window has an **Open file** button (opens the config in your system text editor, ready to hand-edit) and an **Open location** button (opens the folder in Windows Explorer). The binding window shows the exact file and line number, so you always know what to touch.</li>

</ul>

*Editing safety: before every write the plugin creates a .bak copy of the original file next to it (restoring is as easy as deleting the new file and renaming the .bak back). Comments and line endings in the edited files are preserved, writes are refused while a scan is in progress, and the editor warns you if the new key is already claimed by another mod before you save.*

## **■ HOW EDITING A BINDING WORKS (STEP BY STEP)**

<ol>

<li>Click any key, mouse button or gamepad button on the visual map.</li>

<li>A floating window lists every mod using it: mod name, action name, file and line, and the current key.</li>

<li>Hit **Edit**. The dialog shows **miniature maps of your keyboard, mouse and gamepad** painted with their real state colors — the key being edited gets a dashed outline, so you can spot free keys at a glance. Click the capture box and simply **press the key** you want — it also captures **mouse buttons (including the wheel)** and buttons on a **real controller** connected to your PC. No DX code tables to memorize.</li>

<li>If pressing is not an option, pick the key from the categorized list (letters, digits, function keys, numpad, navigation, modifiers, symbols, mouse, gamepad) — or just click the key you want in the miniature maps.</li>

<li>If the chosen key is already used, you get a warning listing the mods that would collide with it. You can still proceed.</li>

<li>Save. A .bak backup is created and the file is updated instantly. The map recolors itself.</li>

</ol>

## **■ REQUIREMENTS**

<ul>

<li>**Mod Organizer 2** (2.4 or newer) — uses the Python interpreter bundled with MO2, nothing extra to install.</li>

<li>**Windows** (same as MO2).</li>

<li>**Any game whose mods store bindings as DX codes**: Skyrim LE/SE/AE, Fallout 4 and similar SKSE/MCM ecosystems. The scanner also recognizes the script extender folder conventions of other Bethesda games.</li>

<li>A web browser — the interface opens in your default browser (see FAQ for why).</li>

</ul>

## **■ INSTALLATION**

<ol>

<li>Download the file and open the archive.</li>

<li>Copy **modkeymanager.py** into your MO2 **plugins** folder: (MO2 folder)\plugins\</li>

<li>Copy **modkeymanager_en.json** and **modkeymanager_es.json** into: (MO2 folder)\translations\</li>

<li>Restart MO2. A new toolbar button with a neon "M" appears — that's ModKey Manager.</li>

</ol>

## **■ QUICK START**

<ol>

<li>Click the neon "M" in the MO2 toolbar. Your browser opens and the first scan starts automatically, with a live progress bar.</li>

<li>Browse the **Keyboard / Mouse / Gamepad** tabs. Colors tell you the state of every control; the top bar shows totals (in use, warnings, conflicts, ignored, mods with bindings).</li>

<li>Click any lit key to see which mods use it, edit it, open its file, or ignore the conflict.</li>

<li>Check the **Conflicts** tab for the global picture — it lists every key with 2 or more assignments, sorted by severity.</li>

<li>After fixing things, hit **Rescan** to confirm the map went green.</li>

</ol>

## **■ SCREENSHOTS**

### **Keyboard view — layouts & colors**

<p align="center">
  <img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181511-185875862.png" alt="ModKey Manager screenshot">
</p>
<p align="center"><em><sub>*The full keyboard with green/yellow/red keys and the stats bar visible.*</sub></em></p>

### **Mouse view**

<p align="center">
  <img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796222608-777364059.png" alt="ModKey Manager screenshot">
</p>
<p align="center"><em><sub>*The mouse silhouette with some buttons in use (side buttons, wheel up/down).*</sub></em></p>

### **Gamepad view — Xbox and PlayStation style**

<p align="center"><em><table>
<tr>
<td><img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796222633-722075859.png" alt="Xbox controller layout"></td>
<td><img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796222634-1609924638.png" alt="PlayStation controller layout"></td>
</tr>
</table></em></p>
<p align="center"><em><sub>*Xbox silhouette with A/B/X/Y symbols and the trigger/bumper rows above the body.*</sub></em></p>
<p align="center"><em><sub>*PlayStation style: cross/circle/square/triangle symbols — drag the slider to switch.*</sub></em></p>

### **Key detail window & binding editor**

<p align="center">
  <img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181510-381671655.png" alt="ModKey Manager screenshot">
</p>
<p align="center">
  <img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796223411-1339494386.png" alt="ModKey Manager screenshot">
</p>
<p align="center"><em><sub>*A clicked key showing the mod list, file and line, and the binding editor with its reference miniatures.*</sub></em></p>

### **Conflicts tab**

<p align="center">
  <img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181515-1479655638.png" alt="ModKey Manager screenshot">
</p>
<p align="center"><em><sub>*The global conflict table with several red entries and the search box.*</sub></em></p>

### **Settings panel**

<p align="center">
  <img src="https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181517-805702206.png" alt="ModKey Manager screenshot">
</p>
<p align="center"><em><sub>*The settings panel showing the custom color pickers and layout options.*</sub></em></p>

## **■ FAQ**

### **Is it safe? Does it touch my mods?**

The plugin is completely read-only until you explicitly edit a binding and press Save. When it does write, it first creates a .bak backup of the original file, preserves comments and line endings, and refuses to write while a scan is running. It never modifies your game files, your load order or MO2's data.

### **Why does it open in my browser?**

Rendering three clickable high-resolution device maps with popups and live filtering is far beyond what MO2's native dialogs can draw. The plugin starts a tiny web server that listens **only on your own machine** (127.0.0.1, port range 8765–8775) and serves the interface to your browser. It requires an internal anti-CSRF header on every write request, and it shuts itself down automatically after 5 minutes without activity.

### **A mod's hotkey doesn't show up. Why?**

<ul>

<li>Make sure the mod is **enabled (active)** in the current MO2 profile — inactive mods are not scanned.</li>

<li>Enable **Deep scan** in Settings if the mod stores configs in an unusual folder.</li>

<li>If the binding lives inside a compiled script, make sure **Include .psc scripts** is enabled (it is by default). Remember those show as read-only.</li>

<li>Very large files (over 2 MB) are skipped to keep scans fast.</li>

</ul>

### **Where are my settings stored?**

In **modkeymanager_config.json** in your MO2 root folder (colors, threshold, ignored keys, chosen layout, gamepad style and scan options). Nothing is written inside your game or mod folders except the .bak backups next to files you chose to edit. An optional debug log (modkeymanager_debug.txt) can be enabled in the plugin settings inside MO2.

### **Does it work with Skyrim LE / Fallout 4 / other games?**

Yes — anything that uses the DX code convention (MCM/SkyUI, MCM Helper, FO4 MCM, SKSE-family frameworks). The scanner knows the folder conventions of the script extenders across Bethesda games.

### **Can I use it while the game is running?**

You can view and scan any time. For edits, it is safest to do them with the game closed, since the game may overwrite config files with its own in-memory values when you quit or save settings in game.

## **■ TECHNICAL NOTES**

<ul>

<li>Local web server on 127.0.0.1 only, automatic port selection (8765–8775), heartbeat with auto-shutdown after 5 idle minutes.</li>

<li>All state-changing POST requests require an internal client header (anti-CSRF defense).</li>

<li>Files created by the plugin: modkeymanager_config.json (your settings) and modkeymanager_debug.txt (optional debug log) in the MO2 folder; .bak backups next to edited files.</li>

<li>Scan targets: active mods of the current profile + Overwrite. Config formats: JSON (MCM), INI, CFG, TXT, TOML, XML, YAML, and Papyrus .psc scripts (read-only).</li>

<li>Interface languages: English and Spanish, switchable at runtime and following MO2 by default.</li>

</ul>

## **■ CREDITS**

<ul>

<li>The **Mod Organizer 2** team — for the plugin API that makes tools like this possible. [Mod Organizer 2](https://www.nexusmods.com/skyrimspecialedition/mods/6194)</li>

<li>Built on the community MO2 Python plugin template.</li>

<li>Thanks to [subirs](https://www.nexusmods.com/skyrimspecialedition/users/115228413) for uploading the Russian translation:  [ModKey Manager - Russian Translation (RU)](https://www.nexusmods.com/skyrimspecialedition/mods/201960)</li>

</ul>

## **■ CHANGELOG**

<details>
<summary>Changelog — previous versions</summary>

**2.1.0**
<ul>

<li>**Fixed: the internal version string was out of sync.** The header of modkeymanager.py still said 1.1.0 — a leftover from the rename — while the actual release was 2.0.0 (MO2's plugin list was already showing the right one; only the file header was stale). Both are now kept in sync, with an automated check so they can't drift apart again. (Thanks to subirs for spotting it.)</li>

<li>**More compact key windows:** the assignments in the key popup (opened by clicking any key or button, or from the Conflicts tab) are now grouped by mod, and the *hardcoded in compiled script* note is shown once per mod instead of being repeated on every binding card — a mod with several .psc bindings on the same key now carries a single note, and the mod name appears once per group. (Thanks to subirs for the suggestion.)</li>

<li>**Script comments shown as tooltips:** bindings found in .psc source scripts — hardcoded properties like *NPCKEY_Default* and RegisterForKey/RegisterForControl calls — now display the original author's comment (the comment block above the statement and/or the inline comment at the end of the line) as a tooltip on the binding, marked with a small speech-bubble icon. You can finally tell what a binding does without ever opening the script. (Thanks to subirs for the suggestion.)</li>

<li>**For translators:** no new interface strings were added in this version, so every existing translation remains 100% compatible — including the Russian translation by subirs, which carries over unchanged.</li>

</ul>

**2.0.0**
<ul>

<li>**Fixed: the Overwrite folder was never actually scanned.** MO2's plugin API silently excludes the Overwrite pseudo-mod from the mod list it hands to plugins (Mod Organizer's own source code filters it out, and its state is "essential" rather than "active"), so although Overwrite was always part of the intended targets, in practice nothing inside (your instance)\overwrite\ was ever analyzed — keys saved there by MCM Helper, Fallout 4 MCM and friends simply didn't show up. It is now added explicitly to the scan, with robust path resolution for custom instance directories and custom Overwrite locations.</li>

<li>**MCM Helper / Fallout 4 MCM user settings are now fully interpreted:** the files the game writes into Overwrite when you change a key in game (MCM/Settings/<mod>.ini, plus SKSE/Plugins/MCM/Settings and the classic mcm_settings folder) are parsed with the full control-ID index built from every mod's MCM config, so entries like *toggleCape:Value=21* or *toggleCape=21* are recognized as the "Toggle Cape" hotkey even when the ID itself gives no clue — and they are listed with the friendly action name from the mod's config instead of the raw ID. Mods that carry their own MCM/Settings files (MCM Settings Loader style) get the same treatment.</li>

<li>**Values that are not a single key are no longer misread:** key combos stored as one value ("42,29") and hotkeys written as text ("F5") are cleanly skipped, and editing an MCM Helper entry from the plugin rewrites only the DX number, preserving the *id:Value=* structure of the line (with the usual .bak backup first).</li>

</ul>

**1.4.0**
<ul>

<li>**Mouse view redesigned:** the silhouette now has flatter shoulders (only the bottom keeps the rounded curve), so no button pokes outside the outline anymore — left/right/middle click, the wheel and the thumb buttons all fit inside. Side buttons sit at thumb height and the extra buttons (5/6/7) form a compact row below.</li>

<li>**Gamepad views recentered** (Xbox and PlayStation): the sticks, D-pad and face buttons now sit in a symmetric arrangement with breathing room between them and away from the edges. The View/Menu pills and the touchpad no longer cut through the top of the controller silhouette.</li>

<li>**The binding editor is now a full reference panel:** a miniature of your keyboard (in your selected layout) on one side, and next to the capture form a miniature mouse and gamepad. The miniatures are painted with the real state colors (gray = free, green = 1 assignment, yellow = 2, red = conflict), the key you are editing gets a dashed outline and the key you pick a bright white one. **Click any key or button in the miniatures to assign it directly** — the fastest way to spot a free key.</li>

</ul>

**1.3.2**
<ul>

<li>**Fixed the frozen scan progress bar:** on first open the loading bar appeared but did not move until the scan suddenly finished. Progress is now delivered live on every update, so the bar actually advances from 0% to 100% while your mods are scanned.</li>

<li>**Smoother interface during scans:** the UI now refreshes every 0.5 s while a scan is running (3 s when idle), and the conflicts table is not rebuilt mid-scan so everything stays responsive.</li>

<li>**New progress phases:** an animated indeterminate bar while the mod list is being collected ("Preparing scan..."), the real mod-by-mod percentage ("Scanning: 34 / 210 — ModName") and a final "Resolving deferred MCM settings..." message.</li>

</ul>

**1.3.1**
<ul>

<li>**Fixed "Open location" on Windows:** Explorer opened the default folder (Documents) instead of showing the file. The cause was the classic *explorer /select,* command being built with a space between the comma and the quoted path, which Explorer silently ignores whenever the path contains spaces (as MO2 installations usually do). It now uses the official shell API (*SHOpenFolderAndSelectItems*, the same one browsers use for "Show in folder") with a triple fallback: shell API → properly built */select,* command → opening the containing folder.</li>

<li>If the file was deleted since the last scan, the plugin now opens its folder instead of failing.</li>

</ul>

**1.3.0**
<ul>

<li>**Universal keyboard catalog:** The Settings selector expands from 4 to **21 real physical keyboard layouts**, grouped by region:
<ul>

<li>Americas: US (ANSI), Spanish (Latin America), Spanish (Spain), Portuguese (Portugal), Portuguese (Brazil — **ABNT2**, including its extra /? key next to the right Shift and the comma key on the numpad).</li>

<li>Europe: International ISO, United Kingdom, German (QWERTZ), Swiss (QWERTZ), French (AZERTY), Italian, Dutch, Polish (Programmer), Swedish/Finnish, Danish, Norwegian, Russian (ЙЦУКЕН), Ukrainian.</li>

<li>Asia: Japanese (JIS 106/109, including 半/全, ¥, 無変換/変換/かな) and Korean.</li>

</ul>

</li>

<li>**Expanded detection:** The active Windows keyboard layout (KLID) is now mapped to the full catalog (previously, only ANSI/ISO/LATAM/Spain were distinguished).</li>

<li>**No more invisible key bindings:** If a mod uses a key that doesn't exist in the selected layout (e.g. the ISO `<>` key while using an ANSI keyboard), it now appears as a chip in the **"Other Controls"** row below the keyboard, with its status color and clickable access.</li>

<li>The keyboard layout label in the top bar now displays the descriptive layout name and **opens Settings when clicked**, making it easy to correct the layout with a single click when the physical keyboard doesn't match the one configured in Windows.</li>

<li>**Settings:** The keyboard layout selector now displays regional groups and includes a hint showing the layout detected by Windows (*"Detected by Windows: …"*).</li>

</ul>

**Why can automatic detection fail?** Detection uses the keyboard layout configured in *Windows*, not the physical keyboard itself. For example, if you have a physical Latin American keyboard but Windows is configured with the US layout (a very common setup), automatic detection will show ANSI. To fix this, select your actual keyboard under Settings → Physical Keyboard Layout. Your preference will be saved.

**1.2.0**
<ul>

<li>New keyboard layouts: Spanish (Latin America) with dedicated Ñ, °|, ?', ¡¿ and ´¨ keys, and Spanish (Spain) with ºª, '?, `^, ´¨ and çÇ. Auto-detected from Windows language, or forced in Settings.</li>

<li>Fixed: the navigation cluster was only drawing the Up arrow — Left, Down and Right now render correctly under it, like a real keyboard.</li>

<li>Gamepad redesigned with real controller silhouettes per style: Xbox (asymmetric sticks, guide button, View/Menu) and PlayStation (touchpad with light strip, Share/Options, symmetric sticks, PS button). Triggers moved above the body where they physically are: big LT/L2 and RT/R2 on top, smaller LB/L1 and RB/R1 just below.</li>

<li>Roomier mouse view: bigger silhouette and more spacing between buttons.</li>

<li>Gamepad round-button counters now hang outside the circle so they never cover the symbol.</li>

</ul>

**1.1.0**
<ul>

<li>Renamed from NeonKeys to ModKey Manager.</li>

<li>New mouse view and new gamepad view with Xbox/PlayStation symbol switch (preference saved).</li>

<li>Improved .psc script detection: RegisterForKey/RegisterForControl plus hardcoded property values, shown read-only with a lock icon.</li>

<li>Binding editor now captures mouse buttons (including wheel) and real gamepad buttons via the browser Gamepad API.</li>

<li>Fixed: mouse/gamepad bindings not shown when clicking their button.</li>

</ul>

**1.0.0**
<ul>

<li>Initial release as NeonKeys: keyboard visualization (ANSI/ISO), MCM/INI/script scanning, in-plugin editor with .bak backups, conflicts tab, custom colors.</li>

</ul>

</details>

<p align="center"><em>If this tool saved you from a hotkey disaster, consider endorsing and leaving a comment — feedback drives the next updates.</em></p>
