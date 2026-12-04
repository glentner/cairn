#!/usr/bin/env bash
# The browser smoke's system packages in CI: from the cache when it holds this runner image's
# set, else from the apt mirror, in tries of at most two minutes.
#
# `playwright install --with-deps` fetches its packages from the runner's Ubuntu mirror, which has
# crawled at tens of kB/s for a whole job. So a job that installs from the mirror keeps the `.deb`
# files apt downloaded, their checksums and the packages the install changed, and CI caches them,
# keyed on the runner image, Playwright and the browser. A later job on that image installs those
# files with apt, from the files alone, and never meets the mirror, then checks that the install
# changed exactly the packages the mirror's did, so the fonts the smoke measures are the ones
# `--with-deps` gives. A set that is incomplete, corrupt, refused by apt or that changes other
# packages is not used: the job installs from the mirror instead, with a warning, and stays green.
#
# The install step takes at most two tries' time (plus a few seconds to stop the last), whatever
# happens: time a refused set spends comes out of the mirror's tries.
#
#   .github/browser-deps.sh key BROWSER           print the cache key, as key=...
#   .github/browser-deps.sh install BROWSER DIR   install, from DIR when it holds a good set
#
# BROWSER is chromium (the headless shell) or webkit.
set -euo pipefail
export LC_ALL=C  # one sort order for the package lists `comm` and `diff` compare

ATTEMPT_SECONDS=${BROWSER_DEPS_ATTEMPT_SECONDS:-120}  # one try from the mirror; normal is 15-40 s
ARCHIVES=${BROWSER_DEPS_ARCHIVES:-/var/cache/apt/archives}
deadline=$((SECONDS + 2 * ATTEMPT_SECONDS))

case ${2:-} in
  chromium) browser=(--only-shell chromium) ;;
  webkit) browser=(webkit) ;;
  *) echo "usage: $0 key|install chromium|webkit [DIR]" >&2; exit 2 ;;
esac

key() {
  local version
  version=$(uv run playwright --version)  # "Version 1.65.2"
  echo "browser-deps-$1-$2-playwright-${version#Version }-$3"
}

installed() {  # every installed package, with its version and state
  dpkg-query -W -f '${binary:Package} ${Version} ${db:Status-Abbrev}\n' | sort
}

changed() {  # BEFORE: the installed packages' lines that are not in BEFORE
  comm -13 <(printf '%s\n' "$1") <(installed)
}

stop_apt() {
  # A stopped try can leave apt-get running under sudo (a signal to sudo's shell doesn't reach the
  # root apt-get), holding apt's locks and the step's output.
  sudo pkill -KILL -x 'apt-get|dpkg' || true
}

