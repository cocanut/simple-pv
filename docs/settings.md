# Settings

All settings are entities on the device pages (**Settings → Devices &
services → SimplePV**). Changes take effect at once and survive restarts.

## Battery

Device *SimplePV battery*.

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Total capacity | from the wizard | kWh | Capacity the state of charge refers to (100 %). Converts the state of charge into energy for every calculation. Also under "Configure". |
| Charging efficiency | 95 | % | Share of the charging energy that ends up in the battery. Lower values make the battery fill more slowly in the forecast. |
| Discharging efficiency | 95 | % | Share of the stored energy that reaches the house when discharging. Lower values make the battery empty faster in the forecast. |
| Max charging power | 5 | kW | Highest power the battery can take. PV surplus above it cannot be stored: it is free for loads or exported. |
| Max discharging power | 5 | kW | Highest power the battery can deliver. Consumption above it comes from the grid and does not drain the battery further. |
| Emergency discharge limit | from the wizard (0) | % | State of charge (of the total capacity) at which the inverter stops discharging in daily use, including any emergency reserve. Example Growatt ARK: the BMS always keeps 10 %, with a 9 % emergency reserve on top enter 19 %. The battery never drops below this in the forecast. "Empty at" and the appliance traffic light count only the energy above it. Also under "Configure". Called "Discharge limit" before 0.6.0. |
| Discharge limit | from the wizard (0) | % | State of charge the battery always keeps (Growatt ARK: 10 %). At most the emergency discharge limit. Base of the sensor *Usable state of charge*, and the card shows the area between the two limits. Also under "Configure". |

The sensor *Usable state of charge* (device *SimplePV battery*) is the state
of charge without the part below the discharge limit:
(SoC − discharge limit) ÷ (100 − discharge limit) × 100, at least 0 %.
With 10 % it is (SoC − 10) × 10/9.

## Forecast and surplus control

Device *SimplePV forecast*. These settings decide how cautiously the
integration plans.

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Max. PV power | from the wizard (10) | kW | Highest power of the PV system. Top of the card's kW axis unless the card sets its own maximum. Also under "Configure". |
| Quantile for the control | P10 | – | PV forecast used for "Reserve today": P10 (cautious, 9 of 10 days produce more), P50 (expected) or P90 (optimistic). Without P10/P90 in the source, P50 is used. |
| Load factor control | 1.25 | – | The learned load profile is multiplied by this for "Reserve today" and "Reserve tomorrow". Higher means more cautious. |
| Reserve buffer | 1.0 | kWh | "Battery surely full" switches on when "Reserve today" reaches this value. Surplus control then also uses the battery's charging power for loads. |
| Reserve hysteresis | 0.5 | kWh | "Battery surely full" switches off only when the reserve falls below buffer minus hysteresis. Stops loads from switching on and off when the reserve hovers around the buffer. 0 switches it off. |
| Full from state of charge | 98 | % | From this state of charge the battery counts as full: "Battery surely full" is always on, and "Battery full tomorrow" uses this threshold. |
| Fallback load without profile | 500 | W | Expected household load for hours without a learned value, for example in the first days after setup. |
| Load factor curve P10 | 1.2 | – | Load factor for the cautious state-of-charge curve (shown with a P10/P90 forecast). |
| Load factor curve P50 | 1.0 | – | Load factor for the expected curve (shown when the forecast has no P10/P90). |
| Load factor curve P90 | 0.8 | – | Load factor for the optimistic curve (shown with a P10/P90 forecast). |

## Fixed in this version

| Value | Setting | Why fixed |
| --- | --- | --- |
| Load profile period | 14 days, hourly means | Long enough to average out single days, short enough to follow the season. |
| "Battery surely full" delay | on after 5 min, off after 2 min | Ignores short forecast jumps. |
| Forecast hold | 1 hour | Bridges restarts of the forecast integration. |

## Planned

These come with the surplus control and the appliance traffic light. Each
load gets its own device with these settings.

**Surplus loads** (run only on PV surplus, for example immersion heater,
electric heater):

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Operating mode | automatic | – | Automatic: switched by surplus. Manual: switched off once, then left alone. |
| Priority | order of creation | – | Higher priority is switched on first and off last. |
| Power | 2000 | W | Power the load draws. Switched on only if this much is free. |
| Switch-on buffer | 200 | W | Extra free power required before switching on. |
| Allowed battery discharge / grid import | 100 | W | Above this for 1 minute, the lowest-priority load is switched off at once. |
| Minimum runtime | 10 | min | A load stays on at least this long unless the battery is drained. |
| Minimum pause | 5 | min | A load stays off at least this long before it is switched on again. |
| Running threshold | 500 | W | Above this power the load counts as running. |

**Deferrable appliances** (start can wait for PV, for example dishwasher,
washing machine, dryer):

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Energy per run (start value) | 1.0 | kWh | Used until 3 runs are learned. |
| Duration per run (start value) | 150 | min | Used until 3 runs are learned. |
| Max wait | 1 | days | Waiting longer than this shows "switch on now" (blue). |
| Running threshold | 5 | W | Above this power a program counts as started. |
| Program end after quiet | 30 | min | A program ends after this long without power. |
| Quantile for the traffic light | P50 | – | PV forecast used for the traffic light. |
| Load factor traffic light | 1.25 | – | Load factor for the traffic light simulation. |

**Target loads** (an electric car or a large storage that must reach a charge
by a time) are an idea for later.
