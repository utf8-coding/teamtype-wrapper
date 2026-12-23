#!/usr/bin/env bash
# Build locally. Nothing here installs a service or an editor extension.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
commit=009c1931a783fd4653246dc20c6225a272777ce0
digest=917b34f40033c1be3603792cab69ed80042899b9722a708a9f87bc090bec782a
target=x86_64-unknown-linux-musl
out=${OUT_DIR:-"$here/../bin/durable"}
mkdir -p "$out"
out=$(realpath "$out")
build=$(mktemp -d "${TMPDIR:-/tmp}/teamtype-build.XXXXXXXX")
trap 'rm -rf -- "$build"' EXIT
archive=${UPSTREAM_ARCHIVE:-"$build/upstream.tar.gz"}
if [[ -z ${UPSTREAM_ARCHIVE:-} ]]; then
    curl --fail --location --retry 3 "https://codeload.github.com/teamtype/teamtype/tar.gz/$commit" -o "$archive"
fi
echo "$digest  $archive" | sha256sum --check -
tar -xzf "$archive" -C "$build"
cd "$build/teamtype-$commit"
patch --batch --fuzz=0 -p1 < "$here/teamtype.patch"
export VERGEN_GIT_SHA=$commit VERGEN_GIT_COMMIT_DATE=2026-10-28 VERGEN_GIT_DIRTY=true VERGEN_GIT_DESCRIBE=v0.9.3
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-"$PWD/target"}
export CARGO_PROFILE_RELEASE_OPT_LEVEL=2 CARGO_PROFILE_RELEASE_STRIP=symbols
export CARGO_PROFILE_TEST_OPT_LEVEL=0 CARGO_PROFILE_TEST_DEBUG=0
cargo test --locked -p teamtype
cargo build --locked --release --target "$target" -p teamtype --bin teamtype
install -m 755 "$CARGO_TARGET_DIR/$target/release/teamtype" "$out/teamtype"
"$out/teamtype" --version | grep -F 'teamtype 0.1.2_beta (durable-v1 '
cp LICENSES/AGPL-3.0-or-later.txt "$out/"
if [[ ${BUILD_EDITOR:-0} == 1 ]]; then
    cd vscode-plugin
    npm ci --ignore-scripts --no-audit --no-fund
    npm run compile
    python3 "$here/package-editor.py" "$out/teamtype-durable.vsix"
    python3 -m zipfile -e "$out/teamtype-durable.vsix" "$build/vsix"
    node "$here/editor-events.cjs" "$build/vsix/extension/out/extension.js"
fi
cd "$out"
files=(teamtype AGPL-3.0-or-later.txt)
if [[ ${BUILD_EDITOR:-0} == 1 ]]; then files+=(teamtype-durable.vsix); fi
sha256sum "${files[@]}" > SHA256SUMS
