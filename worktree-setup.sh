#!/usr/bin/env bash
set -euo pipefail

# The caller supplies the target worktree as the working directory.
# Idempotent. A stray untracked silver/ (e.g. only silver/target, left by a
# build) blocks submodule checkout, so clear it when the submodule is absent.
if [ ! -e silver/.git ] && [ -d silver ]; then
  rm -rf silver
  mkdir silver
fi
git submodule sync -- silver
git submodule update --init --recursive -- silver
