#!/bin/sh
# Review cycle 1, F1 to F3 and the fix check's N1: the guards it added to tests/test_smoke_waits.py ran and passed.
# Runs that file with pytest's per-test report and finds each label PASSED; red when one is
# missing or pytest itself fails. Footprint: one pytest process, no browser.
main() {
    top=$(git rev-parse --show-toplevel) || return 2
    cd "$top" || return 2
    log=$(uv run pytest -p no:cacheprovider -rA tests/test_smoke_waits.py 2>&1) || {
        printf '%s\n' "$log" | tail -20; echo "red C1-guards: pytest failed"; return 1; }
    status=0
    for name in test_only_waits_py_may_look_at_animations \
        test_sent_matches_the_method_and_the_whole_path \
        test_until_polls_until_the_state_arrives test_until_fails_with_what_it_last_saw \
        test_the_fail_line_carries_the_report_whole \
        test_a_lost_act_reaches_the_fail_line_whole; do
        if printf '%s\n' "$log" | grep -q "^PASSED tests/test_smoke_waits.py::$name\$"; then
            echo "ok  C1-guards: $name"
        else
            echo "red C1-guards: $name didn't pass"; status=1
        fi
    done
    return $status
}
main "$@"; exit $?
