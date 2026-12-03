# Dynamic Lock companion 0.2.1

This is an Ubuntu-only preview update. Missing Android beacons now clear departure evidence instead of triggering a lock while the phone is nearby. Sustained weak authenticated readings can still trigger a lock after the idle check. A phone that goes out of range before enough weak readings arrive may require a manual lock.

Use the [existing Android 0.2.0 APK](https://github.com/ayushxaw/dynamic-lock/releases/download/companion-v0.2.0/dynamic-lock.apk). No app reinstall or new setup key is required.

Run `bash install.sh` from the Ubuntu source below. Installation preserves existing configuration and disables automatic locking. Test with `~/.local/bin/dynamic_lock.sh --dry-run` before enabling it again.

All 105 automated tests passed locally. The maintainer's laptop also re-armed after receiving fresh beacons following a gap.
