# Storage, privacy and recovery

## What is stored
The component reads Home Assistant states and hourly Recorder means. It never changes Recorder settings. Enabled integration entities can still contribute to Recorder and long-term statistics. The separate local archive is under `/config/radon_intelligence/<entry_id>.sqlite`. This file contains sensitive information. Include it in recovery planning. Verify that the backup actually contains this directory.

| Data | Default duration | Override key |
|---|---|---|
| Refresh samples | 90 days | detail |
| Hourly inputs | 1,825 days | hour |
| Native run records | 1,825 days | run |
| Forecast issues and weather as received | 730 days each | issue, weather |
| Text reports | 730 days | report |
| AI request time, task and purpose | 90 days | usage |
| Daily summaries, events and experiment results | Retained within budget | None |
| Model snapshots | Latest two after maintenance | None |

For shorter retention use a JSON object in the Learning step, for example

```json
{"detail":30,"hour":730,"issue":365,"weather":365,"report":180}
```

The default combined archive allocation is 100 decimal MB across entries. The smallest budget requested by active entries governs writes. The database reserves about 0.5 MB for state and limits page growth during routine writes. Storage warnings start at 75% of budget. Above 90%, maintenance preferentially trims older detail, reports, weather, predictions and hourly data, then reclaims pages. New history may be skipped if it will not fit. Backup files, SQLite journals, other integrations, Recorder and temporary migration space are outside this estimate. Set a lower allocation before filling the disk. Lowering a limit does not instantly shrink an existing archive.

**Check the whole compressed backup.** The panel reads available automatic backup metadata and uses the largest reported agent size for the latest automatic backup. Advisory levels are 3.5, 4 and 4.5 decimal GB. Unknown metadata is not a successful cloud upload. Check Settings → System → Backups, destination health and the retention policy. The [Home Assistant Cloud backup guide](https://support.nabucasa.com/hc/en-us/articles/25619338169501-About-the-off-site-backup) describes the 5 GB limit. No software here can guarantee that other files will fit. For measured growth see [Test results](../TEST_RESULTS.md).

## Data sharing
Analysis runs locally. There is no telemetry. Home Assistant's own Recorder, logs, automation traces, Assist pipeline, notifications and cloud-connected sensor integrations have their own privacy settings. Protect your configuration and backup encryption keys. Diagnostic downloads omit names, entity IDs, readings, history, prompts and notes. Review all files before sharing.

External enhancement is optional. Configure a dedicated **AI Task** entity without device tools through Home Assistant. The integration does not manage provider keys or call vendor endpoints directly. Provider availability, charges, retention and location depend on the selected integration. Review the underlying account and model whenever an entity is changed. Consent names the selected entity, so replacing the provider behind that entity requires your own review.

| Allowed category | Fields sent if selected |
|---|---|
| Measurements | Highest pCi/L and reporting count |
| Forecasts | Highest forecast in pCi/L |
| Environment | Wind, CO₂, indoor RH, outdoor temperature and RH if available |
| Equipment | Power and recent energy estimate |

The wizard asks for explicit consent. In Intelligence review the current payload. If values change before you send, the request falls back to the local answer. Automatic enhancement of future scheduled reports is a separate switch and does not wait for an interactive preview. Reports, room names, credentials and raw questions are excluded from this AI request. The task receives aggregate values and permitted topic IDs. Its output can select up to two local explanatory sentences. It cannot return executable commands, thresholds or free-form safety advice. Choose **Revoke AI consent** in Settings to disable future sends. This cannot recall data already delivered. A scheduled report sent through a separate automation may disclose its entire text and names. Review that automation separately.

The default cap is ten requests per rolling 24 hours per entry. Repeated requests use an in-memory one-hour cache and a five-minute duplicate guard. Purging usage or replacing an archive can clear the cap history. A provider failure leaves local results available.

## Backup, migration and reset
1. Disarm, independently verify equipment state and wait for history import and training to finish. Create a full Home Assistant backup, then use panel Settings to save both settings and a full private JSON archive. Store exports privately. Keep a copy until recovery has been verified.
2. Install the same version on the destination and create a disarmed entry. Confirm compatible source units and physical device identities. Import only trusted JSON generated by this integration. The panel prompts for missing monitor IDs. Verify every shared, floor, room and equipment mapping manually.
3. Full archive import replaces local data. The browser transfers up to 500 rows per batch. Partial uploads expire after 10 minutes of inactivity. Allow memory for the full JSON in the browser and space for both archives during migration. Restore accepts at most 250,000 records and checks estimated space. Data transfer is intended for a quiet system. Rows collected during export may change between pages.
4. Check the three room summaries if applicable, older hourly samples, events and reports. Models rebuild. A portable export omits runtime state, previous alert timers, model weights and AI usage. Control, commissioning and AI consent remain off after portable restore. A whole-system backup is different and can restore the original consent settings.
5. Reset options remove forecast issues and summaries, ventilation results and models, AI usage, hourly model history, or all managed data. Hourly Recorder history can import again. Select Installation lookback to limit historical loading. Changes to source mappings, weather or lookback can rebuild derived data. Preserve exports first.

If an unreadable SQLite file is quarantined, protect the damaged copy. Review free space and restore from a known good backup before removing it. Monitoring without a healthy store cannot preserve state across restart. Never manipulate a running SQLite file manually.
