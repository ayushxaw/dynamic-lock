#!/usr/bin/env bash
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
sdk="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$HOME/Android/Sdk}}"
tools="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
[[ -x "$tools/aapt2" && -f "$platform" ]] || {
    printf 'Install Android SDK platforms;android-35 and build-tools;35.0.0, then set ANDROID_SDK_ROOT.\n' >&2
    exit 1
}
key_dir="${XDG_DATA_HOME:-$HOME/.local/share}/dynamic-lock-android"
mkdir -p -- build/classes build/dex "$key_dir"
key="$key_dir/local-signing.p12"
if [[ ! -f "$key" ]]; then
    keytool -genkeypair -keystore "$key" -storepass android -keypass android \
        -alias local -keyalg RSA -keysize 2048 -validity 10000 -dname 'CN=Dynamic Lock Local Prototype'
fi
"$tools/aapt2" compile --dir res -o build/resources.zip
"$tools/aapt2" link -I "$platform" --manifest AndroidManifest.xml --java build -o build/base.apk build/resources.zip
javac --release 8 -classpath "$platform" -d build/classes MainActivity.java BeaconService.java build/org/dynamiclock/companion/R.java
"$tools/d8" --min-api 31 --lib "$platform" --output build/dex build/classes/org/dynamiclock/companion/*.class
jar --update --file build/base.apk -C build/dex classes.dex
"$tools/zipalign" -f 4 build/base.apk build/aligned.apk
"$tools/apksigner" sign --ks "$key" --ks-pass pass:android --out build/dynamic-lock.apk build/aligned.apk
"$tools/apksigner" verify build/dynamic-lock.apk
printf 'Installable APK: %s/build/dynamic-lock.apk\n' "$PWD"
