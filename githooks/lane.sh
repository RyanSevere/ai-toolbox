#!/bin/sh
################################################################################
# File: lane.sh
# Path: {PROJECT_ROOT}/githooks/lane.sh
# Created by: Ryan Severe
# Created: 2026-11-30
# Last Updated: 2026-12-02
# Description: The pre-merge lane command: sh .githooks/lane pre-merge
#              [<commit>] [<remote>], from the repository's root, for HEAD and
#              origin by default. Runs the tests gate for the commit with
#              TESTS_LANE=pre-merge, so only the 'run pre-merge:' lines run, in a
#              temporary worktree of the commit, and publishes the result as the
#              tag gate-report/<UTC stamp>/<commit>-pre-merge. A failed run is
#              published too, so the pull request's check can tell failed from
#              not run. A commit that declares no lane line publishes nothing.
#              Exits 0 only when the lane passed and its result reached the remote.
################################################################################
# ===========================================================================
#
#
#            "~,
#                *m,
#                   *9m;
#                       *%pg
#                          "YRWu
#                              *9$&w
#                                  *R$&w
#   ;j]@@W;                   *w,      79&&w;
#   :|*%MT"                     7&&w,      ?78BWw
# . ,|*       -p     ~            *R$$$gw,     '*MU@m,
#            =W/?*%NMWgw             *T&$F ,@w;     "*4[%m,
#              7R$$$$$$$$g          yg$$Gg$@@Hh!j ,w     "*w|j=,
#       ..     ]K@ww[T$Fff            >*MB&&@@Hh ]hk{!!~^     "*v'
#          '|;, *M@@&&$P                 $$&@HHH\  ` ;w,,   ,~""
#            "|jj]]%@F"                  ]$@@H, ;*M%P)a$$C  c
#           . :|j[M"                     ]@@HHr TfR4&$NE*,/~<'
#             `!||j]@@@A`                ]@@Hh~ *TT"" "* ^ r  '~
#                *ojKM"                  l@Hh~  "*|"'   /        `
#                                        @HHkC ,;!"
#                                       ]HHhr/|!"'
#                                       #Hhr!||"
#                             ,@r       hkr!||'
#                                      [k{|!"
#                                     (r!!"        r
#                                     !!"        r
#                                      ";      /
#                                             '
#                                            '
# ===========================================================================


set -u

here="$(dirname "$0")"
lane="${1:-}"
commit="${2:-HEAD}"
remote_name="${3:-origin}"
tab="$(printf '\t')"
lane_tmp=""

# Every temporary file lives in one folder, removed on every exit path.
cleanup() {
  [ -z "$lane_tmp" ] || rm -rf "$lane_tmp"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [ "$lane" != "pre-merge" ]; then
  echo "lane: unknown lane '$lane'. Usage: sh .githooks/lane pre-merge [<commit>] [<remote>]. The only lane is 'pre-merge'." >&2
  exit 1
fi

# A value that starts with a dash would be read by git as an option.
case "$commit" in
  -*)
    echo "lane: '$commit' does not resolve to a commit in this repository." >&2
    exit 1
    ;;
esac
case "$remote_name" in
  -*)
    echo "lane: '$remote_name' is not a remote name." >&2
    exit 1
    ;;
esac

if ! sha="$(git rev-parse --verify --quiet "$commit^{commit}" 2>/dev/null)" || [ -z "$sha" ]; then
  echo "lane: '$commit' does not resolve to a commit in this repository." >&2
  exit 1
fi

# shellcheck source=/dev/null
. "$here/lib/gate_config.sh"
# shellcheck source=/dev/null
. "$here/lib/test_decl.sh"
# shellcheck source=/dev/null
. "$here/lib/report_tag.sh"

if ! config_dir="$(gate_config config-dir)"; then
  echo "lane: refusing - .githooks/gate-config names no config-dir, so there is no telling where" >&2
  echo "      this repo declares its tests. Re-render it from its profile." >&2
  exit 1
fi

lane_tmp="$(mktemp -d)" || {
  echo "lane: could not make a temporary folder." >&2
  exit 1
}

# The declaration as the commit holds it, not as the working tree does. A commit with
# no file there declares no lane line.
if git show "$sha:$config_dir/test-roots" > "$lane_tmp/test-roots" 2>/dev/null; then
  if ! records="$(decl_commands "$lane_tmp/test-roots")"; then
    printf '%s\n' "$records" | grep -v "$tab" >&2 || true
    echo "lane: refusing - the commit's $config_dir/test-roots has a line the gate cannot read." >&2
    exit 1
  fi
else
  records=""
fi
if ! printf '%s\n' "$records" | grep -q "^pre-merge$tab"; then
  echo "lane: no pre-merge lane command is declared at $sha, so nothing ran and nothing was published."
  exit 0
fi

short="$(printf '%.12s' "$sha")"
echo "lane: running the pre-merge lane for $short. This can take a while."

# No pushed ref and no lane inherited from outside: the gate is told the lane here, and
# runs in a temporary worktree of the commit because it is given the commit.
unset PUSH_REMOTE_REF
started="$(date +%s)"
if detail="$(TESTS_LANE=pre-merge sh "$here/gates/tests.sh" "$sha" "" "$remote_name" 2>&1 < /dev/null)"; then
  status="pass"
else
  status="fail"
fi
seconds=$(( $(date +%s) - started ))
printf '%s\n' "$detail"

tag="gate-report/$(date -u +%Y%m%d-%H%M%S)/$sha-pre-merge"
printf '{\n  "commit": "%s",\n  "generated": "%s",\n  "lane": "pre-merge",\n  "status": "%s",\n  "seconds": %s,\n  "detail": "%s"\n}\n' \
  "$sha" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$status" "$seconds" \
  "$(printf '%s' "$detail" | json_escape)" > "$lane_tmp/report.json"

if ! publish_report_tag "$tag" "$lane_tmp/report.json" "pre-merge lane result for $sha" "$remote_name"; then
  echo "lane: the pre-merge lane $status for $short in ${seconds}s, and its result did not reach the remote '$remote_name'." >&2
  echo "      Nothing was published, so the pull request's check will still read it as not run. Fix the remote and run the lane again." >&2
  exit 1
fi

if [ "$status" = "pass" ]; then
  echo "lane: ran the pre-merge lane command(s) for $short in ${seconds}s: passed."
else
  echo "lane: ran the pre-merge lane command(s) for $short in ${seconds}s: FAILED. Fix the failure above and run the lane again."
fi
echo "lane: published $tag to $remote_name."
echo "lane: the pull request's pre-merge check does not read the result again by itself."
echo "      Re-run that failed job once the lane has passed."
[ "$status" = "pass" ]
