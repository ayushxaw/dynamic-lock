# Dynamic Lock Android companion

The app broadcasts a Bluetooth Low Energy beacon. Ubuntu checks its signal strength and uses the existing idle, departure, and return logic. Both devices can stay on the same Wi-Fi network, and Android system Bluetooth pairing is unnecessary. The app works with Android 12 or newer and requires a phone that supports BLE advertising.

1. On your phone, [download the APK from GitHub](https://github.com/ayushxaw/dynamic-lock/releases/download/companion-v0.2.3/dynamic-lock.apk) and open it. If Android prompts you, allow your browser or file manager to install this APK. Install it over the previous companion version to keep your key. If you already have Android app 0.2.0, keep it.
2. Open Dynamic Lock. Tap **Start Bluetooth presence** and allow Nearby devices and notifications. The notification should say **Broadcasting Bluetooth presence**.
3. On Ubuntu, run `bash install.sh` from the [current Ubuntu release](https://github.com/ayushxaw/dynamic-lock/releases/tag/companion-v0.2.3). In the phone app, tap **Show laptop setup key**, then use **Copy setup key** if you need the key on your phone’s clipboard. Run `~/.local/bin/dynamic_lock.sh --setup-companion` and compare the key you enter with the one on your phone. Setup saves the key after receiving a matching Bluetooth signal. The terminal echoes the key, so avoid screen sharing and keep it private. Enable automatic date and time on both devices. Existing setups retain their key on upgrade.
4. Run `~/.local/bin/dynamic_lock.sh --dry-run`. Check that the monitor reports authenticated readings and reaches `NEAR_ARMED` with the phone nearby. Close the app screen and leave the phone beside the laptop with its screen off. Verify that no departure is reported. Then walk away with Wi-Fi on, come back, and check for one `would lock` decision followed by re-arming. Also check phone Bluetooth off/on and laptop Bluetooth off/on separately.
5. After the dry run behaves reliably, stop it and run `~/.local/bin/dynamic_lock.sh --trial` for a 30-minute automatic lock test. Use `--disable` to stop early or `--enable` later if you want login startup. Stopping the app after arming can look like leaving, so pause or disable laptop monitoring first if you intend to stop the app.

If the phone detects presence but the laptop never arms, inspect the signal readings in dry run. Adjust `COMPANION_NEAR_DBM` (default −67) and `COMPANION_AWAY_DBM` (default −80) in the private Ubuntu config based on your readings, keeping the away value lower. The values describe signal strength, not a fixed distance. Bluetooth interference, a stopped app, or aggressive Android background restrictions can interrupt monitoring. The app keeps a partial wake lock while broadcasting to rotate its token, so test battery use and screen-off behavior on your phone. Restart presence after a phone reboot or if Android stops it.

In beacon-only mode, the laptop locks only on sustained weak authenticated readings. A stretch with no beacons disarms monitoring until the phone is seen nearby again. This avoids false locks when the phone or laptop drops Bluetooth reports, but a quick exit straight out of range may require locking manually.

### Optional paired Bluetooth cross-check

If the beacon disappears before enough weak readings arrive, pair the **same Android phone** in Ubuntu's Bluetooth settings and set `COMPANION_CLASSIC_ADDRESS` to that paired address in `~/.config/dynamic_lock/config`. The app key is still required. Start a dry run with both signals available nearby, then do separate desk and walk-away checks. The address stays private and is cleared if you set up a companion key again.

Once an encrypted paired connection has worked with a nearby beacon, repeated direct connection timeouts with a healthy controller can corroborate beacon loss. After a fast exit, an already armed monitor gives the first paired check a short grace period to finish. It still starts the departure timer only after confirming loss. A paired reply cancels departure, and local Bluetooth faults clear the evidence. This may lock farther away than beacon RSSI alone, and phones without reliable paired Classic Bluetooth support should leave the setting blank.

In `--status`, look for `paired_check: verified recently` alongside `NEAR_ARMED` before a walk-away test. `paired_check_detail` shows the latest direct connection result. `PAIRED_REACHABLE` means the beacon was missing but the phone replied to the paired check, so no lock was requested for that gap. Check `--logs` if GNOME reports a lock differently from the monitor.

The app has no Internet permission. It broadcasts a short tag derived from a shared random key and the current five-second time slot. The key is not sent over Bluetooth. A nearby observer can replay or relay a recent tag, so this is a convenience lock, never an unlock or authentication factor. Local scan faults reset arming where BlueZ reports them.

You can manually unlock and keep using the laptop while your phone is away. After one lock request, Dynamic Lock waits for a stable nearby return before it can lock again, even if GNOME failed to confirm the first request.

## Build the APK

Install a JDK and Android SDK `platforms;android-35` and `build-tools;35.0.0`. Run `ANDROID_SDK_ROOT=/path/to/sdk bash android/build.sh` from the repository. The script signs the APK with a local prototype key outside the checkout. Keep the same signing key to install updates over the existing app.

See [verification](../VERIFICATION.md) for observed behavior and remaining device tests.
