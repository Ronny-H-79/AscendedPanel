## [0.70] - 2026-12-12

### Added
- **Single supervisor**: `supervise` takes a lock (`~/.config/ascendedpanel/supervisor.lock`). A second
  process exits with a notice instead of supervising the same instances twice and running schedule
  tasks twice.

### Changed
- **"Running" now means the game process runs.** `runner.game_pid()` / `game_running()` look for
  `ArkAscendedServer.exe` / `AsaApiLoader.exe`. An orphaned Proton starter (`start.exe`) no longer
  counts as a running server - it keeps the port bound and makes the map look "online" forever.
- **Uptime** is taken from the game process instead of the starter (which kept counting hours after a crash).
- **Crash detection**: if the starter lives without a game process and the PID file is older than
  `hang_seconds`, the supervisor treats the instance as crashed and restarts it.

## [0.69] - 2026-12-12

### Changed
- **The schedule honours "wanted off"**: `start` and `restart` tasks no longer bring up an instance
  that was stopped from the panel (marker `<instance>.stopped`) - log line
  "uebersprungen: manuell gestoppt". Previously the schedule started such maps anyway (on 2026-12-12
  this started Aberration at 03:26). Applies to **all** instances, not only the one being updated.

## [0.68] - 2026-12-11

### Changed
- **Scheduled updates keep stopped maps stopped**: if an instance was not running before its
  update (e.g. a rotation map that is currently out of rotation), it is updated but not started,
  and that day's fallback start tasks are skipped for it. Previously the schedule started every
  due instance, even ones that were intentionally offline. The supervisor log now reports
  "aktualisiert, bleibt aus (war vorher aus)" or "uebersprungen: war beim Update aus".

## [0.67] - 2026-12-10

### Fixed
- **Backup folder grew without bound**: `prune()` moves old backups to `.trash/` and nothing ever
  deleted them (132 GB on the ARK host on 2026-12-11). `_trash_purge()` now keeps the two newest
  entries and deletes anything older than three days, on every prune run.

## [0.66] - 2026-12-10

### Fixed
- Update aborted immediately with "Error! App '2430930' state is 0x6 after update job." (rc=8) and
  nothing seemed to happen in the panel. The cause is a broken Steam state (partially installed per
  appmanifest). On exactly this error the runner now moves manifest and download remnants to
  `.update-reparatur-<time>/` and restarts SteamCMD once (it verifies and fetches what is missing).

### Changed
- The history records the repair step as its own "REPARATUR appmanifest ... beiseitegelegt" line.

## [0.65] - 2026-12-10

### Fixed
- "UPDATING" remained after an aborted update (process gone, lock file left behind). Now
  `runner.update_laeuft()` checks the PID stored in the lock; if the process is gone the file is
  removed and a "ABBRUCH ... war nicht mehr da" line is added to the history.

## [0.64] - 2026-12-10

### Changed
- The "follow" checkbox now sits left next to its label instead of in the middle of the row.

## [0.63] - 2026-12-10

### Added
- The SteamCMD output **follows along**: a new "follow" checkbox jumps to the end automatically
  as long as you do not scroll up yourself (then it switches off so you can read).

## [0.62] - 2026-12-10

### Changed
- Status line above the history: "Update beendet" stays for 30 seconds instead of vanishing on the
  next poll, so the finish is visible even if you look away briefly.

## [0.61] - 2026-12-10

### Added
- The update history is **live**: the section polls every 3 s (only while the tab is visible),
  shows "Update laeuft" while one runs and streams the SteamCMD output along.

### Fixed
- "UPDATING" stuck although nothing ran: the state came from a process flag. Now the file
  `<instance>/.update.lock`, created by `runner.update()` and removed in its finally, decides -
  so the display is correct for scheduled and command-line updates too.

## [0.60] - 2026-12-10

### Added
- **Update history** in the instance overview (above the server log): one line per update with
  timestamp, build before, result (rc) and build after, "(neu)" when it changed; the last SteamCMD
  output collapsible below.
