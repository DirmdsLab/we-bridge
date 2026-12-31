#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
for component in . reader video gui src; do
    bash "$component/build.sh"
done
