# Changelog

## 0.9.1

Card:

- In the card picker the card is called *SimplePV*; the description follows
  the language (German: *Ladezustand- und PV-Prognose*)

## 0.9.0

Learning archive, phase 1 of the learning forecast (concept of 20 Dec 2026).
SimplePV now collects what it needs to learn better PV and consumption
forecasts later. Nothing is learned yet and the control works as before.

- New file `/config/.storage/simple_pv/archive.db`, apart from the HA
  database and part of every backup. Only changes are stored: about
  10 to 30 MB a year, kept for 5 years (setting *Lerndaten aufbewahren*)
- PV forecast: every new snapshot with its time, 30-minute slots for 48 h
  (P10/P50/P90) and day sums from day 3; with Solcast also the undamped
  values
- SimplePV's own state of charge forecast every full hour
- Measured PV per 30 minutes (needs *PV-Leistung (gemessen)*), marked when
  curtailed (full battery at the feed-in limit, or PV at its maximum), when
  the sensor failed or when the modules are probably covered with snow
- New setting *Einspeisegrenze* under "Configure", step PV forecast:
  empty = no limit, 0 = zero feed-in
- New step *Lerndaten* under "Configure", all optional: weather entity
  (hourly forecast for 48 h), Bright Sky (DWD, Germany only: radiation,
  sunshine, visibility), residents, guests from FRITZ!Box Wi-Fi devices
- New device *Lernen* (Learning): *Lerndaten mitschreiben* (on), *Abwesend*,
  *Bewohner zuhause*, *Gäste geschätzt*, *Gäste*, *Gäste tatsächlich* (enter
  the real number; a hint asks at most once a day), archive size and
  entries per category
- During a Home Assistant backup the archive waits and writes afterwards

## 0.8.9

Card:

- The red *Jetzt* (now) line moves on while the page stays open; it stayed
  where the chart was first drawn

Integration:

- The devices are named *Batterie*, *Prognose* and *Überschuss* (English:
  Battery, Forecast, Surplus) without "SimplePV" in front. Entity IDs do
  not change, also not for new installs

## 0.8.8

Card:

- After a reload the chart sometimes showed only the last hour instead of
  the whole look back, until it was drawn again (e.g. by a legend tap). The
  history arrives after the first draw; the time axis now follows the new
  data unless you zoomed in

## 0.8.7

Card:

- *Rückschau* and *Vorschau* (look back, look ahead) are duration fields
  with days and hours, like the delay in automations. Defaults: 0 days
  12 hours back, 2 days 0 hours ahead
- Older cards keep their days; the editor shows them as durations and saves
  the new fields

## 0.8.6

Card fixes:

- Measured and forecast curves meet at now: both use the current state of
  charge (and the measured PV power) from Home Assistant, no jump any more
- No gap after now when the forecast was calculated shortly before a
  5-minute step of the look back
- Smoothing no longer lags at the ends: the window shrinks towards now
- Values that changed after the last history fetch (every 5 minutes) are
  used right away

## 0.8.5

Fix:

- State of charge forecast: each point now holds the state of charge at its
  time. Before, the end of a 30-minute slot was shown at its start, so the
  curve ran up to 30 minutes ahead (at 11:55 the 12:00 point already showed
  the state of charge of 12:30). The curve now starts at the current state of
  charge.

## 0.8.4

Card:

- PV lines in front of the battery areas again
- Legend: a hidden entry is grey (text and symbol), no longer struck through
- New card defaults: two days ahead, all three battery forecasts on
- Day lines stay solid next to a dashed PV line

## 0.8.3

Card:

- No grid lines; only the axis ticks and thin grey lines at midnight
- Battery as a fan of areas without lines: measured opaque, cautious 90 %,
  medium 50 %, optimistic 10 % opaque, each down to the next lower curve
- Automatic battery minimum: 0 %, or the top of the emergency reserve while
  it is hidden, back to 0 % when a curve goes below it
- The legend always lists battery, PV and reserve; what is off is greyed
  out and can be shown with a tap (for the view only)
- New card defaults: PV off, reserve off and yellow, battery minimum empty
- "Restore defaults" button at the bottom of the card editor

After the update: to get the automatic minimum on an existing card, clear
*Y-axis minimum* or press *Restore defaults*.

## 0.8.2

Card:

- Smooth curves for battery and PV, forecast and measured (the look back is
  averaged over 30 minutes)
- PV curves lie behind the battery curves and areas; the tooltip still
  lists the battery first
