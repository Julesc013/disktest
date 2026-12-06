#!/bin/bash
# Exact source-only fallback for a reviewed missing GitHub runner binary.
# No host/system Python replacement; install into a private runner directory.
set -euo pipefail
version=$1
prefix=$2
case "$version" in
  3.8.20)
    url='https://www.python.org/ftp/python/3.8.20/Python-3.8.20.tar.xz'
    # The official release archive, SHA-256 independently recorded by
    # pyenv python-build 3.8.20, blob a01e7b5a38e486faec9643c7ebaf4210573c1594.
    digest='6fb89a7124201c61125c0ab4cf7f6894df339a40c02833bfd28ab4d7691fafb4'
    ;;
  *) echo "No reviewed source fallback for $version" >&2; exit 2 ;;
esac
[[ "$prefix" == "$RUNNER_TEMP/"* && ! -e "$prefix" ]]
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends build-essential libssl-dev zlib1g-dev libbz2-dev \
  libreadline-dev libsqlite3-dev libffi-dev liblzma-dev libncursesw5-dev uuid-dev xz-utils curl
build=$(mktemp -d "$RUNNER_TEMP/cpython-build-XXXXXX")
trap 'rm -rf "$build"' EXIT
archive="$build/Python-$version.tar.xz"
curl --fail --location --retry 3 --proto '=https' --output "$archive" "$url"
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check --status
tar -xJf "$archive" -C "$build"
cd "$build/Python-$version"
./configure --prefix="$prefix" --with-ensurepip=install
make -j"$(nproc)"
make install
actual="$prefix/bin/python3.8"
"$actual" -I -B -c 'import sys, ssl, hashlib, bz2, lzma, ctypes, sqlite3, venv, ensurepip; assert sys.version_info[:3] == (3,8,20); print(sys.version, ssl.OPENSSL_VERSION)'
"$actual" -I -B -m ensurepip --version
ln -s python3.8 "$prefix/bin/python"
printf '%s\n' "$prefix/bin" >> "$GITHUB_PATH"
printf 'Verified CPython source %s SHA256 %s; executable %s\n' "$version" "$digest" "$actual"
