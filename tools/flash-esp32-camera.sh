#!/usr/bin/env bash
# Compile and upload the XIAO ESP32S3 camera sketch on the bench host.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: tools/flash-esp32-camera.sh --port DEVICE [--fqbn FQBN]
       tools/flash-esp32-camera.sh --compile-only [--fqbn FQBN]

Requires arduino-cli, the Espressif ESP32 board package and Python 3.
Verify the camera port and follow the hardware review workflow before upload.
EOF
}

port=
compile_only=0
fqbn='esp32:esp32:XIAO_ESP32S3:PSRAM=opi,USBMode=hwcdc,CDCOnBoot=default'
while (($#)); do
  case "$1" in
    --port|--fqbn)
      (($# >= 2)) && [[ -n "$2" && "$2" != --* ]] || { usage >&2; exit 2; }
      if [[ $1 == --port ]]; then port=$2; else fqbn=$2; fi
      shift 2 ;;
    --compile-only) compile_only=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
if ((compile_only)) && [[ -n $port ]] || { ((!compile_only)) && [[ -z $port ]]; }; then
  usage >&2
  exit 2
fi
command -v arduino-cli >/dev/null || { echo 'arduino-cli is required' >&2; exit 1; }
if ((!compile_only)); then
  command -v python3 >/dev/null || { echo 'python3 is required for bench locking' >&2; exit 1; }
fi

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
python3 - "$port" "$fqbn" "$build" "$sketch" <<'PY'
import fcntl
import subprocess
import sys

with open('/tmp/rubicon-agent-bench.lock', 'a') as lock:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit('Bench is busy; upload was not started.')
    sys.exit(subprocess.call([
        'arduino-cli', 'upload', '--port', sys.argv[1], '--fqbn', sys.argv[2],
        '--input-dir', sys.argv[3], sys.argv[4],
    ]))
PY
echo 'Camera sketch uploaded successfully.'
