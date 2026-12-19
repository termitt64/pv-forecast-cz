# PV Forecast

Sun light forecast based on [PV-Forecast][pv-forecast], run by the University Centre for Energy Efficient Buildings, CTU in Prague. Obtaining API key (registration) is needed, to make any use of this integration.

# Installation
You can install the integration using HACS (preferred) or manually.

## HACS (preferred)
1. Open HACS in your Home Assistant instance.
2. Search for "PV Forecast CZ" and install it.
3. Restart Home Assistant.
## Manual
1. Download the custom_components/pv_forecast_cz directory.
2. Copy it into the custom_components folder in your Home Assistant configuration directory.
3. Restart Home Assistant.


# Configuration
In order to get valid forecast from [PV-Forecast](https://wp2.pvforecast.cz/) you have to register (free) to obtain API key for request.
Latitude and Longitute for the forecast is taken automatically from HA configuration.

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

## Upgrading from 0.2
The single "PV peak power (kWp)" value is migrated to one string called "PV string (migrated)", lying flat (tilt 0°) with the same total kWp, so the forecast does not change. Edit that string to your real orientation, tilt and panels.

# Feedback

Feel free to file any bug or feature request directly on [GitHub: termitt64/pv-forecast][issues]

## Buy me a coffee
In case you like this HACS integration, you can support me using LiberaPay

[![liberapay-image]][liberapay-donate]

***
[pv-forecast]: http://pvforecast.cz
[homepage]: https://github.com/termitt64/hacs-pv-forecast
[issues]: https://github.com/termitt64/hacs-pv-forecast/issues
[liberapay-image]: https://liberapay.com/assets/widgets/donate.svg
[liberapay-donate]: https://liberapay.com/termitt64/donate