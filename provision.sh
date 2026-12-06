#!/bin/bash

set -euo pipefail

DEVICE="emulator-5554"
APK_DIR="/tmp/ctf/apks"

rm -f /tmp/ctf-ready

echo "[CTF] Waiting for Android..."

timeout 300 adb -s "$DEVICE" wait-for-device

BOOT=""

for i in $(seq 1 150); do
    BOOT=$(adb -s "$DEVICE" shell getprop sys.boot_completed \
        2>/dev/null | tr -d '\r' || true)

    if [ "$BOOT" = "1" ]; then
        break
    fi

    sleep 2
done

if [ "$BOOT" != "1" ]; then
    echo "[CTF] ERROR: Android boot failed"
    exit 1
fi

echo "[CTF] Android boot completed"

# Verify Android security configuration
BUILD_TYPE=$(adb -s "$DEVICE" shell getprop ro.build.type | tr -d '\r')
DEBUGGABLE=$(adb -s "$DEVICE" shell getprop ro.debuggable | tr -d '\r')
SELINUX=$(adb -s "$DEVICE" shell getenforce | tr -d '\r')

if [ "$BUILD_TYPE" != "user" ] || \
   [ "$DEBUGGABLE" != "0" ] || \
   [ "$SELINUX" != "Enforcing" ]; then
    echo "[CTF] ERROR: Android security checks failed"
    exit 1
fi

echo "[CTF] Android security checks passed"

# Install challenge APKs
shopt -s nullglob
APKS=("$APK_DIR"/*.apk)

if [ "${#APKS[@]}" -eq 0 ]; then
    echo "[CTF] No challenge APKs provided"
else
    for APK in "${APKS[@]}"; do
        echo "[CTF] Installing $(basename "$APK")"
        timeout 120 adb -s "$DEVICE" install -r -t "$APK"
    done
fi

# Apply optional application restrictions
if [ "${RESTRICT_APPS:-true}" = "true" ]; then

    echo "[CTF] Applying application restrictions"

    PACKAGES=$(adb -s "$DEVICE" shell pm list packages --user 0 \
        | tr -d '\r')

    RESTRICTED_PACKAGES=(
        com.android.settings
        com.android.vending
        com.android.chrome
        com.google.android.packageinstaller
        com.android.packageinstaller
        com.google.android.documentsui
        com.android.documentsui
    )

    for P in "${RESTRICTED_PACKAGES[@]}"; do

        if ! grep -Fxq "package:$P" <<< "$PACKAGES"; then
            echo "[CTF] Skipping absent package: $P"
            continue
        fi

        echo "[CTF] Disabling $P"

        if ! adb -s "$DEVICE" shell pm disable-user --user 0 "$P"; then
            echo "[CTF] WARNING: Could not disable $P"
        fi

    done

    # Fail-closed verification
    DISABLED=$(adb -s "$DEVICE" shell pm list packages -d --user 0 \
        | tr -d '\r')

    CRITICAL_PACKAGES=(
        com.android.settings
        com.google.android.packageinstaller
        com.android.packageinstaller
    )

    for P in "${CRITICAL_PACKAGES[@]}"; do

        if grep -Fxq "package:$P" <<< "$PACKAGES"; then

            if ! grep -Fxq "package:$P" <<< "$DISABLED"; then
                echo "[CTF] ERROR: Critical package $P is still enabled"
                exit 1
            fi

            echo "[CTF] Verified disabled: $P"

        fi

    done

    echo "[CTF] Disabled packages:"
    printf '%s\n' "$DISABLED"

    echo "[CTF] Critical restrictions verified"

fi

# Optionally launch challenge application
if [ -n "${CHALLENGE_PACKAGE:-}" ]; then

    echo "[CTF] Launching $CHALLENGE_PACKAGE"

    adb -s "$DEVICE" shell monkey \
        -p "$CHALLENGE_PACKAGE" 1

fi

touch /tmp/ctf-ready

echo "[CTF] INSTANCE READY"
