# LoadShift for Home Assistant

Puts a [LoadShift](https://loadshift.app) home into Home Assistant's Energy dashboard: grid import and export with what they cost and earned, solar, battery charging and discharging, and the daily standing charge, backfilled from your first reading. It also adds LoadShift's solar forecast and live sensors for the battery level, power flows, prices and what the battery is doing.

The full guide is at [loadshift.app/docs/apps/home-assistant](https://loadshift.app/docs/apps/home-assistant).

## Install

1. In LoadShift, open your home's **Settings** tab, find **Home Assistant** and create a token.
2. In HACS, add this repository as a custom repository of type **Integration**, download **LoadShift** and restart Home Assistant.
3. Add the **LoadShift** integration under **Settings → Devices & services** and paste the token.
4. In **Settings → Dashboards → Energy**, fill in each section as the guide's [Setting up the Energy dashboard](https://loadshift.app/docs/apps/home-assistant#setting-up-the-energy-dashboard) lists.

## How it works

- Energy and cost are written as hourly external statistics (`loadshift:plant_<id>_grid_import` and so on), not sensor states, because LoadShift's readings arrive 10 to 20 minutes late and are sometimes corrected. The first run backfills from the first reading a month at a time; every hour after that the last 48 hours are rewritten.
- Live sensors poll LoadShift every 5 minutes.
- The solar forecast is the plan's expected solar for the next 48 hours.

## Developing

This folder lives in the LoadShift monorepo (`apps/homeassistant`) and is mirrored to its own repository for HACS. Intents are in `intent/home-assistant.md`; tests cite them with `# intent: HA-n`.

```bash
python3.14 -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/ruff check custom_components tests
.venv/bin/pytest -q -p no:logging
```
