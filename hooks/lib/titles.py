#!/usr/bin/env python3
################################################################################
# File: titles.py
# Path: {PROJECT_ROOT}/.claude/hooks/lib/titles.py
# Created by: Ryan Severe
# Created: 2026-12-21
# Last Updated: 2026-12-21
# Description: Shared reading of a session's title, for the hooks that grade it
#              or report it. Finds the latest title in the transcript, loads the
#              status-prefix vocabulary (prefixes.yaml) and matches a prefix to
#              its entry. Moved here from hooks/title-prefix/hook.py when a second
#              hook, hooks/activity, began to read the title too.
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

import json
import re
from pathlib import Path

TITLE_TOOL = "mcp__ccd_session_mgmt__set_session_title"
# A title is "<prefix> - <session name>".
SEPARATOR = " - "
# What an entry's optional `activity` may be: the session is waiting on something it started, or
# its work is over. An entry without it is idle between turns.
ACTIVITY_MARKS = ("waiting", "over")


def latest_title(transcript: Path) -> str | None:
    """The title of the last set_session_title call for "self", or None when there is none.
    OSError when the transcript cannot be read."""
    title = None
    with transcript.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            message = entry.get("message") if isinstance(entry, dict) else None
            blocks = message.get("content") if isinstance(message, dict) else None
            if not isinstance(blocks, list):
                continue
            for block in blocks:
                if not (isinstance(block, dict) and block.get("type") == "tool_use"
                        and block.get("name") == TITLE_TOOL):
                    continue
                args = block.get("input")
                if (isinstance(args, dict) and args.get("session_id") == "self"
                        and isinstance(args.get("title"), str)):
                    title = args["title"]
    return title


def load_entries(path: Path) -> list[dict]:
    """The vocabulary entries in file order. OSError or ValueError when unusable."""
    import yaml  # not at import: a missing library must be a reported failure, not a crash

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"not valid YAML: {exc}") from exc
    entries = data.get("prefixes") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise ValueError("no prefixes list")
    for entry in entries:
        if not (isinstance(entry, dict) and entry.get("rule") in ("ask", "no-ask", "unchecked")
                and (isinstance(entry.get("prefix"), str) or isinstance(entry.get("pattern"), str))
                and ("activity" not in entry or entry["activity"] in ACTIVITY_MARKS)):
            raise ValueError(f"bad entry {entry!r}")
    return entries


def match(entries: list[dict], prefix: str) -> dict | None:
    """The first entry that matches the prefix, case-insensitively."""
    for entry in entries:
        if "prefix" in entry and prefix.lower() == entry["prefix"].lower():
            return entry
        if "pattern" in entry and re.fullmatch(entry["pattern"], prefix, re.IGNORECASE):
            return entry
    return None
