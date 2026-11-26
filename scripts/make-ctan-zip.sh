#!/usr/bin/env bash
#
# Build a CTAN-style zip archive.
#
# Usage:
#   scripts/make-ctan-zip.sh [package-id] [version]
#
# The archive has one top-level directory named after the package id.
# The Python script is copied into that directory under the package id
# (for example, texlive-autoinstall.py).
set -euo pipefail

PKG="${1:-texlive-autoinstall}"
VERSION="${2:-1.3.0}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$ROOT/dist"
STAGE="$DIST/$PKG"
ARCHIVE="$DIST/$PKG-$VERSION.zip"

if ! command -v zip >/dev/null 2>&1; then
  echo "error: zip is required" >&2
  exit 1
fi

rm -rf "$DIST"
mkdir -p "$STAGE"

cp "$ROOT/README.md" "$ROOT/LICENSE" "$ROOT/CHANGELOG.md" "$ROOT/AUTHORS.md" "$STAGE/"
cp "$ROOT/texlive-autoinstall.py" "$STAGE/$PKG.py"
cp -r "$ROOT/examples" "$STAGE/"

# Include documentation if it exists.  Do not include docs/, tests/,
# scripts/, .github/, or generated example output.
if [ -d "$ROOT/doc" ]; then
  cp -r "$ROOT/doc" "$STAGE/"
fi

(
  cd "$DIST"
  zip -r -X "$(basename "$ARCHIVE")" "$PKG"
)

echo "Created: $ARCHIVE"
echo
unzip -l "$ARCHIVE"
