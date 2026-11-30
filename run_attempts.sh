#!/usr/bin/env bash
# Run every pilot attempt in sequence, unattended. Stops at the first failure so a broken
# harness cannot burn the whole budget. Requires DEEPSEEK_API_KEY in the environment and the
# campaign hash as the only argument; every single run still confirms that hash for itself.
set -u
HASH="${1:?usage: run_attempts.sh <campaign-sha256> [attempts]}"
ATTEMPTS="${2:-3}"
for attempt in $(seq 1 "$ATTEMPTS"); do
  for task in commanded__commanded-171 rrrene__credo-1095; do
    out="validation_runs/deepseek-${task}-n${attempt}"
    if [ -e "$out" ]; then echo "SKIP $out (exists)"; continue; fi
    echo "=== $(date +%H:%M:%S) attempt ${attempt} ${task}"
    python launch_deepseek.py run --task "$task" --attempt "$attempt" \
      --confirm-campaign-sha256 "$HASH" --output "$out" || {
        echo "STOPPED: $task attempt $attempt exited $?"; exit 1; }
  done
done
echo "=== all attempts finished"
