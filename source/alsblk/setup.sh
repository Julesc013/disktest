#!/bin/sh
# Compatibility entry. The historical install/uninstall commands include consent.
set -eu
usage() { echo 'Usage: sh setup.sh install|upgrade|repair|uninstall [--user|--system|--both]'; }
case ${1-} in
    -h|--help) usage; exit 0 ;;
    install|upgrade|repair|uninstall) action=$1 ;;
    *) usage >&2; exit 2 ;;
esac
[ "$#" -le 2 ] || { usage >&2; exit 2; }
scope=${2---user}
case "$scope" in
    --system) PATH=/usr/bin:/bin; export PATH ;;
    --user|--both) ;;
    *) usage >&2; exit 2 ;;
esac
if [ "$action" = repair ] && [ "$scope" = --both ]; then usage >&2; exit 2; fi
here=$(CDPATH='' cd -P "$(dirname -- "$0")" && pwd)
src=$here/alsblk.py
[ -f "$src" ] && [ ! -L "$src" ] || { echo "Missing regular alsblk.py" >&2; exit 1; }
expected=source
if [ "$expected" != source ]; then
    sum=$(sha256sum < "$src")
    [ "${sum%% *}" = "$expected" ] || { echo "Wrong bundled program" >&2; exit 1; }
fi
python3 -IBS -c 'import sys; sys.exit(sys.version_info < (3, 8))' || {
    echo "Python 3.8 or newer required" >&2
    exit 1
}
exec python3 -IBS "$src" --setup "$action" "$scope" --apply
