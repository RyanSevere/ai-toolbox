#!/bin/sh
################################################################################
# File: test_decl.sh
# Path: {PROJECT_ROOT}/githooks/lib/test_decl.sh
# Created by: Ryan Severe
# Created: 2026-11-29
# Last Updated: 2026-12-12
# Description: Sourced by the tests gate and the orphan gate. decl_commands FILE
#              prints one record for each 'run' line of a test-roots file, as
#              <lane><TAB><command>, with '-' for a plain 'run:' line,
#              'pre-merge' for a 'run pre-merge:' line and 'when:<patterns>'
#              (the patterns space-separated) for a 'run when <pattern> ...:'
#              line; a 'run' line with any other word before its colon is
#              refused, as is 'run when:' with no pattern and a line carrying
#              both 'pre-merge' and 'when'. decl_is_directive LINE
#              says whether a line is a directive of the tests gate rather than
#              a test root.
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


# One record per 'run' line, in file order. A commented line gives none, as the
# gate has always read it. A line the gate cannot read never decides what runs:
# it is named and the status is non-zero, so the caller refuses before anything
# starts.
decl_commands() {
  td_tab="$(printf '\t')"
  td_status=0
  while IFS= read -r td_line || [ -n "$td_line" ]; do
    td_line="$(printf '%s' "$td_line" | tr -d '\r' | sed 's/^[[:space:]]*//')"
    case "$td_line" in
      run:*|run[[:space:]]*:*) ;;
      *) continue ;;
    esac
    td_head="${td_line%%:*}"
    td_head="$(printf '%s' "$td_head" | sed 's/[[:space:]]*$//')"
    td_cmd="$(printf '%s' "${td_line#*:}" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
    case "$td_head" in
      run) td_lane="-" ;;
      "run pre-merge") td_lane="pre-merge" ;;
      "run when"|"run when"[[:space:]]*)
        # The patterns are kept as written, one space between them.
        td_patterns="$(printf '%s' "$td_head" | sed 's/^run[[:space:]]*when//; s/^[[:space:]]*//' | tr -s '[:space:]' ' ')"
        if [ -z "$td_patterns" ]; then
          echo "REFUSED: a 'run when' line names no pattern: $td_line"
          echo "Use 'run when <pattern> [<pattern> ...]: <command>', with at least one pattern."
          td_status=1
          continue
        fi
        td_lane="when:$td_patterns"
        ;;
      "run pre-merge when"|"run pre-merge when"[[:space:]]*)
        echo "REFUSED: a 'run' line cannot carry both 'pre-merge' and 'when': $td_line"
        echo "A 'run pre-merge:' line is the lane's and a 'run when <pattern>:' line is a push's; use one."
        td_status=1
        continue
        ;;
      *)
        echo "REFUSED: a 'run' line the gate cannot use: $td_line"
        echo "Use 'run: <command>' or 'run pre-merge: <command>'. Any other word before the colon is refused."
        td_status=1
        continue
        ;;
    esac
    [ -n "$td_cmd" ] || continue
    printf '%s%s%s\n' "$td_lane" "$td_tab" "$td_cmd"
  done < "$1"
  return "$td_status"
}

# Returns 0 for a line the tests gate owns, so a caller that reads roots from the
# same file does not take it for a path.
decl_is_directive() {
  case "$1" in
    run:*|"run pre-merge:"*|"run when:"*|"run when "*|parallel:*|link:*) return 0 ;;
  esac
  return 1
}
