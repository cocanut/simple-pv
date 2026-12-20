# Settings

All settings are entities on the device pages (**Settings → Devices &
services → SimplePV**). Changes take effect at once and survive restarts.

## Battery

Device *Battery*.

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Total capacity | from the wizard | kWh | Capacity the state of charge refers to (100 %). Converts the state of charge into energy for every calculation. Also under "Configure". |
| Charging efficiency | 95 | % | Share of the charging energy that ends up in the battery. Lower values make the battery fill more slowly in the forecast. |
| Discharging efficiency | 95 | % | Share of the stored energy that reaches the house when discharging. Lower values make the battery empty faster in the forecast. |
| Max charging power | 5 | kW | Highest power the battery can take. PV surplus above it cannot be stored: it is free for loads or exported. |
| Max discharging power | 5 | kW | Highest power the battery can deliver. Consumption above it comes from the grid and does not drain the battery further. |
| Emergency discharge limit | from the wizard (0) | % | State of charge (of the total capacity) at which the inverter stops discharging in daily use, including any emergency reserve. Example Growatt ARK: the BMS always keeps 10 %, with a 9 % emergency reserve on top enter 19 %. The battery never drops below this in the forecast. "Empty at" and the appliance traffic light count only the energy above it. Also under "Configure". Called "Discharge limit" before 0.6.0. |
| Discharge limit | from the wizard (0) | % | State of charge the battery always keeps (Growatt ARK: 10 %). At most the emergency discharge limit. Base of the sensor *Usable state of charge*, and the card shows the area between the two limits. Also under "Configure". |

The sensor *Usable state of charge* (device *Battery*) is the state
of charge without the part below the discharge limit:
(SoC − discharge limit) ÷ (100 − discharge limit) × 100, at least 0 %.
With 10 % it is (SoC − 10) × 10/9.

## Forecast and surplus control

Device *Forecast*. These settings decide how cautiously the
integration plans.

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Max. PV power | from the wizard (10) | kW | Highest power of the PV system. Top of the card's kW axis unless the card sets its own maximum. Also under "Configure". |
| Quantile for the control | P10 | – | PV forecast used for "Reserve today": P10 (cautious, 9 of 10 days produce more), P50 (expected) or P90 (optimistic). Without P10/P90 in the source, P50 is used. |
| Load factor control | 1.25 | – | The learned load profile is multiplied by this for "Reserve today" and "Reserve tomorrow". Higher means more cautious. |
| Reserve buffer | 1.0 | kWh | "Battery surely full" switches on when "Reserve today" reaches this value: the battery is then expected to get full with this much energy to spare. The surplus control then also gives the battery's charging power to the loads. |
| Reserve hysteresis | 0.5 | kWh | "Battery surely full" switches off only when the reserve falls below buffer minus hysteresis. Stops loads from switching on and off when the reserve hovers around the buffer. 0 switches it off. |
| Full from state of charge | 98 | % | From this state of charge the battery counts as full: "Battery surely full" is always on, and "Battery full tomorrow" uses this threshold. With a discharge limit above 0 %, "Battery surely full" compares it with the usable state of charge (98 % usable is 98.2 % real with a limit of 10 %). |
| Fallback load without profile | 500 | W | Expected household load for hours without a learned value, for example in the first days after setup. |
| Load factor curve P10 | 1.2 | – | Load factor for the cautious state-of-charge curve (shown with a P10/P90 forecast). |
| Load factor curve P50 | 1.0 | – | Load factor for the expected curve (shown when the forecast has no P10/P90). |
| Load factor curve P90 | 0.8 | – | Load factor for the optimistic curve (shown with a P10/P90 forecast). |

## Surplus control

Device *Surplus*. These values apply to all surplus loads.
The rules are the same as in the YAML package `pv_ueberschuss_steuerung`.

**Free power** (sensor on this device) is the power the loads may use on top
of what already runs: grid export − battery discharge − grid import, plus
the battery charging power while "Battery surely full" is on (the battery
gets full anyway, so its charging power may go to the loads).

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Switch-on buffer | 200 | W | Extra free power on top of the rated power before a load is switched on. A load of 2000 W needs 2200 W free power. |
| Switch-on delay | 3 | min | The free power must be enough for this long before the load is switched on. Ignores short sunny spells. |
| Switch-on at most every | 3 | min | After any switching, the next switch-on waits at least this long, so the measurements can settle. |
| Minimum time between switchings | 1 | min | At most one switching (on or off) per this time, for all loads together. |
| Off at battery discharge above | 100 | W | When the battery discharges more than this … |
| Off at battery discharge after | 1 | min | … for this long, the least important running load is switched off at once, even during its minimum run time. |
| Off at grid import above | 100 | W | When more than this comes from the grid … |
| Off at grid import after | 1 | min | … for this long, the least important running load is switched off at once, even during its minimum run time. |
| Off at free power below | 50 | W | When the free power stays below this … |
| Off at too little free power after | 3 | min | … for this long, the least important running load is switched off after its minimum run time. While "Battery surely full" is on, the limit is −50 W instead of +50 W: the loads may then take a little from the battery, because it gets full anyway. |
| Prioritization | strict | – | *Strict*: only the most important load that is off may be switched on; less important loads wait. *Smart*: a less important load may go first when it fits and the free power has lasted for the smart delay, so a small load can use surplus that is too little for a big one. |
| Smart prioritization delay | 5 | min | With *Smart*: how long the free power must last before a less important load goes first. Longer than the switch-on delay, so the more important load gets its chance while the sun is still rising. |

