#!/bin/bash
# All release routes download the same version-reviewed qualification set.
set -euo pipefail
run_id=$1
evidence_root=$2
interpreters=$(python3 -B tools/validation_lanes.py --list-interpreters)
linux=$(python3 -B tools/validation_lanes.py --list-linux)
[[ -n "$interpreters" && -n "$linux" ]]
while IFS= read -r series; do
  gh run download "$run_id" --name "validation-$series" --dir "$evidence_root/validation-$series"
done <<< "$interpreters"
while IFS= read -r lane; do
  gh run download "$run_id" --name "linux-$lane" --dir "$evidence_root/linux-userspace"
done <<< "$linux"
