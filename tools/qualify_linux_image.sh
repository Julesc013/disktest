#!/bin/bash
# Run the selected userspace offline after provisioning. No host block devices are passed.
set -euo pipefail
lane=$1
assets=$(realpath "$2")
receipt=$3
image=$(python3 -c 'import sys;sys.path.insert(0,"tools");from qualify_linux import IMAGES; print(IMAGES[sys.argv[1]])' "$lane")
case "$lane" in
  debian|ubuntu) setup='apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 coreutils util-linux e2fsprogs fio' ;;
  arch) setup='pacman -Syu --noconfirm --needed python coreutils util-linux e2fsprogs fio' ;;
  fedora|rocky) setup='dnf -y install python3 util-linux e2fsprogs fio' ;;
  alpine) setup='apk add --no-cache python3 coreutils util-linux e2fsprogs fio' ;;
  systemrescue) setup='' ;;
  *) exit 2 ;;
esac
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
if [[ "$lane" == systemrescue ]]; then
  iso="$scratch/$image"
  digest=$(python3 -c 'import sys;sys.path.insert(0,"tools");from qualify_linux import RESCUE_SHA256;print(RESCUE_SHA256)')
  curl --fail --location --retry 3 --output "$iso" "https://fastly-cdn.system-rescue.org/releases/13.03/$image"
  printf '%s  %s\n' "$digest" "$iso" | sha256sum --check --status
  xorriso -osirrox on -indev "$iso" -extract /sysresccd/x86_64/airootfs.sfs "$scratch/rootfs.sfs"
  sudo unsquashfs -no-progress -d "$scratch/rootfs" "$scratch/rootfs.sfs"
  sudo tar --numeric-owner -C "$scratch/rootfs" -cf - . | docker import - "disktest-rescue:verified" >/dev/null
  sudo rm -rf "$scratch/rootfs"
  prepared=disktest-rescue:verified
  identity="sha256:$digest"
else
  docker pull --platform linux/amd64 "$image"
  pinned=$(docker image inspect --format '{{index .RepoDigests 0}}' "$image")
  identity=${pinned##*@}
  printf 'FROM %s\nRUN %s\n' "$pinned" "$setup" > "$scratch/Dockerfile"
  docker build --platform linux/amd64 --tag "disktest-proof:$lane" "$scratch"
  prepared="disktest-proof:$lane"
fi
# Release builders deliberately produce private files. Populate a read-only
# public-asset mount without granting the container host DAC override.
mkdir "$scratch/downloads"
for item in "$assets"/*; do
  install -m 0444 "$item" "$scratch/downloads/"
done
chmod 0755 "$scratch/downloads"
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  --volume "$scratch/downloads:/assets:ro" --volume "$PWD/tools/qualify_linux.py:/qualify.py:ro" \
  --entrypoint /usr/bin/python3 "$prepared" -I -S -B /qualify.py \
  --assets /assets --lane "$lane" --image-identity "$identity" > "$receipt"
