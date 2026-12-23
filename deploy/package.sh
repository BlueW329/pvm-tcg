#!/bin/sh
# Export tracked files from a single revision. Never include a local pilot database.
set -eu
cd "$(git rev-parse --show-toplevel)"
revision=$(git rev-parse --verify "${1:-HEAD}^{commit}")
name="pvm-tcg-$(git rev-parse --short "$revision")"
# backend.local loads the synthetic collection fixture even in pilot mode.
git archive --prefix="$name/" --format=tar.gz "$revision" -- \
    backend data participant renderer deploy docs assets tests/fixtures/collection.json
