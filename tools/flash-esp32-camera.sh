#!/usr/bin/env bash
# Compile and upload the XIAO ESP32S3 camera sketch on the bench host.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: tools/flash-esp32-camera.sh [--port DEVICE] [--fqbn FQBN]
       tools/flash-esp32-camera.sh --compile-only [--fqbn FQBN]

The default upload port is /dev/ttyACM0. Requires arduino-builder and the
Espressif ESP32 board package, including its esptool executable.
EOF
}

port=/dev/ttyACM0
compile_only=0
fqbn='esp32:esp32:XIAO_ESP32S3:PSRAM=opi,USBMode=hwcdc,CDCOnBoot=default,UploadSpeed=921600'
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

command -v arduino-builder >/dev/null || { echo 'arduino-builder is required' >&2; exit 1; }

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
sketch="$root/Assets/Kod/Obsługa kamery/ESP32Camera"
arduino_ide_root=${ARDUINO_IDE_ROOT:-/usr/share/arduino}
arduino_data_dir=${ARDUINO_DATA_DIR:-/opt/rubicon-arduino}
packages="$arduino_data_dir/packages"
build=$(mktemp -d "${TMPDIR:-/tmp}/rubicon-camera-build.XXXXXX")
trap 'rm -rf "$build"' EXIT

builder_args=(-fqbn "$fqbn" -build-path "$build")
for hardware_dir in "$arduino_ide_root/hardware" "$packages"; do
  if [[ -d $hardware_dir ]]; then
    builder_args+=(-hardware "$hardware_dir")
  fi
done
for tools_dir in "$arduino_ide_root/tools-builder" "$arduino_ide_root/hardware/tools" "$packages"; do
  if [[ -d $tools_dir ]]; then
    builder_args+=(-tools "$tools_dir")
  fi
done
if [[ -d "$arduino_ide_root/libraries" ]]; then
  builder_args+=(-built-in-libraries "$arduino_ide_root/libraries")
fi
if [[ -d "${HOME}/Arduino/libraries" ]]; then
  builder_args+=(-libraries "${HOME}/Arduino/libraries")
fi
if [[ ! -d $packages ]]; then
  echo "ESP32 board-manager packages not found under $packages; set ARDUINO_DATA_DIR" >&2
  exit 1
fi
builder_args+=("$sketch")

prefs=$(arduino-builder -dump-prefs "${builder_args[@]}")
arduino-builder -compile "${builder_args[@]}"

if ((compile_only)); then
  echo 'Camera sketch compiled successfully.'
  exit 0
fi

pref_value() {
  awk -v key="$1" 'index($0, key "=") == 1 { value=substr($0, length(key) + 2); found=1 }
                    END { if (found) print value }' <<<"$prefs"
}

platform=$(pref_value runtime.platform.path)
esptool_path=$(pref_value tools.esptool_py.path)
if [[ $esptool_path == '{runtime.tools.esptool_py.path}' ]]; then
  esptool_path=$(pref_value runtime.tools.esptool_py.path)
fi
esptool_name=$(pref_value tools.esptool_py.cmd)
chip=$(pref_value build.mcu)
upload_speed=$(pref_value upload.speed)
project_name=$(pref_value build.project_name)
bootloader_addr=$(pref_value build.bootloader_addr)
esptool="$esptool_path/$esptool_name"

if [[ -z $platform || -z $esptool_path || -z $esptool_name || -z $chip || \
      -z $upload_speed || -z $project_name || -z $bootloader_addr ]]; then
  echo 'Arduino Builder did not provide the ESP32 upload properties' >&2
  exit 1
fi
if [[ ! -x $esptool ]]; then
  echo "ESP32 esptool executable not found: $esptool" >&2
  exit 1
fi
for artifact in "$build/$project_name.bootloader.bin" "$build/$project_name.partitions.bin" \
                "$platform/tools/partitions/boot_app0.bin" "$build/$project_name.bin"; do
  if [[ ! -f $artifact ]]; then
    echo "Required ESP32 upload artifact not found: $artifact" >&2
    exit 1
  fi
done

upload_flags=$(pref_value upload.flags)
upload_erase_cmd=$(pref_value upload.erase_cmd)
upload_extra_flags=$(pref_value upload.extra_flags)
if [[ $upload_flags == *'{'* || $upload_erase_cmd == *'{'* || $upload_extra_flags == *'{'* ]]; then
  echo 'Arduino Builder returned unresolved upload flags; choose a supported board configuration' >&2
  exit 1
fi
read -r -a upload_flag_args <<<"$upload_flags"
read -r -a upload_erase_args <<<"$upload_erase_cmd"
read -r -a upload_extra_args <<<"$upload_extra_flags"

command -v flock >/dev/null || { echo 'flock is required for bench locking' >&2; exit 1; }
exec 9>>/tmp/rubicon-agent-bench.lock
flock -n 9 || { echo 'Bench is busy; upload was not started.' >&2; exit 1; }
"$esptool" --chip "$chip" --port "$port" --baud "$upload_speed" \
  "${upload_flag_args[@]}" --before default-reset --after hard-reset write-flash \
  "${upload_erase_args[@]}" -z --flash-mode keep --flash-freq keep --flash-size keep \
  "$bootloader_addr" "$build/$project_name.bootloader.bin" \
  0x8000 "$build/$project_name.partitions.bin" \
  0xe000 "$platform/tools/partitions/boot_app0.bin" \
  0x10000 "$build/$project_name.bin" "${upload_extra_args[@]}"
echo 'Camera sketch uploaded successfully.'