from_cache() {  # DIR BEFORE: install DIR's .deb files if all are there and intact; 2 if they
  # are, but don't fit this runner's base packages (runners of one image can differ, by cloud)
  local dir=$1 before=$2
  [[ -s $dir/SHA256SUMS && -s $dir/changed.txt ]] || return 1
  (cd "$dir" && sha256sum --check --quiet SHA256SUMS) || return 1
  [[ $(find "$dir" -name '*.deb' | wc -l) -eq $(wc -l <"$dir/SHA256SUMS") ]] || return 1
  # apt, not dpkg, so the files go in in dependency order (a library upgraded before the data
  # package that Breaks its old version). With no sources, apt can take nothing but these files
  # and what is installed, so it never meets the mirror. (Not --no-download: that refuses to copy
  # in the local files too.) Its dry run first leaves the system untouched when the set can't go
  # in, so the mirror's install still can.
  local apt=(sudo apt-get install --yes --no-install-recommends
    -o Dir::Etc::SourceList=/dev/null -o Dir::Etc::SourceParts=/dev/null)
  "${apt[@]}" --simulate "$dir"/*.deb >/dev/null || return 2
  "${apt[@]}" "$dir"/*.deb || return 2
  changed "$before" | diff "$dir/changed.txt" - >&2 || return 2
}

from_mirror() {  # DIR BEFORE: install with --with-deps, then keep what apt downloaded in DIR
  local dir=$1 before=$2 listing try bound status
  listing=$(ls "$ARCHIVES")
  for try in 1 2; do
    bound=$((deadline - SECONDS < ATTEMPT_SECONDS ? deadline - SECONDS : ATTEMPT_SECONDS))
    ((bound > 0)) || break
    stop_apt
    # The clean-up runs inside the try's bound: dpkg can be left half done by a stopped try.
    status=0
    timeout --kill-after=5 "$bound" bash -c \
      'sudo dpkg --configure -a; exec uv run playwright install --with-deps "$@"' \
      _ "${browser[@]}" || status=$?
    if ((status == 0)); then
      keep "$dir" "$listing" "$before"
      return 0
    elif ((status == 124 || status == 137)); then  # timeout's own: stopped, or killed after
      echo "::warning::Try $try: the browser's system packages did not install from the apt" \
        "mirror within $bound s."
    else
      echo "::warning::Try $try: installing the browser's system packages from the apt mirror" \
        "failed (exit $status; apt's output above)."
    fi
  done
  stop_apt
  echo "::error::The browser's system packages did not install from the apt mirror: no try" \
    "succeeded (the warnings above say why)."
  return 1
}

keep() {  # DIR LISTING BEFORE: the .deb files not in LISTING, their sums, the packages changed
  local dir=$1 listing=$2 before=$3 deb kept
  # A set that could not be used is set aside. A hit's key is never saved again, so even a partial
  # set kept here after a refused hit never reaches the cache.
  if [[ -e $dir ]]; then mv "$dir" "$dir.unused"; fi
  kept=$(mktemp -d)
  for deb in "$ARCHIVES"/*.deb; do
    [[ -e $deb ]] || continue
    grep -qxF "$(basename "$deb")" <<<"$listing" || cp "$deb" "$kept/"
  done
  if [[ -z $(ls "$kept") ]]; then
    echo "::warning::apt kept no .deb files, so there is nothing to cache."
    return 0
  fi
  (cd "$kept" && sha256sum -- *.deb >SHA256SUMS)
  changed "$before" >"$kept/changed.txt"
  mv "$kept" "$dir"
  echo "Kept $(($(wc -l <"$dir/SHA256SUMS"))) .deb files for the cache," \
    "changing $(($(wc -l <"$dir/changed.txt"))) packages."
}

case $1 in
  key)
    : "${ImageOS:?}" "${ImageVersion:?}"  # set on every GitHub-hosted runner
    echo "key=$(key "$ImageOS" "$ImageVersion" "$2")"
    ;;
  install)
    dir=${3:?usage: $0 install BROWSER DIR}
    before=$(installed)
    status=0; from_cache "$dir" "$before" || status=$?
    if ((status == 0)); then
      echo "Installed the browser's system packages from the cache, not the apt mirror. The" \
        "install changed the packages the mirror's did ($(($(wc -l <"$dir/changed.txt"))))."
      uv run playwright install "${browser[@]}"
      exit 0
    fi
    if ((status == 2)); then
      echo "::warning::The cached set does not fit this runner's base packages (apt above), so" \
        "the browser's system packages come from the apt mirror. Runners of one image can" \
        "differ; the set is still good for those it was built on."
    elif [[ -e $dir ]]; then
      echo "::warning::The cached set for this runner image could not be used (above), so the" \
        "browser's system packages come from the apt mirror. Delete the entry for the cache to" \
        "fill again: gh cache delete $(key "${ImageOS:-?}" "${ImageVersion:-?}" "$2")"
    else
      echo "The cache holds no set for this runner image: installing from the apt mirror."
    fi
    from_mirror "$dir" "$before"
    ;;
  *) echo "usage: $0 key|install chromium|webkit [DIR]" >&2; exit 2 ;;
esac