- The red now line is labelled "Jetzt" ("Now")
- Height: rows chosen in the card's Layout tab make the chart fill the card;
  "auto" (default) keeps the height it needs

## 0.8.1

Card:

- Click or tap a legend entry ("Battery (%)", "Photovoltaics (kW)",
  "Emergency reserve") to hide or show its curves, like in Home
  Assistant's statistics graphs. Hidden entries are greyed out; the card
  settings are not changed
- The battery area stops at the top of the emergency reserve also while the
  reserve is hidden

## 0.8.0

After the update: add **PV power (measured)** under **Configure**, step PV
forecast (optional), so the card can show the PV look back.

- New optional field *PV power (measured)* in the wizard and in "Configure"
- Card: *Days back* (default 1) and *Days ahead* (default 3), both number
  fields from 0. Left of a red dashed "now" line the card shows the
  measured state of charge and PV power from Home Assistant's history,
  solid, in the colour of their section; the battery with an area
- Card: the battery area stops at the top of the emergency reserve, so the
  colours no longer mix

## 0.7.2

Card:

- Legend: "Battery (%)" and "Photovoltaics (kW)", without P10/P50/P90
- Curve names in the editor: "Forecast cautious (90% certainty)", "medium
  (50% certainty)", "optimistic (10% certainty)"; the tooltip says for
  example "Battery, cautious"
- Wider dashes (P50) and dots further apart (P90)

## 0.7.1

Card:

- Fixed: the card could stay empty until the page was reloaded. It is now
  drawn again when the dashboard shows it again (view or tab change, edit
  mode), and a slower earlier update can no longer replace a newer one
- An empty title shows no header, like Home Assistant's own cards. New
  cards get "Strom Prognose" / "Power forecast" filled in. A card that never
  saved a title now shows none: enter one in the editor
- Lines: P10 solid, P50 dashed, P90 dotted (battery and PV)
- Battery: area under the most conservative curve that is switched on; PV:
  no areas
- "Emergency reserve colour", teal by default
- Empty y-axis limits scale automatically (battery and PV). New cards get
  0 to 100 % and 0 kW to the max. PV power filled in. Before, an empty PV
  maximum meant the max. PV power

## 0.7.0

Surplus control. Nothing changes for existing setups until you add a load.

- **Add surplus load** (Settings → Devices & services → SimplePV): switch,
  optional power sensor, priority, rated power, mode. Each load gets its own
  device with its settings, *Switch-on recommendation* and *Reason*
- New loads start in mode *Manual*: SimplePV only recommends and never
  switches. In mode *Automatic* it switches by the rules of the YAML package
  `pv_ueberschuss_steuerung` (buffer 200 W, on after 3 min, off at battery
  discharge or grid import above 100 W for 1 min, off below 50 W free power
  for 3 min, one switching per minute, all automatic loads off at sunset)
- Prioritization *Strict* (default) or *Smart* (a smaller load may go first
  after 5 minutes)
- Without a power sensor the rated power counts while the switch is on; with
  one the rated power is learned while the load runs
- New device *SimplePV surplus control* with *Free power* and the central
  settings
- "Battery surely full" compares the state of charge limit (98 %) with the
  usable state of charge when a discharge limit is set
- Clearer descriptions of the grid and battery power fields in the wizard

## 0.6.2

- Card defaults for new cards: 3 days; battery green on the usable state of
  charge with cautious and realistic forecast; emergency reserve yellow; PV
  orange with the realistic forecast only. Existing cards keep their settings
- Card names: "Forecast cautious 10%", "realistic 50%", "optimistic 90%";
  the area switch is called "Emergency reserve"

## 0.6.1

- New setting *Max. PV power* (wizard and "Configure", step PV forecast, and
  on the device *SimplePV forecast*), 10 kW by default; existing setups get
  10 kW
- Card, photovoltaics: y-axis minimum (default 0 kW) and maximum (default:
  max. PV power), with the same warning as the battery axis. The kW axis no
  longer scales itself

## 0.6.0

After the update: set **Discharge limit** on the device *SimplePV battery*
(Growatt ARK: 10 %). The former "Discharge limit" is now called **Emergency
discharge limit** and keeps its value.

- New setting *Discharge limit*: what the BMS always keeps; at most the
  emergency discharge limit (wizard, "Configure" and device page). Both
  limits start at 0 % in the wizard
- New sensor *Usable state of charge*: state of charge without the part
  below the discharge limit
- Card: area between discharge limit and emergency discharge limit (switch
  and colour, default yellow) instead of the dashed line
