#!/usr/bin/env bash
# Spec §5 / docs/workflow.md dry run of experiment 012's pipeline (20_ to 23_) on synthetic worlds.
#
# zero:        no effect on any contrast. 22_model --expect: H1 not supported on either
#              platform, H3 / H5 / H6 not REAL (Holm), controls pass; secondaries reported.
# above_sesoi: every contrast planted above its SESOI. H1 supported on both platforms,
#              H3 / H5 / H6 / H3b / H7 REAL; H2 and H6b reported.
# realistic:   pilot and exploration magnitudes. H1 supported, H6 REAL, controls pass.
# partc_fail:  set A and set B share most domains. H_pos_C fails, Part C stops
#              (H5 and H6 not tested), 22_model exits 4, 23_robustness still runs Parts A/B.
# broken_join: every Part A/B answer filed under a random prompt of its run. H_pos fails,
#              22_model exits 1 and 23_robustness refuses.
#
# A single seeded world can return a false REAL by chance; the rates are in results/power.md.
# Everything lands under data/interim/synthetic/<world>/ and results/synthetic/<world>/
# (gitignored); real data are never read.
# Usage: experiments/012-source-churn-vs-shortlist/pipeline/check_synthetic.sh
set -euo pipefail

PIPELINE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$PIPELINE/../../.." && pwd)"
cd "$REPO"
run() { uv run python "$PIPELINE/$1" "${@:2}"; }

for w in zero above_sesoi realistic; do
  echo "=== $w ==="
  run 20_answers.py --synthetic "$w"
  run 21_audits.py --synthetic "$w" > /dev/null
  run 22_model.py --synthetic "$w" --expect | sed -n '/dry-run check/,$p'
  run 23_robustness.py --synthetic "$w"
done

echo "=== partc_fail: H_pos_C must stop Part C (exit 4) ==="
run 20_answers.py --synthetic partc_fail > /dev/null
run 21_audits.py --synthetic partc_fail > /dev/null
set +e
run 22_model.py --synthetic partc_fail --expect | sed -n '/dry-run check/,$p'
status=${PIPESTATUS[0]}
set -e
if [ "$status" -ne 4 ]; then
  echo "expected exit 4 (Part C stopped) from 22_model, got $status" >&2
  exit 1
fi
run 23_robustness.py --synthetic partc_fail

echo "=== broken_join: H_pos must stop the study (exit 1) ==="
run 20_answers.py --synthetic broken_join > /dev/null
run 21_audits.py --synthetic broken_join > /dev/null
set +e
out="$(mktemp)"
run 22_model.py --synthetic broken_join > "$out"
status=$?
grep "FAIL: STOP" "$out" | head -3
rm -f "$out"
run 23_robustness.py --synthetic broken_join > /dev/null 2>&1
rstatus=$?
set -e
if [ "$status" -ne 1 ]; then
  echo "expected exit 1 from H_pos, got $status" >&2
  exit 1
fi
if [ "$rstatus" -eq 0 ]; then
  echo "23_robustness.py ran after a failed H_pos" >&2
  exit 1
fi
echo "=== every dry-run world behaved as planted ==="
