#!/usr/bin/env bash
set -euo pipefail
base=$(git symbolic-ref --short refs/remotes/origin/HEAD)
git diff --check "$base"...HEAD
