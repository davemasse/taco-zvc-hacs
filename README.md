# Taco ZVC Monitor

A Home Assistant custom integration for the Taco ZVC series Bluetooth zone
controllers (ZVC403 / ZVC404 / ZVC405 / ZVC406 — the trailing digit is the
zone count). Connects over BLE using Home Assistant's built-in Bluetooth
stack (no pairing/bonding required) and exposes whether any thermostat is
calling for heat, which zone valves are open, and the controller's DIP switch
settings.

## Features

- Automatic and manual Bluetooth discovery, with confidence-ranked
  candidates when multiple nearby devices are found
- Reads serial number, firmware version, system name, and zone names/count
  directly from the device during setup
- Lets you override each zone's name during setup or later via the
  integration's Options
- Reads current zone status immediately on connect, then stays up to date
  via BLE notifications (no polling)
- Automatically reconnects if the BLE connection drops
- Registers a single device per controller with manufacturer, model
  (derived from zone count), serial number, and firmware version

## Installation (HACS)

1. In HACS, add this repository as a custom repository:
   `https://github.com/davemasse/taco-zvc-hacs` (category: Integration).
2. Install "Taco ZVC Monitor" from HACS.
3. Restart Home Assistant.
4. Go to **Settings → Devices & Services → Add Integration**, search for
   "Taco ZVC Monitor", and follow the setup steps. If your controller is
   already advertising nearby, it may also appear as an automatic discovery.

## Entities created

- **Heat call** (`binary_sensor`, device class `heat`): **on** when any
  thermostat wired to the controller is calling for heat.
- **Zone valve** (`valve`, one per zone, read-only): **open** when the
  controller has that zone's valve open.
- **DIP 1–6** (`binary_sensor`, diagnostic): the position of each DIP switch:
  expansion mode, zone 1 priority, primary pump / AUX 2, post purge, pump
  exercise, and time delay for 2-wire zone valves.

### Why there are no per-zone thermostat sensors

While zone 1 priority (DIP 2) is holding the other zones off, the controller
reports *every* zone's thermostat as calling whenever any non-priority zone
calls, so the calling zone can't be identified. The zone valves still show
which zones are actually being heated. Version 0.2.0 replaced the
per-zone thermostat sensors with the single heat-call sensor and removes the
old entities automatically. Update any automations or dashboards that used
them.

## Issues

Please report bugs and feature requests at
https://github.com/davemasse/taco-zvc-hacs/issues.
