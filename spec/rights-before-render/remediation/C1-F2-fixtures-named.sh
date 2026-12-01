#!/bin/sh
# Review cycle 1, F2: every test fixture that a command regenerates is named in AGENTS.md,
# in its commands and in its testing section, with the command and its commit rule. The
# fixtures are the files under tests/ that aren't Python; the commands are the tests that
# write a fixture when an environment variable says "write".
set -eu
cd "$(git rev-parse --show-toplevel)"
commands=$(sed -n '/^## Commands/,/^## /p' AGENTS.md)
testing=$(sed -n '/^### 9\. Tests/,/^### /p' AGENTS.md)
dirs=$(git ls-files tests | grep -v '\.py$' | xargs -n1 dirname | sort -u)
writers=$(git grep -l -E 'environ\.get\("[A-Z_]+"\) == "write"' -- tests)
test -n "$dirs" && test -n "$writers"
for d in $dirs; do
  printf '%s\n' "$testing" | grep -qF "\`$d/\`" || { echo "C1-F2: $d/ not in § 9 Tests"; exit 1; }
done
for w in $writers; do
  var=$(grep -o -E 'environ\.get\("[A-Z_]+"\) == "write"' "$w" | head -n1 | sed -E 's/.*"([A-Z_]+)".*/\1/')
  cmd="$var=write uv run pytest $w"
  printf '%s\n' "$commands" | grep -qF "$cmd" || { echo "C1-F2: '$cmd' not in Commands"; exit 1; }
  printf '%s\n' "$testing" | grep -qF "$cmd" || { echo "C1-F2: '$cmd' not in § 9 Tests"; exit 1; }
done
printf '%s\n' "$testing" | grep -qF 'in a commit of its own' || { echo "C1-F2: no commit rule"; exit 1; }
echo "C1-F2: ok ($(echo $dirs | wc -w | tr -d ' ') fixture dirs, $(echo $writers | wc -w | tr -d ' ') writers)"
