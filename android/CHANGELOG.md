# Android companion releases

## Ubuntu 0.2.3

Adds a GNOME notification after you unlock from a confirmed Dynamic Lock event. Improves lock confirmation and logs whether GNOME accepted the message. Android stays at 0.2.0.

## Ubuntu 0.2.2

Added an optional paired Bluetooth check for fast departures and beacon gaps. The phone APK remains at 0.2.0 and uses the same setup key. See the [release](https://github.com/ayushxaw/dynamic-lock/releases/tag/companion-v0.2.2).

## 0.2.0

- Added **Copy setup key**, a live Bluetooth status panel, and a custom launcher icon.
- Added a warning before stopping the phone beacon, plus recovery when Android never replies to a broadcast startup request.
- The Ubuntu monitor tolerates a short gap between beacons and invalidates pre-adjustment evidence after a local clock jump.
- One lock request per departure, even if GNOME fails to confirm it. Manual unlock remains usable while the phone is away.
- Ubuntu now offers a 30-minute `--trial`, plus status, pause, resume, and stop controls during the trial.

Install the APK over 0.1.0 to keep the setup key. Update Ubuntu from the same release tag. See the [setup guide](https://github.com/ayushxaw/dynamic-lock/blob/companion-v0.2.0/android/README.md) and [verification record](https://github.com/ayushxaw/dynamic-lock/blob/companion-v0.2.0/VERIFICATION.md).

## 0.1.0

First Android companion with authenticated rotating BLE advertisements, a foreground service, and Ubuntu proximity monitoring.
