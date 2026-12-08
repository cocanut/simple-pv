# Installation

The Home Assistant Marketplace (formerly HACS) installs integrations from
public GitHub repositories.

## Install

1. Home Assistant: **Settings → Marketplace**.
2. Menu (⋮, top right) → **Custom repositories**.
3. Repository `https://github.com/cocanut/simple-pv`, type **Integration**, **Add**.
4. Open the repository in the list and select **Download**.
5. Restart Home Assistant.
6. **Settings → Devices & services → Add integration**, search for "SimplePV".

## Setup wizard

**Step 1, battery and grid:** state of charge, total capacity, discharge limit, charging and discharging power, grid import and export power, and the
household consumption.

Choose the state of charge sensor **as the inverter reports it**, not a
template that already subtracts a reserve. *Total capacity* is the capacity
this sensor refers to (for example 10.24 kWh for four Growatt ARK modules).
*Discharge limit* is the state of charge at which the inverter stops
discharging in daily use, including any emergency reserve. Example Growatt
ARK: the BMS always keeps 10 % (depth of discharge 90 %); with a 9 % emergency
reserve on top, enter 19 %. Only the energy above it is usable.

The consumption sensor must **not** contain loads that only run on surplus
(immersion heater, electric heater switched by surplus). Otherwise they distort
the learned load profile. Appliances like dishwashers belong in it.

**Step 2, PV forecast:** the median forecast is required.

> **Tip:** The [Solcast](https://github.com/BJReplay/ha-solcast-solar)
> integration gives the best results. It provides a low (P10) and high (P90)
> forecast in addition to the median, in 30-minute steps for 7 days. Select its
> "forecast today" sensor; the other days and the P10/P90 values are found
> automatically. Forecast.Solar and other integrations that feed the energy
> dashboard work too, with the median only.

You can select separate P10 and P90 sensors if another source provides them.
Leave both empty with Solcast. The fields only list sensors of Solcast,
Forecast.Solar and Open-Meteo Solar Forecast.

## Change the setup later

**Settings → Devices & services → SimplePV → Configure** shows the wizard again
with the current answers. Saving reloads the integration. All settings on the
device pages are kept across restarts and updates; they are only lost when
you delete the integration.

## What you get

Two devices:

| Device | Entities |
| --- | --- |
| *SimplePV battery* | Full at, Empty at (at the current power) |
| *SimplePV forecast* | Reserve today, Reserve tomorrow, Battery surely full, Battery full tomorrow, State of charge forecast (current state of charge, with the 30-minute curve as attribute), Inputs (diagnostic) |

## Settings

All settings are number or select entities on the device pages. They take
effect at once and survive restarts. See [settings.md](settings.md) for every
setting with its default, unit and effect.

## When an input fails

If an input sensor is missing, unknown, unavailable, not a number or out of
range, only the values that depend on it become *unknown*. The diagnostic
sensor **Inputs** then shows *problem* and names the entity in its attribute.
Everything else keeps working. If the PV forecast disappears, the last good
forecast is used for up to one hour.

## Battery forecast card

The integration brings its own dashboard card, no extra installation needed.
Edit a dashboard → **Add card** → search for **Battery forecast (SimplePV)**.

```yaml
type: custom:simple-pv-forecast-card
days: 2              # optional, days ahead (1 to 7, up to the forecast's end)
title: Battery       # optional, empty string hides the title
```

All options are also in the visual card editor. The card never shows more
than the forecast provides (Solcast 7 days, Forecast.Solar 2 days). The older
option `hours` still works; `days` wins if both are set.

With P10 and P90 (Solcast) it shows the range from the cautious (P10) to the
optimistic case (P90), otherwise the expected state of charge (P50). The load
factor per curve is a setting. The red dashed line is the discharge limit.

## Updates

Each test version is published as a GitHub release. It appears under
**Settings → Updates**. Install it and restart Home Assistant.

## Manual installation

Copy `custom_components/simple_pv` to `/config/custom_components/simple_pv` and
restart Home Assistant. To update, replace the folder and restart again.

## Removal

Delete the integration under **Settings → Devices & services**, remove it in the
Marketplace (or delete the folder) and restart.
