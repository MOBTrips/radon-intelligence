# Setup and operation

## Choosing sensors
Enable Advanced for protection inputs, schedules and operating limits. Configure each home separately through **Settings → Devices & services → Radon Intelligence → Configure**. Editing settings disarms control. Review commissioning and consent on each edit.

The wizard proposes active sensors with compatible concentration units. It groups by device registry identity where available. Confirm the primary measurement. Do not select maximum, pulse count, battery level, quality labels or duplicate devices. Manually review sources without registry identities. When a monitor moves or changes entity ID, update its mapping, record the event, and exclude incomparable history. A change in source mapping can invalidate cached history, predictions and models. Export first.

Each room has a name, floor, native averaging duration (hours), optional environmental overrides and an optional alert profile. Set 0 only for an instantaneous source. A device updating every ten minutes may still return a one-hour moving average. Use 24 for a one-day source. Shorter rolling windows are omitted. A mean of rolling readings is a smoothed description of reported values. It does not recover the original raw measurements. Comparisons of unlike windows need particular care. Display units apply to the whole entry. Auto follows the first monitor. Internal thresholds, reports and the administrative API use pCi/L. One pCi/L equals 37 Bq/m³.

Inputs selected in the environment step apply to the building. A floor can override defaults and an individual room can override that floor for model inputs. Use Home Assistant entity IDs. For example, in the floor input field enter

```json
{"Lower":{"co2":"sensor.lower_co2","temperature":"sensor.lower_temperature"}}
```

For the room inputs field enter

```json
{"occupancy":"binary_sensor.study_occupied","humidity":"sensor.study_humidity"}
```

For additional shared inputs enter

```json
{"soil_moisture":"sensor.soil_water","opening":"binary_sensor.entry","alternate_temperature":"sensor.outdoor_probe"}
```

Available analysis keys include co2, humidity, temperature, pressure, voc, outside_temperature, alternate_temperature, outside_humidity, dew_point, wind, gust, direction, barometer, rain, soil_moisture, soil_temperature, airflow, rpm, hvac_temperature, hvac_humidity, power, aqi, pm25, pm10, ozone, pollen, smoke, occupancy, opening, heating, cooling, fan, runtime, ventilation, intake, exhaust, energy and hvac_mode. Use explicit equipment and protection selectors for controls. Shared protection inputs drive the controller. A room override does not change whole-building interlocks.

Temperatures accept Celsius, Fahrenheit or Kelvin. Other supported inputs include % RH, ppm CO₂, common pressure units including psi and inHg, wind speed in mph, knots, km/h or m/s, power W/kW and airflow CFM, m³/h, m³/s or L/s. Use consistent native units for optional VOC, soil, direction, ozone and pollen readings. Never interpret barometric or duct pressure as pressure across a foundation. Missing readings stay missing. Source freshness uses Home Assistant report time and cannot detect a device continually retransmitting an old measurement. Power and blower feedback have a five-minute maximum age while armed.

## Alerts and exposure
| Profile | Watch | Elevated | High |
|---|---|---|---|
| More sensitive | 1.5 for 2 h | 2 for 1 h | 4 immediately |
| Standard | 2 for 3 h | 3 for 2 h | 4 immediately |
| Less sensitive | 3 for 6 h | 3.5 for 3 h | 4 immediately |

All entries above are pCi/L. Custom levels must increase and High cannot exceed 4. Default recovery requires one continuous hour below the active threshold minus 0.2. Escalations apply immediately once their dwell time passes. Default repeat intervals are 24, 12 and 6 hours. A gap interrupts dwell and preserves the last alert. A monitor returning below threshold must still complete recovery. Forecast advisories and unusual rises are separate. Profile values are user preferences, not a testing protocol.

Choose an occupancy binary sensor or schedule. A configured occupancy signal takes precedence over the optional local sleep interval. Missing occupancy remains unknown. Estimates use up to 30 days of recorded hourly samples. A daily rolling instrument cannot establish occupied-hour exposure. Sleep estimates require a configured interval. They are room-level concentrations, not an individual's dose or medical risk.

## Devices and entity reference
The entity registry assigns actual IDs. Search Settings → Devices & services → Entities by the **Radon Intelligence** label and the home device. The registry retains user renames. Diagnostic entities are generally disabled until enabled in their entity settings.

| Device | Default readings | Optional or conditional |
|---|---|---|
| Room | Measured status, 24h, 7d, 30d, 90d means, five forecast sensors | 3h, 6h, 12h, 365d, since install, coverage fractions, age in seconds, recorded hours, rate, occupied mean, historical and live errors |
| Room flags | Measured alert, forecast advisory, sustained watch, rising, baseline shift, unusual rise | Missing current data keeps the last measured latch |
| Floor and home | Highest reading, room name, peak forecast, reporting count, shared rise | Covers reporting instruments only |
| Intelligence | Learning, storage warning, relearn, disarm and stop experiment, generate report | Combined database bytes and latest automatic backup size |
| Ventilation | Mode, reason, block reason, override, demand, measured and forecast demand, permission, external readiness, power detected, controller armed, experiment active, evidence of lower readings | Suggested duration only for a supported matched duration within the configured limit |

The panel provides five forecast horizons, prediction ranges when available, measured comparisons, occupancy, associations, storage, report history and supervision. Use the date controls or drag the history plot. Shift-scroll zooms. CSV exports the selected hourly range. A shaded region means recorded power exceeded the threshold. The chart's overlaid variable uses a separate scale.

## Dashboard cards, reports and Assist
Use the card picker or copy a sample from `dashboards/radon.yaml`. Choose Overview, Monitor, Forecast, Exposure, Ventilation, Environment, Accuracy, Intelligence, Comparison or Compact. For multiple homes select the config entry ID. For individual rooms use the original monitor ID. Example:

```yaml
type: custom:radon-intelligence-card
mode: Forecast
monitor: sensor.study_radon
```

Local weekly, monthly, event and experiment reports are enabled by default. Optional morning and evening hours use the Home Assistant time zone. Daily is at 20:00, weekly Sunday at 09:00, monthly on the first at 09:00. Timers require a running instance. In Intelligence ask about forecasts, accuracy, associations, the ERV or overnight readings. Answers use local keyword matching. For optional English Assist phrases copy `dashboards/assist-sentences.yaml` into `custom_sentences/en/radon.yaml` and reload the conversation integration. The read-only intent gives a summary across configured homes. Only expose it where authorized.

Install optional blueprints from the source package in `blueprints/automation/radon_intelligence/`. Reload automations, then create an automation from each desired blueprint. Select a single entry and explicit destinations. Apply the feature label and an air quality category. Avoid duplicate persistent notifications. Notice events carry entry_id, kind and message. Report events carry entry_id, kind and text. A destination may receive private room names. No destinations are selected automatically.

## Troubleshooting
If a sensor is missing, check its unit, state, area, registry, reporting interval and Recorder inclusion. A long-term statistic requires a supported numeric source. If no history is available forecasts initially hold the last reading. If the panel is missing check administrator access and reload the browser. Check the Settings view and integration diagnostics before resetting data. Review storage pressure, unavailable sources and model sample counts first.
