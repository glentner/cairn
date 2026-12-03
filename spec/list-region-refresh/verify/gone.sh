#!/bin/sh
# The routing that guessed what a page draws is gone from the index, by name and by behaviour:
# 1. no name of it under src/;
# 2. hx-swap-oob only in the files allowed to keep it (vendored htmx, the admin tables, API keys,
#    an attachment's rename, a project's clip, and the fragment layout's pane for navigation);
# 3. no route reads where a change came from or which page asked (`from`, `mine`, `p`, and
#    `completed` outside the person's-view routes in views.py), and only routes/tasks.py reads
#    HX-Current-URL (in `redraw`);
# 4. tasks/oob.html, tasks/changed.html and fields/changed.html out of the index.
# Runs from the repo root whatever the caller's directory; a git error is red, never "not found".
# Footprint: a few git greps; no servers.
NAMES='_around|is_drawn|_changed\b|_pane_after|row_context|settle_rows|_pane_shows|_value_changed|columns_context|current_list|is_mine|IS_MINE|branch_oob|sub_oob|value_oob|oob_(row|parent|kid|sub|remove|pane|history)|in_list|in_this_list|tasks/oob\.html|tasks/changed\.html|fields/changed\.html'
OOB_ALLOWED='^src/cairn/web/(static/js/[A-Za-z-]+\.min\.js|templates/(account/api_keys|admin/doors_table|admin/people_table|admin/teams_list|components/attachments|components/project_clip|layouts/fragment)\.html)$'
DEAD='src/cairn/web/templates/tasks/oob.html src/cairn/web/templates/tasks/changed.html src/cairn/web/templates/fields/changed.html'

# Print matches; return 0 when there are none, 1 when there are, 2 on a git error.
none() {
  git grep --cached "$@"
  case $? in 0) return 1 ;; 1) return 0 ;; *) echo "red: git grep failed"; return 2 ;; esac
}

main() {
  cd "$(git rev-parse --show-toplevel)" || return 2
  red=0
  none -nE "$NAMES" -- src; rc=$?; [ "$rc" -eq 2 ] && return 2; [ "$rc" -ne 0 ] && red=1
  files=$(git grep --cached -l 'hx-swap-oob' -- src); [ $? -gt 1 ] && { echo "red: git grep failed"; return 2; }
  stray=$(printf '%s\n' "$files" | grep -vE "$OOB_ALLOWED" | grep -v '^$')
  [ -n "$stray" ] && { echo "hx-swap-oob outside the allowed files:"; echo "$stray"; red=1; }
  none -nE 'data\.get\("(from|mine|p)"' -- src/cairn/web/routes; rc=$?
  [ "$rc" -eq 2 ] && return 2; [ "$rc" -ne 0 ] && red=1
  none -nE 'data\.get\("completed"' -- src/cairn/web/routes ':(exclude)src/cairn/web/routes/views.py'; rc=$?
  [ "$rc" -eq 2 ] && return 2; [ "$rc" -ne 0 ] && red=1
  none -niE 'hx-current-url' -- src/cairn/web/routes ':(exclude)src/cairn/web/routes/tasks.py'; rc=$?
  [ "$rc" -eq 2 ] && return 2; [ "$rc" -ne 0 ] && red=1
  for path in $DEAD; do
    if git ls-files --cached --error-unmatch "$path" >/dev/null 2>&1; then
      echo "$path is still in the index"; red=1
    fi
  done
  if [ "$red" -ne 0 ]; then echo "red: the guessing routing is still here"; return 1; fi
  echo "ok gone"
}
main "$@"; exit $?
