#!/bin/bash
# Hosted Ubuntu verification only. Keep the source set local to each command.
set -euo pipefail
[[ $# -eq 1 ]] || exit 2
case "$1" in
  native) packages=(fio e2fsprogs util-linux zsh) ;;
  encoder) packages=(zstd) ;;
  delivery) packages=(zstd zsh) ;;
  rescue) packages=(xorriso squashfs-tools) ;;
  python38)
    packages=(build-essential libssl-dev zlib1g-dev libbz2-dev libreadline-dev
              libsqlite3-dev libffi-dev liblzma-dev libncursesw5-dev uuid-dev xz-utils curl)
    ;;
  *) echo "Unknown verification package set" >&2; exit 2 ;;
esac

source_list=/etc/apt/sources.list.d/ubuntu.sources
if [[ ! -s "$source_list" ]]; then
  source_list=/etc/apt/sources.list
fi
[[ -s "$source_list" ]] || { echo "Ubuntu distribution sources missing" >&2; exit 1; }
options=(-o "Dir::Etc::sourcelist=$source_list" -o Dir::Etc::sourceparts=-
         -o Acquire::Retries=3 -o APT::Get::List-Cleanup=false)
sudo apt-get "${options[@]}" update -qq --error-on=any
sudo apt-get "${options[@]}" install -y --no-install-recommends "${packages[@]}"