- Card: curves can refer to the real or to the usable state of charge
- Card: title in Home Assistant's card header, default "Power forecast"
  ("Strom Prognose"); the left axis has the battery colour
- Card: HA colour names no longer turn into bright CSS colours when the theme
  answers late (for example "lime")

## 0.5.1

- Forecast: the same Solcast sensor can be chosen for P10, P50 and P90; the
  P10 and P90 sources now give their own P10/P90 values (before, all three PV
  curves showed P50)
- Card editor: colours are picked from Home Assistant's colour list (the
  colour field did not react to the mouse on desktop). Colours set in 0.5.0
  and CSS colours in YAML keep working
- Card: all curves are thin solid lines, PV included

## 0.5.0

- Forecast: any Solcast sensor works; the 30-minute forecast with P10/P90 is
  read from all sensors of the same Solcast entry (before, a sensor without
  `detailedForecast`, such as "remaining today", gave P50 only)
- Diagnostic sensor "Inputs": new attribute `hints` with `no_quantiles` when
  the forecast has no P10/P90 (state stays ok)
- Card editor in sections: title (default "Battery"), days, battery (main
  switch, colour, P10/P50/P90, discharge limit, y-axis) and photovoltaics
  (main switch, colour, P10/P50/P90 in kW); no entity picker
- Curves: one = line, two = lines with area between, three = lines with area
  P10 to P90; the same for PV. The kW axis moves left without battery
- The card takes the height it needs (no more overlap); zoom hint removed

## 0.4.0

- Battery forecast card rebuilt on [uPlot](https://github.com/leeoniya/uPlot)
  (MIT, shipped in `frontend/vendor`, no build step)
- Switches in the visual editor for the P10, P50 and P90 curves, the P10–P90
  area, the discharge limit and the PV forecast; only for what the forecast
  provides
- PV forecast in kW on a right axis, tooltip with all values, drag to zoom
  (double-click resets; the zoom survives forecast updates)
- Y-axis minimum (0–99 %) and maximum (1–100 %)
- The state of charge forecast now carries P50 also with Solcast, and the PV
  forecast per slot (`pv_p10`, `pv_p50`, `pv_p90` in kW) in its `forecast`
  attribute

## 0.3.3

- Battery forecast card: new option **days** (1 to 7, default 2) in the
  visual card editor, together with title and entity. The card ends at the
  end of the forecast if it is shorter. `hours` still works
- Card tests with Node (no extra dependencies) in the CI

## 0.3.2

- "Lowest state of charge" is now called **discharge limit**: the state of
  charge at which the inverter stops discharging, including any emergency
  reserve (Growatt ARK example: 10 % BMS + 9 % reserve = 19 %). Use the state
  of charge sensor as the inverter reports it
- "State of charge" is now **"State of charge forecast"**: its state is the
  current state of charge (no more fluttering), the 30-minute curve stays in
  the `forecast` attribute. The highest value of the day is gone

## 0.3.1

- "Configure" changes every answer of the setup wizard later (sensors,
  battery, forecast); capacity and lowest state of charge stay in sync with
  their number entities
- Battery capacity is now the **total** capacity the state of charge refers
  to, with two decimals (for example 10.24 kWh). New in the wizard: lowest
  state of charge (10 %). Please check both under "Configure" after updating
- Forecast fields only list sensors of Solcast, Forecast.Solar and Open-Meteo
  Solar Forecast, refuse sensors without a readable forecast and explain what
  to choose
- Icons for the forecast and battery entities, app icon (public domain, CC0)
- Releases are created automatically, so the version is shown instead of the
  commit

## 0.3.0

- Renamed to SimplePV (entity IDs now start with `simplepv_`)
- Reserve today: PV surplus above the max charging power counts as free for
  loads (only once the battery gets full)
- Separate settings for charging and discharging efficiency and max power
- New setting: reserve hysteresis (0.5 kWh)
- New documentation of all settings: docs/settings.md

## 0.2.0

- New settings: fallback load without profile (500 W), full from state of
  charge (98 %), load factor per curve (P10 1.2, P50 1.0, P90 0.8)
- Curves: P10 and P90 when the forecast has quantiles, otherwise P50
- Robust against failing inputs: unknown, unavailable, non-numeric or
  out-of-range values make only the dependent values unknown; new diagnostic
  sensor "Inputs"; last good forecast kept for one hour; negative power counts
  as 0; kW and MW are converted

## 0.1.0

First test version: setup wizard, battery forecast entities, own dashboard card.
