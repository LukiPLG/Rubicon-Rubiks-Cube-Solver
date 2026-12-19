#!/bin/sh
# Build and flash the Uno receiver.
set -eu

usage() {
  echo "Usage: $0 [--port DEVICE]"
}

port=/dev/serial/by-id/usb-Arduino__www.arduino.cc__0043_1453630343035181D040-if00
while [ "$#" -gt 0 ]; do
  case "$1" in
    --port)
      [ "$#" -ge 2 ] || { usage >&2; exit 2; }
      port=$2
      shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
build=$(mktemp -d "${TMPDIR:-/tmp}/rubicon-build.XXXXXX")
trap 'rm -rf "$build"' EXIT
trap 'exit 1' HUP INT TERM

arduino-builder -compile -hardware /usr/share/arduino/hardware \
  -tools /usr/share/arduino/hardware/tools -fqbn arduino:avr:uno \
  -build-path "$build" "$root/Assets/Kod/Arduino_Protocol/Arduino_Protocol.ino"

flock -n /tmp/rubicon-agent-bench.lock \
  avrdude -C /etc/avrdude.conf -p atmega328p -c arduino -P "$port" \
  -b 115200 -D -U "flash:w:$build/Arduino_Protocol.ino.hex:i"

echo "Flashed successfully."