- Record in `<instance>/.update-history.log` (last 400 lines), written by `runner.update()` -
  scheduled updates included. New endpoint `/api/update/history`.

## [0.59] - 2026-12-10

### Changed
- The bar with the counter and "Stop all" is now **centred** between panels and cards
  (before: counter left, button on the far right).

## [0.58] - 2026-12-10

### Changed
- The "Stop all" button now sits **between the panels and the instance cards** instead of in the
  header. To its left the counter shows how many are running ("3 running of 13").

## [0.57] - 2026-12-10

### Added
- **"Stop all"** button in the header: stops every running server one after another, including
  saving (each game saves on stop; running them in parallel would only slow things down). The
  button asks for confirmation, reports how many servers it is handling and reloads afterwards.
- New endpoint `/api/stop-all`.

## [0.56] - 2026-12-10

### Changed
- Tighter card grid (280 px minimum, 12 px gap/padding): six instances fit side by side on
  1920 px. Previously the large inner padding left room for only five columns.

## [0.55] - 2026-12-10

### Changed
- Instance cards are all the same width now (no `span 2` for running servers), so six instances
  fit side by side on 1920 px (~300 px each).

## [0.54] - 2026-12-10

### Changed
- View restored to the state from three weeks ago: running servers span two grid columns from
  900 px again, stopped ones a single column (`auto-fill`, min. 300 px). Panel grid and the
  top-right notice match the earlier version again.

## [0.53] - 2026-12-09

### Added
- Map **Dragontopia** (`Dragontopia_WP`) in the instance map list. Official expansion map, no mod
  entry needed - the map data arrives with the server update; players need the expansion.

## [0.52] - 2026-12-09

### Fixed
- Start failed on a stale systemd scope of the same name ("Unit … was already loaded"): the server
  then ran without a scope inside the web service and was killed with every web restart - which
  looked like a game crash followed by an immediate restart. If the scope already exists, the start
  now uses a unique name.

## [0.51] - 2026-12-09

### Fixed
- Crash report: `journalctl -k` is not readable for the panel user and only returned "No entries"
  with a permission hint. `dmesg` is read first now (dmesg_restrict=0), journalctl only as fallback.

## [0.50] - 2026-12-09

### Added
- Card badge **NO PORT**: if the process runs but the game port is not open, the card now shows this
  in orange. Previously a crash loop showed "RUNNING" although no player could join.

### Changed
- `/api/instances` reports `port` (open yes/no) per instance - all ports are read in a single `ss` call.

## [0.49] - 2026-12-09

### Fixed
- File list: the action icons (download, full view, rename, delete) were stacked in a narrow column
  instead of sitting in one row. The cell was both a table cell and a wrapping flex container; the
  icons now live in their own group (`.fakt-icons`, `inline-flex`, no wrapping) and the cell stays
  right-aligned.

## [0.48] - 2026-12-09

### Added
- Crash report: when a server disappears without saying goodbye, the supervisor now writes
  `.ascendedpanel-crash-<time>.log` into the instance directory - kernel log of the last two minutes,
  memory state, the last 60 server and 20 console lines and any core files present. The last five
  reports per instance are kept.

### Changed
- The crash notification names the report path, so the cause no longer has to be guessed.

## [0.47] - 2026-12-08

### Changed
- Dashboard: stopped instances now come last, running servers (including starting and updating ones)
  first. Within each group the order in which they were created is kept.

## [0.46] - 2026-12-08

### Fixed
- Cards showed "Starting" although the server had been up for hours: readiness was re-read from the
  last 64 KB of the log on every status call, and the "has successfully started" marker had long
  scrolled out of that window. The panel now remembers the detected readiness together with the PID
  (a new PID means a restart, so it checks again); a process running for more than five minutes also
  counts as ready. The marker is removed on stop.

## [0.45] - 2026-12-08

### Changed
- Dashboard: running instance cards are no longer double width (734 px); they take one grid column
  like the others (about 360 px at 1920 px). Five cards now fit per row.

## [0.44] - 2026-11-26

