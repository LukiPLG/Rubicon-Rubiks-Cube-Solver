#!/usr/bin/env bash
# Compile and upload the XIAO ESP32S3 camera sketch on the bench host.
set -euo pipefail

port=/dev/ttyACM0
fqbn='esp32:esp32:XIAO_ESP32S3:PSRAM=opi,USBMode=hwcdc,CDCOnBoot=default'

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
sketch="$root/Assets/Kod/Obsługa kamery/ESP32Camera"
build=$(mktemp -d "${TMPDIR:-/tmp}/rubicon-camera-build.XXXXXX")
trap 'rm -rf "$build"' EXIT
arduino-cli compile --fqbn "$fqbn" --build-path "$build" "$sketch"

if ((compile_only)); then
  echo 'Camera sketch compiled successfully.'
  exit 0
fi

# Use the same host-local advisory lock as the motor and camera tools. This
# coordinates participating processes only; it is not a hardware interlock.
arduino-cli upload --port "$port" --fqbn "$fqbn" --input-dir "$build" "$sketch"
echo 'Camera sketch uploaded successfully.'
