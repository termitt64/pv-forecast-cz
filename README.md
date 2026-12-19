# PV Forecast CZ

Home Assistant integration for the solar irradiance forecast from [PV-Forecast][pv-forecast], run by the University Centre for Energy Efficient Buildings (UCEEB), CTU in Prague. It turns the forecast into the expected power and energy of your own PV system and feeds the solar forecast of the Home Assistant **Energy dashboard**.

You need a free PV-Forecast API key to use it: [register here][pv-forecast-register].

## Features
* Hourly irradiance forecast for your location (Czech Republic and surroundings).
* Power and energy forecast for one or more PV strings, each with its own orientation, tilt and panels.
* System losses (performance ratio) and an optional inverter AC limit.
* Sensors for the whole system, per string, or both.
* Solar production forecast in the Energy dashboard.

## Requirements
* Home Assistant 2026.12 or newer
* HACS 2.0.5 or newer (for installation through HACS)
* A PV-Forecast API key: [register at pvforecast.cz][pv-forecast-register] (the page is in Czech: fill in your email, name and the coordinates of your system; the key arrives by email)

# Installation
You can install the integration using HACS (preferred) or manually.

## HACS (preferred)
1. Open HACS in your Home Assistant instance.
2. Search for "PV Forecast CZ" and install it. If it is not listed, add `https://github.com/termitt64/hacs-pv-forecast` as a custom repository (type *Integration*) first.
3. Restart Home Assistant.

## Manual
1. Download the `custom_components/pv_forecast_cz` directory.
2. Copy it into the `custom_components` folder in your Home Assistant configuration directory.
3. Restart Home Assistant.

# Configuration
Add the integration in **Settings → Devices & services → Add integration → PV Forecast CZ** and enter:

* **API key** from your [PV-Forecast registration][pv-forecast-register].
* **Latitude / Longitude** of the system. They are prefilled from the Home Assistant configuration and must lie within the area the service covers (latitude 48.5–51°, longitude 12–19°).
* **Performance ratio** and **Inverter AC limit** (see [System settings](#system-settings)).
* The first **PV string** (see below).

The forecast is refreshed every 3 hours. PV-Forecast publishes a new forecast twice a day and allows only a few requests per forecast, so a shorter interval would not give fresher data.

## PV strings
The forecast is converted to power and energy for your own PV system. The system is made of one or more **PV strings**: groups of identical panels with the same orientation and tilt. Each string has:

| Setting | Meaning |
| --- | --- |
| Name | Free text, e.g. "South roof" |
| Orientation (azimuth) | Direction the panels face: 0° = north, 90° = east, 180° = south, 270° = west |
| Tilt | Angle from the horizontal: 0° = flat, 90° = vertical (facade) |
| Number of panels | Panels in the string |
| Panel peak power | Rated power of one panel in Wp (datasheet, STC) |

The first string is set up together with the API key. Further strings are added with **Add PV string** on the integration page (Settings → Devices & services → PV Forecast CZ). Each string can be edited or deleted there.

PV-Forecast gives the irradiance on a horizontal surface. For every string it is converted to the irradiance on the panel plane, from the sun position, the split of the irradiance into direct and diffuse light (Erbs model) and the Hay-Davies sky model. The power of all strings is added up.

## System settings
Under **Configure** on the integration page:

* **Performance ratio**: the share of the rated power that reaches the AC side (cables, inverter, temperature, dirt). 0.80 is typical.
* **Inverter AC limit** (optional): maximum AC output; the sum of all strings is clipped to it.
* **Sensors**: which sensors are shown.
  * *Total* (default): one set for the whole system: current irradiance forecast (horizontal, from PV-Forecast), power now, energy today, energy remaining today, energy tomorrow.
  * *Per string*: a device for every PV string with its own sensors: irradiance on the string's panel plane, power now, energy today, energy remaining today, energy tomorrow. When the inverter limit clips the total, each string is reduced in the same proportion, so the strings always add up to the total.
  * *Total and per string*: both sets.

  Sensors of a set that is switched off are removed. The Energy dashboard solar forecast always uses the total.

# Sensors

| Sensor | Unit | Total | Per string |
| --- | --- | --- | --- |
| Current irradiance forecast | W/m² | ✔ (horizontal irradiance from PV-Forecast) | |
| Plane irradiance forecast | W/m² | | ✔ (on the string's panel plane) |
| Power production now | W | ✔ | ✔ |
| Energy production today | kWh | ✔ | ✔ |
| Energy production today remaining | kWh | ✔ | ✔ |
| Energy production tomorrow | kWh | ✔ | ✔ |

The *Current irradiance forecast* sensor carries the whole hourly forecast from PV-Forecast in its attributes (hour → W/m²), e.g. for charts or automations.

Per string sensors are named after the string, e.g. "South roof Power production now".

# Energy dashboard
In **Settings → Dashboards → Energy**, edit your solar panels production and, under **Solar production forecast**, select **PV Forecast CZ**. The dashboard then shows the hourly forecast of the whole system next to the measured production.

## Upgrading from 0.2
The single "PV peak power (kWp)" value is migrated to one string called "PV string (migrated)", lying flat (tilt 0°) with the same total kWp, so the forecast does not change. Edit that string to your real orientation, tilt and panels.

# Feedback

Feel free to file any bug or feature request directly on [GitHub: termitt64/hacs-pv-forecast][issues].

## Development
The repository contains a dev container. Inside it:

* `scripts/setup` installs the dependencies,
* `scripts/develop` starts Home Assistant with the integration on port 8123 (configuration in `config/`),
* `scripts/lint` formats and checks the code with Ruff,
* `pytest` runs the tests.

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to contribute. The integration is released under the [MIT License](LICENSE).

## Buy me a coffee
In case you like this HACS integration, you can support me using LiberaPay

[![liberapay-image]][liberapay-donate]

***
[pv-forecast]: https://www.pvforecast.cz/
[pv-forecast-register]: https://wp2.pvforecast.cz/registrace/
[homepage]: https://github.com/termitt64/hacs-pv-forecast
[issues]: https://github.com/termitt64/hacs-pv-forecast/issues
[liberapay-image]: https://liberapay.com/assets/widgets/donate.svg
[liberapay-donate]: https://liberapay.com/termitt64/donate