# Installation

The Home Assistant Marketplace (formerly HACS) installs integrations from
public GitHub repositories.

## Install

1. Home Assistant: **Settings → Marketplace**.
2. Menu (⋮, top right) → **Custom repositories**.
3. Repository `https://github.com/cocanut/simple-pv`, type **Integration**, **Add**.
4. Open the repository in the list and select **Download**.
5. Restart Home Assistant.
6. **Settings → Devices & services → Add integration**, search for "OpenEMS".

## Setup wizard

**Step 1, battery and grid:** state of charge, usable capacity, charging and
discharging power, grid import and export power, and the household consumption.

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

## What you get

Two devices:

| Device | Entities |
| --- | --- |
| *OpenEMS battery* | Full at, Empty at (at current power) |
| *OpenEMS forecast* | Reserve today, Reserve tomorrow, Battery surely full, Battery full tomorrow, State of charge (with the 30-minute curve as attribute), Inputs (diagnostic) |

### Settings

All settings are on the device pages and survive restarts.

| Device | Setting | Default | Used for |
| --- | --- | --- | --- |
| battery | Usable capacity | from the wizard | all calculations |
| battery | Efficiency | 95 % | charging and discharging losses |
| battery | Max power | 5 kW | battery charging/discharging limit |
| battery | Emergency reserve | 10 % | lowest state of charge, "Empty at" |
| forecast | Quantile for the control | P10 | reserve today |
| forecast | Load factor control | 1.25 | reserve today and tomorrow |
| forecast | Reserve buffer | 1 kWh | "battery surely full" switches on above it, off below half |
| forecast | Full from state of charge | 98 % | "battery surely full" is always on from here |
| forecast | Fallback load without profile | 500 W | hours without learned load |
| forecast | Load factor curve P10 / P50 / P90 | 1.2 / 1.0 / 0.8 | state-of-charge curves |

### When an input fails

If an input sensor is unknown, unavailable, not a number or out of range, the
values depending on it become *unknown* and the diagnostic sensor **Inputs**
shows *problem* with the affected entity in its attribute. Everything else keeps
working. If the PV forecast disappears, the last good forecast is used for up to
one hour.

## Battery forecast card

The integration brings its own dashboard card, no extra installation needed.
Edit a dashboard → **Add card** → search for **Battery forecast (OpenEMS)**.

```yaml
type: custom:simple-pv-forecast-card
hours: 48            # optional, how far ahead to show
title: Battery       # optional, empty string hides the title
```

With P10 and P90 (Solcast) it shows the range from the cautious (P10) to the
optimistic case (P90), otherwise the expected state of charge (P50). The load
factor per curve is a setting. The red dashed line is the emergency reserve.

## Updates

Each test version is published as a GitHub release. It appears under
**Settings → Updates**. Install it and restart Home Assistant.

## Manual installation

Copy `custom_components/simple_pv` to `/config/custom_components/simple_pv` and
restart Home Assistant. To update, replace the folder and restart again.

## Removal

Delete the integration under **Settings → Devices & services**, remove it in the
Marketplace (or delete the folder) and restart.
