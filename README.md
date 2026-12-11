# SimplePV

A Home Assistant integration that uses your solar power as well as possible:

- **Battery forecast:** how much energy is left over today and tomorrow, based on
  your PV forecast and your learned load profile.
- **PV surplus control:** switches heaters and similar loads on when there is
  surplus, and never lets them drain the battery.
- **Appliance traffic light:** tells you when to start the dishwasher, washing
  machine or dryer so they run on solar power, and learns how much energy each
  program needs.

> **Status:** early development. Contains the battery forecast with its
> dashboard card and the surplus control. Surplus loads start in mode
> *Manual*: SimplePV only recommends and switches nothing until you set a
> load to *Automatic*. The appliance traffic light follows.

## Requirements

- Home Assistant 2026.10 or newer
- A battery with sensors for state of charge, charging and discharging power
- Sensors for grid import and export power
- A PV forecast (for example Forecast.Solar or Solcast). Low (P10) and high (P90)
  forecasts are optional.

## Installation

Via the Home Assistant Marketplace (HACS) as a custom repository, see
[docs/installation.md](docs/installation.md). All settings are explained in
[docs/settings.md](docs/settings.md).

## Tests

- `tests/core/`: the calculations (forecast, traffic light, learning, surplus
  control), with exact numbers.
- `tests/test_battery_forecast.py`: the battery forecast entities in a test
  Home Assistant.
- `tests/test_surplus_loads.py`: surplus loads and their switching in a test
  Home Assistant.
- `tests/test_config_flow.py`, `tests/test_translations.py`: setup wizard and
  translations.

## Development

```bash
uv sync                      # install Python 3.14 tools and Home Assistant
uv run pytest                # tests
uv run ruff check .          # lint
uv run ruff format .         # format
uv run mypy custom_components
```

Code, comments, commits and documentation are in English. The user interface is
translated through `custom_components/simple_pv/translations/`; German and
English are maintained. To add a language, copy `en.json` and translate the
values. Terms are defined in [GLOSSARY.md](GLOSSARY.md).

## License

[Apache-2.0](LICENSE)

The battery forecast card ships [uPlot](https://github.com/leeoniya/uPlot)
(MIT license, see `custom_components/simple_pv/frontend/vendor/uPlot.LICENSE`).
The app icon is public domain (CC0), see [docs/brand](docs/brand/README.md).
