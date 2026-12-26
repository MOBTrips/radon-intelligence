# Implementation status • 0.1.0

**Local evaluation build.** The tested target is Core 2026.12.3. The manual component ZIP is installable independently of HACS. Use Monitor Only until the actual installation and interlocks have been evaluated. This repository contains no required household configuration.

| Interview items | Included | Limits to keep in mind |
|---|---|---|
| 1–15 | Discovery, setup, options, multiple homes, rooms and floors, source overrides, averaging windows, conversions, rolling views, historical import and forecast-weather capture | Device metadata may be incomplete. Confirm units and mappings. A lack of hourly statistics limits historical learning. |
| 16–20 | Three visible sensitivity presets, custom thresholds, dwell, recovery, repeats, occupancy, anomalies and measured alerts | Exposure is a room-level proxy. Stale or retransmitted source data can obscure actual conditions. |
| 21–37 | Entities, notifications, explicit ownership, interlocks, supervision, power observations, cost estimate, schedule inputs, demand target comparison, modes and rollback | External automations must enforce their own limits. A software switch acknowledgement cannot verify delivered airflow, balance or combustion safety. No legacy automation is modified. |
| 38–44 | Per-horizon chronological evaluation, baselines, conditional ranges and probabilities, recorded outcomes, drift, associations, matching, events and exclusions | Interpolated overnight summaries require reliable points. Historical hourly targets differ from future live samples. Matching cannot prove cause. |
| 45–50 | Local answers, optional English Assist summary, report schedules, explicit AI Task sharing, provider preview, request cap, revocation and local fallback | Local questions use keywords. Optional AI ranks approved explanation topics only. Speech and outbound destinations require separate configuration. |
| 51–57 | Responsive sidebar, ten card modes, editor, native diagnostics, interactive hourly history and CSV | Custom management views require an administrator. User-facing language is English. |
| 58–64 | Bounded archive, maintenance, daily summaries, model fallback, size estimates, backup warnings, redacted diagnostics, export, paged import and resets | No control over system-wide Recorder or actual cloud size. Portable archive schema 1 has no older shipped format to migrate. |
| 65–70 | Moisture and air checks, limits, eligibility, historical replay, observational comparisons and individually approved bounded trials | Trial types label a common supervised protocol. There is no autonomous repeated experimentation. Results from a single run are inconclusive. |
| 71–78 | Component, source and optional private companion, assets, examples, test tooling, technical notes and checksums | No deployment, release tag, selected distribution license, external publishing, live control or HACS approval. |

See [Test results](TEST_RESULTS.md) for what ran. The [control guide](docs/CONTROL.md) and [data guide](docs/DATA.md) describe decisions that must be reviewed per installation.
