# DB Hygiene MariaDB Edition

**English** · [Deutsch](https://github.com/Reluca/rs-db-hygiene-manager/blob/mariadb-hybrid-adapter/rs_db_hygiene/DOCS.de.md)

Retention times per entity and per event type for the Home Assistant recorder database (SQLite or MariaDB).
The app analyses the database, lets you define rules, shows a forecast of what the rules would delete and runs the deletion.

Full documentation, screenshots and example automations: [README on GitHub](https://github.com/Reluca/rs-db-hygiene-manager/tree/mariadb-hybrid-adapter#readme).

This is a fork with MariaDB support for large databases; the original project is [Raketenschnecke/rs-db-hygiene-manager](https://github.com/Raketenschnecke/rs-db-hygiene-manager) (MIT).

## Before you start

- Recorder with **SQLite** or **MariaDB** (MySQL and PostgreSQL are not supported). See [MariaDB](#mariadb).
- Install the **integration** “DB Hygiene MariaDB Edition” as well (Settings → Marketplace). The app alone can only delete states.
  Statistics, events and deletion runs from automations need the integration. After the app has started, the integration
  announces itself under Settings → Devices & services; confirm it there.
- Make a backup first. Deleted rows cannot be restored without one.

## First steps

1. Start the app and open it from the sidebar (“DB Hygiene”).
2. Let it analyse the database. Then review the tabs “Entitäten” (entities), “Events” and “Empfehlungen” (recommendations)
   and create rules.
3. Check the effect in the tab “Prognose” (forecast).
4. Switch on **Deletion enabled** in the configuration of the app and start a deletion run in the tab “Löschen” (delete).

Without the main switch **Deletion enabled** the app never deletes anything.

## Configuration

| Option | Meaning |
|---|---|
| `db_pfad` | Path of the recorder database. Opened read-only; default `/homeassistant/home-assistant_v2.db`. |
| `loeschen_freigegeben` | **Deletion enabled** (main switch). Only when on can a deletion run start. |
| `automatik_freigegeben` | **Automation enabled.** Allows deletion runs from Home Assistant (button, action `rs_db_hygiene.loeschlauf_starten`, automations). Needs the main switch as well. |
| `vollpruefung` | **Full database check** (default on). Off: deletion runs from Home Assistant only do the quick check, and there is no check at night. See [Check for a damaged database](#check-for-a-damaged-database). |
| `loeschen_max_zeilen` | Maximum states rows deleted per run; the rest follows in the next run. |
| `loeschen_max_zeilen_b` | Separate limit for 5-minute statistics, long-term statistics and events (via the integration). |
| `loeschen_max_zeilen_attr` | Separate limit for attribute rules. |
| `protokoll_tage` | Retention of the deletion log in days; 0 = unlimited. |
| `zuwachs_monate` | Retention of the daily growth values in months (1–240, default 24). |
| `prognose_jahre` | Forecast period of the “Forecast” sensor and the status report in years (0.5–20, default 1). |
| `bericht_*` | Optional thresholds of the status report (write rate jump, growth versus forecast, ranking, dead patterns) and the address used for its links. |
| `regelcheck_kaum_volumen_mb` | Rule check: below this volume a shorter rule is shown in grey only (default 20 MB, 0 = off). |
| `design` | Look of the interface: `rs-classic` (default) or `rs-aura`, a calm soft UI in shades of grey. Light or dark follows the system. The design rs-aura is inspired by [Aura domu](https://github.com/krystianokris/aura-domu) by krystianokris (MIT license). |

Each option is also explained in the configuration tab of the app. Changed options only take effect after restarting the app; this also applies to switching off “Deletion enabled”.

## MariaDB

The app reads the connection from the Recorder configuration (`db_typ: auto`). If it cannot, the app shows a warning; set `db_typ` to
`mariadb` and enter host, database, user and password. A read-only analysis user (`db_analyse_benutzer`) is enough for the analysis.

| Option | Meaning |
|---|---|
| `mariadb_timeout_s` | Time limit per analysis query in seconds (120–3600, default 120). Raise it on error 1969. |
| `mariadb_batch_size` | Rows per Recorder deletion batch (100–10000, default 1000). |

- The daily row counts of `states`, `statistics` and `statistics_short_term` are read in portions of 50 `metadata_id`s; the progress shows the portion.
- The attribute analysis looks up the newest state of each entity through the index and uses the same time limit. After a database error it
  continues from its last checkpoint when you start it again.
- There is no repack on MariaDB: the app never runs `OPTIMIZE TABLE`. Restoring from a single database file works with SQLite files only.
- With `db_typ: auto`, an unreadable configuration no longer falls back to an unused SQLite file; the app reports the problem instead.
- Known limitations on very large databases: only the daily counts of `states` and the statistics tables are read in portions, other queries
  (for example events) run in one piece. Delete statements of the integration have a fixed time limit of 30 seconds that `mariadb_timeout_s` does not change.

### What works with which database

| Function | SQLite | MariaDB |
|---|---|---|
| Analysis, attribute analysis, rules, rule check, deletion runs | yes | yes |
| Restore from another entity, a backup, a database file or a CSV file into the running database | yes | yes |
| Backups of Home Assistant as a source | yes | only backups that contain an SQLite database |
| Damaged database file as a source, notice about a renamed database | yes | file as a source only |
| Check of the database file for damage | yes | no (connection, schema and privileges only) |
| Repack | Home Assistant | not available |

## Large deletion runs

With the integration, more than 250,000 states of one package are deleted in stages, oldest first, with a short pause between the stages. The app never
deletes beyond the limit shown in the plan. If nothing moves for 10 minutes or the connection is lost, the app waits up to 15 minutes for the database and
sends the rest again; after two attempts without any progress the run ends with a message naming the likely cause. You can cancel at any time.

The Recorder itself already deletes in small batches, so the stages do not lower the memory the database server needs. If the server is stopped for lack of
memory (on Linux: the OOM killer), give it more memory or a smaller `innodb_buffer_pool_size`. A buffer pool larger than about half of the memory of a small
container is a common cause.

## Scheduled analyses

| Option | Meaning |
|---|---|
| `analyse_nachts` | Run the analysis on schedule (default on). |
| `analyse_uhrzeit` | Time as `HH:MM` (default `23:55`). |
| `analyse_tage` | Weekdays (`mo`, `di`, `mi`, `do`, `fr`, `sa`, `so` = Monday to Sunday); empty = every day. |
| `attribut_analyse_nachts` | Run the attribute analysis on schedule (default on). It reads all states and takes long on large databases. |
| `attribut_analyse_uhrzeit` | Own time of the attribute analysis. |
| `attribut_analyse_tage` | Own weekdays of the attribute analysis; empty = every day (if it has an own time). |

- Without an own time and own weekdays the attribute analysis starts right after the analysis, as before.
- With an own time or own weekdays it is independent, also when the analysis is switched off. An unset own time falls back to `analyse_uhrzeit`.
- The attribute analysis does not require a current analysis.
- A scheduled run that falls into another job (including a deletion run) starts when that job is finished. This waiting state is lost if the app restarts.
- A scheduled attribute analysis continues an unfinished one, also one you stopped. An analysis interrupted by a restart is resumed at app start.
- The button "Analyse starten" runs the analysis only; the attribute analysis has its own button.

## Incremental attribute analysis

| Option | Meaning |
|---|---|
| `attribut_analyse_art` | `vollstaendig` (default) reads all states, `inkrementell` only the new ones. Applies to scheduled runs and starts from Home Assistant. |
| `attribut_analyse_voll_tage` | With `inkrementell`: run in full again when the last full run is older than this many days (default 30, 0 = never). |

The button asks each time. An incremental run builds on the last completed run; without one, or after the database was changed or replaced, it runs in full.
It reads the new states and then checks the oldest remaining state of every entity, so data removed by the recorder purge or by this app is taken out.
Until the next full run: states deleted from the middle of a period by other means are still counted, and the day of first use of a partly deleted attribute row stays.
The figures are then too high, not too low; a deletion run counts again before deleting. The first incremental run builds an index in the app's own working file, which takes time and disk space on large databases.
The normal analysis is always complete.

While a new full attribute analysis is running, the app keeps the data of the last finished one, so “New data only” stays available if the new run is
cancelled. This needs the space of the working file twice for that time. If a run is still open, the button offers “Continue” or “Start over”.

## Default rule `HA:standard`

On a new installation and after "reset to starting rules", `HA:standard` takes over the retention of the recorder (`purge_keep_days`). If that cannot be detected
(configuration not readable, or `auto_purge: false` without `purge_keep_days`), the rule stays passive. Existing rules are never changed silently.
If the rule keeps data for a shorter time than the recorder, the app shows a notice with the amount affected and offers to align it (rules are backed up first)
or to keep it. Until you have done one of the two, runs from Home Assistant that include `HA:standard` do not start.

### Simple view and "next step"

The app starts in the simple view: Overview, Suggestions, Delete and Help. **Expert view** (top right) shows all tabs and technical details.

- **Overview** guides you through six steps (database connected, analysis done, rules checked, backup available, dry run viewed, deletion enabled) with exactly one button for the next one. The checklist only guides: it neither locks nor unlocks anything. The backup confirmation is valid for seven days; rule and dry run confirmations end when the rules change.
- **Templates** (cautious = 1 year, default; balanced = 3 months; lean = 1 month) only set the rule `HA:standard`; hourly values are kept and your own rules take precedence. A template is applied only after confirmation, the current rules are backed up first. Note: if "Automation released" is on, the next run from Home Assistant deletes according to the new rules.
- Before deleting, the app states in plain words what goes away and how long Home Assistant keeps it today.
- Wording: individual values = states, 5-minute values = short-term statistics, hourly values = long-term statistics.

### Very large databases

**Very large databases (100 million states and more):** plan for long runs and noticeable load on the database server. In one test with about 129 million states on MariaDB, the attribute analysis had not finished after more than three hours. While it runs, queries from Home Assistant (history, logbook) may become slower, a server with little memory may struggle, and single queries can hit the time limit and stop the analysis. The analysis only reads. Before you start: give the database server enough memory, raise `mariadb_timeout_s`, start at a quiet time, and consider switching off `attribut_analyse_nachts` so that the run does not repeat every night.

## Automations and status report

Example automations for the nightly deletion run, the repack and the weekly status report are in the
[`docs/` folder on GitHub](https://github.com/Reluca/rs-db-hygiene-manager/tree/mariadb-hybrid-adapter/docs).

## Restore and move long-term data

Select entities in the tab “Entitäten” (entities) and choose **Restore …**. The app adds missing hourly values (long-term statistics) to
an existing entity, either from a Home Assistant backup, from a single database file, from a CSV file with your own data or from another entity in the running database, for example after
replacing a sensor. Existing values stay unchanged unless you choose to replace them in the preview of a single entity. Measurements, meters (energy, gas, water …), angles such as wind direction and external statistics are supported, short-term states are not.
Home Assistant writes the values itself; the app only hands them over.

- The entity does not need long-term data yet: for a sensor with measurements (`state_class: measurement`)
  Home Assistant creates the statistics during the restore, even while the sensor reports `unknown`.
- **Different unit:** the app converts the values with the same factors as Home Assistant, for example from Wh to kWh. Units that cannot be converted are refused.
- **Angles** need a version of the DB Hygiene MariaDB Edition integration with the action `rs_db_hygiene.winkel_importieren`. Angles and normal mean values cannot be mixed.
- **Deleted entities and external statistics:** after reading a backup or a database file, “Without entity in HA …” lists all statistics in it that have no entity, for example
  those written by Tibber. Home Assistant creates the long-term data again, but not the entity. A rule for deleted entities can delete the data again later.
- **Backups:** the app lists all backups with a database that Home Assistant knows, local or on network storage. Backups that exist only in the
  cloud must be downloaded first; put the file into the `share` folder, or add network storage with the usage “Share”.
- **Database file:** put `home-assistant_v2.db` into the `share` folder and it is listed next to the backups. The app only reads it and works on a
  copy if there is enough space. The name may have additions, such as `home-assistant_v2.db.old`. Files the app cannot use are listed with the reason. Copy the file while Home Assistant is stopped. If there is a file ending in `-wal` next to it, always copy it as well; it holds the latest changes.
- **CSV file with your own data:** put a CSV file into the `share` folder to import long-term data from any other source, even from before your Home Assistant installation. There is one
  fixed format with the column names of Home Assistant's long-term statistics: `statistic_id`, `unit`, `start`, then `mean`, `min`, `max`, `mean_weight` for measurements and angles or
  `state`, `sum`, `delta`, `last_reset` for meters. `start` is always the start of the hour: 14:00 stands for 14:00 to 15:00, and a meter reading is the one at the end of that hour. The app offers a template for
  download, its help explains every column. If a line is wrong, nothing is imported from the file and the errors are listed with their line numbers.
- **Database started anew:** with some kinds of damage Home Assistant renames the database itself (`home-assistant_v2.db.corrupt.<time>`) and starts with an empty one.
  The app shows a note and lists the old file as an import source. If its long-term data is damaged too, the app extracts what is still readable. If damage had already been reported, it checks the new database right away and lifts the lock if that one is fine.
- **Disk space:** the app puts a copy of the database into its data folder. This needs as much free space as the database is large plus 1 GB; in a
  backup the database is larger than the packed file. If the space is clearly not enough, the selection says so. If Home Assistant runs in a VM, the easiest way is to enlarge its disk.
  Otherwise a single database file is
  read directly from its folder without a copy; this can take much longer depending on the network, so leave the file there until you are done. It does not work with a `-wal` file next to it.
  If a backup is too large to unpack: download the backup in Home Assistant and unpack it on your PC. The file home-assistant_v2.db is inside homeassistant.tar.gz in the folder data. Put it on network storage that is connected to Home Assistant with the usage “Share”. Then select it as a database file in the restore; the app reads it directly from there. The copy the app makes is deleted 2 hours after its
  last use, when the app restarts or when you read another backup, and it is excluded from Home Assistant backups. The encryption key is neither stored nor logged; only the open
  browser tab remembers it until you choose “Done” or reload the page.
- “Data from” offers only entities that fit: the same kind of data and the same or a convertible unit.
- **Preview:** the mouse wheel or “+” and “−” zoom into the chart. This only changes the view, not the period of the restore.
- **Replacing faulty values:** choose the period in the preview and switch on “Replace existing values in this period”. The app saves the old values
  first; “Undo …” writes them back: in the message after the restore, or later under “Previous restores and undo” (the last 20).
- If the app stops during a restore, the hours already added stay. Just repeat the restore; only the missing hours are added.
- Added hours cannot be undone. Make a backup first.

### What can be restored, and what cannot

| Data | Can be restored? |
|---|---|
| Hourly values of measurements (mean, minimum, maximum) | yes |
| Meters: energy, gas, water | yes, once the meter has been running in Home Assistant for about five minutes |
| Angles such as wind direction | yes, with the integration 1.3.0 or newer |
| Deleted entities, external statistics | yes, the long-term data, but not the entity itself |
| Disabled entity without long-term data | only after you enable it |
| Short-term data: single states, attributes, events, 5-minute values | no |
| Hours on destroyed pages of a damaged database | no, the app extracts only what is still readable |

Possible sources: a Home Assistant backup, a single database file (from Home Assistant 2023.3), a damaged database file, a CSV file, or another entity in the running database.
While the running database itself is damaged, all restores are locked. The app cannot tell whether readable values are correct, so check the preview.

## Check for a damaged database

**SQLite only.** With MariaDB there is no database file to check: before a deletion run or a restore the app verifies the connection, the
Recorder schema and the `SELECT` privileges, and the option `vollpruefung` has no effect. Damage inside MariaDB is the job of the database
server (for example `CHECK TABLE` or `mariadb-check`).

With SQLite, every deletion run and every restore first checks the Home Assistant database file for damage (read-only) and only continues if the check is good.

| When | Check |
|---|---|
| Deletion run started from Home Assistant (automation, action, button) | full (`PRAGMA integrity_check`, also finds damage that affects only an index) |
| Deletion run or restore started in the app | quick (`PRAGMA quick_check`) |
| At night after the analysis, if no deletion run did a full check in the last 24 hours | full |
| After damage: button “Check database again” in the red banner of the app | full |

If the app finds damage, it stops deletion runs and restores, shows a red banner and, with the integration, a message under Settings → System → Repairs.
It is best to first copy the damaged database (`home-assistant_v2.db`) to another place. Then restore a backup from before the damage and click “Check database again” in the banner. Only a good full check lifts the block; the app then
runs a new analysis. If you do not click, the app checks at night by itself. The “Repack” example automation skips
the repack while the database is damaged or the app does not answer; if you already use it, add the new condition. A database extracted from a backup is checked right after reading.
The check covers the file only, not whether the values make sense, and the app does not repair anything.

**Switching off the full check:** on large databases or weak hardware (e.g. a Raspberry Pi with an SD card) the full check can take a long time and
put a heavy load on the system. The option `vollpruefung` switches it off. Deletion runs from Home Assistant then only do the quick check, and there is
no check at night. Some damage to an index goes unnoticed, and the app deletes anyway; you accept this risk knowingly. The quick check
cannot be switched off. The button “Check database again” in the damage banner does a full check anyway, and only this button then lifts a block.

## Security

- The web interface is only reachable through Home Assistant (Ingress).
- The Home Assistant configuration folder is mounted read-only; the app deletes only through the recorder of Home Assistant.
- The app has the Supervisor role `backup` to list and read your backups. This role would also allow deleting and restoring them; Home Assistant
  offers no read-only role. The app only uses the list (and has it refreshed), the details and the download, and an automatic test guards this.
- `/share` is mounted read-only, only for restoring data. The app opens `.tar`, SQLite and CSV files there to find
  backups, databases of the recorder and your own data.

## Removal

**Before you remove the app, check `recorder:` in `configuration.yaml`.** Removing the app does not change this file:

- If you remove `purge_keep_days` and `auto_purge: false`, the default of Home Assistant applies after the next restart: every night at 04:12 it
  permanently deletes all states, 5-minute statistics and events older than **10 days**, including everything your rules kept for longer.
- If you leave both lines as they are, nothing is deleted any more and the database keeps growing.
- If Home Assistant should clean up but keep more than 10 days, set your own value first, for example `purge_keep_days: 90` with `auto_purge: true`
  and `auto_repack: true`.

Long-term statistics are not affected; Home Assistant never deletes them on its own.

Stop and uninstall the app under Settings → Apps. Home Assistant also removes the data folder of the app with your rules,
so export your rules first if you want to keep them. Remove the integration under Settings → Devices & services.

## Support

Report problems with this edition in the [issue tracker of this repository](https://github.com/Reluca/rs-db-hygiene-manager/issues). The original project takes bug reports only for its own versions.
