#!/usr/bin/env python3
################################################################################
# File: rendered.py
# Path: {PROJECT_ROOT}/.claude/hooks/lib/rendered.py
# Created by: Ryan Severe
# Created: 2026-12-21
# Last Updated: 2026-12-21
# Description: Finds a file a render placed in the project, for the hooks that
#              run one: the nearest ancestor of the hook that holds it.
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


from __future__ import annotations

from pathlib import Path


def find_rendered(relative: Path, start: Path) -> Path | None:
    """The file `relative` under the nearest ancestor of `start` (the folder holding it
    first) that holds it, or None. `start` is resolved first."""
    here = start.resolve().parent
    for directory in (here, *here.parents):
        candidate = directory / relative
        if candidate.is_file():
            return candidate
    return None
