#!/bin/sh
# Only the original short forms imply consent. Forward every other option unchanged.
set -eu
case ${1-} in
    install|upgrade|repair|uninstall)
        if [ "$#" -eq 1 ]; then
            set -- "$1" --user --apply
        elif [ "$#" -eq 2 ]; then
            case "$2" in --user|--system|--both) set -- "$@" --apply ;; esac
        fi ;;
    ''|-h|--help)
        echo 'Usage: sh setup.sh ACTION [OPTIONS]'
        echo 'Short install, upgrade, repair and uninstall commands with only a scope apply immediately (default --user).'
        echo 'Add --dry-run for a preview. The options below also work here.' ;;
esac
for option do
    if [ "$option" = --system ]; then PATH=/usr/bin:/bin; export PATH; fi
done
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
exec python3 -IBS "$src" --setup "$@"
