#!/bin/sh
# Build and flash the Uno receiver with a per-reset command limit.
set -eu

usage() {
  echo "Usage: $0 --limit 1-1024 [--port DEVICE]"
}

limit=
port=/dev/serial/by-id/usb-Arduino__www.arduino.cc__0043_1453630343035181D040-if00
while [ "$#" -gt 0 ]; do
  case "$1" in
    --limit|--port)
      option=$1
      if [ "$#" -lt 2 ]; then
        echo "Missing value for $option" >&2
        usage >&2
        exit 2
      fi
      case "$option" in
        --limit) limit=$2 ;;
        --port) port=$2 ;;
      esac
      shift 2
      ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done
case "$limit" in
  ''|*[!0-9]*) echo "--limit must be an integer between 1 and 1024" >&2; exit 2 ;;
esac
# Normalize leading zeroes, avoiding octal constants in the compiler flag.
while [ "${limit#0}" != "$limit" ]; do limit=${limit#0}; done
if [ -z "$limit" ] || [ "${#limit}" -gt 4 ] || [ "$limit" -gt 1024 ]; then
  echo "--limit must be an integer between 1 and 1024" >&2
  exit 2
fi

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
build=$(mktemp -d "${TMPDIR:-/tmp}/rubicon-build.XXXXXX")
trap 'rm -rf "$build"' EXIT
trap 'exit 1' HUP INT TERM

arduino-builder -compile -hardware /usr/share/arduino/hardware \
  -tools /usr/share/arduino/hardware/tools -fqbn arduino:avr:uno \
  -prefs "compiler.cpp.extra_flags=-DMOVE_LIMIT=$limit" \
  -build-path "$build" "$root/Assets/Kod/Arduino_Protocol/Arduino_Protocol.ino"

flock -n /tmp/rubicon-agent-bench.lock \
  avrdude -C /etc/avrdude.conf -p atmega328p -c arduino -P "$port" \
  -b 115200 -D -U "flash:w:$build/Arduino_Protocol.ino.hex:i"

echo "Flashed successfully. The limit is $limit commands per Arduino reset."