- Line numbers now form a column to the left of the text. The first attempt rendered them as a row of
  digits above the file because the CSS block was not loaded on the instance page; the dimensions are
  now set inline on the elements, so they apply on every page.

## [0.43] - 2026-11-26

- Line numbers in the file view: on the left margin, following scroll and typing. Applies to the
  editor in the instance tab and to the full-screen view. Line wrapping is off there so numbers and
  lines stay exactly aligned.

## [0.42] - 2026-11-25

- New switch under Mods: start the server without AsaApi when the loader does not match after an
  ARK update. The server stays reachable; quests, starter kit and kill counting are missing in game.
  Switch it back once the loader works again.

## [0.41] - 2026-11-25

- Every delete now asks first: file, mod, mod files, snapshot, backup and whitelist entry. The texts
  exist in both languages; they used to be hard-coded German.

## [0.40] - 2026-11-24

- File editor: long lines are no longer wrapped but scroll sideways. The Bjarnheim ini has a single
  line of 13,896 characters that used to wrap across the screen.

## [0.39] - 2026-11-24

- Tests instead of "works on my machine". 27 checks using the standard library (`tests/`): ini
  handling (duplicate keys, comments, CRLF, idempotence), mod order and pinning, update decision
  (never offer a downgrade), route-table completeness, and a smoke test that starts the web server
  in a temporary directory and exercises login, core routes and instance management.
- **GitHub Actions** (`.github/workflows/ci.yml`): on every push and pull request, Python 3.10, 3.12
  and 3.13 - style check, text check, tests.
- **`ruff` clean** with configuration in `pyproject.toml`; real bugs it found are fixed: duplicated
  translation keys (the second entry silently overrode the first), unused assignments, missing
  `raise … from`, ambiguous variable names.
- The POST handler is split up. Instead of one 559-line chain there are now 22 methods per topic
  (mods, files, backups, schedule …) and a `_POST_ROUTES` table. Behaviour unchanged: 31 requests
  were compared against the previous version, no difference.
- `CONTRIBUTING.md` covers the test run, change rules and bug reports.

## [0.38] - 2026-11-24

- Free licence: MIT. The project was "all rights reserved" until now. From here on anyone may
  use, modify, redistribute and also sell it - the only condition is that the copyright notice and
  the warranty disclaimer stay. `LICENSE` holds the full text, README and docs are updated, the
  footer shows "MIT licence".

## [0.37] - 2026-11-24

- File list on phones without sideways scrolling. Each row is a small block now: filename top
  left, size top right, date bottom left, the four action boxes bottom right. Instead of panning a
  520 px table, everything fits the screen width.

## [0.36] - 2026-11-24

- Action boxes are 36 × 36 px on phones. The mobile enlargement got lost while tidying up; the
  fields are large enough for a thumb again.

## [0.35] - 2026-11-24

- Stray brace in the stylesheet. Reworking the mobile rules left an extra `}` in the base
  styles; the file list lost its `overflow-x` and pushed the page to 543 px. The rule now sits in
  the mobile block and the page stays at 375 px.

## [0.34] - 2026-11-24

- The file list pushed the page wider. The 520 px minimum table width forced the whole page to
  556 px on a 390 px screen, so you had to pan sideways. Sections and cards may shrink now
  (`min-width:0`); the table scrolls inside its own box only.

## [0.33] - 2026-11-24

- Readable server log on phones. Font raised to 12 px with more line height and a taller log
  box (58 vh) so you don't have to zoom. The status badges in the header are slightly larger and
  easier to hit.

## [0.32] - 2026-11-24

- The header is a single row on phones. CPU, RAM, version, changelog, panel restart and the
  language switch sit side by side and scroll horizontally instead of stacking into four rows.
  That shrinks the header from 227 to roughly 90 pixels.

## [0.31] - 2026-11-24

- The mobile rules did not apply. The mobile block sat in the middle of the stylesheet and was
  overridden by later base rules - inputs stayed at 14 px (which makes iOS zoom in on tap) and the
  header stayed 248 px tall. The rules are now a separate block at the end of the stylesheet and
  apply reliably.

