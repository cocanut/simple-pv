# Changelog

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
