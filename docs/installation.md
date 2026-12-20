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

**Step 1, battery and grid:** state of charge, total capacity, emergency discharge limit, discharge limit, charging and discharging power, grid import and export power, and the
household consumption.

Choose the state of charge sensor **as the inverter reports it**, not a
template that already subtracts a reserve. *Total capacity* is the capacity
this sensor refers to (for example 10.24 kWh for four Growatt ARK modules).
*Emergency discharge limit* is the state of charge at which the inverter
stops discharging in daily use, including any emergency reserve. Example
Growatt ARK: the BMS always keeps 10 % (depth of discharge 90 %); with a 9 %
emergency reserve on top, enter 19 %. Only the energy above it is used in the
forecast. *Discharge limit* is what the BMS always keeps (Growatt ARK: 10 %);
it must not be above the emergency discharge limit. Both start at 0 %.

The consumption sensor must **not** contain loads that only run on surplus
(immersion heater, electric heater switched by surplus). Otherwise they distort
the learned load profile. Appliances like dishwashers belong in it.

**Step 2, PV forecast:** the median forecast is required.

> **Tip:** The [Solcast](https://github.com/BJReplay/ha-solcast-solar)
> integration gives the best results. It provides a low (P10) and high (P90)
> forecast in addition to the median, in 30-minute steps for 7 days. Select its
> "forecast today" sensor; the other days and the P10/P90 values are found
> automatically. Any other Solcast sensor works as well: SimplePV reads the
> 30-minute forecast from the sensors of the same Solcast entry. Forecast.Solar
> and other integrations that feed the energy dashboard work too, with the
> median only. The diagnostic sensor "Inputs" shows the hint `no_quantiles`
> when the forecast has no P10/P90.

You can select separate P10 and P90 sensors if another source provides them.
Leave both empty with Solcast. The fields only list sensors of Solcast,
Forecast.Solar and Open-Meteo Solar Forecast.

*Max. PV power* is the highest power of your PV system. *PV power
(measured)* is optional: a sensor with the current PV power (W or kW), for
example from the inverter. The card shows its history in the look back;
without it the look back shows only the battery.

## Change the setup later

**Settings → Devices & services → SimplePV → Configure** shows the wizard again
with the current answers. Saving reloads the integration. All settings on the
device pages are kept across restarts and updates; they are only lost when
you delete the integration.

## What you get

Three devices, plus one per surplus load. Entity IDs start with `simplepv_`, e.g. `sensor.simplepv_battery_usable_state_of_charge`:

| Device | Entities |
| --- | --- |
| *Battery* | Full at, Empty at (at the current power), Usable state of charge |
| *Forecast* | Reserve today, Reserve tomorrow, Battery surely full, Battery full tomorrow, State of charge forecast (current state of charge; the 30-minute curves and PV forecast as attribute), Inputs (diagnostic) |
| *Surplus* | Free power, and the central settings of the surplus control |
| one per surplus load | Mode, Priority, Rated power, Learn rated power, Running threshold, Minimum run time, Minimum pause, Switch-on recommendation, Reason |

## Surplus loads

Devices that should run on PV surplus (immersion heater, electric heater)
are added one by one with **Settings → Devices & services → SimplePV → Add
surplus load**:

1. Give the load a name, choose its switch and, if there is one, its power
   sensor. Without a power sensor SimplePV counts the rated power while the
   switch is on.
2. Check priority (1 = most important) and rated power. With a power sensor
   the rated power is learned while the load runs.
3. Leave the mode on **Manual** at first. SimplePV then only shows a
   recommendation and a reason and never switches, so it can run next to
   another control. Switch the mode to **Automatic** on the load's device
   page once the other control is off.

Adding, renaming or removing a load reloads the integration; changing a
load's values does not. The central values (buffer, delays, limits,
prioritization) are on the device *Surplus*. See
[settings.md](settings.md#surplus-control).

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
All options are in the visual card editor: title, days back, days ahead,
then a section for
the battery and one for photovoltaics. Each section has a main switch, a
colour for all its curves (Home Assistant's colour list) and a switch per
curve; switches for P10 and P90 only appear when the forecast provides them.
All curves are thin lines: P10 solid, P50 dashed, P90 dotted. The editor
calls them "Forecast cautious (90% certainty)", "medium (50% certainty)" and
"optimistic (10% certainty)": with 90 % certainty there will be at least the
cautious value. For PV these are the forecast's own quantiles; the battery
curves are scenarios calculated from them, so there the certainty is only
approximate. The legend shows "Battery (%)" and "Photovoltaics (kW)"; the
tooltip names each curve, for example "Battery, cautious". The legend always
lists battery, PV and the emergency reserve (if the integration has one);
what is not drawn is shown in grey (text and symbol). Click or tap an entry to hide or show its
curves, like the section switch in the settings. This applies to the
current view only: the card settings stay unchanged, and reloading the page
shows the card as configured.

```yaml
type: custom:simple-pv-forecast-card
title: Strom Prognose  # empty or missing: no title, like other HA cards
history:           # look back ("Rückschau"), days and hours; 0: no look back
  days: 0
  hours: 12
forecast:           # look ahead ("Vorschau"), days and hours (never more
  days: 2           # than the forecast); at most 30 days each
  hours: 0
show_battery: true  # battery section: state of charge in %
battery_color: green  # HA colour name or any CSS colour
show_p10: true      # forecast cautious (90% certainty), area 90 % opaque
show_p50: true      # forecast medium (50% certainty), area 50 % opaque
show_p90: true      # forecast optimistic (10% certainty), area 10 % opaque
soc_basis: usable   # real: state of charge of the inverter; usable: the
                    # sensor "Usable state of charge" (curves and area converted)
show_reserve: false # emergency reserve: area between discharge limit and
                    # emergency discharge limit (only if the first is lower)
reserve_color: yellow # emergency reserve colour; HA colour name or any CSS colour
y_min:              # 0 to 99 %; empty: automatic (see below)
y_max: 100          # 1 to 100 %; empty: automatic
show_pv: false      # PV section: PV forecast in kW (P10 solid, P50 dashed,
                    # P90 dotted)
pv_color: orange    # HA colour name or any CSS colour
show_pv_p10: false
show_pv_p50: true
show_pv_p90: false
pv_y_min: 0         # kW; empty: automatic
pv_y_max: 10        # kW; empty: automatic
```

All options are optional. The values above are the defaults (since 0.8.4).
A new card gets the title, a maximum of 100 % and 0 kW to the integration's
"Max. PV power" filled in. **Restore defaults** at the bottom of the card
editor sets all of this again; title, entity and the Layout tab stay. Clear
a field to drop the title or to let the axis scale itself. The automatic
battery minimum is 0 %, or the top of the emergency reserve while the
reserve is hidden (in the settings or the legend); as soon as a battery
curve shown goes below that top, it is 0 % again, so the whole range is
visible. The automatic maximum goes up in steps of 20 to 100 %, the kW axis
from 0 kW with a little room above the highest value shown. With
`soc_basis: usable` but no discharge limit set, the curves show the real
state of charge.

**Look back and now:** a red dashed vertical line marks now. Left of it
the card shows the measured values of the *look back*: the state of
charge sensor and, if set, the PV power sensor, as solid lines in the
colour of their section (in the tooltip: "Battery, measured"). They come
from Home Assistant's history, so they reach back at most as far as the
recorder keeps data (10 days by default). Look back and look ahead cannot
both be 0. The older options `history_days` and `days` still work; the
editor turns them into the two duration fields when you save.

The battery is drawn as areas without lines, a fan: the measured state of
charge opaque, the cautious forecast 90 %, medium 50 % and optimistic 10 %
opaque. Each area reaches down to the next lower curve that is on, the
lowest down to the top of the emergency reserve (also while the reserve is
hidden), so each band has exactly its opacity and the colours never mix.
The PV curves are lines without an area. The chart has no grid lines, only
ticks on the axes and thin grey lines at midnight. The
PV axis is on the right, or on the left when the battery section is off. If
a minimum is not below its maximum, the editor warns and the card scales
that axis automatically. By default the card takes the height it needs
(Layout tab: rows "auto"). Choose a number of rows in the card's Layout tab
(sections view) and the chart fills the card. All curves are drawn smooth;
the measured look back is averaged over 30 minutes for that (less towards
now, so it does not lag). At now, measured and forecast curves meet in the
current state of charge (and PV power) of the sensors. The PV lines
lie in front of the battery areas, and the now line is labelled "Now". The older
option `hours` still works; `days` wins if both are set.

Hover (or tap) for a tooltip with all values at that time. Drag across the
chart to zoom in, double-click to zoom out again. The zoom stays while new
forecasts arrive.

The curves are state of charge simulations with the load factor per curve
(a setting). The chart uses [uPlot](https://github.com/leeoniya/uPlot)
(MIT license), shipped with the integration.

## Updates

Each test version is published as a GitHub release. It appears under
**Settings → Updates**. Install it and restart Home Assistant.

## Manual installation

Copy `custom_components/simple_pv` to `/config/custom_components/simple_pv` and
restart Home Assistant. To update, replace the folder and restart again.

## Removal

Delete the integration under **Settings → Devices & services**, remove it in the
Marketplace (or delete the folder) and restart.
