#!/bin/sh
################################################################################
# File: pushed_lines.sh
# Path: {PROJECT_ROOT}/githooks/lib/pushed_lines.sh
# Created by: Ryan Severe
# Created: 2026-12-22
# Last Updated: 2026-12-22
# Description: Sourced by gates that read the text a push adds. pushed_lines
#              WORK LOCAL [EXCLUDE...] reads the added lines of every commit in
#              the range, not only the net change, and fails when any step does.
#              read_added WORK turns WORK/diff into WORK/locs and WORK/texts,
#              line for line: where each added line is, and its text. Shared by
#              the secret scan and the leak denylist gate.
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


# Sourced, so no `set` here: it would leak into the caller.

# Appends to WORK/locs and WORK/texts, which the caller creates empty first. A location is
# "<12 characters of the commit> <path>:<line>", or "tip <path>:<line>" for a diff of two
# trees, which names no commit. Headers are told from content by position: inside a hunk
# every line is content, whatever its text looks like. A combined diff has one marker
# column per parent, and a line is added only when every column is "+": a "+" in only some
# came from a parent, which is read as its own commit or is from before the range.
read_added() {
  LC_ALL=C awk -v locs="$1/locs" -v texts="$1/texts" '
    BEGIN { commit = "tip" }
    /^@@/ {
      match($0, /^@+/); columns = RLENGTH - 1
      split($(columns + 2), range, ","); line = substr(range[1], 2) + 0
      next
    }
    /^diff / { columns = 0; next }
    length($0) >= 40 && /^[0-9a-f]+$/ { columns = 0; commit = substr($0, 1, 12); next }
    columns == 0 {
      if (/^\+\+\+ /) {
        file = substr($0, 5)
        sub(/\t$/, "", file)
        # git quotes a path with unusual bytes, and the b/ is then inside the quotes.
        if (!sub(/^b\//, "", file)) sub(/^"b\//, "\"", file)
      }
      next
    }
    {
      markers = substr($0, 1, columns)
      if (markers ~ /[-\\]/) next
      if (markers !~ / /) {
        print commit " " file ":" line >> locs
        print substr($0, columns + 1) >> texts
      }
      line++
    }
  ' "$1/diff"
}

# Reads every commit reachable from LOCAL and not excluded. Files, not a pipe, so no exit
# code is lost.
pushed_lines() {
  pl_work="$1" pl_local="$2"
  shift 2
  git rev-list "$pl_local" "$@" > "$pl_work/commits" 2>/dev/null || return 1
  git -c core.quotePath=true diff-tree --stdin --root -r -p -c -M --unified=0 --no-color \
    --no-ext-diff < "$pl_work/commits" > "$pl_work/diff" 2>/dev/null || return 1
  read_added "$pl_work"
}
