#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
node tests/ui.js
python3 -m unittest discover -s tests
for test in tests/test.sh tests/activation.sh gui/test.sh reader/test.sh; do bash "$test"; done
for test in tests/export/check.py tests/combined.py video/{async_test,source_test,audio_test,profile_test,pair}.py; do
    python3 "$test"
done
bash tests/export/tests.sh