## [0.30] - 2026-11-24

- Mobile layout tidied up. Below 720 px: single column, cards and sections full width, stats in
  a 2×2 grid instead of four across, settings with the label above the field, tabs scroll
  horizontally, buttons at least 40 px tall and inputs at 16 px (so iOS does not zoom in). The
  header wraps instead of running over the edge.

## [0.29] - 2026-11-24

- The action icons in the file list are boxes now. Instead of bare little glyphs each action
  sits in its own field (30×30 px, 34×34 on phones): download outlined in green, delete in red.
  That makes them easy to hit with a finger.
- The file list scrolls horizontally on narrow screens instead of squeezing columns.

## [0.28] - 2026-11-24

- The full view sat in the wrong section. The overlay lived inside the overview tab (hidden on
  open) instead of outside the tabs, so it stayed invisible although the content loaded. It now
  sits right after `<main>` and covers the page regardless of the active tab.

## [0.27] - 2026-11-24

- Download files. Each file in the list gets its own download arrow (⬇) - a real link, so the
  browser saves it straight away instead of routing it through the editor. Name and extension are
  preserved (`Content-Disposition`).
- Direct full view. The ⤢ icon opens the file full-screen: a large editor with save, download
  and close. `Esc` closes it again. The small preview box below stays for a quick look.

- Action column in the file list. Download, full view, rename and delete now sit as their own
  icons at the right of each row instead of between filename and size.

## [0.26] - 2026-11-24

- The update badge offered a downgrade. When the local build was already newer than GitHub
  (own deploy before the push), the panel reported “update 0.25 → 0.24” - a downgrade as an
  update. Only a **higher** GitHub version counts as an update now; if the local build is ahead,
  the badge stays on “up to date”.
- A stale cache pinned the old reading. The 10-minute cache was served even when the “newer”
  version it recorded was older than the installed one. Such entries are dropped and re-checked.
- The build file is no longer shipped. `.build` was tracked in the repo and overwritten with a
  stale version (0.3.34) on every deploy, so the panel kept reporting “new build available” even
  though version and commit already matched. The file is now only written on update or deploy.

## [0.25] - 2026-11-24

- Action bar on the instance cards. Instead of six grey text buttons each card now carries a
  coloured pill with three groups - like a file manager: **red** stop and delete, **blue** menu,
  update, AsaApi, **green** start and restart. The icons keep the text as a tooltip, disabled
  actions stay visible (faded) instead of disappearing, and a small dot on the AsaApi icon marks a
  pending update.

## [0.24] - 2026-11-24

- Sort and pin mods. In the mods tab, active mods can be reordered with ▲/▼ or by drag & drop;
  a pin (📍) keeps a mod at the top for good (📌) - stacking mods, for instance, which have to load
  early. The order is the **load order**: it goes into `-mods=` on the command line and into
  `ActiveMods` in Game.ini. A pure reorder rewrites that single line only.

- Game.ini is no longer rewritten. `write_ini()` used to regenerate it through `configparser`,
  which keeps only one value per key and section and drops duplicates. In a real ARK file this
  removed 795 `EngramEntryAutoUnlocks`, 156 `ConfigOverrideItemMaxQuantity` and 99
  `OverridePlayerLevelEngramPoints` entries - 1,182 lines and 121 KB became 128 lines and 18 KB.
  Values were normalised as well (`true` → `True`, `DifficultyOffset=4` → `1.0`). Now only single
  lines are touched; everything else is preserved byte for byte, including comments, order and CRLF.
- Admin values in GameUserSettings.ini survive. `ServerPVE`, `DifficultyOffset`,
  `ServerCrosshair` and `ShowMapPlayerLocation` are only written when the key is missing. RCON,
  passwords, ports and `MaxPlayers` are still enforced by the panel.
- INI backups go into the `backup/` subfolder next to the INIs instead of a `.bak` file beside
  them (last 20 versions per file). The config folder no longer collects backup files.
- Line endings are preserved. Saved INIs were written with LF instead of CRLF, shrinking them by
  one byte per line.
