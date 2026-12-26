<img src="custom_components/radon_intelligence/brand/icon.png" width="96" alt="Radon Intelligence">

# Radon Intelligence
**0.1.0 · local evaluation release · Home Assistant Core 2026.12.3**

Compare room measurements, see what tends to precede a rise, and check whether predictions beat a simple baseline. The optional ventilation controller starts disarmed in Monitor Only. Monitoring and local calculations do not require a cloud account, MCP server, external database or AI provider. Individual input integrations may use the internet.

![Illustrative dashboard with synthetic data](docs/overview.png)

## Install from a custom repository

Requires Home Assistant Core 2026.12.3 or later. The repository must be public before this method works.

1. Create a backup. Open **Settings → Marketplace**. In a standalone HACS interface, open **HACS → ⋮ → Custom repositories**.
2. Add `https://github.com/MOBTrips/radon-intelligence` by URL. Choose **Integration** if prompted.
3. Find **Radon Intelligence**, download the integration, then restart Home Assistant. The frontend ships with the integration. No separate card installation is needed.
4. Continue with step 3 below. For updates, disarm first, use the same store and restart. If you previously copied the component manually, back up your configuration first and keep only one copy of the component and the existing config entry.

## Manual installation and setup
1. Save a Home Assistant backup before installing custom code. Keep a recovery copy off the appliance.
2. Extract the **install** ZIP into the Home Assistant configuration directory. The result must be `/config/custom_components/radon_intelligence/manifest.json`. If using the source archive, copy only its `custom_components/radon_intelligence` directory into `custom_components`. Avoid nesting the directory twice.
3. Restart Core. Open **Settings → Devices & services → Add integration → Radon Intelligence**. Give each property a unique name. Choose one active radon source per physical instrument. Verify units, rooms, floors and each instrument's averaging window. See [Setup and operation](docs/HANDBOOK.md).
4. Select environmental sources deliberately. Leave optional fields empty if uncertain. Leave commissioning and external consent unchecked. Finish the wizard. Measured monitoring can begin before historical import finishes. Confirm that the expected rooms and units appear and that the controller says **Monitor Only**.
5. As an administrator, open **Radon Intelligence** in the sidebar. Reload the frontend after the first installation. Native entities also work without custom cards. Panel and custom card data use an administrator-only management service. Use native cards to share a limited view with non-admin accounts.

This version bundles the panel, cards, editor, styles, icons and English translations. No additional card repository is required. Optional blueprints, Assist phrases and sample dashboards live in the source package. No automations or equipment are taken over on installation.

## Important limits
These are environmental monitoring estimates. A dashboard reading or low forecast cannot establish safety. For US homes, EPA recommends mitigation at 4 pCi/L or above and consideration at 2–4 pCi/L. Follow local guidance, test procedures and professional advice. [EPA action level](https://www.epa.gov/radon/what-epas-action-level-radon-and-what-does-it-mean) · [Testing guidance](https://www.epa.gov/radon/how-often-should-i-testretest-my-home-radon)

The control and experiment features are for supervised evaluation. Do not use this integration as the sole ventilation or combustion-safety system. **Never select a dedicated mitigation fan, required continuous ventilation, or life-safety equipment.** Read [Commissioning and recovery](docs/CONTROL.md) before considering any command. A crash, network outage or externally changed device can prevent software from stopping equipment.

## Upgrade and remove
Disarm in Ventilation and independently verify equipment state first. Export settings and a complete archive and create a system backup. For upgrades replace the component directory as a unit, restart and verify mappings, source windows, retention and disarmed state. Preserve the previous release until verified.

For removal, remove dashboard cards, dependent automations, phrases and blueprints, then remove each Radon Intelligence entry in Settings. This permanently deletes its managed SQLite archive. Export first. After removing the last entry delete only the component directory, restart, and review any unused label or quarantined database copies. Recorder history, other integrations, backups, user exports and pre-existing equipment automations are separate. Re-enable a previous controller only after verifying exclusive ownership.

## Further reading
- [Handbook and entity reference](docs/HANDBOOK.md)
- [Control, simulation and experiments](docs/CONTROL.md)
- [Storage, privacy and migration](docs/DATA.md)
- [Architecture, model evaluation and reproducibility](ARCHITECTURE.md)
- [Requirements](PRODUCT_REQUIREMENTS.md) · [Coverage and limitations](IMPLEMENTATION_STATUS.md) · [Test report](TEST_RESULTS.md)
- [Release checklist](docs/RELEASE.md)
