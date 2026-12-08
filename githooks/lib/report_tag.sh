#!/bin/sh
################################################################################
# File: report_tag.sh
# Path: {PROJECT_ROOT}/githooks/lib/report_tag.sh
# Created by: Ryan Severe
# Created: 2026-11-29
# Last Updated: 2026-12-07
# Description: Sourced by the pre-push hook, the lane command and the tests gate.
#              Four functions. publish_report_tag TAG FILE MESSAGE REMOTE stores
#              FILE as the one report.json of a tag and pushes the tag, returning
#              non-zero when the push fails. It prints nothing: each caller words
#              its own failure. json_escape turns text on stdin into a JSON string
#              body, and json_list turns lines on stdin into a JSON array of
#              strings. newest_report_tests_status SHA prints what the newest local
#              push report of a commit shows of the tests gate: pass, fail, other,
#              no-tests, none or unreadable.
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


# A gate's detail as a JSON string body. Colour sequences (ESC [ ... letter) are removed
# whole, then every control character JSON forbids raw is dropped, after newlines become
# spaces: coloured test output once made report.json invalid, so CI showed a parse error
# in place of the gates' findings.
json_escape() {
  je_esc="$(printf '\033')"
  sed -e "s/${je_esc}\[[0-9;]*[A-Za-z]//g" -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/\t/\\t/g' \
    | tr '\n' ' ' | tr -d '\000-\037'
}

json_list() {
  # Lines on stdin as a JSON array of strings.
  jl_first=1
  printf '['
  while IFS= read -r jl_item; do
    [ "$jl_first" -eq 1 ] || printf ', '
    jl_first=0
    printf '"%s"' "$(printf '%s' "$jl_item" | json_escape)"
  done
  printf ']'
}

# $1 tag name, $2 a file holding the report's JSON, $3 the commit message, $4 the remote.
# The push is the thing that has to have happened, not the update-ref: a report that
# never reached the remote is indistinguishable from one never written.
publish_report_tag() {
  rt_blob="$(git hash-object -w "$2")" || return 1
  rt_tree="$(printf '100644 blob %s\treport.json\n' "$rt_blob" | git mktree)" || return 1
  rt_object="$(git commit-tree "$rt_tree" -m "$3")" || return 1
  git update-ref "refs/tags/$1" "$rt_object" || return 1
  GATE_REPORT_PUSH=1 git push --quiet "$4" "refs/tags/$1"
}

# $1 a full commit sha. Prints one word for what the newest local push report of that
# commit shows of the tests gate, and returns 0: pass, fail, other (any other status),
# no-tests (a readable report with no tests entry), none (no local report), or unreadable
# (the tags cannot be listed, or the report cannot be read). It prints nothing else, makes
# no network call, and reads local tags only. A tag ending '<sha>-pre-merge' is a lane
# result, not a push report, and is never counted. The newest is the greatest stamp in the
# tag's name. sed and grep only: the hook writes one gate per line, quotes in a detail
# escaped, so the tests entry is the line that begins with it, never one that merely
# contains the text.
newest_report_tests_status() {
  nr_sha="$1"
  case "$nr_sha" in
    ''|*[!0-9a-f]*) echo unreadable; return 0 ;;
  esac
  nr_refs="$(git for-each-ref --format='%(refname)' 'refs/tags/gate-report/**' 2>/dev/null)" || {
    echo unreadable
    return 0
  }
  nr_tag="$(printf '%s\n' "$nr_refs" | grep -E "^refs/tags/gate-report/[^/]+/$nr_sha\$" | sort | tail -n 1)"
  if [ -z "$nr_tag" ]; then
    echo none
    return 0
  fi
  nr_json="$(git show "$nr_tag:report.json" 2>/dev/null)" || {
    echo unreadable
    return 0
  }
  if ! printf '%s\n' "$nr_json" | grep -q '^[[:space:]]*"gates"[[:space:]]*:'; then
    echo unreadable
    return 0
  fi
  nr_line="$(printf '%s\n' "$nr_json" | grep -m 1 '^[[:space:]]*"tests": {"status": "')"
  if [ -z "$nr_line" ]; then
    echo no-tests
    return 0
  fi
  nr_status="$(printf '%s\n' "$nr_line" | sed 's/^[[:space:]]*"tests": {"status": "\([^"]*\)".*/\1/')"
  case "$nr_status" in
    pass|fail) echo "$nr_status" ;;
    *) echo other ;;
  esac
  return 0
}
