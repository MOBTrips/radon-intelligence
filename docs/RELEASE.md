# Local builds and release checklist

Use Python 3.14.11 and a clean virtual environment. The browser test expects a local Chrome installation. Run these from the repository root.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
mkdir -p .dev
.venv/bin/python -m tools.strings
cp frontend/radon.js custom_components/radon_intelligence/www/radon.js
.venv/bin/ruff check custom_components tests tools
.venv/bin/ruff format --check custom_components tests tools
.venv/bin/python -m pytest -q
.venv/bin/python tests/volume.py
.venv/bin/python tests/browser.py
cp .dev/overview-1230.png docs/overview.png
cp .dev/overview-390.png docs/mobile.png
.venv/bin/python tools/release.py
.venv/bin/python tests/core_smoke.py releases/radon-intelligence-0.1.0-install.zip
(cd releases && shasum -a 256 -c SHA256SUMS)
```

The browser test also rasterizes the local SVG into brand icons. Core testing needs permission to bind a local test listener. It creates its own temporary configuration and never needs production credentials. A private companion is created only if its separate folder exists with the required files. **Never publish the private folder, ignored files, database, exports, personal blueprint, logs or raw research.** Review the actual ZIP member lists and search contents for local identifiers, locations, tokens and personal data before each release. Checksums detect changed bytes. They do not establish publisher identity.

## Before public distribution
- Confirm the license decision and the planned public repository MOBTrips/radon-intelligence. Enable issues, add a short description and set topics such as home-assistant, hacs, radon and indoor-air-quality. Review naming, icons and support policy.
- Keep the repository layout with one integration under `custom_components/radon_intelligence`. Review the [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/) and [publication guide](https://www.hacs.xyz/docs/publish/start/). Review the HACS and hassfest workflow results on GitHub. The workflow checks repository metadata including licensing. HACS downloads the component directory from GitHub. No ZIP release asset is needed. Verify actual HACS installation in a disposable system.
- Run tests from clean source on target hardware and confirm dashboard access, updated icons, alert delivery, archive recovery, available storage and long-term behavior. Test a short monitored upgrade and rollback on a disposable installation.
- For a version change update manifest, device software version, frontend cache URL, changelog, documentation and test paths. Rebuild before generating checksums. The manual installation archive is rooted at `custom_components`. Do not offer it as an integration-directory-only archive.
- Publish or tag only after approval. No online repository or public distribution is required for local evaluation.

![Synthetic mobile dashboard](mobile.png)
