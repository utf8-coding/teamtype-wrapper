#!/bin/sh
# Remove empty directories left in a Teamtype project.
#
# Teamtype syncs files, not directories. Deleting or moving files leaves
# empty parent directories behind on peers. This is the cleanup step Git
# performs on checkout. It skips every hidden directory (including
# .teamtype, .git and other VCS dirs).
#
# Keep an empty directory on purpose by placing a .gitkeep file in it.
#
# Usage: tt-prune [--delete] [PROJECT_DIR]
# Without --delete it only lists the directories.

set -eu

usage() {
    echo "usage: $0 [--delete] [PROJECT_DIR]" >&2
    exit 2
}

delete=0
root=.

while [ $# -gt 0 ]; do
    case "$1" in
        --delete) delete=1 ;;
        -h|--help) usage ;;
        --) shift; break ;;
        -*) echo "unknown option: $1" >&2; usage ;;
        *) root=$1 ;;
    esac
    shift
done

[ -d "$root" ] || { echo "not a directory: $root" >&2; exit 2; }
root=$(cd "$root" && pwd -P)

if [ "$delete" -eq 1 ]; then
    cd "$root"
    find . -depth -mindepth 1 -type d -empty ! -path '*/.*' -exec rmdir {} \;
else
    cd "$root"
    find . -depth -mindepth 1 -type d -empty ! -path '*/.*' -print
fi
