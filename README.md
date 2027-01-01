# DB Hygiene MariaDB Edition

**English** · [Deutsch](README.de.md)

[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-%E2%89%A5%202026.10.0-18BCF2.svg)](https://www.home-assistant.io/)
[![Validate](https://img.shields.io/github/actions/workflow/status/Reluca/rs-db-hygiene-manager/validate.yml?branch=mariadb-hybrid-adapter&label=validate)](https://github.com/Reluca/rs-db-hygiene-manager/actions/workflows/validate.yml)
[![hassfest](https://img.shields.io/github/actions/workflow/status/Reluca/rs-db-hygiene-manager/hassfest.yml?branch=mariadb-hybrid-adapter&label=hassfest)](https://github.com/Reluca/rs-db-hygiene-manager/actions/workflows/hassfest.yml)
[![License](https://img.shields.io/github/license/Reluca/rs-db-hygiene-manager)](LICENSE)

Keeps the Home Assistant database lean and healthy: individual retention times per entity, recovery of long-term data and checks for damage.

> **DB Hygiene MariaDB Edition** is an independent edition with MariaDB support for large databases, with its own version numbers starting at 1.0.0. It builds on [RS DB Hygiene Manager](https://github.com/Raketenschnecke/rs-db-hygiene-manager) by Andreas Felsch (MIT) and on the MariaDB work of [seebaer1976](https://github.com/seebaer1976/rs-db-hygiene-manager). Please report problems [here](https://github.com/Reluca/rs-db-hygiene-manager/issues), not to the original project.
>
> It uses the same technical IDs (`rs_db_hygiene`) as the original, so rules, settings and entity IDs stay. **The original and this edition cannot be installed side by side.** Version numbers 0.x in this documentation refer to the original project.

<a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/00-data-retention.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/00-data-retention.png" alt="Comparison: Home Assistant alone deletes the details of all entities after 10 days and keeps long-term statistics forever; with DB Hygiene MariaDB Edition every entity can have its own retention times" width="100%"></a>

*How data retention works: Home Assistant compared with DB Hygiene MariaDB Edition*

## How the app and the integration work together

DB Hygiene MariaDB Edition consists of two components: the app and the integration.

**The app does the actual work.** It analyses the database, manages your rules, shows in advance what would be deleted and controls the deletion run. It also restores long-term data and checks the database for damage. You do everything in its web interface.

**A tool for the engine room.** Once set up, the app works quietly in the background, ideally controlled only by your automations. That is why all analyses and charts are in the app, not on your dashboards.

Requirements: Home Assistant OS or Supervised 2026.10 or later (the app needs the Supervisor, so Home Assistant Container and Core installations cannot run it), a Recorder database using SQLite or MariaDB, and a 64-bit system (`amd64` or `aarch64`, for example a Raspberry Pi 4/5 with 64-bit Home Assistant OS, Home Assistant Green/Yellow or an Apple Silicon Mac running Home Assistant OS in a VM). See [Hardware](#hardware) for small devices.

**The integration connects the app and Home Assistant.** It works in two directions:

- **From the app to Home Assistant:** the app only reads the database and never writes to it. During a deletion run it passes the jobs to the integration, and Home Assistant deletes the data.
- **From Home Assistant to the app:** the integration lets you control the app from Home Assistant, for example with an automation that starts the deletion run every night. Its sensors report the status and the result.

**Install both parts.** Without the integration, the app can only delete states, but no 5-minute statistics, long-term statistics or events, and automations cannot control it. Without the app, the integration has nothing to do.

They are installed in different places: the app from the App Store, the integration from the Marketplace. See [Installation](#installation).

## At a glance

**Requirements:** Home Assistant OS or Supervised 2026.10 or later (the app needs the Supervisor, so Home Assistant Container and Core installations cannot run it), recorder with SQLite or MariaDB, 64-bit system (`amd64` or `aarch64`, for example a Raspberry Pi 4/5 with 64-bit Home Assistant OS, Home Assistant Green/Yellow or an Apple Silicon Mac running Home Assistant OS in a VM). See [Hardware](#hardware) for small devices.

**Languages:** The app, the status report and the integration are available in German and English. The app follows the language of your Home Assistant user profile, the status report the system language of Home Assistant (or the field `sprache`).

**Design:** Two themes, `rs-classic` (default) and the new `rs-aura`, each in light and dark. See [Themes](#themes).

**Quality:** The integration meets the requirements of the **Bronze** tier of the Home Assistant [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/). This is our own assessment against the published criteria, not an official rating by Home Assistant; the status of every rule is listed in [`quality_scale.yaml`](custom_components/rs_db_hygiene/quality_scale.yaml).

## How it works inside

**Open the interactive module map:** [English](https://raketenschnecke.github.io/rs-db-hygiene-manager/module-map.html) · [Deutsch](https://raketenschnecke.github.io/rs-db-hygiene-manager/module-map.de.html)

It shows which module uses which, where the app, the integration and Home Assistant meet, and the main processes step by step.

## Screenshots

Click an image to open it in full size. All still images show version 1.3.0 with generated demo data. These images show the theme `rs-classic`; the same views in the new theme are under [Themes](#themes).

<table>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/01-cockpit.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/01-cockpit.png" alt="Cockpit with tiles and data volume by integration, device and entity"></a><br><sub>Cockpit: current data with daily trend lines, deletable now and forecast per table; data volume by integration, device and entity</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/02-recommendations.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/02-recommendations.png" alt="Recommendations with the heavy writers and suggested rules"></a><br><sub>Recommendations: “Who writes the most?” and suggested rules</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/03-events.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/03-events.png" alt="Events tab with retention times and breakdown per event type"></a><br><sub>Events tab: retention times, growth and current rows per event type</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/04-rules-check.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/04-rules-check.png" alt="Rules tab with rule-set check, retention times, hits and recommendations"></a><br><sub>Rules with rules check (dead patterns, maintenance hints), retention times, hits and recommendations</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/05-forecast-per-rule.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/05-forecast-per-rule.png" alt="Forecast per rule"></a><br><sub>Forecast per rule: effect, savings and current rows</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/06-growth-forecast-active.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/06-growth-forecast-active.png" alt="Growth forecast of the database with and without rules"></a><br><sub>Growth forecast of the database, with and without rules</sub></td>
  </tr>
</table>

## Themes

**`rs-aura`** (from 0.7.4), a calm soft UI in shades of grey with a single accent colour, inspired by [Aura domu](https://github.com/krystianokris/aura-domu) (MIT). The previous look is called `rs-classic` and remains the default.

To switch, open Settings → Apps → DB Hygiene MariaDB Edition → Configuration, set the option `design` to `rs-aura` and restart the app. Light or dark follows the system setting of your device in both themes.

<table>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/01-cockpit.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/01-cockpit.png" alt="Cockpit in the theme rs-aura, light"></a><br><sub>rs-aura light</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/01-cockpit.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/01-cockpit.png" alt="Cockpit in the theme rs-aura, dark"></a><br><sub>rs-aura dark</sub></td>
  </tr>
</table>

<details>
<summary>More views in rs-aura, light and dark</summary>

<table>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/02-recommendations.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/02-recommendations.png" alt="Recommendations in rs-aura, light"></a><br><sub>Recommendations, light</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/02-recommendations.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/02-recommendations.png" alt="Recommendations in rs-aura, dark"></a><br><sub>Recommendations, dark</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/03-events.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/03-events.png" alt="Events in rs-aura, light"></a><br><sub>Events, light</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/03-events.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/03-events.png" alt="Events in rs-aura, dark"></a><br><sub>Events, dark</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/04-rules-check.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/04-rules-check.png" alt="Rules with rule check in rs-aura, light"></a><br><sub>Rules with rule check, light</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/04-rules-check.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/04-rules-check.png" alt="Rules with rule check in rs-aura, dark"></a><br><sub>Rules with rule check, dark</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/05-forecast-per-rule.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/05-forecast-per-rule.png" alt="Forecast per rule in rs-aura, light"></a><br><sub>Forecast per rule, light</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/05-forecast-per-rule.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/05-forecast-per-rule.png" alt="Forecast per rule in rs-aura, dark"></a><br><sub>Forecast per rule, dark</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/06-growth-forecast-active.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-light/06-growth-forecast-active.png" alt="Growth forecast in rs-aura, light"></a><br><sub>Growth forecast, light</sub></td>
    <td width="50%" align="center"><a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/06-growth-forecast-active.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/rs-aura-dark/06-growth-forecast-active.png" alt="Growth forecast in rs-aura, dark"></a><br><sub>Growth forecast, dark</sub></td>
  </tr>
</table>

</details>

**Simple view** with the next step, and the question before an attribute analysis:

<a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/09-simple-view.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/09-simple-view.png" alt="Simple view with the next step and three retention templates" width="100%"></a>

<a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/08-analysis-dialog.png"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/08-analysis-dialog.png" alt="Dialog of the attribute analysis: full run or new data only" width="100%"></a>

All images: [`rs-aura-light`](docs/screenshots/rs-aura-light), [`rs-aura-dark`](docs/screenshots/rs-aura-dark).

## Installation

Both parts are installed in different places. Install the app first, then the integration.

| Part | Installed via | Purpose |
|---|---|---|
| **App** “DB Hygiene MariaDB Edition” | Home Assistant **App Store** (add the repository URL below) – **not** the Marketplace | Web interface, analysis, rules, deletion run |
| **Integration** “DB Hygiene MariaDB Edition” | **Marketplace** (formerly HACS) | Device with sensors, buttons and services for automations |

1. **App (via the App Store, not the Marketplace):** Settings → Apps → App Store → ⋮ → Repositories → add `https://github.com/Reluca/rs-db-hygiene-manager#mariadb-hybrid-adapter`. Then install and start the app “DB Hygiene MariaDB Edition”.

   Or use this button:

   [![Add the app repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FReluca%2Frs-db-hygiene-manager%23mariadb-hybrid-adapter)

2. **Integration (via the Marketplace):** open Settings → Marketplace → ⋮ → Custom repositories, add `https://github.com/Reluca/rs-db-hygiene-manager` with type “Integration”, then download “DB Hygiene MariaDB Edition”. Do not pick the search result “RS DB Hygiene Manager”: that is the original project. The Marketplace installs only the integration, not the app. Restart Home Assistant after the download. As soon as the app is running, it announces itself via discovery; confirm the integration under Settings → Devices & services. On Home Assistant 2026.10 (before the Marketplace) the same works through HACS.

   Or use this button:

   [![Open the repository in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Reluca&repository=rs-db-hygiene-manager&category=integration)


## Quick start

**Manual mode:**
Let the Hygiene Manager analyse the Home Assistant database → review the results in the tabs “Entitäten” (entities) and “Events” and derive deletion rules (or adopt suggestions from the tab “Empfehlungen”, recommendations) → assess the forecast deletion results in the tab “Prognose” (forecast, sub-tab “Tabelle”) → start the manual deletion run in the tab “Löschen” (delete) → done.

**Automatic mode:**
Create an automation in HA that starts a deletion run through the DB Hygiene MariaDB Edition integration (action `rs_db_hygiene.loeschlauf_starten`) → done.

Data is only deleted if “Deletion enabled” (the main switch; German: „Löschen freigegeben“) is switched on in the app configuration; for control by an automation, “Automation enabled” („Automatik freigegeben“) must be switched on as well.

## Recorder database setup (SQLite and MariaDB)

Open **Settings → Apps → DB Hygiene MariaDB Edition → Configuration**. The `db_typ` option defaults to `auto`: the app reads `recorder.db_url` from `/homeassistant/configuration.yaml` (including Recorder settings in Home Assistant packages) and supports `!include` and `!secret` values. When MariaDB is detected, the app shows the detected non-secret connection target as a setup suggestion; all values remain manually overridable in the app configuration. Include directories are read like Home Assistant reads them (files of the wrong type are skipped). If the configuration cannot be read, a secret cannot be resolved, or multiple Recorder URLs conflict, the app displays a manual-setup warning; it uses the default SQLite file only if the Recorder wrote to it within the last 24 hours, and otherwise reports the problem. The normal SQLite database path and all existing SQLite defaults remain unchanged.

Choose `sqlite` or `mariadb` in `db_typ` to override detection. Non-empty `db_host`, `db_port`, `db_name`, `db_benutzer`, `db_passwort`, `db_socket`, `db_tls` and `db_tls_ca` values override detected connection values; `db_port` defaults to 3306. Use `db_analyse_benutzer` and `db_analyse_passwort` for a separate analysis account. Leave fields blank to use the detected Recorder setting. The `db_pfad` option remains the SQLite path override.

Before every sharp deletion run, the app tests the connection, Recorder schema and required `SELECT` privileges; a failed or incomplete check prevents deletion. Analysis and dry-runs remain read-only. The MariaDB connection is read-only; all deletions still run through Home Assistant's Recorder queue, not direct SQL from the app. The Recorder integration verifies that database, server ID, host and port match the database used for analysis before accepting a MariaDB deletion.

**Large MariaDB databases (fork):** if the analysis stops with MariaDB error 1969, raise `mariadb_timeout_s` (120–3600 seconds, default 120) in the app configuration. The daily row counts of `states`, `statistics` and `statistics_short_term` are read in portions of 50 `metadata_id`s, and the status display shows the portion. To install this fork's app, add the repository `https://github.com/Reluca/rs-db-hygiene-manager#mariadb-hybrid-adapter` to the App Store.

**Very large databases (100 million states and more):** plan for long runs and noticeable load on the database server. In one test with about 129 million states on MariaDB, the attribute analysis had not finished after more than three hours. While it runs, queries from Home Assistant (history, logbook) may become slower, a server with little memory may struggle, and single queries can hit the time limit and stop the analysis. The analysis only reads. Before you start: give the database server enough memory, raise `mariadb_timeout_s`, start at a quiet time, and consider switching off `attribut_analyse_nachts` so that the run does not repeat every night.

**Simple view:** the app starts with a short checklist ("your next step"), three retention templates and plain-language warnings before anything is deleted. All other tabs are one click away ("Expert view"). Nothing is deleted or enabled without your confirmation.

**Scheduled analyses:** analysis and attribute analysis can be switched on or off and scheduled separately by weekday and time (`analyse_*`, `attribut_analyse_*`). Without changes nothing differs from before.

**Incremental attribute analysis:** instead of reading all states again, the attribute analysis can read only those added since the last run (`attribut_analyse_art`, or choose when starting it).

**Safe default rule:** `HA:standard` follows the retention of the recorder on new installations. A shorter value is pointed out and must be confirmed before automatic runs delete with it.

**MariaDB privileges:** grant the analysis account `SELECT` on the Home Assistant Recorder database (including `information_schema` visibility for that schema). It does not need `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `ALTER`, `DROP`, `LOCK TABLES` or `PROCESS`. The Home Assistant Recorder's own configured MariaDB account remains responsible for writes. For least privilege, use a separate read-only user in `db_analyse_benutzer` / `db_analyse_passwort`.

MariaDB table and index sizes, InnoDB free-space estimates and the exact row counts from analysis are shown separately; `information_schema.TABLES.TABLE_ROWS` and `DATA_FREE` are estimates, not exact fragmentation measurements. MariaDB deletion batches default to 1,000 rows and can be adjusted with `mariadb_batch_size` (100–10,000). The Recorder queue serializes batches, uses a short lock-wait timeout and retries deadlocks / lock-wait timeouts with bounded backoff.

**Maintenance is backend-specific:** SQLite `VACUUM` repack remains SQLite-only. The app does not run MariaDB `OPTIMIZE TABLE` or other table-rebuild operations; the displayed InnoDB free-space figure is diagnostic only. A table rebuild can hold locks for a long time and require substantial temporary disk space. If you choose to run one manually, first make and verify a backup, check free disk space and schedule downtime. Keep MariaDB's own maintenance and Home Assistant Recorder purge settings separate from SQLite repack automations.

### Long attribute analysis: progress and resume

The attribute analysis reads Recorder data in bounded pages of 2,000 states; on MariaDB the queries use the time limit `mariadb_timeout_s`, and the newest state of each entity is looked up through the index. The status display reports its current phase, processed pages and rows, entity/group counts, elapsed time, last checkpoint heartbeat and automatic-resume count; it continues to update after a browser reload. Each page and its cursor are committed together.

The private checkpoint and intermediate aggregates are stored in `/data/attribute.db.resume.db`, next to the existing attribute cache. They contain aggregate counts, numeric Recorder identifiers, cursors and a one-way fingerprint of the selected database target, but no connection credentials, raw state values or SQL error messages. A changed database target prevents resuming the old checkpoint.

After each three-minute work period the app pauses briefly, then continues automatically. On app restart an interrupted active checkpoint resumes from its last committed page. A user-requested stop retains the checkpoint but is not automatically resumed; use **Resume attribute analysis** in the status panel to continue it. SQL or schema errors are reported as failures and are not retried automatically. When you start the analysis again (button or daily run), it continues from the last checkpoint after a database error. This bounded behavior avoids endless retries on persistent database errors and leaves the Recorder database read-only throughout.

## Recommended setup

The idea: Home Assistant keeps everything for a long time by default, and the Hygiene Manager shortens specifically what you don't need for that long. This takes three steps.

### 1. Recorder in `configuration.yaml`

```yaml
recorder:
  purge_keep_days: 3650   # example and recommendation: 10 years as the upper limit for everything without its own rule (up to 7300 possible)
  auto_purge: false       # HA's nightly purge off – data is only deleted according to your rules
  auto_repack: false      # HA's monthly repack off – handled by the "Repack" automation
```

- **`purge_keep_days`** is the longest retention time; 3650 days (10 years) is an example and our recommended starting value. Everything without its own rule (“global”) stays in the database this long. Rules can only shorten it; a rule with a longer time is capped at this value.
- **`auto_purge: false`** switches off HA's own purge at 04:12. The database is then managed solely by the Hygiene Manager and its deletion run.
- **`auto_repack: false`** switches off HA's own repack on the 2nd Sunday of the month (it only runs together with `auto_purge` anyway). The repack is done by the “Repack” automation (example: weekly, optionally monthly).
- Important: only switch off `auto_repack` once the “Repack” automation is in place, otherwise the file never shrinks after deletion runs. After the change, check the configuration and restart HA.

**Entity IDs:** from integration 0.7.1 every entity of the integration gets a fixed ID `<domain>.rs_db_hygiene_<key>`, independent of the system language and the device name; the examples in this README and in `docs/` use these IDs: `sensor.rs_db_hygiene_status`, `sensor.rs_db_hygiene_geplante_zeilen`, `sensor.rs_db_hygiene_fortschritt`, `sensor.rs_db_hygiene_letzter_lauf`, `sensor.rs_db_hygiene_letzter_lauf_geloescht`, `sensor.rs_db_hygiene_db_groesse`, `sensor.rs_db_hygiene_repack_potenzial` (from 0.7.3), `sensor.rs_db_hygiene_prognose`, `sensor.rs_db_hygiene_analyse_stand`, `sensor.rs_db_hygiene_letzte_attribut_analyse`, `sensor.rs_db_hygiene_version_integration`, `sensor.rs_db_hygiene_tote_muster`, `sensor.rs_db_hygiene_regelcheck_rot`, `sensor.rs_db_hygiene_neu_ohne_regel`, `sensor.rs_db_hygiene_ampel`, `binary_sensor.rs_db_hygiene_laeuft`, `button.rs_db_hygiene_loeschlauf_starten`, `button.rs_db_hygiene_analyse_starten`, `button.rs_db_hygiene_attribut_analyse_starten`, `button.rs_db_hygiene_abbrechen`. Existing entities keep their IDs. If the integration was set up earlier, your IDs can differ (e.g. `sensor.rs_db_hygiene_manager_status` or names in English such as `sensor.rs_db_hygiene_manager_planned_rows`); look them up under Settings → Devices & services → Devices → DB Hygiene MariaDB Edition and adapt the examples.

### 2. Automation “Deletion run”

Starts a deletion run in the DB Hygiene MariaDB Edition every night at 00:30 (and thus merely automates “pressing the delete button” by hand). The app analyses the database right before deleting; if the nightly analysis (23:55) is still running, the automation waits for it.

Example YAML: [`docs/example_automation_deletion_run.yaml`](docs/example_automation_deletion_run.yaml) – paste it under Settings → Automations & scenes → new automation → Edit in YAML (comments in English and German).

- If there is nothing to delete (state `nichts_zu_tun`), it ends quietly. Otherwise a notification shows the result or the reason why no run was possible. The variable `sprache` (`en`/`de`) sets the language of this notification.
- The event `rs_db_hygiene_lauf_beendet` provides `status`, `geloescht` (deleted rows), `attributzeilen` (attribute rows), `dauer_s` (duration), `umfang` (scope) and `fehler` (error).
- The state `bereit` of `sensor.rs_db_hygiene_status` is shown as “ready” in the UI; in automations the internal, language independent value `bereit` is used.

### 3. Automation “Repack”

**Why a repack?** SQLite does not return space freed by deletion to the file system. Deleted rows leave free pages in the file, which new data gradually fills again. The file `home-assistant_v2.db` therefore stays as large after a deletion run as before, even if millions of rows are gone. Only a repack (SQLite `VACUUM`) rewrites the database without gaps; afterwards the file is smaller.

This is useful or necessary above all:

- **after large deletion runs**, e.g. the first run with new rules that removes years of data. Without a repack, the space on the storage stays occupied;
- **for backups:** HA backs up the database file including its free pages. A smaller file makes every backup smaller and faster;
- **against fragmentation:** after many delete and write operations the data is scattered across the file. A repack reorders it, and queries for history and statistics often become faster again.

If, on the other hand, the database stays roughly the same size because about as much is deleted each day as is newly written, a repack achieves little. Once a month is then entirely sufficient. How much a repack would free right now is shown by `sensor.rs_db_hygiene_repack_potenzial` (from 0.7.3, measured at every analysis): completely free pages plus the gaps that deletions leave inside partly used pages. The gaps are the larger part; the recorder hardly fills them, so they stay until the next repack.

Example YAML: [`docs/example_automation_repack.yaml`](docs/example_automation_repack.yaml) – every Sunday at 04:00, with enough distance to the deletion run (if a run is still active, it waits up to 3 hours, otherwise it skips the week). For a monthly repack (2nd Sunday, like HA's own `auto_repack`) enable the prepared condition. After the repack the app analyses again, so the status report sees the new file size.


- HA has no service just for the repack; it runs through `recorder.purge` with `repack: true`. Without `keep_days`, the service only deletes what is older than `purge_keep_days`, i.e. nothing your setting does not already allow.
- A repack locks the recorder for a few minutes, with large databases also longer. The recorder buffers new values during this time and writes them afterwards.
- It temporarily needs free space the size of the database. Do not run it at the same time as a backup.

## Restore and move long-term data

New in 0.7.5, extended in 0.7.6 (meters, angles, damaged databases, CSV files). Deleted too much, replaced a sensor, or a gap in the statistics? The app adds the missing hours without restoring the whole backup.

<a href="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/07-restore-workflow.gif"><img src="https://raw.githubusercontent.com/Reluca/rs-db-hygiene-manager/mariadb-hybrid-adapter/docs/screenshots/07-restore-workflow.gif" alt="Restore in six steps: select entities, read a backup, check the missing hours, preview, add the data, done" width="800"></a>

- **Restore from a backup:** select entities in the tab “Entitäten” (entities), choose “Restore …” and pick a backup, encrypted or not. A single database file in the `share` folder works as well, for example from an old system. If it is damaged, the app extracts what is still readable.
- **Import your own data:** long-term data from any other source as a CSV file in a fixed format, even from before your Home Assistant installation. The app offers a template, its help explains the columns.
- **Move to a new sensor:** the new sensor takes over the long-term data of the old one. If that data is still in Home Assistant, no backup is needed.
- **Replace faulty values:** existing values stay unchanged unless you choose to replace them for a period in the preview. The app saves the old values first, so you can undo this for the last 20 restores.
- **Check before changes:** before every deletion run and every restore the app checks the database for damage. If it finds any, it changes nothing and tells you.

**What it covers:** the hourly values of sensors with measurements, of meters (energy, gas, water), of angles such as wind direction (needs the integration), and external statistics that an integration writes itself. Different units are converted. Data of deleted entities can be restored too if you select it explicitly.

**What it cannot do:** short-term data such as “light on/off”. Added hours cannot be undone, so make a backup first. Overview: [What can be restored, and what cannot](rs_db_hygiene/DOCS.md#what-can-be-restored-and-what-cannot).

The app needs access to your backups for this, see [Security and permissions](#security-and-permissions). Details: [documentation of the app](rs_db_hygiene/DOCS.md#restore-and-move-long-term-data).

## Check for a damaged database

New in 0.7.6. Before every deletion run and every restore the app checks the Home Assistant database file for damage, read-only. If it finds any, it stops deletion runs and restores, shows a red banner and, with the integration, a message under Settings → System → Repairs. It does not repair the database.

We tested these cases. The damage was created on purpose, except for the one from the production system:

| Type of damage | Quick check | Full check | As import source |
|---|---|---|---|
| Index points to wrong rows | **not detected** | detected | rest readable |
| Index pages destroyed | detected | detected | rest readable |
| Data pages destroyed | detected | detected | rest readable |
| Start of the file destroyed | detected | detected | rest readable |
| File cut off | detected | detected | rest readable |
| File copied while in use and therefore inconsistent | detected | detected | rest readable |
| Damaged database from a production system | detected | detected | accepted |
| Intact SQLite database | no damage | no damage | accepted |

Database from the production system: A 33 GB database from a Home Assistant system in daily use. The damage occurred there by itself; we did not create it. The history (states), the 5-minute statistics and some indexes are damaged. The long-term data is intact, so the file can still serve as an import source.

For an import source the app checks only the long-term data, because that is all it reads from it. Damage elsewhere does not matter. “Rest readable” means the app extracts every hour that was not on a destroyed page. Other kinds of damage than those tested are possible; the check is no guarantee.

The quick check runs before deletion runs and restores started in the app. The full check runs before deletion runs started from Home Assistant, and at night if there was no such run in the last 24 hours; it can be switched off on weak hardware. Details: [documentation of the app](rs_db_hygiene/DOCS.md#check-for-a-damaged-database).

## Status report (weekly mail)

From version 0.6.2 the app can summarise how well your rules still work while entities change: a traffic light (green/yellow/red) with reasons, coverage (entities with their own rule, new entities without one), drift (dead rule patterns, suspected renames, write-rate jumps), effect (database size, growth versus forecast, deleted rows), runs and recommendations. From 0.7.1 red always means that the rules may let the manager delete data unintentionally (for example a rule that keeps data shorter overrules the one you meant to apply); everything else that needs your attention is yellow, a request for maintenance with no impending data loss. The app computes it after every analysis and never sends anything to the network. Home Assistant sends the mail itself through the [SMTP integration](https://www.home-assistant.io/integrations/smtp/) (action `smtp.send_message`).

- Integration action `rs_db_hygiene.bericht_erstellen` returns the report as response data (`zeitraum_tage` 1–30 or `vergleich_monate` 1–24 – if both are set, the months take precedence –, `top_n`, `details`, `sprache`; the field `stichtag_setzen` was removed in 0.7.3, automations that still set it keep running with a log warning).
- From 0.7.0 the response also contains the finished mail in `mail.betreff`, `mail.text` and `mail.html`. From 0.7.1 the report and the mail follow the system language of Home Assistant (German for `de`, English for every other language); the optional field `sprache` (e.g. `de`, `en`) sets the language explicitly. The automation only sends it, e.g. `smtp.send_message` with `title: "{{ b.mail.betreff }}"`, `message: "{{ b.mail.text }}"`, `html: "{{ b.mail.html }}"`. The report is never stored in sensor attributes.
- Comparison ("new since …"): after every analysis the app stores a daily snapshot in its data folder (last 31 days, plus the last snapshot of each of the previous 25 months): active entities, registry, active rule IDs and (from 0.7.0) the report figures. A report compares against the snapshot from `zeitraum_tage` days ago, or with `vergleich_monate` (1–24) against the last snapshot before the first day of the month that many months back (e.g. on Dec 4 with 3: the snapshot of Aug 31, period from Sep 1); if the history is shorter, against the oldest one, and shows a short summary plus a table "then – now – change" (block `vergleich`). Beta and release app each keep their own history.
- Sensors for alarms: `sensor.rs_db_hygiene_tote_muster`, `sensor.rs_db_hygiene_regelcheck_rot`, `sensor.rs_db_hygiene_neu_ohne_regel`, `sensor.rs_db_hygiene_ampel`.
- Example YAML: [`docs/example_automation_status_report.yaml`](docs/example_automation_status_report.yaml) – every Sunday at 05:30, after the deletion run (00:30) and the repack (04:00); replace the placeholder `notify.recipient` with the notify entity of your SMTP integration. Remove the weekday condition for a daily report. Thresholds are optional app options `bericht_*`.
- Privacy: the content of the mail reaches your mail provider. The mail never lists entities: it shows counts and links into the app (internal Home Assistant address). `details: ids` adds entity and rule IDs to the response data of the action (for your own automations) and shows the recommendations with their own titles in the mail, which may name entities. The default `details: zahlen` contains no entity IDs or rule patterns.

## Actions

The integration provides these actions. All of them require an administrator; automations can call them as usual.

| Action | What it does |
|---|---|
| `rs_db_hygiene.loeschlauf_starten` | Starts a deletion run in the app with all active rules, or only with the rule given in `regel`. Needs “Deletion enabled” and “Automation enabled” in the app configuration. |
| `rs_db_hygiene.analyse_starten` | Starts the analysis in the app (read-only). |
| `rs_db_hygiene.attribut_analyse_starten` | Starts the attribute analysis in the app (read-only, minutes to many hours, depending on the size of the database). |
| `rs_db_hygiene.bericht_erstellen` | Returns the status report as response data, see [Status report](#status-report-weekly-mail). |
| `rs_db_hygiene.purge` | Deletes rows of the 5-minute statistics, the long-term statistics or events for the names given in `namen`. Called by the app during a deletion run. |
| `rs_db_hygiene.purge_states` | Deletes the states of the given entities before an exact point in time (`vor_ts`). Called by the app during a deletion run. |
| `rs_db_hygiene.winkel_importieren` | Imports hourly long-term statistics of angles, including their weight, and overwrites existing hours. Called by the app during a restore. |

> **Caution:** `purge` and `purge_states` delete immediately and permanently, without the rules, limits and locks of the app. Calling them yourself is not needed for normal use; with `purge`, `nur_zaehlen: true` only counts the rows.

## Updates

- **App:** appears as an update in the App Store or under Settings → Updates.
- **Integration:** appears in the Marketplace or under Settings → Updates; restart Home Assistant afterwards.
- From 0.7.1 app and integration share the same version number. Update both together; new features of the status report (`vergleich_monate`, `sprache`) need both.
- Changes are listed in [`rs_db_hygiene/CHANGELOG.md`](rs_db_hygiene/CHANGELOG.md) (German).

## Removal

> **Before you remove the app, check `recorder:` in `configuration.yaml`.** Removing the app does not change this file. What happens to your data afterwards depends on these lines:
>
> - **You remove `purge_keep_days` and `auto_purge: false`:** after the next restart, the default of Home Assistant applies. The nightly purge at 04:12 then permanently deletes all states, 5-minute statistics and events older than **10 days**, including everything your rules kept for longer.
> - **You leave both lines as they are:** nothing is deleted any more, neither by the app nor by Home Assistant. Your data stays, but the database keeps growing.
> - **Home Assistant should clean up, but keep more than 10 days:** set your own value first, for example `purge_keep_days: 90` together with `auto_purge: true` and `auto_repack: true`.
>
> Long-term statistics are not affected; Home Assistant never deletes them on its own.

1. **Integration:** Settings → Devices & services → DB Hygiene MariaDB Edition → three-dot menu → Delete. This removes the entities; the actions `rs_db_hygiene.*` disappear after the next restart of Home Assistant. Then uninstall it in the Marketplace if you no longer want the files.
2. **App:** stop it in Settings → Apps → DB Hygiene MariaDB Edition, then uninstall it. The app keeps its own data (for example your rules in `regeln.json`) in its data folder; Home Assistant removes that folder when you uninstall the app, so export or note down your rules first if you want to keep them.
3. **Optional:** delete the file `rs_db_hygiene_kompatibilitaet.json` in the Home Assistant configuration folder if you created it.

Rows already deleted from the recorder database cannot be restored by removing the app or the integration. Restore them from a backup if needed; long-term statistics of single entities can be restored in the app, see [Restore and move long-term data](#restore-and-move-long-term-data).

## Notes

- Deletion runs are only possible with the main switch enabled in the app configuration. Without it, the app deletes nothing.
- The value `purge_keep_days` in `configuration.yaml` determines the maximum retention time of states and 5-minute values in the database. If you switch off `auto_purge`, the manager or an automation takes over managing the Recorder data.

## Hardware

The app runs on `amd64` and `aarch64` (64-bit ARM). 32-bit systems (`armv7`, `armhf`, `i386`) are not supported, as Home Assistant itself no longer supports them. The `aarch64` build is tested automatically on GitHub (build, start, web interface), but not on real devices such as a Raspberry Pi.

Whether a small device is up to the job is your decision. Points to consider:

- Analysis and deletion runs read and write large parts of the Recorder database. On a Raspberry Pi with an SD card and 1–4 GB RAM this can take much longer than on an x86 machine and slow down Home Assistant while it runs.
- A repack (`recorder.purge` with `repack: true`) needs free disk space of about the size of the database.
- With a large database, start with smaller limits per run (`loeschen_max_zeilen`, `loeschen_max_zeilen_b`, `loeschen_max_zeilen_attr`) and schedule runs at night.

## Origin and support

This edition is based on [RS DB Hygiene Manager](https://github.com/Raketenschnecke/rs-db-hygiene-manager) by Andreas Felsch, released under the MIT license. The original author does not review, test or support this edition. Report problems in the [issue tracker of this repository](https://github.com/Reluca/rs-db-hygiene-manager/issues).

## Security and permissions

**Safeguards**

- Nothing is deleted unless “Deletion enabled” is switched on in the app configuration. Runs started by an automation also need “Automation enabled”.
- Each run has limits for the number of rows and is recorded in a log. Protected entities are left out, and the app shows the risks before a manual run.
- The app never writes to the database itself. Deleting and adding values happens inside Home Assistant, through the recorder and the integration.
- The web interface is only reachable through Home Assistant (Ingress). The integration connects to the app with a random key created on your system.
- While running, the app talks only to Home Assistant and its Supervisor. It sends no data to the internet and fetches none from it. Only during installation and updates does Home Assistant download the app and its components.

**Permissions of the app**

| Permission | What it is for |
|---|---|
| Home Assistant API (`homeassistant_api`) | Read states and statistics, call the actions of the recorder and the integration |
| Supervisor API (`hassio_api`) | Information about the system, running backups and the app itself; connection to the integration |
| Supervisor role `backup` (from 0.7.5) | List your backups and read the one you select, for restoring long-term data |
| Home Assistant configuration folder, read-only | The database, the entity list and the check where entities are used |
| `share` folder, read-only | Backup files that Home Assistant does not know itself, and single database files or CSV files to import from |

**About the role `backup`:** technically it also allows creating, deleting and restoring backups, because Home Assistant offers no read-only role. The app does not use this: all requests except list (including a refresh of the list), details and download are blocked in the code, and an automatic test checks this with every change.

**When reading a backup or a database file,** the app puts only the database into its own data folder. This needs as much free disk space as the database is large, plus 1 GB. The copy is not encrypted there, just like the running database. It is excluded from Home Assistant backups and deleted 2 hours after its last use or when the app restarts. The encryption key of the backup is not saved to disk and not logged. Only the open browser tab remembers it, until you click “Done” or reload the page.

**Third-party components:** `aiohttp` (web server and connection to Home Assistant), `securetar` (from the Home Assistant project, for reading backups; pinned to a fixed version and checksum), and `cryptography` and `PyNaCl`, which `securetar` requires. The web interface uses no third-party libraries and loads nothing from external sources; one icon comes from Material Design Icons.

## License

MIT, see [LICENSE](LICENSE).
