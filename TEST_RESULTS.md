# Local test report • December 26, 2026

Tested the 0.1.0 evaluation build on macOS arm64, Python 3.14.11, Home Assistant Core 2026.12.3, frontend 20261125.7 and NumPy 2.3.2. [Reproduction steps](docs/RELEASE.md)

| Check | Result |
|---|---|
| Python tests | 55 passed. Five deprecation warnings from Home Assistant HTTP and backoff dependencies. |
| Ruff | Checks and formatting passed for the component, tests and tools. |
| Temporary Core | Real Core instance with a reduced set of bootstrap platforms, local Recorder, fake inputs and simulated switch services. Loaded the component from the install ZIP. |
| Setup and learning | Config and options wizard, two isolated homes, mixed units, 1,000 imported hourly means, training, snapshot serialization, redacted diagnostics, labels, 75 registry entries including disabled entities for the single-monitor fixture. |
| Operation | High alert and reload, uncommissioned refusal, external delegation versus native ownership, simulated start and fireplace stop, no restart after disarm, paged export and restore with AI and commissioning disabled, unload. |
| Blueprints | Both public templates and the separate optional personal routine template passed Core schema, substitution and action validation. No messages or audio sent. |
| Frontend | Headless Chrome against synthetic management responses. Nine panel views at 1,230 and 390 CSS pixels, document width and navigation checks, range buttons, local answer display and rendering of all ten card modes. |
| Archive volume | 140,040 synthetic records. 44,904,448 bytes on disk, 35.13 decimal MB after zlib compression. Restored in 281 pages to a separate 42,668,032-byte database. Verified total record count, first page and final-day hourly values. |
| Recorder sample | 96 accelerated synthetic updates of one instrument produced 1,056 state rows and roughly 80 kB of additional compressed SQLite data. This stress sample excludes normal long-term growth from other resources. |
| Packages | ZIP integrity, public allowlist, install root, matching component assets, bundled JavaScript equality, checksums and separate private material. |

Unit cases include conversion, DST, gaps, persistence and recovery, threshold profiles, missing and conflicting inputs, air and moisture protection, hysteresis, schedules, manual and fault handling, experiment interruption, forecast inputs and fallback, paired scores, exposure, matching, cap behavior, corrupted model recovery and mock provider failure, payload and consent checks.

The capacity fixture uses three monitors, five years of hourly rows, two years of 15-minute issues and hourly weather, and 90 days of detailed samples. It does not represent every possible annotation, report, input count, backup algorithm or hardware combination. Compression is an estimate for this archive alone. The large transfer exercised the database paging and restore implementation. The isolated Core transfer used a smaller archive. A multi-year restore through a real browser on the target appliance remains unverified.

## Outside the test boundary
No installation on a household instance, switch or blower operation, physical safety test, live experiment, message delivery, external AI call, speech, actual cloud backup or restore, online HACS validation or publication. Browser coverage uses a simulated service response, separate from the Core lifecycle test. Continuous wall-clock scheduling, processor and memory use on target hardware, prospective model skill and equipment behavior after outages require observation in the actual environment. A separate private study examined historical readings without operating equipment.
