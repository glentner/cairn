#!/bin/sh
# Gate checks for the object-storage cycle that pytest can't make.
#   sh spec/object-storage/verify/gate.sh hygiene   no new dependency; no spec ids in the cycle's code
#   sh spec/object-storage/verify/gate.sh docs      R9's sections and examples present, the hand-copy advice gone
# Footprint: one process at a time, a few MB; no network, no servers. Squash-safe: the base is
# ${GATE_BASE:-$(git merge-base HEAD main)}. Reads the working tree (a phase stages before it runs).

main() {
  cd "$(git rev-parse --show-toplevel)" || return 1
  base=${GATE_BASE:-$(git merge-base HEAD main)} || { echo "red: no base (main)"; return 1; }
  git cat-file -e "${base}^{commit}" 2>/dev/null || { echo "red: base $base is not a commit"; return 1; }
  case "$1" in
    hygiene) hygiene ;;
    docs) docs ;;
    *) echo "usage: gate.sh hygiene|docs"; return 2 ;;
  esac
}

hygiene() {
  if ! git diff --quiet "$base" -- pyproject.toml uv.lock; then
    echo "red: pyproject.toml or uv.lock changed (the bucket adds no dependency)"; return 1
  fi
  echo "ok no-new-dependency"
  # The cycle's source and test files, added or changed since the base (tracked or staged).
  files=$(git diff --name-only --diff-filter=AM "$base" -- src tests)
  [ -n "$files" ] || { echo "red: no source or test changes since $base"; return 1; }
  # shellcheck disable=SC2086
  git grep -nIP '\b[RPQ][0-9]+\b' -- $files
  status=$?
  case $status in
    0) echo "red: spec ids in source or tests (above)"; return 1 ;;
    1) echo "ok no-spec-ids" ;;
    *) echo "red: git grep failed ($status)"; return 1 ;;
  esac
}

docs() {
  for f in README.md docs/deploy.md docs/architecture.md; do
    test -f "$f" || { echo "red: $f missing"; return 1; }
  done
  need() { grep -qF -- "$2" "$1" || { echo "red: $1 lacks: $2"; return 1; }; }
  for name in CAIRN_BUCKET_NAME CAIRN_BUCKET_ENDPOINT CAIRN_BUCKET_REGION CAIRN_BUCKET_KEY_ID \
      CAIRN_BUCKET_KEY_SECRET; do
    need README.md "$name" && need docs/deploy.md "$name" || return 1
  done
  need docs/architecture.md "bucket.py" || return 1
  need docs/deploy.md "files/<aa>/<sha256>" || return 1
  need docs/deploy.md "backups/<name>.db" || return 1
  need docs/deploy.md "password hashes" || return 1
  need docs/deploy.md "cairn restore --bucket" || return 1
  need docs/deploy.md "Expiration" || return 1
  # The lifecycle example expires backups/ only: a rule on files/ would strand backups naming
  # files the bucket dropped. The example policy lets the copy list, put and get, never delete.
  grep -qE 'Prefix.{0,6}backups/' docs/deploy.md || { echo "red: no lifecycle Prefix on backups/"; return 1; }
  if grep -qE 'Prefix.{0,6}(files/|"")|Prefix>[[:space:]]*<' docs/deploy.md; then
    echo "red: a lifecycle Prefix other than backups/"; return 1
  fi
  for action in s3:ListBucket s3:PutObject s3:GetObject; do
    need docs/deploy.md "$action" || return 1
  done
  if grep -qE 's3:DeleteObject|s3:\*' docs/deploy.md; then
    echo "red: the example policy grants delete or every action"; return 1
  fi
  echo "ok docs-sections"
  for gone in "Copy one off the server now and then" "The backups to copy off the server are in"; do
    if grep -qF -- "$gone" docs/deploy.md README.md; then
      echo "red: the hand-copy advice is still there: $gone"; return 1
    fi
  done
  echo "ok hand-copy-advice-gone"
}

main "$@"; exit $?