- “Before update” backups are labelled as such instead of showing up as “older”.

## [0.23] - 2026-11-22

### New
- Save button in the snapshot section. Snapshot times and "keep auto-snapshots" had no save
  control of their own; users had to scroll to the schedule. The new button writes only those two
  values (`/api/schedule` with `snaptimes`/`snapkeep`) and leaves restart, backup and warning times
  untouched.
- **The backup box is back** (0.22). The "Manage" tab lists world backups again (list, "Back up now",
  restore, delete). The JavaScript functions existed, the HTML container was missing; the list loads
  when the tab opens. A hint next to it points to instance snapshots for rolling back the server
  version.

- **New instances** get `OverrideOfficialDifficulty=10.0` (wild dinos up to level 300) and
  `bServerRCONOutputTribeLogs`/`bServerGameLogIncludeTribeLogs` (tribe logs to RCON/gamelog, required
  for tame/claim quests).

## [0.21] - 2026-11-16

### New
- The card shows what is happening. Previously an update in progress showed only "STOPPED". Now
  a hint line appears (⏳ UPDATING, INSTALLING, RESTARTING, STOPPING, DELETING, SETTING UP ASAPI)
  sourced from the panel's running actions; `runner.stop()` reports its state so the stop is visible.
  The status badges also name the action on the detail page ("SHUTTING DOWN" in yellow instead of
  "RUNNING" until the end), and the buttons stay locked until it finishes.

- **Mod descriptions** are translated completely (no 400-character cut, chunked with retry,
  fallback service on Google rate limits, no English text cached) and wrapped for readability:
  role sections ("Primary roles", "Hauptfunktionen", "Hauptaufgaben") and long sentences get their
  own lines; up to five lines in the result list instead of a hard 90-character cut.

## [0.18] - 2026-11-15

- No extra window when creating or installing. Creating stays on the overview (the new card
  appears there), and the installation shows its progress in the same tab.

- Server password survives. `write_ini()` hard-coded `ServerPassword` to empty on every start, so
  a configured join password was gone after the next start. It now lives in the instance, is written
  to the INI and passed as `?ServerPassword=` on the command line (admin password stays the last
  option, otherwise it swallows the rest).
- Ammo in the item dialog. All ammo entries pointed at `Items/…` while the assets live under
  `Weapons/…` - giving failed silently. Paths corrected, missing ammo added (simple rifle ammo among
  them). Label fixed: `OneShotRifle` is the longneck rifle, the shotgun (`PrimalItem_WeaponShotgun`)
  was missing entirely.

## [0.17] - 2026-11-14

### New
- AsaApi is part of the installation. After the SteamCMD run the panel sets up AsaApi
  automatically (the complete release including `config.json` and the bundled DLLs) and starts the
  instance through `AsaApiLoader.exe` from then on. The **"API"** button on the card installs or
  updates the API by hand at any time; it only appears when there is something to do and shows a
  version badge for a newer release. A checkbox in the "Mods" tab turns the API and its plugins off
  again (starting without the loader). If the setup fails, the server stays installed and the button
  is the way to catch up. Install detection and the start guard still check the real server binary,
  so an instance without a loader is not reported as "not installed".
- Firewall comes along. On start the panel adds the game and query port (UDP) to `ufw`, and
  removes those rules when the instance is deleted. For `ufw` the installer creates a tightly scoped
  `sudo` rule (only `/usr/sbin/ufw`); if it is missing, the server still starts and the panel log
  names the reason.
- Paste mod IDs directly. The "Mods" tab has a field for mod IDs (comma, semicolon or space as
  separator). It shows the active list and replaces it on save.
- File browser inside the panel. The "Files" tab shows the instance directory: open folders,
  upload several files at once, download, rename, delete, create folders. Paths with `..` are
  rejected, downloads are streamed. Clicking a name opens text files up to 2 MB in the browser
  (binary files rejected); "Save" writes it back and keeps a `.bak` copy.
