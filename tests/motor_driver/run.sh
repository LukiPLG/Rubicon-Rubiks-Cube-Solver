#!/bin/sh
set -eu

test_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_dir=$(CDPATH= cd -- "$test_dir/../.." && pwd)
build_dir=$(mktemp -d "${TMPDIR:-/tmp}/rubicon-motor-test.XXXXXX")
trap 'rm -rf "$build_dir"' EXIT HUP INT TERM

"${CXX:-c++}" -std=c++11 -Wall -Wextra -Werror -pedantic \
  -I "$test_dir" \
  "$repo_dir/Assets/Kod/Arduino_Motor_Test/MotorDriver.cpp" \
  "$test_dir/motor_driver_test.cpp" \
  -o "$build_dir/motor_driver_test"
"$build_dir/motor_driver_test"
