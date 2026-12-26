# Ventilation commissioning and rollback

## Ownership
Every setup and reload begins in **Monitor Only**. This mode makes no physical calls. The external readiness signal defaults off. To enable it, explicitly select delegation to an external automation during equipment commissioning. That setting disables all native starts and trials. A delegated readiness signal can resume automatically after reload once its prerequisites are satisfied. The disarm button suppresses delegation for the current session. Disable delegation in the configuration before returning to an old controller. The separate demand signal can be true when ventilation is blocked. Never bind raw demand directly to a switch. External readiness cannot enforce runtime, physical protections or process failures in another automation.

Use only one owner. Observe an existing installation first. Save and disable conflicting automations before deliberately handing over a discretionary target. Do not delete them. A conflict input must reliably be on whenever another controller owns the equipment. Native control requires an explicit administrator action, an off switch with a stable registry identity, no duplicate target, confirmed equipment commissioning and available protection signals. Editing configuration or restarting returns to observation. Disarm first, then independently check the equipment before restoring another owner. A restart with an interrupted run raises a hold and does not blindly switch anything.

## Before selecting any switch
Have a qualified installer confirm balanced supply and exhaust, suitable switching method, minimum on/off times, permitted temperatures, manufacturer limits, combustion-air safety and any minimum building ventilation. Use independent hardware safeguards and an independent way to stop equipment. Do not connect a dedicated radon system, combustion appliance or required continuous system. Selection checks can reject obvious names but cannot infer the actual wiring.

For return-to-return installations verify the physical blower interlock. HVAC airflow is a secondary diagnostic. Absence of monitoring never establishes safety. Confirm fireplace and combustion restrictions with a qualified professional. [Building America fireplace guidance](https://basc.pnnl.gov/resource-guides/fireplaces-and-wood-stoves-have-proper-ventilation)

## Operating modes
| Mode | Meaning |
|---|---|
| Monitor Only | Observe and calculate requests, no native actuation |
| Off | Suppress new requests and disarm |
| Auto | Allow measured and configured ventilation requests |
| Predictive Auto | Also allow forecasts with live and historical support and favorable matched evidence |
| Manual On | A user request that still respects interlocks and maximum runtime |
| Vacation | Suppress operation and continue observation |
| Experiment | Authorize one bounded run from the experiment screen |
| Maintenance | Inhibit native starts. Physically isolate equipment before servicing |

Disarming may request shutdown of a run started by this integration. It does not turn off an externally started system. An unrecognized switch change relinquishes ownership. Check actual state before rearming. For a network outage or failed switch call use independent controls. Software timers cannot enforce hard physical deadlines when a host is offline.

## Decision rules
The default ventilation target is 1.65 pCi/L with a ±0.15 band, independent of measured alerts. CO₂ uses a 650 ppm target and ±50 ppm band. Optional demands include drying, favorable weather, minimum schedule and pre-occupancy with supporting evidence. Priority controls the order of displayed active reasons. Any active eligible demand can request ventilation. Safety blocks outrank all demands, including minimum schedule and Manual On. This is not a code-compliance ventilation scheduler.

An AQI over 50 blocks requests until 45 or lower by default. Pollutants use their configured cutoffs. Smoke, conflict, fireplace, fault and lockout inputs block when active or unknown. Missing radon, required power, blower, AQI or moisture inputs block commissioned control. Outdoor moisture gain defaults to 1.5 g/m³, tightening to zero at 60% indoor RH. Default dew point ceiling is 12.8 °C, weather restriction range 0–35 °C. Rain and specified wet weather block operation. These are illustrative settings, not manufacturer specifications. Ambient sensors cannot detect actual duct condensation.

Minimum runtime yields to protection stops and cancellation. A maximum run or failed feedback creates a hold. A rolling start count and daily budget include recorded native runs. The controller reserves the maximum run against the remaining budget. A commissioned controller waits through minimum off time on startup. Never use another owner to bypass a hold.

## Reviewing the demand target
For an instrument with at most one hour of averaging, the panel compares the current upper demand threshold with a target 0.1 pCi/L lower. It uses non-overlapping three-hour snapshots that start below watch, with at least 240 complete pairs and 20 later watch readings. A suggestion to review requires five or more extra flags followed by a watch reading and at least half of the extra flags followed by watch. This is a screening rule. It does not simulate equipment, revise the measured alert settings or change a controller target.

## Simulation and trials
Replay computes historical hourly demand, blocked hours and differences from hours with measured power. Missing contacts and missing records limit interpretation. It does not reconstruct precise switch duty cycles or alternate radon outcomes. Monitor Only also lets you compare live demand and actual power.

A supervised trial requires an idle target, no existing demand, satisfied safeguards, and an individually confirmed duration within commissioned limits. Choose the research question and inspect current conditions. Trials do not turn ventilation off deliberately to raise concentrations. A new demand or restriction interrupts the test. Cancellation is available from Ventilation and the stop button. The event record includes sampled conditions, changes and an inconclusive single-run finding. Use the resulting history for longer comparisons. Do not infer a causal effect from a single run. A run without power confirmation is a fault to investigate.