- Per-instance SFTP access. Own user, generated password, port from `sftp_base_port + running
  number` (default 2225), chroot to the instance directory - FileZilla compatible (SFTP, not FTP).
  "New password" copies it to the clipboard, "off" closes the port. The service runs as
  `ascendedpanel-sftp`; when no user bus is reachable (panel started via `nohup`) it starts detached
  with `sftp.pid`. Requirement: `asyncssh` - without it the panel keeps working and only the SFTP
  service reports the missing module in the panel log.

- Metrics count every process of the instance. Under Wine/Proton and with the API loader the
  server process is not attached to the starter PID, which is why CPU and RAM showed as 0; all
  processes of the instance are now found via their command line and summed up.
- SessionName and MaxPlayers survive (values from `GameUserSettings.ini` are carried back into the
  instance), and the section in `Game.ini` is recognised regardless of its capitalisation.
- Token stays the same. The web token is generated on the very first start only and read from
  `~/.config/ascendedpanel/token` afterwards - restarts, updates and self-updates do not change it; a
  new one is only created when that file is deleted. The instance JSON gained `sftp_enabled`,
  `sftp_user`, `sftp_password`, `sftp_port` and the card shows `sftp://***@host:port`.
- Tribe logs over RCON. The start command now also passes `-ServerRCONOutputTribeLogs`; together
  with `-servergamelog` and `-servergamelogincludetribelogs` claim/tame lines reach both the server
  log file and the RCON log buffer.

- Starting through `AsaApiLoader.exe` aborted with "LoaderFailed, Reason: UnknownLoaderResult" when
  the API release's `config.json` was missing in the Win64 directory.
- A duplicate `ActiveMods` line could make the server silently ignore configured mods on start.

## [0.14] - 2026-11-13

### New
- Download speed in the install window. Alongside step and percentage the current rate in MB/s is
  shown - computed from the byte counters in the steamcmd lines and smoothed so the number does not
  jump around.

- Instances no longer start by themselves after installation. The supervisor was enabled right
  after the install and read "process gone" on a server that never ran as a crash. The instance is
  now marked as "stopped" before the service starts (`runner.mark_stopped`); starting only happens via
  "Start" in the panel, also after a system boot.
- Install progress bar and progress API. The bar jumped back because SteamCMD restarts every phase
  at 0 % - it now shows the overall progress and never drops below its previous maximum.
  `/api/install/progress` raised an error as soon as a progress line appeared in the log (the phase
  table `_PHASE_STEP` was used but never defined). "Install" shows the progress again even if the
  "Settings" tab was open last.
- Deleting no longer blocks the UI. Stopping and removing several GB run as a background job; the
  card shows "stopping the server …", then "deleting server files …" and the freed size. Every delete
  is logged with timestamp and freed MB in `panel.log`.
- No empty entries on the instance card. If the map or the RCON port is missing, there is no bare
  "·" but only `<map> · Port <n> · RCON <n>`.
- Wine is installed without asking: like Xvfb. The "install Wine?" question was answered with
  "no" in practice, and afterwards no Windows game started.

## Overview

Rough summary of what the panel contains.

- One panel, one base: AscendedPanel for ARK: Survival Ascended, browser UI, service on the
  server.
- **Dashboard:** instance cards with status, map, ports, build, CPU/RAM, players and uptime; start,
  restart, update, stop and delete right on the card, buttons locked by state.
- Instance page: live log, config editor with backup and validation (INI values as a form or raw),
  mod management with CurseForge search and update check, backups, snapshots, schedule, an RCON
  console with one-click commands, file browser and SFTP.
- **Players:** list with kick, ban, whitelist and giving items - catalogue with search and a quantity
  window; the required player id (ARKID) is read from the `.arkprofile` files because ARK only
  exposes the EOS id over RCON.
- **Bans:** its own "banned players" window with per-row unban and an honest note on why ARK does not
  hand out its ban list over RCON.
- **Operation:** crash detection with automatic restart, Discord notifications, German/English
  switchable at any time, several instances in one process.
- Bug reports: button in the panel, report goes to the operator (webhook, console-only) with
  version, instance, system and log excerpt, passwords stripped.