Switching off always takes the least important load that really draws
power. At sunset every load in mode *Automatic* is switched off.

## Surplus loads

Add a load with **Settings → Devices & services → SimplePV → Add surplus
load**. Name and switch are enough; everything else has a default. Each
load gets its own device, named like the load, with these entities. Its
settings can also be changed with the load's **⋮ → Reconfigure**.

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Switch (setup only) | – | – | Switch or smart plug that turns the device on and off (`switch` or `input_boolean`). One switch belongs to one load only. |
| Power sensor (setup only) | none | W/kW | Optional: measures the device's power. Without it SimplePV counts the rated power whenever the switch is on, and cannot tell when a thermostat has switched the device off. |
| Mode | manual | – | *Manual*: SimplePV never switches, it only shows *Switch-on recommendation* and *Reason*. Use it to compare with another control, for example the YAML package. *Automatic*: SimplePV switches the load. |
| Priority | next free number | – | 1 is the most important load: it gets the surplus first and is switched off last. With the same priority the load added first comes first. |
| Rated power | 2000 | W | Power the device draws while running. Switched on only when rated power + switch-on buffer is free. |
| Learn rated power | on | – | Takes over the typical measured power as the rated power: the median of the last 60 minutes while running, in 10 W steps, after at least 10 minutes. Needs a power sensor. |
| Running threshold | 100 | W | Above this measured power the device counts as running. Below it, while switched on, it is *idle* (for example its thermostat has switched off): it is not switched off for lack of surplus and its power is not learned. Only with a power sensor. |
| Minimum run time | 10 | min | After switching on, the load keeps running at least this long when the free power gets too small. Battery discharge and grid import still switch it off at once. |
| Minimum pause | 5 | min | After switching off, the load stays off at least this long. |

Two more entities show what the control thinks:

- **Switch-on recommendation**: on when, by the rules above, the load
  should run now. Also in mode *Manual*.
- **Reason**: why the load is (recommended) on or off this minute: *Running
  on surplus*, *Switch on*, *On, draws no power*, *Not enough surplus*,
  *Surplus enough, waiting for the delay*, *More important load first*,
  *Minimum pause*, *Waiting for the time between switchings*, *Too little
  surplus, minimum run time*, *Off: too little surplus*, *Off: battery
  discharges*, *Off: grid import*, *No measurements*, *Off: sunset*. A load
  in mode *Manual* is judged as if all loads were automatic.

## Learning data

Device *Learning*. SimplePV writes the forecasts and what really happened to
its own archive, `/config/.storage/simple_pv/archive.db` (part of every
backup, about 10 to 30 MB a year). Only changes are stored. Nothing is
learned yet; this is phase 1 of the learning forecast.

| Setting | Default | Unit | Meaning and effect |
| --- | --- | --- | --- |
| Feed-in limit | empty | kW | Under "Configure", step PV forecast. Empty = no limit, 0 = zero feed-in. Times with a full battery at this limit are marked as curtailed, so learning does not take them for bad weather. |
| Weather forecast | empty | – | Under "Configure", step Learning data. Any weather entity with an hourly forecast (for example Met.no). Stored every hour for 48 hours. |
| Bright Sky (DWD) | off | – | Germany only. Adds radiation, sunshine and visibility. Sends the location rounded to about 1 km to api.brightsky.dev once an hour. |
| Residents | empty | – | The people who live here; *Residents at home* counts them. |
| Count guests from Wi-Fi devices | off | – | Uses the FRITZ!Box devices. A device whose visit lasts at most 4 days is a guest device; a visit ends after 10 days away; absences under 30 minutes are Wi-Fi drop-outs. Devices known at the first start belong to the household. |
| Collect learning data | on | – | Off: nothing is stored, the control is unchanged. |
| Away | off | – | Holiday. Also on by itself when all residents have been away for 12 hours. |
| Guests confirmed | estimate | persons | Enter the real number of guests. It holds until you change it or no guest device has been home for 12 hours. 0 makes the devices at home household devices. From your entries SimplePV learns how many devices a guest brings (start 1.5). |
| Keep learning data | 5 | years | Older entries are deleted once a day. |

## Fixed in this version

| Value | Setting | Why fixed |
| --- | --- | --- |
| Load profile period | 14 days, hourly means | Long enough to average out single days, short enough to follow the season. |
| "Battery surely full" delay | on after 5 min, off after 2 min | Ignores short forecast jumps. |
| Forecast hold | 1 hour | Bridges restarts of the forecast integration. |
| Learning the rated power | median of the last 60 minutes while running, at least 10 values | Robust against start-up peaks and short drops. |

## Planned

These come with the appliance traffic light. Each appliance gets its own
device with these settings.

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
