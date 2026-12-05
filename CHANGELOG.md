# Changelog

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
