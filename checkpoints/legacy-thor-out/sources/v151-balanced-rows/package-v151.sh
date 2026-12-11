#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
archive=Thor-v151-Balanced-Rows.zip
image=boot-thor-unixnu-v151-balanced-rows.img
test ! -e "$archive"
temp=$(mktemp -d "$PWD/v151-zip.XXXXXXXX")
trap 'rm -rf "$temp"' EXIT
/usr/bin/zip -q -6 "$temp/$archive" "$image" README-v151.md
mv -n "$temp/$archive" "$archive"
