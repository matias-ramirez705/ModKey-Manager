[size=5][b][color=#00E5FF]MODKEY MANAGER[/color][/b][/size]
Backup page:  [url=https://www.nexusmods.com/site/mods/2688?published=1]ModKey Manager[/url]

[size=4][i]Visual hotkey conflict manager for Mod Organizer 2 — keyboard, mouse & gamepad[/i][/size]

[center][img]https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181511-185875862.png[/img][/center]
[center][size=2][i](Main preview — the full Keyboard view with a few keys in use)[/i][/size][/center]

[size=5][b][color=#00E5FF]■ WHAT DOES IT DO?[/color][/b][/size]

ModKey Manager is a [b]Mod Organizer 2 plugin[/b] that answers one simple but painful question: [i]"Which of my mods are using which keys... and which of them are fighting over the same one?"[/i]

When your modlist grows past a hundred mods, hotkeys start piling up: MCM menus, SKSE frameworks, scripts and INI files all register keys, mouse buttons and controller buttons — and most of the time you only find out about a conflict [i]in game[/i], when two mods react to the same keypress.

This plugin scans the configuration files of every mod that is [b]active in your current MO2 profile[/b] (plus the Overwrite folder), extracts all the bindings it can find, and paints them over three neon-style visual maps: a [b]full keyboard[/b], a [b]mouse[/b] and a [b]gamepad[/b]. At a glance you can see what is in use, what is being double-booked and what is a real conflict — and you can [b]rebind it right there[/b], without launching the game.

[size=5][b][color=#00E5FF]■ KEY FEATURES[/color][/b][/size]

[list]
[*][b]Three visual device views[/b] — keyboard, mouse and gamepad, all rendered as clickable maps with a neon-on-dark theme.[/*]
[*][b]Complete keyboard layout catalog — 21 physical layouts[/b]: US (ANSI), International ISO, Spanish (Latin America) with its dedicated Ñ key, Spanish (Spain), Portuguese (Portugal and Brazil/ABNT2), German and Swiss (QWERTZ), French (AZERTY), Italian, Dutch, Polish, Swedish/Finnish, Danish, Norwegian, Russian (ЙЦУКЕН), Ukrainian, Japanese (JIS) and Korean. Auto-detected from your Windows keyboard layout, with manual override in Settings — and a key bound by a mod that doesn't exist in the selected layout appears as a clickable chip below the keyboard instead of vanishing.[/*]
[*][b]Mouse view[/b] — full mouse silhouette with left/right/middle click, wheel up and wheel down, side buttons B3/B4 and extra buttons 5/6/7.[/*]
[*][b]Gamepad view[/b] — real controller silhouettes for both styles, with a saved [b]Xbox / PlayStation[/b] symbol switch (A/B/X/Y ↔ cross/circle/square/triangle, LB/RB ↔ L1/R1, LT/RT ↔ L2/R2, View/Menu ↔ Share/Options). Triggers and bumpers are drawn above the controller where they physically sit: big rectangles (LT/L2 and RT/R2) on top, smaller ones (LB/L1 and RB/R1) just below.[/*]
[*][b]Click any key or button[/b] to open a floating window showing every mod that uses it, with the exact file and line where the binding is defined.[/*]
[*][b]Built-in rebinding editor[/b] — capture a keypress, a mouse button (including the wheel) or even a button on your real controller, or pick the key from a categorized list. The editor is also a [b]live reference panel[/b]: miniature keyboard, mouse and gamepad maps painted with the real state colors (free, in use, shared, conflict), where [b]clicking any key assigns it directly[/b]. It warns you if the new key is already used by another mod.[/*]
[*][b]Direct file editing[/b] — the plugin writes the new value straight into the mod's own config file. You do not need to open the game (details below).[/*]
[*][b]Conflicts tab[/b] — a global table for keyboard + mouse + gamepad, sorted by number of assignments, with a search box and ignore/unignore buttons.[/*]
[*][b]Ignore system[/b] — mark a key as "ignored by me" and it stops counting toward conflict stats (shown in purple).[/*]
[*][b]Fully customizable appearance[/b] — every state color, the neon border, the key background and text color, and the glow intensity can be changed from the Settings panel. The red threshold is adjustable too.[/*]
[*][b]English and Spanish interface[/b], following MO2's language automatically (or forced in Settings).[/*]
[*][b]Safe by design[/b] — read-only until you explicitly save a change, automatic .bak backup before every edit, original comments and line endings preserved, writes blocked while a scan is running.[/*]
[/list]
[size=5][b][color=#00E5FF]■ WHAT THE COLORS MEAN[/color][/b][/size]

Every key, mouse button and gamepad button is colored by [b]how many mods have assigned it[/b]:

[center][size=4]
[color=#3DDC84]■[/color] [b]GREEN — In use (1 assignment)[/b]
[color=#FFB020]■[/color] [b]YELLOW — Warning (2 assignments)[/b]
[color=#FF5C7A]■[/color] [b]RED — Conflict (3 or more assignments)[/b]
[color=#A87BFF]■[/color] [b]PURPLE — Ignored by you[/b]
[color=#00E5FF]■[/color] [b]CYAN BORDER — Unused key[/b][/size]
[/center]

[list]
[*][b]Green[/b] means exactly one mod owns that key. Healthy.[/*]
[*][b]Yellow[/b] means two mods share it. It may still work (many mods only listen while their menu is open), but it deserves a look.[/*]
[*][b]Red[/b] means the key reached the conflict threshold — [b]3 by default[/b], configurable in Settings (raise it if you like sharing keys across "menu-only" mods).[/*]
[*][b]Purple[/b] is your personal veto: keys you marked as ignored. They no longer count as conflicts in the statistics, which is perfect for keys that are intentionally shared (e.g. "R" used by several toggle mods).[/*]
[*]Keys with the plain [b]cyan neon border[/b] have no assignments from any scanned mod.[/*]
[/list]
All of these colors (plus background, text and neon border) can be customized in the Settings panel, so you can match your favorite MO2 theme.

[size=5][b][color=#00E5FF]■ WHERE DOES IT DETECT THE KEYS FROM?[/color][/b][/size]

The scanner walks your [b]active mods and the Overwrite folder[/b] looking for bindings in these sources:

[list]
[*][b]MCM configuration files (config.json)[/b] — SkyUI MCM, MCM Helper and Fallout 4 MCM menus. Every keymap and hotkey control declared by the mod is read, including its display name, so the list shows friendly action names.[/*]
[*][b]mcm_settings files (Overwrite)[/b] — the files MCM writes when you change a key in game. ModKey Manager indexes the mod's control IDs first so these files are interpreted correctly, not just dumped as raw numbers.[/*]
[*][b]INI and general text configs[/b] — .ini, .cfg, .txt, .toml, .xml, .yaml and .yml files. A name-based heuristic engine detects binding variables by splitting camelCase and snake_case names and scoring them against strong/weak keyword lists, with a block list to avoid false positives.[/*]
[*][b]Papyrus scripts (.psc)[/b] — both RegisterForKey / RegisterForControl style registrations and hardcoded property values baked into the script (for example an integer property initialized to a button code). These entries appear with a lock icon and are read-only.[/*]
[*][b]Virtual-key normalization[/b] — variables whose names indicate a Windows VK code (iVKCode and similar) are converted to the DX code that MCM/SkyUI actually uses, so nothing is "lost in translation".[/*]
[/list]
All detected values are interpreted as [b]DX codes[/b] (DirectInput), which is the numbering used by MCM/SkyUI and friends: keyboard 1–255, mouse buttons 256–265, gamepad buttons 266–281.

By default the scanner focuses on folders that typically hold configs (mcm, skse/f4se, config, settings, interface, menus, scripts, hotkey, keybind, keymap and similar). If a mod keeps its bindings somewhere unusual, enable [b]Deep scan[/b] in Settings to search every folder. There is also a toggle to include or exclude .psc scripts. Files larger than 2 MB are skipped to keep the scan fast.

[size=5][b][color=#00E5FF]■ CAN I EDIT A KEY DIRECTLY, OR ONLY FROM THE GAME?[/color][/b][/size]

Both — and here is exactly how it works:

[list]
[*][b]Yes, you can edit directly from the plugin, game closed.[/b] For anything stored in a text config (MCM config.json, mcm_settings, .ini, .cfg, .txt, .toml, .xml, .yaml), ModKey Manager writes the new DX code into the file itself — the very same file and value that MCM would write if you changed the key in game. Save your change, launch the game whenever you want, and the mod picks up the new key when it loads its config (at startup, or when you open its MCM menu for mods that re-read it live).[/*]
[*][b]Hardcoded script values cannot be edited this way.[/b] If a binding is baked into a compiled Papyrus script, the plugin shows it with a lock icon and marks it read-only — changing the source would require recompiling the script. For those, change the key from the mod's own MCM in game (if it exposes one), or recompile the script yourself.[/*]
[*][b]Prefer your own text editor?[/b] Every binding window has an [b]Open file[/b] button (opens the config in your system text editor, ready to hand-edit) and an [b]Open location[/b] button (opens the folder in Windows Explorer). The binding window shows the exact file and line number, so you always know what to touch.[/*]
[/list]
[i]Editing safety: before every write the plugin creates a .bak copy of the original file next to it (restoring is as easy as deleting the new file and renaming the .bak back). Comments and line endings in the edited files are preserved, writes are refused while a scan is in progress, and the editor warns you if the new key is already claimed by another mod before you save.[/i]

[size=5][b][color=#00E5FF]■ HOW EDITING A BINDING WORKS (STEP BY STEP)[/color][/b][/size]

[list=1]
[*]Click any key, mouse button or gamepad button on the visual map.[/*]
[*]A floating window lists every mod using it: mod name, action name, file and line, and the current key.[/*]
[*]Hit [b]Edit[/b]. The dialog shows [b]miniature maps of your keyboard, mouse and gamepad[/b] painted with their real state colors — the key being edited gets a dashed outline, so you can spot free keys at a glance. Click the capture box and simply [b]press the key[/b] you want — it also captures [b]mouse buttons (including the wheel)[/b] and buttons on a [b]real controller[/b] connected to your PC. No DX code tables to memorize.[/*]
[*]If pressing is not an option, pick the key from the categorized list (letters, digits, function keys, numpad, navigation, modifiers, symbols, mouse, gamepad) — or just click the key you want in the miniature maps.[/*]
[*]If the chosen key is already used, you get a warning listing the mods that would collide with it. You can still proceed.[/*]
[*]Save. A .bak backup is created and the file is updated instantly. The map recolors itself.[/*]
[/list]
[size=5][b][color=#00E5FF]■ REQUIREMENTS[/color][/b][/size]

[list]
[*][b]Mod Organizer 2[/b] (2.4 or newer) — uses the Python interpreter bundled with MO2, nothing extra to install.[/*]
[*][b]Windows[/b] (same as MO2).[/*]
[*][b]Any game whose mods store bindings as DX codes[/b]: Skyrim LE/SE/AE, Fallout 4 and similar SKSE/MCM ecosystems. The scanner also recognizes the script extender folder conventions of other Bethesda games.[/*]
[*]A web browser — the interface opens in your default browser (see FAQ for why).[/*]
[/list]
[size=5][b][color=#00E5FF]■ INSTALLATION[/color][/b][/size]

[list=1]
[*]Download the file and open the archive.[/*]
[*]Copy [b]modkeymanager.py[/b] into your MO2 [b]plugins[/b] folder: (MO2 folder)\plugins\[/*]
[*]Copy [b]modkeymanager_en.json[/b] and [b]modkeymanager_es.json[/b] into: (MO2 folder)\translations\[/*]
[*]Restart MO2. A new toolbar button with a neon "M" appears — that's ModKey Manager.[/*]
[/list]
[size=5][b][color=#00E5FF]■ QUICK START[/color][/b][/size]

[list=1]
[*]Click the neon "M" in the MO2 toolbar. Your browser opens and the first scan starts automatically, with a live progress bar.[/*]
[*]Browse the [b]Keyboard / Mouse / Gamepad[/b] tabs. Colors tell you the state of every control; the top bar shows totals (in use, warnings, conflicts, ignored, mods with bindings).[/*]
[*]Click any lit key to see which mods use it, edit it, open its file, or ignore the conflict.[/*]
[*]Check the [b]Conflicts[/b] tab for the global picture — it lists every key with 2 or more assignments, sorted by severity.[/*]
[*]After fixing things, hit [b]Rescan[/b] to confirm the map went green.[/*]
[/list]
[size=5][b][color=#00E5FF]■ SCREENSHOTS[/color][/b][/size]

[size=4][b]Keyboard view — layouts & colors[/b][/size]
[center][img]https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181511-185875862.png[/img][/center]
[center][size=2][i]The full keyboard with green/yellow/red keys and the stats bar visible.[/i][/size][/center]

[size=4][b]Mouse view[/b][/size]
[center][img]https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796222608-777364059.png[/img][/center]
[center][size=2][i]The mouse silhouette with some buttons in use (side buttons, wheel up/down).[/i][/size][/center]

[size=4][b]Gamepad view — Xbox and PlayStation style[/b][/size]
[center][compare before=https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796222633-722075859.png]https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796222634-1609924638.png[/compare]
[/center]
[center][size=2][i]Xbox silhouette with A/B/X/Y symbols and the trigger/bumper rows above the body.[/i][/size][/center]
[center][size=2][i]PlayStation style: cross/circle/square/triangle symbols — drag the slider to switch.[/i][/size][/center]

[size=4][b]Key detail window & binding editor[/b][/size]
[center][img]https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181510-381671655.png[/img][/center]
[center][img]https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796223411-1339494386.png[/img][/center]
[center][size=2][i]A clicked key showing the mod list, file and line, and the binding editor with its reference miniatures.[/i][/size][/center]

[size=4][b]Conflicts tab[/b][/size]
[center][img]https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181515-1479655638.png[/img][/center]
[center][size=2][i]The global conflict table with several red entries and the search box.[/i][/size][/center]

[size=4][b]Settings panel[/b][/size]
[center][img]https://staticdelivery.nexusmods.com/mods/1704/images/201454/201454-1796181517-805702206.png[/img][/center]
[center][size=2][i]The settings panel showing the custom color pickers and layout options.[/i][/size][/center]

[size=5][b][color=#00E5FF]■ FAQ[/color][/b][/size]

[size=4][b]Is it safe? Does it touch my mods?[/b][/size]
The plugin is completely read-only until you explicitly edit a binding and press Save. When it does write, it first creates a .bak backup of the original file, preserves comments and line endings, and refuses to write while a scan is running. It never modifies your game files, your load order or MO2's data.

[size=4][b]Why does it open in my browser?[/b][/size]
Rendering three clickable high-resolution device maps with popups and live filtering is far beyond what MO2's native dialogs can draw. The plugin starts a tiny web server that listens [b]only on your own machine[/b] (127.0.0.1, port range 8765–8775) and serves the interface to your browser. It requires an internal anti-CSRF header on every write request, and it shuts itself down automatically after 5 minutes without activity.

[size=4][b]A mod's hotkey doesn't show up. Why?[/b][/size]
[list]
[*]Make sure the mod is [b]enabled (active)[/b] in the current MO2 profile — inactive mods are not scanned.[/*]
[*]Enable [b]Deep scan[/b] in Settings if the mod stores configs in an unusual folder.[/*]
[*]If the binding lives inside a compiled script, make sure [b]Include .psc scripts[/b] is enabled (it is by default). Remember those show as read-only.[/*]
[*]Very large files (over 2 MB) are skipped to keep scans fast.[/*]
[/list]
[size=4][b]Where are my settings stored?[/b][/size]
In [b]modkeymanager_config.json[/b] in your MO2 root folder (colors, threshold, ignored keys, chosen layout, gamepad style and scan options). Nothing is written inside your game or mod folders except the .bak backups next to files you chose to edit. An optional debug log (modkeymanager_debug.txt) can be enabled in the plugin settings inside MO2.

[size=4][b]Does it work with Skyrim LE / Fallout 4 / other games?[/b][/size]
Yes — anything that uses the DX code convention (MCM/SkyUI, MCM Helper, FO4 MCM, SKSE-family frameworks). The scanner knows the folder conventions of the script extenders across Bethesda games.

[size=4][b]Can I use it while the game is running?[/b][/size]
You can view and scan any time. For edits, it is safest to do them with the game closed, since the game may overwrite config files with its own in-memory values when you quit or save settings in game.

[size=5][b][color=#00E5FF]■ TECHNICAL NOTES[/color][/b][/size]

[list]
[*]Local web server on 127.0.0.1 only, automatic port selection (8765–8775), heartbeat with auto-shutdown after 5 idle minutes.[/*]
[*]All state-changing POST requests require an internal client header (anti-CSRF defense).[/*]
[*]Files created by the plugin: modkeymanager_config.json (your settings) and modkeymanager_debug.txt (optional debug log) in the MO2 folder; .bak backups next to edited files.[/*]
[*]Scan targets: active mods of the current profile + Overwrite. Config formats: JSON (MCM), INI, CFG, TXT, TOML, XML, YAML, and Papyrus .psc scripts (read-only).[/*]
[*]Interface languages: English and Spanish, switchable at runtime and following MO2 by default.[/*]
[/list]
[size=5][b][color=#00E5FF]■ CREDITS[/color][/b][/size]

[list]
[*]The [b]Mod Organizer 2[/b] team — for the plugin API that makes tools like this possible. [url=https://www.nexusmods.com/skyrimspecialedition/mods/6194]Mod Organizer 2[/url][/*]
[*]Built on the community MO2 Python plugin template.[/*]
[*]Thanks to [url=https://www.nexusmods.com/skyrimspecialedition/users/115228413]subirs[/url] for uploading the Russian translation:  [url=https://www.nexusmods.com/skyrimspecialedition/mods/201960]ModKey Manager - Russian Translation (RU)[/url][/*]
[/list]
[size=5][b][color=#00E5FF]■ CHANGELOG[/color][/b][/size]

[spoiler][b]2.1.0[/b]
[list]
[*][b]Fixed: the internal version string was out of sync.[/b] The header of modkeymanager.py still said 1.1.0 — a leftover from the rename — while the actual release was 2.0.0 (MO2's plugin list was already showing the right one; only the file header was stale). Both are now kept in sync, with an automated check so they can't drift apart again. (Thanks to subirs for spotting it.)[/*]
[*][b]More compact key windows:[/b] the assignments in the key popup (opened by clicking any key or button, or from the Conflicts tab) are now grouped by mod, and the [i]hardcoded in compiled script[/i] note is shown once per mod instead of being repeated on every binding card — a mod with several .psc bindings on the same key now carries a single note, and the mod name appears once per group. (Thanks to subirs for the suggestion.)[/*]
[*][b]Script comments shown as tooltips:[/b] bindings found in .psc source scripts — hardcoded properties like [i]NPCKEY_Default[/i] and RegisterForKey/RegisterForControl calls — now display the original author's comment (the comment block above the statement and/or the inline comment at the end of the line) as a tooltip on the binding, marked with a small speech-bubble icon. You can finally tell what a binding does without ever opening the script. (Thanks to subirs for the suggestion.)[/*]
[*][b]For translators:[/b] no new interface strings were added in this version, so every existing translation remains 100% compatible — including the Russian translation by subirs, which carries over unchanged.[/*]
[/list]

[b]2.0.0[/b]
[list]
[*][b]Fixed: the Overwrite folder was never actually scanned.[/b] MO2's plugin API silently excludes the Overwrite pseudo-mod from the mod list it hands to plugins (Mod Organizer's own source code filters it out, and its state is "essential" rather than "active"), so although Overwrite was always part of the intended targets, in practice nothing inside (your instance)\overwrite\ was ever analyzed — keys saved there by MCM Helper, Fallout 4 MCM and friends simply didn't show up. It is now added explicitly to the scan, with robust path resolution for custom instance directories and custom Overwrite locations.[/*]
[*][b]MCM Helper / Fallout 4 MCM user settings are now fully interpreted:[/b] the files the game writes into Overwrite when you change a key in game (MCM/Settings/<mod>.ini, plus SKSE/Plugins/MCM/Settings and the classic mcm_settings folder) are parsed with the full control-ID index built from every mod's MCM config, so entries like [i]toggleCape:Value=21[/i] or [i]toggleCape=21[/i] are recognized as the "Toggle Cape" hotkey even when the ID itself gives no clue — and they are listed with the friendly action name from the mod's config instead of the raw ID. Mods that carry their own MCM/Settings files (MCM Settings Loader style) get the same treatment.[/*]
[*][b]Values that are not a single key are no longer misread:[/b] key combos stored as one value ("42,29") and hotkeys written as text ("F5") are cleanly skipped, and editing an MCM Helper entry from the plugin rewrites only the DX number, preserving the [i]id:Value=[/i] structure of the line (with the usual .bak backup first).[/*]
[/list]
[b]1.4.0[/b]
[list]
[*][b]Mouse view redesigned:[/b] the silhouette now has flatter shoulders (only the bottom keeps the rounded curve), so no button pokes outside the outline anymore — left/right/middle click, the wheel and the thumb buttons all fit inside. Side buttons sit at thumb height and the extra buttons (5/6/7) form a compact row below.[/*]
[*][b]Gamepad views recentered[/b] (Xbox and PlayStation): the sticks, D-pad and face buttons now sit in a symmetric arrangement with breathing room between them and away from the edges. The View/Menu pills and the touchpad no longer cut through the top of the controller silhouette.[/*]
[*][b]The binding editor is now a full reference panel:[/b] a miniature of your keyboard (in your selected layout) on one side, and next to the capture form a miniature mouse and gamepad. The miniatures are painted with the real state colors (gray = free, green = 1 assignment, yellow = 2, red = conflict), the key you are editing gets a dashed outline and the key you pick a bright white one. [b]Click any key or button in the miniatures to assign it directly[/b] — the fastest way to spot a free key.[/*]
[/list]
[b]1.3.2[/b]
[list]
[*][b]Fixed the frozen scan progress bar:[/b] on first open the loading bar appeared but did not move until the scan suddenly finished. Progress is now delivered live on every update, so the bar actually advances from 0% to 100% while your mods are scanned.[/*]
[*][b]Smoother interface during scans:[/b] the UI now refreshes every 0.5 s while a scan is running (3 s when idle), and the conflicts table is not rebuilt mid-scan so everything stays responsive.[/*]
[*][b]New progress phases:[/b] an animated indeterminate bar while the mod list is being collected ("Preparing scan..."), the real mod-by-mod percentage ("Scanning: 34 / 210 — ModName") and a final "Resolving deferred MCM settings..." message.[/*]
[/list]
[b]1.3.1[/b]
[list]
[*][b]Fixed "Open location" on Windows:[/b] Explorer opened the default folder (Documents) instead of showing the file. The cause was the classic [i]explorer /select,[/i] command being built with a space between the comma and the quoted path, which Explorer silently ignores whenever the path contains spaces (as MO2 installations usually do). It now uses the official shell API ([i]SHOpenFolderAndSelectItems[/i], the same one browsers use for "Show in folder") with a triple fallback: shell API → properly built [i]/select,[/i] command → opening the containing folder.[/*]
[*]If the file was deleted since the last scan, the plugin now opens its folder instead of failing.[/*]
[/list]
[b]1.3.0[/b]
[list]
[*][b]Universal keyboard catalog:[/b] The Settings selector expands from 4 to [b]21 real physical keyboard layouts[/b], grouped by region:
[list]
[*]Americas: US (ANSI), Spanish (Latin America), Spanish (Spain), Portuguese (Portugal), Portuguese (Brazil — [b]ABNT2[/b], including its extra /? key next to the right Shift and the comma key on the numpad).[/*]
[*]Europe: International ISO, United Kingdom, German (QWERTZ), Swiss (QWERTZ), French (AZERTY), Italian, Dutch, Polish (Programmer), Swedish/Finnish, Danish, Norwegian, Russian (ЙЦУКЕН), Ukrainian.[/*]
[*]Asia: Japanese (JIS 106/109, including 半/全, ¥, 無変換/変換/かな) and Korean.[/*]
[/list]
[/*]
[*][b]Expanded detection:[/b] The active Windows keyboard layout (KLID) is now mapped to the full catalog (previously, only ANSI/ISO/LATAM/Spain were distinguished).[/*]
[*][b]No more invisible key bindings:[/b] If a mod uses a key that doesn't exist in the selected layout (e.g. the ISO `<>` key while using an ANSI keyboard), it now appears as a chip in the [b]"Other Controls"[/b] row below the keyboard, with its status color and clickable access.[/*]
[*]The keyboard layout label in the top bar now displays the descriptive layout name and [b]opens Settings when clicked[/b], making it easy to correct the layout with a single click when the physical keyboard doesn't match the one configured in Windows.[/*]
[*][b]Settings:[/b] The keyboard layout selector now displays regional groups and includes a hint showing the layout detected by Windows ([i]"Detected by Windows: …"[/i]).[/*]
[/list]
[b]Why can automatic detection fail?[/b] Detection uses the keyboard layout configured in [i]Windows[/i], not the physical keyboard itself. For example, if you have a physical Latin American keyboard but Windows is configured with the US layout (a very common setup), automatic detection will show ANSI. To fix this, select your actual keyboard under Settings → Physical Keyboard Layout. Your preference will be saved.

[b]1.2.0[/b]
[list]
[*]New keyboard layouts: Spanish (Latin America) with dedicated Ñ, °|, ?', ¡¿ and ´¨ keys, and Spanish (Spain) with ºª, '?, `^, ´¨ and çÇ. Auto-detected from Windows language, or forced in Settings.[/*]
[*]Fixed: the navigation cluster was only drawing the Up arrow — Left, Down and Right now render correctly under it, like a real keyboard.[/*]
[*]Gamepad redesigned with real controller silhouettes per style: Xbox (asymmetric sticks, guide button, View/Menu) and PlayStation (touchpad with light strip, Share/Options, symmetric sticks, PS button). Triggers moved above the body where they physically are: big LT/L2 and RT/R2 on top, smaller LB/L1 and RB/R1 just below.[/*]
[*]Roomier mouse view: bigger silhouette and more spacing between buttons.[/*]
[*]Gamepad round-button counters now hang outside the circle so they never cover the symbol.[/*]
[/list]
[b]1.1.0[/b]
[list]
[*]Renamed from NeonKeys to ModKey Manager.[/*]
[*]New mouse view and new gamepad view with Xbox/PlayStation symbol switch (preference saved).[/*]
[*]Improved .psc script detection: RegisterForKey/RegisterForControl plus hardcoded property values, shown read-only with a lock icon.[/*]
[*]Binding editor now captures mouse buttons (including wheel) and real gamepad buttons via the browser Gamepad API.[/*]
[*]Fixed: mouse/gamepad bindings not shown when clicking their button.[/*]
[/list]
[b]1.0.0[/b]
[list]
[*]Initial release as NeonKeys: keyboard visualization (ANSI/ISO), MCM/INI/script scanning, in-plugin editor with .bak backups, conflicts tab, custom colors.[/*]
[/list]
[/spoiler]

[center][color=#8090A0]If this tool saved you from a hotkey disaster, consider endorsing and leaving a comment — feedback drives the next updates.[/color][/center]
