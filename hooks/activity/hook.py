#!/usr/bin/env python3
################################################################################
# File: hook.py
# Path: {PROJECT_ROOT}/.claude/hooks/activity/hook.py
# Created by: Ryan Severe
# Created: 2026-12-21
# Last Updated: 2026-12-21
# Description: Claude Code hook for UserPromptSubmit, Stop, Interrupt, StopFailure
#              and SessionEnd. Takes the workstream's name from the session's
#              title and runs the rendered activity.py to say a turn started,
#              finished, was cut off, or that the session ended. An observer: it
#              gives up after a few seconds, never blocks or sends a turn back,
#              always exits 0, and sends a name, the session id, an action and
#              what comes next, never any of the conversation.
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
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
# The vocabulary the title hook grades by, rendered beside it.
PREFIXES = Path(__file__).resolve().parents[1] / "title-prefix" / "prefixes.yaml"
# Where sync renders the command in every repository.
COMMAND = Path(".github") / "scripts" / "activity.py"
# The command holds the service's time limit; this only backstops the command itself.
COMMAND_TIMEOUT = 6
URL_VAR = "AGENT_ACTIVITY_URL"
TOKEN_VAR = "AGENT_ACTIVITY_TOKEN"
# activity.py's exit code for a turn-start whose workstream the service does not know.
NOT_KNOWN = 3
# What Claude Code names each event in the payload's hook_event_name.
TURN_START = "UserPromptSubmit"
TURN_END = "Stop"
CUT_OFF = ("Interrupt", "StopFailure")
SESSION_END = "SessionEnd"
EVENTS = (TURN_START, TURN_END, *CUT_OFF, SESSION_END)


def find_command(start: Path | None = None) -> Path | None:
    """The rendered command, from the nearest ancestor of this file that holds it."""
    here = (start or Path(__file__)).resolve().parent
    for directory in (here, *here.parents):
        candidate = directory / COMMAND
        if candidate.is_file():
            return candidate
    return None


def actions(event: str, entry: dict) -> list[str]:
    """The arguments after the workstream and session that say what happened: turn-start, or
    turn-end with what the session does next. The prefix's entry decides it only when a turn
    finishes; a cut-off turn is idle and a session that ended is over."""
    if event == TURN_START:
        return ["turn-start"]
    if event == SESSION_END:
        return ["turn-end", "--then", "over"]
    then = entry.get("activity", "idle") if event == TURN_END else "idle"
    return ["turn-end", "--then", then]


def title_parts(title: str | None) -> tuple[str, str] | None:
    """The prefix and the name of a title, or None when it is not a workstream: no title yet,
    no separator, or nothing after it."""
    import titles

    if title is None or titles.SEPARATOR not in title:
        return None
    prefix, name = (part.strip() for part in title.split(titles.SEPARATOR, 1))
    return (prefix, name) if name else None


def workstream(title: str | None, entries: list[dict]) -> tuple[str, dict] | None:
    """The name and the prefix entry of a title that is a workstream, or None."""
    import titles

    parts = title_parts(title)
    if parts is None:
        return None
    entry = titles.match(entries, parts[0])
    return None if entry is None else (parts[1], entry)


def not_known_line(name: str) -> str:
    """The one line the session reads when the service does not know its workstream."""
    script = f"python {COMMAND.as_posix()}"
    return (f"This session's workstream {name!r} is not on the activity board yet. Say what you "
            f"are working on: run `{script} list` to see the names, then `{script} set "
            f"--workstream {shlex.quote(name)} --product KEY --component ID`, or `{script} set "
            f"--workstream {shlex.quote(name)} --other` when no map covers it.")


def first_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return re.sub(r"^activity:\s*", "", lines[0]) if lines else "no reason given"


def say(text: str) -> None:
    print("activity: " + " ".join(text.split()), file=sys.stderr)  # always one line


def main() -> int:
    sys.path.insert(0, str(LIB))
    import hookio  # the shared runtime library, rendered beside this hook's folder
    import titles  # the title reading, shared with the title hook

    if hookio.hooks_off():
        return 0
    # Neither variable set means the feature is not set up here: silent, and nothing runs.
    if not (os.environ.get(URL_VAR, "").strip() or os.environ.get(TOKEN_VAR, "").strip()):
        return 0
    payload, problem = hookio.read_payload(sys.stdin.buffer)
    if payload is None:
        say(f"unreadable payload ({problem}), so nothing was sent")
        return 0
    event = payload.get("hook_event_name")
    if event not in EVENTS:
        say(f"no known event in the payload ({event!r}), so nothing was sent")
        return 0
    transcript = payload.get("transcript_path")
    if not isinstance(transcript, str) or not transcript:
        say("no transcript_path in the payload, so nothing was sent")
        return 0
    try:
        title = titles.latest_title(Path(transcript))
    except OSError as exc:
        say(f"transcript unreadable ({exc}), so nothing was sent")
        return 0
    # A title that is not a workstream stays silent, whatever state prefixes.yaml is in.
    if title_parts(title) is None:
        return 0
    try:
        found = workstream(title, titles.load_entries(PREFIXES))
    except (OSError, ValueError, ImportError, re.error) as exc:
        say(f"prefixes.yaml unusable ({exc}), so nothing was sent")
        return 0
    if found is None:
        return 0
    name, entry = found
    command = find_command()
    if command is None:
        say(f"{COMMAND.as_posix()} not found above {Path(__file__).parent}, so nothing was sent")
        return 0
    session = payload.get("session_id")
    argv = [sys.executable, "-B", str(command), *actions(event, entry), f"--workstream={name}"]
    if isinstance(session, str) and session:
        argv.append(f"--session={session}")
    try:
        ran = subprocess.run(argv, capture_output=True, timeout=COMMAND_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        say(f"the command did not run ({type(exc).__name__}), so nothing was sent")
        return 0
    if ran.returncode == 0:
        return 0
    if ran.returncode == NOT_KNOWN and event == TURN_START:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": TURN_START,
                                                 "additionalContext": not_known_line(name)}}))
        return 0
    say(f"not sent (exit {ran.returncode}): "
        + first_line(ran.stderr.decode("utf-8", errors="replace")))
    return 0


def run() -> int:
    """main(), and nothing it does wrong ever becomes a nonzero exit."""
    try:
        return main()
    except Exception as exc:  # an observer must not get in the way, whatever broke
        say(f"failed ({type(exc).__name__}), so nothing was sent")
        return 0


if __name__ == "__main__":
    sys.exit(run())
