#!/bin/sh
# Managed local copy of Adaptive LSBLK. No package manager or shell profile changes.
set -eu
umask 022
die() { printf 'alsblk setup: %s\n' "$*" >&2; exit 1; }
usage() { echo 'Usage: sh setup.sh install|uninstall [--user|--system|--both]'; }
case ${1-} in
    -h|--help) usage; exit 0 ;;
    install|uninstall) action=$1 ;;
    *) usage >&2; exit 2 ;;
esac
[ "$#" -le 2 ] || { usage >&2; exit 2; }
scope=${2---user}
here=$(CDPATH='' cd -P "$(dirname -- "$0")" && pwd)
uid=$(id -u)
case "$scope" in
    --user|--both)
        [ "$uid" != 0 ] || die "run $scope as the intended user, without sudo"
        case ${HOME-} in /*) prefix=$HOME/.local ;; *) die "HOME must be absolute" ;; esac
        if [ "$scope" = --both ]; then
            command -v sudo >/dev/null || die "use --user and run --system separately as root"
        fi ;;
    --system)
        [ "$uid" = 0 ] || die "use sudo sh setup.sh $action --system"
        PATH=/usr/bin:/bin
        export PATH
        prefix=/usr/local ;;
    *) usage >&2; exit 2 ;;
esac

bin=$prefix/bin
store=$prefix/share/alsblk
cmd=$bin/alsblk
hash() { result=$(sha256sum < "$1") || return 1; printf '%s\n' "${result%% *}"; }
# The release builder replaces this value in the ZIP. A source checkout needs no sidecar.
expected=source
if [ "$action" = install ]; then
    src=$here/alsblk.py
    [ -f "$src" ] && [ ! -L "$src" ] || die "missing regular file $src"
    sum=$(hash "$src")
    [ "$expected" = source ] || [ "$sum" = "$expected" ] || die "wrong bundled program"
    python3 -IBS -c 'import sys; sys.exit(sys.version_info < (3, 8))' || die "need Python 3.8 or newer"
fi

for dir in "$prefix" "$bin" "$prefix/share" "$store"; do
    [ ! -L "$dir" ] || die "refusing linked directory $dir"
    if [ ! -d "$dir" ]; then
        [ "$action" = install ] || continue
        mkdir -p -- "$dir"
    fi
    if [ "$scope" = --system ]; then
        [ "$(stat -c %u "$dir")" = 0 ] && [ -z "$(find "$dir" -maxdepth 0 -perm /022 -print)" ] ||
            die "system directory must be root-owned and protected: $dir"
    fi
done

old=
dest=
if [ -d "$store" ]; then
    exec 9<"$store"
    flock -n 9 || die "another setup is active in $prefix"
fi
if [ -L "$cmd" ]; then
    target=$(readlink "$cmd")
    name=${target##*/}
    [ "$target" = "../share/alsblk/$name" ] || die "unmanaged link $cmd"
    old=$store/$name
    [ -f "$old" ] && [ ! -L "$old" ] || die "missing or linked payload $old"
    [ "$(hash "$old").py" = "$name" ] || die "locally modified $old"
elif [ -e "$cmd" ]; then
    die "unmanaged command $cmd"
fi

tmp=
staged=
added=
switched=no
finish() {
    status=$?
    trap - 0 HUP INT TERM
    if [ "$status" != 0 ]; then
        if [ "$switched" = yes ]; then
            if [ -n "$old" ]; then
                mv -Tf "$tmp/before" "$cmd" || die "restore $tmp/before manually"
            elif [ -L "$cmd" ] && [ "$(readlink "$cmd")" = "../share/alsblk/$sum.py" ]; then
                rm "$cmd"
            fi
        fi
        if [ -n "$added" ]; then rm -f "$added"; fi
    fi
    if [ -n "$staged" ]; then rm -f "$staged"; fi
    if [ -n "$tmp" ]; then rm -f "$tmp/before" "$tmp/next"; rmdir "$tmp"; fi
    exit "$status"
}
trap finish 0
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

if [ "$action" = install ]; then
    dest=$store/$sum.py
    if [ "$old" != "$dest" ]; then
        tmp=$(mktemp -d "$bin/.alsblk.XXXXXXXX")
        staged=$(mktemp "$store/.stage.XXXXXXXX")
        cp "$src" "$staged"
        chmod 755 "$staged"
        [ "$(hash "$staged")" = "$sum" ] || die "payload changed during install"
        identity=$(python3 -IBS "$staged" --auto-version)
        case "$identity" in "alsblk "[0-9]*) ;; *) die "invalid program identity" ;; esac
        ln -T "$staged" "$dest" || die "destination exists: $dest"
        added=$dest
        ln -s "../share/alsblk/$sum.py" "$tmp/next"
        if [ -n "$old" ]; then ln -s "$target" "$tmp/before"; fi
        switched=yes
        mv -Tf "$tmp/next" "$cmd"
    fi
    actual=$("$cmd" --auto-version)
    [ "$actual" = "$(python3 -IBS "$dest" --auto-version)" ] || die "installed command mismatch"
elif [ -n "$old" ]; then
    tmp=$(mktemp -d "$bin/.alsblk.XXXXXXXX")
    ln -s "$target" "$tmp/before"
    switched=yes
    rm "$cmd"
fi

# Retain the user rollback link until the second scope has succeeded.
if [ "$scope" = --both ]; then
    sudo -- /bin/sh "$here/setup.sh" "$action" --system 9<&-
fi
switched=no
added=
if [ -n "$old" ] && [ "$old" != "$dest" ]; then rm "$old"; fi
printf '%s complete: %s\n' "$action" "$cmd"
if [ "$action" = install ] && [ "$(command -v alsblk || :)" != "$cmd" ]; then
    printf 'Check PATH, then run %s --auto-version\n' "$cmd"
fi
