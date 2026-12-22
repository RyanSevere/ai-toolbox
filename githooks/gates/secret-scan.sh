#!/bin/sh
################################################################################
# File: secret-scan.sh
# Path: {PROJECT_ROOT}/githooks/gates/secret-scan.sh
# Created by: Ryan Severe
# Created: 2026-09-26
# Last Updated: 2026-12-22
# Description: Refuses a push where a line added by any commit in it carries a
#              credential shape: a private key header, a bare 32-hex token, or an env-style
#              NAME=value where NAME ends in KEY, TOKEN, SECRET or PASSWORD and
#              the value is long and not a placeholder. Heuristic by design -
#              a line can opt out with 'secret-scan: allow'. The
#              shapes are in .githooks/lib/secret_shapes.py, shared
#              with the write-observer hook. A feature branch is scanned from
#              where it left the deploy branch, not from its previous push.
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

local_sha="${1:-HEAD}"
remote_sha="${2:-}"
allow="secret-scan: allow"

# The new lines are the ones since the branch left the deploy branch, so both a new and
# an existing branch are scanned from the merge base (commit_range.sh has the existing
# branch's cases). Anything unknown scans every line: an unknown is never a narrower scan.
remote="${3:-origin}"
# shellcheck source=/dev/null
. "$(dirname "$0")/../lib/gate_config.sh"
# shellcheck source=/dev/null
. "$(dirname "$0")/../lib/commit_range.sh"
range_base="" range_line=""  # set by existing_branch_base
if is_new_branch "$remote_sha"; then
  if deploy_branch="$(gate_config deploy-branch)" \
      && base="$(git merge-base "$local_sha" "refs/remotes/$remote/$deploy_branch" 2>/dev/null)" \
      && [ -n "$base" ]; then
    echo "scanning from merge-base with $remote/$deploy_branch"
  else
    base=""
    echo "scanning the whole history (new branch, no merge base)"
  fi
else
  existing_branch_base "$local_sha" "$remote_sha" "$remote"
  base="$range_base"
  echo "$range_line"
fi
if [ -z "$base" ] || ! git cat-file -e "$base^{commit}" 2>/dev/null; then
  base="$(git hash-object -t tree /dev/null)"
fi

work="$(mktemp -d)" || { echo "REFUSED: no temporary directory."; exit 1; }
trap 'rm -rf "$work"' EXIT

unread() {
  echo "REFUSED: could not read the commits this push adds, so none were scanned."
  exit 1
}

# Every commit in the range is read. A base that is not a commit excludes nothing.
# shellcheck source=/dev/null
. "$(dirname "$0")/../lib/pushed_lines.sh"
: > "$work/locs"
: > "$work/texts"
if git cat-file -e "$base^{commit}" 2>/dev/null; then
  set -- "^$base"
else
  set --
fi
pushed_lines "$work" "$local_sha" "$@" || unread

# The shapes live in one place, the core's secret_shapes.py, rendered beside the gates.
# The write-observer hook reads the same file, so the two cannot drift.
lib="$(cd "$(dirname "$0")/../lib" 2>/dev/null && pwd)/secret_shapes.py"
if [ ! -f "$lib" ]; then
  echo "REFUSED: $lib is missing. Run sync.py against this repo."
  exit 1
fi
# python3 first would find the Windows Store stub, which exists and does not run.
py=""
for candidate in python python3; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "import sys" >/dev/null 2>&1; then
    py="$candidate"
    break
  fi
done
if [ -z "$py" ]; then
  echo "REFUSED: no working python, so the lines cannot be scanned."
  exit 1
fi

# Every line in is "<commit> file:line: text"; every hit out is "<commit> file:line: <shape>".
LC_ALL=C awk -v allow="$allow" '
  FILENAME == ARGV[1] { loc[FNR] = $0; next }
  index($0, allow) == 0 { print loc[FNR] ": " $0 }
' "$work/locs" "$work/texts" > "$work/lines" || unread

# The scanner's error output is discarded, as it could quote a line. Exit 1 with no output
# is an uncaught Python error, not a match.
"$py" "$lib" < "$work/lines" > "$work/hits" 2>/dev/null
code=$?
if [ "$code" -eq 0 ] && [ ! -s "$work/hits" ]; then
  echo "No credential-shaped strings in the lines being pushed."
  exit 0
fi
if [ "$code" -ne 1 ] || [ ! -s "$work/hits" ]; then
  echo "REFUSED: the secret scanner did not finish (exit $code), so this push was not fully scanned."
  exit 1
fi
found="$(sort -u "$work/hits")"

echo "REFUSED: $(printf '%s\n' "$found" | grep -c .) line(s) look like a committed credential."
# Report where, never what. Printing the match would copy the secret into the
# hook's output and from there into the published gate report.
printf '%s\n' "$found" | cut -d: -f1,2 | sed 's/^/  /'
echo ""
echo "Once pushed, a key is in history for good and the only remedy is rotation."
echo "Move it to an untracked .env, or if the line is genuinely not a secret,"
echo "add '$allow' to it."
echo "Fix it in the commit named, by amending or rebasing: a later commit that removes"
echo "the line does not take it out of the push. The allow marker too must be on the"
echo "line in the commit that adds it."
exit 1
