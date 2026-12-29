#!/bin/bash
# Reproduce CI using tracked input only, including the pinned predecessor.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
old=$(python3 -B -c 'import sys; sys.path.insert(0,"tools"); from validation_lanes import RC16_COMMIT; print(RC16_COMMIT)')
test "$(git rev-parse 'v0.9.0-rc.16^{commit}')" = "$old"
git -c tar.umask=0022 archive HEAD tools/guest source/disktest run.py install.py tools/disktest_launcher.py tools/inventory_custody.py |
  tar -xf - -C "$stage"
git -c tar.umask=0022 archive --prefix=rc16/ "$old" source/disktest run.py install.py tools/disktest_launcher.py tools/inventory_custody.py |
  tar -xf - -C "$stage"
docker build -t disktest-guest -f "$stage/tools/guest/Dockerfile" "$stage"
