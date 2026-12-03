# Dynamic Lock companion 0.2.2

Ubuntu can now use an optional paired Bluetooth check when it stops hearing the Android app. A reply from the paired phone cancels the departure timer. Repeated direct connection timeouts can corroborate beacon loss after both checks have worked nearby. Beacon-only setups still wait for sustained weak readings and disarm on silence.

Install Ubuntu from the source attached to this release. See the [setup guide](https://github.com/ayushxaw/dynamic-lock/blob/companion-v0.2.2/android/README.md) for the private paired-device setting. The Android APK attached here is the unchanged app version 0.2.0. Existing app installs and setup keys remain valid.

All 111 automated tests passed. One physical walk-away test produced one real lock request, no repeat request while the phone stayed away, and re-armed after it returned. GNOME reported the session locked even though the monitor logged a confirmation warning. See the [verification record](https://github.com/ayushxaw/dynamic-lock/blob/companion-v0.2.2/VERIFICATION.md).
