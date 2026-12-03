#!/bin/sh
# C1-F1, C1-F2: the smoke passed, and its step 24 line names the checks review 1 asked for.
# Usage: sh C1-F1-step24-labels.sh <smoke log>
log="$1"
grep -q '^smoke: all [0-9]* steps passed' "$log" || { echo "the smoke did not pass"; exit 1; }
line=$(grep '^PASS 24 ' "$log") || { echo "no PASS line for step 24"; exit 1; }
for label in sorted-column refused-drop archived-column; do
  case "$line" in
    *"$label"*) ;;
    *) echo "step 24 did not pass $label"; exit 1 ;;
  esac
done
echo "step 24 passed sorted-column, refused-drop and archived-column"
