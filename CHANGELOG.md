# Changelog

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
