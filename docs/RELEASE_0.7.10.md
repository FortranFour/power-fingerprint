# Power Fingerprint 0.7.10

Much less recorder traffic. On a large installation Power Fingerprint's sensors
were about a quarter of all Home Assistant history, because every 5-second publish
changed some value or live attribute and each change was stored with its attributes.

## What changes

- Power sensors write a new state for a change of at least 1 W or 2 %; smaller
  drift reaches the state within a minute.
- Energy sensors write once per watt-hour; their states are kept to 0.001 kWh.
- Fingerprint coverage writes for half a percentage point, otherwise every 5 minutes.
- Learning status writes its state and recorded counts at once and refreshes its
  live diagnostics once a minute.
- Per-device and outdoor-block sensors no longer record their fast-changing evidence
  attributes. All attributes remain available in the live state and in diagnostics.

## After updating

1. Download 0.7.10 through HACS and restart Home Assistant.
2. Nothing else is needed. Long-term statistics and the Energy dashboard continue
   from the existing totals.

Learning, calibration, model storage and energy accounting are unchanged.
