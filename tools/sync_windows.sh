#!/usr/bin/env bash
# A0: copy this repository (the only place the code is changed) over the
# Windows test copy, C:\AOOP3D\code. One way: whatever was changed there is
# lost. The Windows environment, C:\AOOP3D\.venv, is left alone.
#
#   tools/sync_windows.sh
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
target="/mnt/c/AOOP3D/code"
mkdir -p "$target"
cd "$root"
staging="$(mktemp -d)"
trap 'rm -rf "$staging"' EXIT
# The files git tracks and the new ones it does not ignore, as they are now.
git ls-files -co --exclude-standard -z | while IFS= read -r -d '' file; do
    [ -f "$file" ] && printf '%s\0' "$file"
done | rsync -a --from0 --files-from=- ./ "$staging/"
cat > "$staging/DO_NOT_EDIT_HERE.txt" <<NOTE
這是 Windows 測試副本，不要在這裡修改程式。
程式只在 WSL 的 $root 修改，
再執行 tools/sync_windows.sh 覆蓋過來；這裡的改動會全部消失。
版本：$(git rev-parse --short HEAD)$(git diff --quiet HEAD && [ -z "$(git ls-files -o --exclude-standard)" ] || echo "，含未提交的改動")
NOTE
rsync -rt --delete --exclude=__pycache__ --exclude=frontend3d_shots "$staging/" "$target/"
echo "synced $(git rev-parse --short HEAD) to C:\\AOOP3D\\code"
