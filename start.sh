#!/bin/bash

set -e

rm -f /tmp/ctf-ready

# Private ADB server
adb start-server

# Provision challenge APKs
bash /tmp/ctf/provision.sh &

# Start APK uploader
python3 -u /tmp/ctf/uploader.py &

# Start Android emulator
exec sh -c "${APP_PATH}/mixins/scripts/run.sh"
