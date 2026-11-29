#!/bin/sh
################################################################################
# File: report_tag.sh
# Path: {PROJECT_ROOT}/githooks/lib/report_tag.sh
# Created by: Ryan Severe
# Created: 2026-11-29
# Last Updated: 2026-11-29
# Description: Sourced by the pre-push hook and the lane command.
#              publish_report_tag TAG FILE MESSAGE REMOTE stores FILE as the one
#              report.json of a tag and pushes the tag, returning non-zero when
#              the push fails. It prints nothing: each caller words its own
#              failure.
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
