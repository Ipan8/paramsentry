#!/usr/bin/env bash
# ParamSentry 2-minute tour. Live parts need network; diff/tests are offline.
set -u
cd "$(dirname "$0")"
echo "== 1. Live snapshot (free Taoswap API, no key) =="
python3 paramsentry.py snapshot --netuids 1,8,9,19,64 --out /tmp/paramsentry-snap.json || echo "(offline? skipping live snapshot)"
echo
echo "== 2. Audit live configuration =="
python3 paramsentry.py audit /tmp/paramsentry-snap.json --md 2>/dev/null || python3 paramsentry.py audit examples/live-snapshot.json --md
echo
echo "== 3. Diff: live vs synthetic mutation (labelled synthetic) =="
python3 paramsentry.py diff examples/live-snapshot.json examples/synthetic-mutated-snapshot.json --md
echo "diff exit=$? (2 = high/critical governance change)"
echo
echo "== 4. Tests =="
python3 -m unittest discover -s tests 2>&1 | tail -3
